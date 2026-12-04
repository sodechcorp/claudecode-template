# -*- coding: utf-8 -*-
"""Excel _meta シートへのメタデータ読み書き"""

import hashlib
import io
import json
import xml.etree.ElementTree as _ET
import zipfile
from pathlib import Path as _Path

from openpyxl import Workbook, load_workbook

META_SHEET = "_meta"

# _meta に保存しない大きなキー（describe は生の Salesforce レスポンスで巨大）
_EXCLUDE_KEYS = {"describe"}


# Excel セルの文字数上限は 32,767 文字なので分割して保存する
_CHUNK = 30000


def read_meta(source_file: str) -> dict | None:
    """既存 Excel の _meta シートからメタデータを読み込む。
    _meta シートが無いときは None を返す。読めないときは例外を上げる（None は新規作成として扱われ、改版履歴が消える）。"""
    try:
        # data_only=False: 「=」で始まるかたまりが数式として保存された旧版のファイルも、その文字列のまま読む
        wb = load_workbook(source_file, read_only=True, data_only=False)
        if META_SHEET not in wb.sheetnames:
            print(f"  [INFO] _meta シートなし: {source_file}")
            wb.close()
            return None
        ws = wb[META_SHEET]
        chunks = []
        for row in ws.iter_rows(min_col=1, max_col=1, values_only=True):
            if row[0] is not None:
                chunks.append(str(row[0]))
        wb.close()
        return json.loads("".join(chunks))
    except Exception as e:
        raise RuntimeError(f"_meta の読込に失敗: {source_file}: {e}（新規作成にすると改版履歴が消えるため書かずに止めた。"
                           f"ファイルは動かさずに報告する。作り直すなら担当者が別の場所へ移して再実行する）") from e


def write_meta(wb, data: dict):
    """Workbook に _meta シートを追加（非表示）。既存シートは上書き。
    JSON が 30,000 字を超える場合は複数行に分割して保存する。"""
    if META_SHEET in wb.sheetnames:
        del wb[META_SHEET]
    ws = wb.create_sheet(META_SHEET)
    ws.sheet_state = "hidden"
    json_str = json.dumps(data, ensure_ascii=False, default=str)
    for i, start in enumerate(range(0, len(json_str), _CHUNK)):
        cell = ws.cell(row=i + 1, column=1, value=json_str[start:start + _CHUNK])
        cell.data_type = "s"   # 「=」で始まるかたまりを数式として保存させない


def _meta_part_name(z: zipfile.ZipFile) -> str | None:
    """xlsx の中の _meta シートの部品名（xl/worksheets/sheetN.xml）。無ければ None。"""
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rid_attr = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    rid = next((s.get(rid_attr) for s in _ET.fromstring(z.read("xl/workbook.xml")).iter(f"{main}sheet")
                if s.get("name") == META_SHEET), None)
    for rel in _ET.fromstring(z.read("xl/_rels/workbook.xml.rels")) if rid else ():
        if rel.get("Id") == rid:
            target = rel.get("Target", "")
            return target.lstrip("/") if target.startswith("/") else "xl/" + target
    return None


def update_source_hash(source_file: str, source_hash: str) -> bool:
    """既存 Excel の _meta の source_hash だけを書き換える（バージョン・改版履歴・ほかのシートは変えない）。
    _meta シートの部品だけを差し替え、ほかの部品は中身をそのまま写す（openpyxl で読み直して保存すると、図の枠線の指定などが書き足される）。
    書き換えたら True。_meta が無い・値が同じ・差し替えられないときは何もせず False。"""
    meta = read_meta(source_file)
    if meta is None or not source_hash or meta.get("source_hash") == source_hash:
        return False
    meta["source_hash"] = source_hash
    # _meta シートの XML を、新規作成のときと同じ書き方（write_meta）で作る
    tmp_wb = Workbook()
    write_meta(tmp_wb, meta)
    buf = io.BytesIO()
    tmp_wb.save(buf)
    with zipfile.ZipFile(buf) as z:
        new_xml = z.read(_meta_part_name(z))
    orig = _Path(source_file).read_bytes()
    with zipfile.ZipFile(io.BytesIO(orig)) as zin:
        part = _meta_part_name(zin)
        # 文字列を共有文字列の表に置く書き方（t="s"）は、ほかの部品と切り離して差し替えられない
        if part is None or part not in zin.namelist() or b't="s"' in new_xml:
            return False
        items = [(info, new_xml if info.filename == part else zin.read(info.filename)) for info in zin.infolist()]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        for info, data in items:
            zout.writestr(info, data)
    # 書く前に、差し替えた後の中身から _meta を読み戻して確かめる
    try:
        if read_meta(io.BytesIO(out.getvalue())) != meta:
            return False
    except RuntimeError:
        return False
    warn = "  [WARN] ソースハッシュを _meta に保存できませんでした（ファイルを開いているアプリを閉じるか、読み取り専用を外して再実行すると保存されます）: "
    try:
        f = open(source_file, "r+b")   # 切り詰めずに開く。開けなければ何も書かない
    except OSError as e:
        print(f"{warn}{e}")
        return False
    with f:
        try:
            f.write(out.getvalue())
            f.truncate()
        except OSError as e:
            # 書いている途中で失敗したら元の中身に戻す（戻せなければ例外のまま止まる）
            f.seek(0)
            f.write(orig)
            f.truncate()
            print(f"{warn}{e}")
            return False
    print("  [INFO] 内容の差分が無いため、_meta のソースハッシュだけを更新しました")
    return True


def strip_meta(obj: dict) -> dict:
    """保存不要な大きなキーを除去した軽量メタデータを返す"""
    return {k: v for k, v in obj.items() if k not in _EXCLUDE_KEYS}


def compute_source_hash(paths: list) -> str:
    """複数ファイル／ディレクトリの SHA256 ハッシュを計算する。
    ディレクトリが渡された場合は配下の全ファイルを再帰展開する。
    パスでソートして順序を安定させる。
    """
    h = hashlib.sha256()
    all_files: list[str] = []
    for raw in paths:
        p = _Path(str(raw))
        if p.is_dir():
            all_files.extend(str(f) for f in p.rglob("*") if f.is_file())
        elif p.exists():
            all_files.append(str(p))
    for f in sorted(all_files):
        h.update(_Path(f).read_bytes())
    return h.hexdigest()


def get_stored_hash(source_file: str) -> str | None:
    """既存 Excel の _meta から source_hash を取得する。なければ None。"""
    meta = read_meta(source_file)
    return meta.get("source_hash") if meta else None
