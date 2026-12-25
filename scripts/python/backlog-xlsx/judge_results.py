# -*- coding: utf-8 -*-
"""backlog-xlsx / judge_results.py
test-spec.md の期待結果と証跡ファイルの実際の結果を突き合わせ、
OK/NG を判定する（テスト・検証シートは廃止済みのため xlsx への書き戻しは行わない。証跡はエビデンス.xlsx に集約）。

Usage:
    python judge_results.py \
      --issue-id GF-350 \
      --spec /path/to/test-spec.md \
      --evidence-dir /path/to/evidence/after \
      --out /path/to/judgment-result.json
"""

import argparse
import glob
import json
import os
import re
import shutil
import sys
from pathlib import Path

from _common import parse_test_spec, row_signature, spec_signature


def _next_archive_round(out_path: str) -> int:
    """out_path（judgment-result.json）に対応する既存の .R{N}.json の最大回次から次の回次番号を返す。"""
    base = os.path.splitext(out_path)[0]
    files = glob.glob(base + ".R*.json")
    nums = [int(m.group(1)) for f in files for m in [re.search(r'\.R(\d+)\.json$', f)] if m]
    return (max(nums) if nums else 0) + 1


def _archive_previous_round(out_path: str) -> None:
    """判定結果を上書きする前に、まだ退避されていない前回の judgment-result.json を
    R{N}.json として退避する（自己防衛）。

    回次退避（前回データのアーカイブ）は Phase A では行わない設計のため（`.claude/commands/test.md` 参照）、
    判定側（judgment-result.json）の退避責務は本関数が単独で担う。会話の流れで判定だけを
    直接再実行するショートカットを踏んでも、ここで自己防衛することで判定履歴を保護する
    （証跡ディレクトリの退避は auto-evidence-runner 側が証跡採取開始前に行う）。
    """
    if not os.path.isfile(out_path):
        return
    archive_n = _next_archive_round(out_path)
    archived_json = f"{os.path.splitext(out_path)[0]}.R{archive_n}.json"
    if not os.path.isfile(archived_json):
        shutil.copy2(out_path, archived_json)
        print(f"[INFO] 回次退避（自己防衛）: {archived_json}")


# ── 証跡ファイル探索 ────────────────────────────────────────────────────────

# 種別別サブディレクトリ（複合種別 "AnonApex + SOQL" 等にも対応）
_SHUBETSU_SUBDIR = {
    "SOQL": "soql",
    "AnonApex": "apex",
    "UI": "screen",
    "メタ確認": "meta",
    "ファイル確認": "meta",
}

# サブディレクトリ → 種別ラベル群（meta は複数ラベルが乗るため list）
_SUBDIR_SHUBETSU_LABELS: dict = {}
for _label, _subdir in _SHUBETSU_SUBDIR.items():
    _SUBDIR_SHUBETSU_LABELS.setdefault(_subdir, []).append(_label)


# spec の全 TC の No（main が読む）。英字の枝番の TC（TC-006 と TC-006b、TC-P2 と TC-P2C）の証跡を分けるのに使う
_SPEC_NOS: tuple = ()


def _set_spec_nos(nos) -> None:
    global _SPEC_NOS
    _SPEC_NOS = tuple(n for n in nos if n)


def _tc_prefix_gate(fname: str, tc_no: str) -> bool:
    """ファイル名が tc_no で始まり（大文字・小文字は区別しない。generate_evidence_xlsx.py・cleanup_evidence.py と同じ）、
    tc_no が数字で終わるなら直後が数字でない（＝ TC-1 が TC-10 等の別 TC に誤マッチしない）。英字で終わる No（TC-006b）は
    直後を問わない（TC-006b2・TC-006bre 等の撮り直しもその TC の証跡）"""
    return bool(tc_no) and fname.lower().startswith(tc_no.lower()) \
        and (tc_no[-1].isalpha() or not fname[len(tc_no):len(tc_no) + 1].isdigit())


def _tc_prefix_match(fname: str, tc_no: str) -> bool:
    """ファイル名が tc_no の証跡か（境界チェック付き前方一致。_tc_prefix_gate）。spec の No（_SPEC_NOS）があれば、ファイル名が
    当たる spec の No のうち最も長いものだけを持ち主にする（TC-006 と TC-006b があれば TC-006b_… は TC-006b の証跡で、
    TC-006 からは外す。TC-P2 と TC-P2C も同じ。spec に無い枝番〔TC-010b・TC-009re 等の撮り直し〕は枝番の無い TC の証跡のまま。
    generate_evidence_xlsx.py の find_evidence_files・cleanup_evidence.py の _tc_num と同じ分け方）"""
    if not _tc_prefix_gate(fname, tc_no):
        return False
    owners = [o for o in _SPEC_NOS if _tc_prefix_gate(fname, o)]
    return not owners or len(max(owners, key=len)) <= len(tc_no)


def find_evidence_files(evidence_dir: str, tc_no: str, shubetsu: str, allow_before: bool = False) -> list:
    """証跡ディレクトリから TC-001 に対応する全ファイルを返す（複数証跡・分岐ラベル対応）。
    allow_before=True（前後比較・Phase3 Before 参照の TC）の場合のみ、after/ に無ければ before/ を探す
    （SOQL の before は after の代わりにしない）。
    それ以外で before/ に代替すると、操作途中で失敗し after 証跡が無い TC が操作前の画面で判定され偽 OK になる。"""
    # " + " で分割して各サブディレクトリを収集（重複なし・順序維持）
    subdirs_ordered = []
    seen_subdirs: set = set()
    for part in re.split(r'\s*\+\s*', shubetsu):
        sd = _SHUBETSU_SUBDIR.get(part.strip(), "")
        if sd and sd not in seen_subdirs:
            seen_subdirs.add(sd)
            subdirs_ordered.append(sd)

    search_dirs = [os.path.join(evidence_dir, sd) for sd in subdirs_ordered]
    search_dirs.append(evidence_dir)

    found = []
    seen: set = set()
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for fname in sorted(os.listdir(d)):
            # before / リサイズ済みサムネイルは対象外
            if "_before." in fname or "_resized." in fname:
                continue
            if _tc_prefix_match(fname, tc_no):
                fpath = os.path.join(d, fname)
                if fpath not in seen:
                    seen.add(fpath)
                    found.append(fpath)

    # after/ で見つからない場合は sibling の before/ も検索（Before 証跡ケース: TC-016 等）
    if not found and allow_before:
        before_dir = os.path.join(os.path.dirname(os.path.abspath(evidence_dir)), "before")
        if os.path.isdir(before_dir):
            for fname in sorted(os.listdir(before_dir)):
                if "_resized." in fname:          # サムネイルは除外
                    continue
                if _tc_prefix_match(fname, tc_no):
                    fpath = os.path.join(before_dir, fname)
                    # SOQL の before（soql_evidence.py の証跡）は after の代わりにしない
                    if fname.lower().endswith(".txt") and _read_text_evidence(fpath).lstrip("= \r\n").startswith("SOQL 証跡"):
                        continue
                    if fpath not in seen:
                        seen.add(fpath)
                        found.append(fpath)

    return found


def find_evidence_file(evidence_dir: str, tc_no: str, shubetsu: str, allow_before: bool = False) -> str:
    """後方互換: 最初の1ファイルのみ返す。"""
    files = find_evidence_files(evidence_dir, tc_no, shubetsu, allow_before)
    return files[0] if files else ""


def find_prefix_mismatch_files(evidence_dir: str, tc_no: str) -> list:
    """通常の prefix 一致で証跡が見つからない場合の診断用: TC- 接頭辞の有無違いで
    一致しそうなファイル（証跡採取エージェントが命名規約からズレて出力した疑い）を探す。
    tc_no='TC-001' なら '001' 始まりを、tc_no='001' なら 'TC-001' 始まりを探す。"""
    alt_prefix = tc_no[3:] if tc_no.startswith("TC-") else f"TC-{tc_no}"
    if not alt_prefix:
        return []
    found = []
    for root, _dirs, files in os.walk(evidence_dir):
        for fname in sorted(files):
            if "_before." in fname or "_resized." in fname:
                continue
            if fname.startswith(alt_prefix):
                found.append(os.path.join(root, fname))
    return found


def evidence_fingerprint(evidence_dir: str, tc_no: str, shubetsu: str, allow_before: bool = False):
    """TC に対応する全証跡ファイルの最終更新時刻の最大値を返す（差分再実行の stale reuse 検出用）。
    証跡ファイルが1つも無い場合は None を返す。"""
    files = find_evidence_files(evidence_dir, tc_no, shubetsu, allow_before)
    if not files:
        return None
    try:
        return max(os.path.getmtime(f) for f in files)
    except OSError:
        return None


# ── 判定ロジック ─────────────────────────────────────────────────────────────

def _read_text_evidence(path: str) -> str:
    """UTF-16 LE 自動検出してテキストを読む。"""
    try:
        raw = Path(path).read_bytes()
        if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
            return raw.decode("utf-16", errors="replace")
        elif len(raw) > 1 and raw[1] == 0x00:
            return raw.decode("utf-16-le", errors="replace")
        else:
            return raw.decode("utf-8", errors="replace")
    except Exception:
        return ""


# 空撮り検出のしきい値（DOM 可視文字数）。Lightning シェルのメニュー等を含んでもこの程度は残るため、
# これを下回る場合は「画面がほぼ空白のまま撮影された」疑いとして扱う。
_BLANK_DOM_CHAR_THRESHOLD = 300


def _kiki_match_keys(kiki: str) -> list:
    """期待結果(kiki)から実際に照合すべきキーワードを抽出する。
    「」『』で値が引用されている場合はその中身のみを照合キーとする
    （周辺の説明文「エラーメッセージ『◯◯』が表示される」等は証跡に
    逐語で出現しないため、放置すると verbose な期待結果が構造的に
    誤NGになる）。引用符が無ければ kiki 全体を単一キーとする
    （従来の逐語一致にフォールバック・後方互換）。
    """
    quoted = re.findall(r"[「『]([^」』]+)[」』]", kiki)
    return quoted if quoted else ([kiki] if kiki else [])


def _kiki_matches(kiki: str, search_scope: str) -> bool:
    """kiki の照合キー（複数なら AND）が search_scope に全て含まれるか判定する。"""
    keys = _kiki_match_keys(kiki)
    if not keys:
        return True
    scope_l = search_scope.lower()
    return all(k.lower() in scope_l for k in keys)


def _unquote(s: str) -> str:
    """照合対象の文字列から引用符（「」『』）を除去する。証跡側には引用符が出現しないため、
    残したまま照合すると否定確認は常に「なし」（偽OK）、アンカーは常に「未検出」（偽NG）になる。"""
    return re.sub(r"[「」『』]", "", s or "").strip()


def _ai_pending(reason: str, actual: str = "AI判定待ち") -> dict:
    """機械判定では信頼できる結論を出せないケース。人間の目視には回さず、/test Phase D-2 で
    AI が証跡と期待値を読んで OK/NG を確定する（apply_ai_judgment.py で反映）。"""
    return {"ok": None, "ai": True, "actual": actual, "reason": reason}


# SOQL 期待値の「項目=値」表記（例: IsLease__c=false）。soql_evidence.py の証跡は
# 「列名 | 値」の表形式のため、逐語の部分一致では照合できない。
# 空白・カンマを含む値は '…' か「…」で囲む（例: valueName='Life card business'）
_FIELD_PAIR_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*)\s*[=＝]\s*('[^']*'|「[^」]*」|[^\s,、;；/]+)")


def _field_pairs(kiki: str) -> list:
    return [(f, _unquote(v[1:-1] if len(v) >= 2 and v[0] == v[-1] == "'" else v)) for f, v in _FIELD_PAIR_RE.findall(kiki or "")]


def _parse_soql_table(scope: str):
    """soql_evidence.py の表形式（ヘッダー行 / 区切り行 / データ行）を (headers, rows) に分解する。
    表が見つからなければ None を返す。"""
    lines = (scope or "").splitlines()
    for i in range(len(lines) - 1):
        sep = lines[i + 1].strip()
        if not lines[i].strip() or not re.fullmatch(r"-+(?:-\+-+)*", sep):
            continue
        headers = [h.strip() for h in lines[i].split(" | ")]
        rows = []
        for line in lines[i + 2:]:
            if not line.strip():
                break
            cells = [c.strip() for c in line.split(" | ")]
            if len(cells) != len(headers):
                break
            rows.append(dict(zip(headers, cells)))
        return headers, rows
    return None


def _norm_val(v: str) -> str:
    v = (v or "").strip().lower()
    return "" if v in ("null", "none") else v


def _table_pair_hits(table, pairs):
    """期待値の「項目=値」を全て満たす行を返す。期待値の項目が表に無ければ None（表照合不可）。"""
    headers, rows = table
    by_lower = {h.lower(): h for h in headers}
    usable = [(by_lower[f.lower()], v) for f, v in pairs if f.lower() in by_lower]
    if not pairs or len(usable) != len(pairs):
        return None
    return [r for r in rows if all(_norm_val(r.get(h, "")) == _norm_val(v) for h, v in usable)]


def _parse_positive_anchor(kiki: str):
    """期待結果からポジティブアンカー形式（test-pattern-map.md 準拠）を抽出する。
    形式: "画面描画確認: {アンカー} が表示 / 非表示確認: {対象} が非表示"
    見つからない場合は (None, None) を返す（アンカー未指定の旧形式 spec）。
    """
    m_anchor = re.search(r"画面描画確認\s*[:：]\s*(.+?)\s*が表示", kiki)
    m_target = re.search(r"非表示確認\s*[:：]\s*(.+?)\s*が非表示", kiki)
    if m_anchor and m_target:
        return _unquote(m_anchor.group(1)), _unquote(m_target.group(1))
    return None, None


def _parse_kiki_by_shubetsu(kiki: str) -> dict:
    """期待結果が種別ラベル（UI/SOQL/AnonApex/メタ確認/ファイル確認）ごとに "/" 区切りで
    書き分けられている場合、種別→期待値の dict を返す。
    例: "UI:取引は開始されています / SOQL:3件" → {"UI": "取引は開始されています", "SOQL": "3件"}
    複合種別（例 "UI + SOQL"）の TC で証跡ごとに期待値が異なる場合に使う（test-spec-builder.md 参照）。
    セグメントが1つしかない、またはラベル形式に一致しないセグメントが混じる場合は {} を返し、
    従来どおり kiki 全文を全証跡に共通適用させる（後方互換）。
    """
    labels = "|".join(re.escape(l) for l in _SHUBETSU_SUBDIR)
    # 値に "/" を含む場合（日付 2026/07/18 等）に分割が崩れないよう、前後に空白のある " / " を
    # 優先して区切りとみなし、ラベル形式に一致しない場合のみ従来の "/" 分割を試す
    for splitter in (r"\s+/\s+", r"/"):
        segments = [s.strip() for s in re.split(splitter, kiki)]
        if len(segments) < 2:
            continue
        parsed = {}
        for seg in segments:
            m = re.match(rf"^({labels})\s*[:：]\s*(.+)$", seg)
            if not m:
                parsed = {}
                break
            parsed[m.group(1)] = m.group(2).strip()
        if parsed:
            return parsed
    return {}


def _is_blank_dom(text: str) -> bool:
    """DOM スナップショットが空撮り（前提データ未成立等で画面がほぼ空白）の疑いがあるかを判定する。"""
    return len(re.sub(r"\s+", "", text or "")) < _BLANK_DOM_CHAR_THRESHOLD


# Salesforce 標準エラー画面のシグネチャ（日英）。撮っただけで中身を見ずに OK にするのを防ぐ最終ガード。
_SF_ERROR_SIGNATURES = [
    "問題が発生しました",
    "問題が発生しているようです",
    "is malformed",
    "関連リストはレイアウトにありません",
    "権限が不十分です",
    "Insufficient Privileges",
    "このページには到達できません",
    "URL No Longer Exists",
    "予期しないエラーが発生しました",
    "Unexpected Error",
]

# ログイン画面（セッション失効でリダイレクトされた場合）特有の複合マーカー（日英）。
# 単一キーワード（例:「ユーザー名」）だけで判定すると Setup の User 詳細/編集画面の
# フィールドラベルとも一致してしまうため、ログインフォーム特有の複数マーカーが
# 揃って出現した場合のみ検知する（グループ内は AND・グループ間は OR）。
# ui-evidence-runner.md 側は採取時に page.url() で URL ベースのセッション失効検知を
# 行うが、judge_results.py は保存済み DOM テキストのみを再検査する独立経路であり
# URL 情報を持たないため、DOM 内の複合マーカーで同じ事象を検知する。
_LOGIN_SCREEN_MARKER_GROUPS = [
    ["ユーザー名", "ログイン情報を保存する", "パスワードをお忘れですか"],
    ["Username", "Remember me", "Forgot Your Password"],
]


def _detect_login_screen(text: str, kiki: str) -> bool:
    """DOM/証跡テキストがログイン画面（セッション失効によるリダイレクト）である
    疑いを検知する。いずれかのマーカーグループが全て出現した場合のみ true を返す。
    期待結果(kiki)自体が該当グループを含む場合は正当なテストとみなし検知しない。"""
    if not text:
        return False
    kiki_l = (kiki or "").lower()
    text_l = text.lower()
    for group in _LOGIN_SCREEN_MARKER_GROUPS:
        if all(m.lower() in kiki_l for m in group):
            continue
        if all(m.lower() in text_l for m in group):
            return True
    return False


def _detect_sf_error(text: str, kiki: str) -> str:
    """DOM/証跡テキストに Salesforce 標準エラー画面のシグネチャが含まれるか検知する。
    期待結果(kiki)自体にそのシグネチャが含まれる場合は、エラーメッセージの表示を
    検証する正当なテスト（バリデーション/権限エラー確認等）とみなし検知しない。
    セッション失効によるログイン画面へのリダイレクトも _detect_login_screen で
    併せて検知する（URL 情報を持たないため DOM 内複合マーカーで判定）。
    見つからなければ "" を返す。"""
    if not text:
        return ""
    kiki_l = (kiki or "").lower()
    for sig in _SF_ERROR_SIGNATURES:
        if sig.lower() in kiki_l:
            continue
        if sig.lower() in text.lower():
            return sig
    if _detect_login_screen(text, kiki):
        return "セッション失効(ログイン画面へ遷移)"
    return ""


def _validate_png(path: str) -> tuple:
    """PNGとして実際にデコード可能か検証する。

    サイズチェックのみでは、Playwright の screenshot を経由せず文字列生成だけで
    「1000バイト以上のダミーファイル」を作っても素通りしてしまう。ここで PIL に
    よる実デコードを通すことで、本物の画像データではないファイル（捏造・破損）を
    機械的に弾く（DOM内容照合と並ぶ「実際に画面操作で撮影されたか」の最終ガード）。
    """
    try:
        from PIL import Image as PILImage
    except ImportError:
        return True, "PIL未導入のため画像検証スキップ"
    try:
        with PILImage.open(path) as img:
            w, h = img.size
            img.verify()
        if w < 50 or h < 50:
            return False, f"画像サイズが異常に小さい ({w}x{h})"
        return True, f"{w}x{h}"
    except Exception as e:
        return False, f"PNGとしてデコード不可（{e}）"


def _mentions_no_error(kiki: str, judge_method: str) -> bool:
    """期待結果・判定方法に例外・エラーが起きない旨の判定語があるか（値の中・否定の言い方も含む部分一致）。"""
    return any(re.search(r"例外なし|エラーなし|(?:例外|エラー)が(?:発生し|起き)ない|正常終了", re.sub(r"[\s。．.]", "", t))
               for t in (kiki, judge_method))


def _expects_no_error(kiki: str) -> bool:
    """期待結果が例外なく完了することだけか（test-spec-builder.md の `例外なし` と同じ意味の短い言い方）。値の併記・
    値そのもの（Status__c=正常終了）・否定（正常終了しない）など、それ以外の言い方は当たらない。"""
    return bool(re.fullmatch(r"(?:例外|エラー)(?:なし|が(?:発生し|起き)ない(?:こと)?)|正常終了(?:する(?:こと)?)?",
                             re.sub(r"[\s。．.]", "", kiki)))


def _no_error_only_pending() -> dict:
    """期待結果が例外なし系の判定語だけ（_expects_no_error）で、匿名 Apex の証跡として判定できなかった証跡の AI 判定。
    判定語そのものを証跡の中で探すと、含むは偽 NG（ng_type 空で Phase F-2 の自動修正に回る）、含まないは偽 OK になる"""
    return _ai_pending("期待結果が例外なし系の判定語だけで、この証跡（画面の DOM・SOQL・匿名 Apex の印の無い出力）には照らす値が"
                       "ありません。例外・エラーが起きていないかを証跡から判定してください（複合種別の TC は、期待結果を"
                       " `UI:… / AnonApex:例外なし` のように種別ごとに書き分けると機械判定できる）",
                       "AI判定待ち（例外なしの期待結果・照らす値なし）")


def _split_apex_evidence(content: str) -> tuple:
    """anon_apex_runner.py の証跡を（実行コード, System.debug 出力, 最後の回の System.debug 出力）に分ける
    （auto-evidence-runner 3-3b で末尾に足した2回目の分も含む）。観点・実行コードに書かれた文字列を debug 出力と
    取り違えないため。最後の回は否定確認の空白ガードに使う（3-3b で2回に分けた TC の結果は2回目に出る。
    結果の後に後片付けを足した証跡は最後の回が短くなり AI 判定に回る＝安全側）。
    この形式でなければ（"", content, None）を返す。"""
    content = content.replace("\r\n", "\n")  # Windows で書かれた証跡は CRLF
    debug = re.findall(r"^--- System\.debug 出力 ---$(.*?)(?=^=+\n匿名 Apex 実行証跡|\Z)",
                       content, re.MULTILINE | re.DOTALL)
    if not debug:
        return "", content, None
    code = re.findall(r"^--- 実行コード ---$(.*?)^実際の値\s*[:：]", content, re.MULTILINE | re.DOTALL)
    return "\n".join(code), "\n".join(debug), debug[-1]


def _evidence_outputs(content: str) -> str:
    """画面エラーの文言を探す範囲。soql_evidence.py・anon_apex_runner.py の証跡は、各回の見出し（「実際の値:」より前）の
    観点・クエリの行と実行コード（次の「--- System.debug 出力 ---」の手前まで）を除く（書き手の文は画面に出たエラーではない）。
    それ以外（DOM の .txt 等）は全文。"""
    text = content.replace("\r\n", "\n")
    if not re.search(r"^(?:SOQL 証跡|匿名 Apex 実行証跡)", text, re.MULTILINE):
        return text
    parts = re.split(r"(^実際の値\s*[:：].*?(?=^=+\n(?:匿名 Apex 実行証跡|SOQL 証跡)|\Z))", text,
                     flags=re.MULTILINE | re.DOTALL)
    return "".join(p if i % 2 else re.sub(r"^--- 実行コード ---$.*?(?=^--- System\.debug 出力 ---$|\Z)", "",
                                         re.sub(r"^(?:観点|クエリ)\s*[:：].*$", "", p, flags=re.MULTILINE),
                                         flags=re.MULTILINE | re.DOTALL)
                   for i, p in enumerate(parts))


def _result_scope(content: str) -> str:
    """含む・含まない・前後比較の照合範囲: 匿名 Apex の証跡は System.debug 出力、それ以外は「実際の値:」セクション（無ければ全文）。"""
    _code, text, last = _split_apex_evidence(content)
    if last is not None:
        return text
    m = re.search(r"実際の値\s*[:：](.+?)(?=判定\s*[:：]|\Z)", text, re.DOTALL)
    return m.group(1) if m else text


# auto-evidence-runner（3-3b・実行できなかった TC の扱い）・ui-evidence-runner が書き足す「判定: 未確認 — {理由}」行
# （コロン・ダッシュの表記ゆれを許す）
_UNCONFIRMED_RE = re.compile(r"^判定\s*[:：]\s*未確認(.*)$", re.MULTILINE)


def _screen_error_result(content: str, kiki: str, apex_last):
    """テキスト証跡の Salesforce エラー画面・ログイン画面の検知（最終ガード）。当たらなければ None。
    観点・クエリ・実行コードに書いた文言は探さない（_evidence_outputs）。全回が成功した匿名 Apex の証跡は画面ではないため、
    debug 出力の文言（catch した例外・入力規則のメッセージ等）は期待どおりのエラーか決められず、画面エラーにせず AI 判定に回す"""
    sf_err = _detect_sf_error(_evidence_outputs(content), kiki)
    if not sf_err:
        return None
    if apex_last is not None and re.search(r"^成功\s*:\s*True", content, re.MULTILINE) \
            and not re.search(r"^成功\s*:\s*False|^判定\s*[:：]\s*NG", content, re.MULTILINE):
        return _ai_pending(f"匿名 Apex の debug 出力に Salesforce のエラー文言「{sf_err}」があります。期待結果どおりの"
                           "エラー（catch した例外・入力規則のメッセージ等）か、期待しないエラーかを判定してください。"
                           "期待しないエラーで、原因がテスト側（前提データ・テストコード・実行ユーザー）なら NG の ng_type は"
                           "「未実行」、実装かテスト側かを証跡から決められなければ「画面エラー」（要調査）にしてください",
                           f"AI判定待ち（debug にエラー文言「{sf_err[:20]}」）")
    return {"ok": False, "actual": f"画面エラー検出（{sf_err}）",
            "reason": f"Salesforce のエラー画面が撮影されています（「{sf_err}」を検出）。"
                       "操作手順・前提データを見直してください",
            "ng_type": "画面エラー"}


def _self_check_result(content: str, scope: str, apex_code: str, kiki: str, judge_method: str):
    """匿名 Apex の自己検証出力（auto-evidence-runner Step 3-1: 結果を取り直して比較した結果。NG項目数=）での判定。
    自己検証の出力が無いとき・期待結果が `例外なし` だけで自己検証に NG が無いとき（judge_single_evidence が例外の有無で
    判定する〔前後比較では値の照合に回る〕。比較出力を作らない決まりなので、CHECK は期待結果の外を比べたもの）は None。
    期待結果が例外なし系で照らせる値（=・N件・判定語でない引用符の値）が無いのに NG なら、期待結果の外を比べた CHECK の
    可能性があるため AI 判定に回す。
    例外の文字列では NG にしない（未処理の例外は anon_apex_runner.py が「判定: NG」の証跡にし、catch した例外が
    期待どおりかは CHECK が比べる。例外を確かめる TC はコードや debug に例外の型名が出る）。全項目一致でも catch が
    あれば、期待しない例外を catch して確認項目が途中で止まった可能性があるため AI 判定に回す。
    否定の期待結果（「今回作った … 1件、… 0件」）で NG が `アンカー:` の CHECK（出るべきレコード・書き込みの形の
    出てはいけないレコードの件数）だけなら未実行にする"""
    m_self = re.search(r"NG項目数=(\d+)\s*/\s*(\d+)", scope)
    if not m_self:
        return None
    if int(m_self.group(1)) > 0 and _mentions_no_error(kiki, judge_method) \
            and not (re.search(r"[=＝]|\d+\s*件", kiki)
                     or any(not _mentions_no_error(q, "") for q in re.findall(r"[「『]([^」』]+)[」』]", kiki))):
        return _ai_pending("期待結果は例外なし系で照らせる値が無いのに、自己検証の出力に NG があります。CHECK の確認項目が"
                           "観点・期待結果の範囲かを見て判定してください", "AI判定待ち（例外なし系・自己検証 NG）")
    if _expects_no_error(kiki):
        return None
    ng_c, total_c = int(m_self.group(1)), int(m_self.group(2))
    if ng_c == 0 and total_c > 0:
        m_err = re.search(r"((?:FATAL_ERROR|System\.\w+Exception).{0,80})", scope)
        if m_err or re.search(r"\bcatch\s*\(", apex_code, re.IGNORECASE):
            caught = f"debug 出力に例外（{m_err.group(1)[:60]}）が出ています" if m_err else "実行コードが例外を catch しています"
            return _ai_pending(f"自己検証は全{total_c}項目一致だが、{caught}。期待結果どおりの例外を確かめたものか、"
                               "期待しない例外を catch して確認項目が途中で止まっていないかを判定してください"
                               "（CHECK が try の外にあり、debug 出力の CHECK 行の数が期待結果の確認項目の数〔NG項目数= の分母ではない〕と一致すれば止まっていない）",
                               "AI判定待ち（自己検証一致・例外/catch あり）")
        return {"ok": True, "actual": f"AnonApex 自己検証 全{total_c}項目一致", "reason": ""}
    if total_c == 0:
        return _ai_pending("匿名 Apex の自己検証が0項目でした。期待結果に照らして実行ログを判定してください",
                           "AI判定待ち（自己検証0項目）")
    ng_lines = re.findall(r"CHECK\|([^\n]*\|NG)", scope)
    # NG がアンカー（否定確認の「今回作った出るべきレコード 1件」と、書き込みの形の「出てはいけないレコードの件数」。
    # auto-evidence-runner Step 3-1 が `アンカー:` を付ける）だけなら、否定確認は判定できない（前提データが作られていないか
    # 取り直せていない・メソッドのほかの条件を満たしていない・修正が出るべきレコードまで外している）。画面・SOQL のアンカーが無いときと同じく未実行にし、実装の NG として自動修正に回さない
    if ng_lines and len(ng_lines) == ng_c and re.search(r"今回作った|(?<!\d)0\s*件", kiki) \
            and all(re.match(r"\s*アンカー\s*[:：]", x) for x in ng_lines):
        anchor = re.sub(r"^\s*アンカー\s*[:：]\s*", "", ng_lines[0].split("|")[0])
        return {"ok": False, "actual": "アンカー未検出のため否定確認は判定不能",
                "reason": f"アンカー「{anchor[:30]}」が自己検証で見つからず、結果が採れていない疑い"
                          "（前提データ〔出るべき・出てはいけないレコード〕が作られていないか取り直せていない、"
                          "メソッドのほかの条件を満たしていない、または修正が出るべきレコードまで外している）",
                "ng_type": "未実行"}
    detail = ng_lines[0][:80] if ng_lines else f"NG項目数={ng_c}"
    return {"ok": False, "actual": f"AnonApex 自己検証 NG {ng_c}/{total_c}項目",
            "reason": f"期待値と不一致: {detail}"}


def _png_file_result(evidence_path: str):
    """PNG の証跡が撮れているか（1000B 未満・画像として開けない → NG〔証跡不正〕）。撮れていれば None。"""
    size = os.path.getsize(evidence_path)
    if size < 1000:
        return {"ok": False, "actual": f"スクショあり ({size}B・小さすぎる)", "reason": "PNG が不正に小さい",
                "ng_type": "証跡不正"}
    png_valid, png_note = _validate_png(evidence_path)
    if not png_valid:
        return {"ok": False, "actual": f"PNG不正（{png_note}）",
                "reason": "PNGファイルが正しい画像として開けません。Playwright の screenshot で実際に撮影されたか確認してください",
                "ng_type": "証跡不正"}
    return None


def judge_single_evidence(evidence_path: str, kiki: str, judge_method: str, no: str) -> dict:
    """1証跡ファイルを判定し {"ok": bool|None, "actual": str, "reason": str} を返す。"""

    # スクショ（PNG）: DOM スナップショット (.txt) があれば内容照合、なければ存在判定
    if evidence_path.lower().endswith(".png"):
        r_png = _png_file_result(evidence_path)
        if r_png:
            return r_png
        # 同名の .txt（DOMスナップショット）を探す
        snap_path = re.sub(r'\.png$', '.txt', evidence_path, flags=re.IGNORECASE)
        if os.path.exists(snap_path):
            snap = _read_text_evidence(snap_path)
            # Salesforce エラー画面検知（最優先・最終ガード）: 採取側の「判定: OK」や
            # 期待文字列の照合結果に関わらず、エラー画面は撮れているだけで強制 NG にする。
            sf_err = _detect_sf_error(snap, kiki)
            if sf_err:
                return {"ok": False, "actual": f"画面エラー検出（{sf_err}）",
                        "reason": f"Salesforce のエラー画面が撮影されています（「{sf_err}」を検出）。"
                                   "操作手順・前提データを見直してください",
                        "ng_type": "画面エラー"}
            # 構造化証跡「判定: OK/NG」を最優先で参照
            m_verdict = re.search(r"^判定\s*:\s*(OK|NG)", snap, re.MULTILINE)
            if m_verdict:
                ok = m_verdict.group(1) == "OK"
                m_reason = re.search(r"^判定\s*:.+?[-—]\s*(.+)$", snap, re.MULTILINE)
                reason = m_reason.group(1).strip() if m_reason else ""
                if ok and _expects_no_error(kiki):
                    return _no_error_only_pending()
                # F-5: 期待結果がある場合は「実際の値:」セクション内で追加照合（採取側OK行を盲信しない）
                if ok and kiki:
                    m_snap_section = re.search(r"実際の値\s*[:：](.+?)(?=判定\s*[:：]|\Z)", snap, re.DOTALL)
                    if m_snap_section and not _kiki_matches(kiki, m_snap_section.group(1)):
                        ok = False
                        reason = f"採取側はOKとしているが期待値「{kiki[:30]}」が「実際の値:」セクションに見つかりません"
                actual_str = f"画面表示{'OK' if ok else 'NG'}（DOM照合済）" + (" — " + reason[:40] if reason else "")
                return {"ok": ok, "actual": actual_str, "reason": "" if ok else reason}
            if _expects_no_error(kiki):
                return _no_error_only_pending()
            # F-2/F-3: kiki による DOM 照合（「実際の値:」セクション優先スコープ）
            if kiki or "含まない" in judge_method or "非表示" in judge_method or "なし確認" in judge_method:
                m_snap_section = re.search(r"実際の値\s*[:：](.+?)(?=判定\s*[:：]|\Z)", snap, re.DOTALL)
                search_scope = m_snap_section.group(1) if m_snap_section else snap
                # F-3: 否定確認（PNG+DOM の場合も適用）。空撮り（前提データ未成立で画面が空白のまま撮影）による
                # 誤 OK を防ぐため、ポジティブアンカー（test-pattern-map.md 準拠）があればアンカー未検出時に NG、
                # アンカー未指定の旧形式 spec では DOM がほぼ空白なら AI 判定に回す。
                if "含まない" in judge_method or "非表示" in judge_method or "なし確認" in judge_method:
                    anchor, neg_target = _parse_positive_anchor(kiki)
                    target_str = neg_target if neg_target else _unquote(kiki)
                    if anchor:
                        anchor_present = anchor.lower() in search_scope.lower()
                        if not anchor_present:
                            return {"ok": False,
                                    "actual": "画面表示NG（DOM照合済）— アンカー未検出のため非表示確認は判定不能",
                                    "reason": f"画面描画確認NG: アンカー「{anchor[:30]}」が DOM に見つからず、画面が未描画/空白の疑い",
                                    "ng_type": "未実行"}
                        ok = target_str.lower() not in search_scope.lower() if target_str else True
                        actual_str = f"画面表示{'OK' if ok else 'NG'}（DOM照合済・アンカー確認済）— 「{target_str[:20]}」{'なし(OK)' if ok else 'あり(NG)'}"
                        reason = "" if ok else f"「{target_str[:30]}」が DOM に残存（非表示のはずが表示されている）"
                        return {"ok": ok, "actual": actual_str, "reason": reason}
                    if _is_blank_dom(search_scope):
                        visible_len = len(re.sub(r"\s+", "", search_scope))
                        return _ai_pending(
                            "DOM がほぼ空白でありポジティブアンカー未指定のため、非表示確認を機械判定できません。"
                            "スクショで画面が正常に描画されているかを確認して判定してください",
                            f"AI判定待ち（DOM {visible_len}文字・空白疑い）")
                    ok = target_str.lower() not in search_scope.lower() if target_str else True
                    actual_str = f"画面表示{'OK' if ok else 'NG'}（DOM照合済）— 「{target_str[:20]}」{'なし(OK)' if ok else 'あり(NG)'}"
                    reason = "" if ok else f"「{target_str[:30]}」が DOM に残存（非表示のはずが表示されている）"
                    return {"ok": ok, "actual": actual_str, "reason": reason}
                ok = _kiki_matches(kiki, search_scope)
                actual_str = f"画面表示{'OK' if ok else 'NG'}（DOM照合済）— 「{kiki[:20]}」{'あり' if ok else 'なし'}"
                reason = "" if ok else f"DOM に「{kiki[:30]}」が含まれない（DOM照合失敗）"
                return {"ok": ok, "actual": actual_str, "reason": reason}
            return {"ok": True, "actual": "画面表示OK（DOM照合済）", "reason": ""}
        # F-1: DOM スナップショットなし → 機械照合できないため AI がスクショを読んで判定する
        return _ai_pending(
            "DOM スナップショット（.txt）が採取されていないため機械照合できません。スクショ画像を読んで期待結果が"
            "表示されているかを判定してください（ui-evidence-runner の saveText 失敗の可能性）",
            "AI判定待ち（DOM未取得・スクショのみ）")

    # テキスト証跡（SOQL/Apex ログ / DOM スナップショット .txt）
    content = _read_text_evidence(evidence_path)

    # 照合範囲: 匿名 Apex の証跡（anon_apex_runner.py）は System.debug 出力だけ（観点・実行コードや、3-3b で末尾に足した
    # 2回目の見出し・実行コードに書いた期待値・NG項目数= に当てない）。それ以外の証跡は全文
    apex_code, scope, apex_last = _split_apex_evidence(content)

    # Salesforce エラー画面検知（最終ガード）。UI の DOM スナップショット .txt が
    # PNG を介さず単独で判定対象になるケース（PNG なし・txt のみ）を含めてここでも検知する
    r_err = _screen_error_result(content, kiki, apex_last)
    if r_err:
        return r_err

    # JSON SOQL 証跡（sf data query --json の出力）: 件数判定
    if content.strip().startswith("{"):
        try:
            json_data = json.loads(content)
            if isinstance(json_data, dict) and "result" in json_data:
                result = json_data["result"]
                total = result.get("totalSize", len(result.get("records", [])))
                m_exp = re.search(r"(\d+)\s*件", kiki)
                if m_exp:
                    exp = int(m_exp.group(1))
                    ok = (total >= exp) if "以上" in judge_method else (total == exp)
                    return {"ok": ok, "actual": f"SOQL {total} 件取得", "reason": "" if ok else f"期待 {exp} 件 / 実際 {total} 件"}
                if not any(k in judge_method for k in ("含む", "存在", "含まない", "非表示", "なし確認", "完全一致")):
                    return _ai_pending("SOQL 証跡に対する期待件数・照合値の指定がなく機械判定できません。"
                                       "観点と期待結果の意図に照らして取得レコードを判定してください",
                                       f"AI判定待ち（SOQL {total} 件取得・照合条件なし）")
                # 値の照合（含む/含まない/完全一致）は以降のテキスト照合に委ねる
        except Exception:
            pass

    # 構造化証跡（auto-evidence-runner 生成）: 「判定: OK/NG —」行を最優先参照
    m_verdict = re.search(r"^判定\s*:\s*(OK|NG)", content, re.MULTILINE)
    if m_verdict:
        ok = m_verdict.group(1) == "OK"
        m_reason = re.search(r"^判定\s*:.+?—\s*(.+)$", content, re.MULTILINE)
        reason = m_reason.group(1).strip() if m_reason else ""
        if ok and _expects_no_error(kiki):
            return _no_error_only_pending()
        # F-5: 期待結果がある場合は「実際の値:」セクション内で追加照合（採取側OK行を盲信しない）
        if ok and kiki:
            m_actual_section = re.search(r"実際の値\s*[:：](.+?)(?=判定\s*[:：]|\Z)", content, re.DOTALL)
            if m_actual_section and not _kiki_matches(kiki, m_actual_section.group(1)):
                ok = False
                reason = f"採取側はOKとしているが期待値「{kiki[:30]}」が「実際の値:」セクションに見つかりません"
        actual_str = "OK — " + reason if ok else "NG — " + reason
        return {"ok": ok, "actual": actual_str, "reason": "" if ok else reason}

    # 件数一致判定 (期待結果が "N 件" 形式)
    m_expected_count = re.search(r"(\d+)\s*件", kiki)
    m_actual_count = re.search(r"^件数\s*:\s*(\d+)\s*件", scope, re.MULTILINE)
    # sf CLI の "Total number of records retrieved: N." 形式にも対応
    if not m_actual_count:
        m_actual_count = re.search(r"Total number of records retrieved:\s*(\d+)", scope, re.IGNORECASE)
    # 期待件数の指定がない「件数一致」は仕様の不備。取得できただけで OK にすると値の誤りを見逃すため
    # AI 判定に回す（旧: 1件以上取れれば OK にしており偽 OK の原因になっていた）。
    # 期待件数なしの「完全一致」は以降の値照合（含む/完全一致の分岐）で判定する
    if not m_expected_count and m_actual_count and "件数一致" in judge_method:
        act = int(m_actual_count.group(1))
        return _ai_pending("「件数一致」だが期待結果に期待件数（N件）がありません。観点の意図に照らして取得件数・値を判定してください",
                           f"AI判定待ち（SOQL {act} 件取得・期待件数なし）")
    if m_expected_count and m_actual_count:
        exp = int(m_expected_count.group(1))
        act = int(m_actual_count.group(1))
        # F-4: 件数デフォルトは完全一致。spec に「以上」と明記した場合のみ >= に緩和
        ok = (act >= exp) if "以上" in judge_method else (exp == act)
        # 匿名 Apex の自己検証の出力（NG項目数=）がある証跡は、件数が合っても下の自己検証で判定する
        # （debug の件数の行だけで OK にすると、ほかの確認項目の NG を見逃す）。合わないときは、期待結果に N件 が
        # 2つ以上あり（「戻り値のうち 今回作った X 1件、… 0件」等。最初の N件 と debug の件数の行が別の対象のことがある）
        # 自己検証の確認数（NG項目数= の分母）が N件 の数以上で、N件 の数値がすべて CHECK の「期待=N」に出ているなら
        # 自己検証で判定する（合っている自己検証を偽 NG にしない）。
        # それ以外で自己検証が NG でないなら、どちらが正しいか決められないので AI 判定に回す（件数の CHECK を出し忘れた
        # 自己検証を偽 OK にしない）
        m_self_tot = re.search(r"NG項目数=\d+\s*/\s*(\d+)", scope)
        if not m_self_tot:
            actual_str = f"{act} 件"
            reason = "" if ok else f"期待 {exp} 件 / 実際 {act} 件"
            return {"ok": ok, "actual": actual_str, "reason": reason}
        nums = re.findall(r"(\d+)\s*件", kiki)
        chk_exp = re.findall(r"CHECK\|[^|\n]*\|\s*期待\s*=\s*(\d+)\s*件?\s*\|", scope)
        covered = all(nums.count(n) <= chk_exp.count(n) for n in set(nums))
        if not ok and (len(nums) < 2 or int(m_self_tot.group(1)) < len(nums) or not covered):
            r_self = _self_check_result(content, scope, apex_code, kiki, judge_method)
            if r_self and r_self.get("ok") is not False:
                return _ai_pending(f"debug の件数の行（{act} 件）が期待結果の件数（{exp} 件）と合わない。"
                                   + (r_self.get("reason") or "自己検証は一致しています。")
                                   + "自己検証が件数を確かめているかを見て判定してください",
                                   "AI判定待ち（件数の行と自己検証が不一致）")

    # 匿名 Apex の自己検証出力（auto-evidence-runner Step 3-1: 結果を取り直して比較した結果）は
    # 値照合・「例外なし」より先に判定する（期待結果の文言そのものは証跡に出ないため、値照合に回すと偽 NG になる）。
    # 期待結果が `例外なし` だけの TC は比較出力を作らない決まり（auto-evidence-runner Step 3-1）なので、自己検証が
    # 一致・0項目でも下の分岐で例外の有無で判定する（_self_check_result が None を返す）
    r_self = _self_check_result(content, scope, apex_code, kiki, judge_method)
    if r_self:
        return r_self
    # 成功の印（「成功 : True」・Executed successfully.）があり、失敗した回（成功 : False）が無い
    ran_ok = re.search(r"^成功\s*:\s*True|Executed successfully\.", content, re.MULTILINE | re.IGNORECASE) \
        and not re.search(r"^成功\s*:\s*False", content, re.MULTILINE | re.IGNORECASE)

    # 期待結果が「例外なく完了すること」だけ（`例外なし`）の匿名 Apex 証跡は、値照合より先に例外の有無で判定する
    # （値照合に回すと「例外なし」という文言自体が証跡に無いため偽 NG になる。値を併記した期待結果は、自己検証の出力が
    # あれば上が先に判定する）。
    # 判定語を含むそれ以外の期待結果（値の併記・値そのもの・否定の言い方 等）は、例外の有無だけでは OK/NG を決められず、
    # 値照合でも判定語の文言で偽 NG になるため AI 判定に回す。成功の印が無いか失敗した回がある匿名 Apex の証跡（手で
    # 書いた証跡等。anon_apex_runner.py の実行失敗の証跡は上の「判定: NG」で判定済み）も、例外の有無を決められないため
    # AI 判定に回す（期待結果が `例外なし` だけなら自己検証の出力があっても上が None を返すので、その出力も匿名 Apex の印にする）。
    # 未処理の例外は anon_apex_runner.py が「判定: NG」の証跡にするため、ここで見るのは TC が catch して debug に出した
    # 例外と、catch で握りつぶしうるか
    if _mentions_no_error(kiki, judge_method) and not ran_ok \
            and (apex_last is not None
                 or re.search(r"^(?:匿名 Apex 実行証跡|成功\s*:\s*(?:True|False)\b)|NG項目数=\d+\s*/\s*\d+",
                              content, re.MULTILINE | re.IGNORECASE)):
        return _ai_pending("期待結果・判定方法に例外なし系の判定語があるが、匿名 Apex の証跡に成功の印（成功 : True・"
                           "Executed successfully.）が無いか"
                           "失敗した回（成功 : False）があるため、例外の有無を機械で判定できません。実行ログ・備考（意図的な例外で"
                           "取り消した実行 等）を見て判定してください（期待しない例外で、原因がテスト側なら NG の ng_type は「未実行」）",
                           "AI判定待ち（例外なし系・成功の印なし／失敗の回あり）")
    if _mentions_no_error(kiki, judge_method) and ran_ok:
        if not _expects_no_error(kiki):
            return _ai_pending("期待結果・判定方法に例外なし系の判定語があるが、期待結果が `例外なし` だけではなく（値の併記・値の中の"
                               "判定語・否定の言い方 等）、自己検証の出力（NG項目数=）もないため、例外の有無だけでは判定できません。"
                               "観点・期待結果の意図に照らして実行ログを判定してください",
                               "AI判定待ち（例外なし以外の期待結果・自己検証なし）")
        m_err = re.search(r"((?:FATAL_ERROR|System\.\w+Exception).{0,80})", scope)
        if m_err:
            return {"ok": False, "actual": "AnonApex 実行エラー", "reason": m_err.group(1)[:80]}
        if re.search(r"\bcatch\s*\(", apex_code, re.IGNORECASE):
            return _ai_pending("期待結果は例外なしだが、実行コードが例外を catch しているため、匿名 Apex の成功だけでは"
                               "例外が起きなかったと言えません。catch した例外が debug 出力に出ていないかを見て判定してください",
                               "AI判定待ち（例外なし・catch あり）")
        return {"ok": True, "actual": "AnonApex 実行成功（例外なし）", "reason": ""}

    # 期待結果が例外なし系の判定語だけなのに、上の匿名 Apex の判定に当たらなかった証跡（画面の DOM・SOQL・匿名 Apex の
    # 印の無い出力）は、照らす値が無い
    if _expects_no_error(kiki):
        return _no_error_only_pending()

    # F-3: 否定確認（含まない/非表示/なし確認）: 期待文字列が証跡に存在しないことを確認。
    # 証跡（_result_scope。匿名 Apex の空白ガードは最後の回）自体がほぼ空（=処理が動いていない・結果が採れていない）だと
    # 対象文字列も自明に「なし」になり誤 OK になるため、アンカーまたは空白ガードで防ぐ。
    if "含まない" in judge_method or "非表示" in judge_method or "なし確認" in judge_method:
        search_scope = _result_scope(content)
        anchor, neg_target = _parse_positive_anchor(kiki)
        target_str = neg_target if neg_target else _unquote(kiki)
        table = _parse_soql_table(search_scope)
        # 「項目=値」は引用符を外す前の文字列から取る（「…」で囲んだ空白を含む値を切らないため）
        m_raw_target = re.search(r"非表示確認\s*[:：]\s*(.+?)\s*が非表示", kiki) if neg_target else None
        neg_pairs = _field_pairs(m_raw_target.group(1) if m_raw_target else kiki)
        if table is not None and neg_pairs:
            hits = _table_pair_hits(table, neg_pairs)
            if hits is not None:
                if anchor and anchor.lower() not in search_scope.lower():
                    return {"ok": False, "actual": "アンカー未検出のため非表示確認は判定不能",
                            "reason": f"アンカー「{anchor[:30]}」が証跡に見つからず、結果が採れていない疑い",
                            "ng_type": "未実行"}
                if not table[1] and not anchor:
                    return _ai_pending("SOQL 結果が0件のため「含まない」が自明に成立しています。"
                                       "クエリ条件・前提データが正しく、0件が期待どおりかを判定してください",
                                       "AI判定待ち（SOQL 0件・否定確認）")
                ok = not hits
                return {"ok": ok, "actual": f"「{target_str[:30]}」に一致する行 {len(hits)} 件",
                        "reason": "" if ok else f"「{target_str[:30]}」に一致する行が {len(hits)} 件残存"}
        if anchor:
            if anchor.lower() not in search_scope.lower():
                return {"ok": False, "actual": "アンカー未検出のため非表示確認は判定不能",
                        "reason": f"アンカー「{anchor[:30]}」が証跡に見つからず、結果が採れていない疑い",
                        "ng_type": "未実行"}
            ok = not _scope_contains(target_str, content, search_scope) if target_str else True
            actual_str = f"（アンカー確認済）「{target_str[:30]}」{'あり（NG）' if not ok else 'なし（OK）'}"
            return {"ok": ok, "actual": actual_str,
                    "reason": "" if ok else f"「{target_str[:30]}」が証跡に残存（非表示のはずが表示されている）"}
        blank_scope, where = (search_scope, "証跡") if apex_last is None else (apex_last, "最後の回の debug 出力")
        if _is_blank_dom(blank_scope):
            visible_len = len(re.sub(r"\s+", "", blank_scope))
            return _ai_pending(f"{where}がほぼ空でありポジティブアンカー未指定のため、非表示確認を機械判定できません。"
                               "処理が実行され結果が採れているかを確認して判定してください",
                               f"AI判定待ち（{where} {visible_len}文字・空白疑い）")
        ok = not _scope_contains(target_str, content, search_scope) if target_str else True
        actual_str = f"「{target_str[:30]}」{'あり（NG）' if not ok else 'なし（OK）'}"
        return {"ok": ok, "actual": actual_str,
                "reason": "" if ok else f"「{target_str[:30]}」が証跡に残存（非表示のはずが表示されている）"}

    # 含む判定 (期待結果に含まれるべき文字列): _result_scope（「実際の値:」以降・匿名 Apex は debug 出力）だけを検索し期待値行の誤ヒットを防ぐ
    if "含む" in judge_method or "存在" in judge_method or "完全一致" in judge_method:
        search_scope = _result_scope(content)
        table = _parse_soql_table(search_scope)
        pos_pairs = _field_pairs(kiki)
        if table is not None and pos_pairs:
            hits = _table_pair_hits(table, pos_pairs)
            if hits is not None:
                rows = table[1]
                ok = bool(rows) and (len(hits) == len(rows) if "完全一致" in judge_method else bool(hits))
                scope_word = "全行" if "完全一致" in judge_method else "いずれかの行"
                return {"ok": ok, "actual": f"「{kiki[:30]}」一致 {len(hits)}/{len(rows)} 行",
                        "reason": "" if ok else f"{scope_word}で「{kiki[:30]}」を満たしません（一致 {len(hits)}/{len(rows)} 行）"}
        if not kiki:
            return _ai_pending("期待結果が空のため照合できません。観点の意図に照らして証跡を判定してください")
        ok = all(_scope_contains(k, content, search_scope) for k in _kiki_match_keys(kiki))
        actual_str = f"「{kiki[:30]}」{'あり' if ok else 'なし'}"
        return {"ok": ok, "actual": actual_str, "reason": "" if ok else f"「{kiki[:30]}」が証跡に含まれない"}

    # anon_apex_runner.py の成功証跡で、自己検証の出力（NG項目数=）も「例外なし」の期待も無いもの（どちらも上で判定済み）
    if re.search(r"^成功\s*:\s*True", content, re.MULTILINE):
        return _ai_pending("匿名 Apex は例外なく終了したが、期待結果を検証するアサーション出力（NG項目数）がありません。"
                           "実行ログの出力値が期待結果を満たすかを判定してください",
                           "AI判定待ち（AnonApex 実行成功・検証出力なし）")

    # Anonymous Apex 実行成功: "Executed successfully." を正として判定
    if re.search(r"Executed successfully\.", content, re.IGNORECASE):
        if not re.search(r"(Error:|FATAL_ERROR|System\.\w+Exception)", content):
            return _ai_pending("匿名 Apex は例外なく終了したが、期待結果を検証する出力がありません。"
                               "実行ログの出力値が期待結果を満たすかを判定してください",
                               "AI判定待ち（AnonApex 実行成功・検証出力なし）")
    if re.search(r"(FATAL_ERROR|System\.\w+Exception)", content):
        m_err = re.search(r"((?:FATAL_ERROR|System\.\w+Exception).{0,80})", content)
        reason = m_err.group(1)[:80] if m_err else "AnonApex 実行エラー"
        return {"ok": False, "actual": "AnonApex 実行エラー", "reason": reason}

    # デフォルト: 判定パターン未一致 — 証跡があるだけで OK にせず、AI が期待結果と照らして判定する
    return _ai_pending("判定方法が機械照合パターンに一致しません。観点・期待結果の意図に照らして証跡を判定してください",
                       "AI判定待ち（判定パターン未一致）")


def _strip_trailing_annotation(s: str) -> str:
    """末尾の括弧書き注記（値本体とは別に書き手が添えた補足説明）を除去する。
    例: "2026-07-18（連携先データも含む）" → "2026-07-18"。
    証跡側にはこの補足説明までは出現しないため、除去しないと逐語照合が必ず
    失敗する（偽NG）。値自体が括弧を含む場合（例: "ビザ申請料実費(立替費)"）は
    除去後に残る本体部分がなお有効な照合キーとして機能するため副作用はない。
    除去後に空文字になる場合（値全体が括弧書きだった場合）は元の文字列を返す。"""
    stripped = re.sub(r"(?:\s*[（(][^（）()]*[）)])+\s*$", "", s).strip()
    return stripped if stripped else s


def _value_scope(content: str, scope: str) -> str:
    """文字列で照合する範囲。soql_evidence.py の SOQL の証跡は表の見出しの行と区切りの行を外す（期待値が列名に当たらないように。
    値の続きの行〔改行を含む値〕は残す）。ほかの証跡は scope のまま。"""
    if not content.lstrip("= \r\n").startswith("SOQL 証跡"):
        return scope
    out, removed = [], False
    for line in scope.splitlines():
        # 外すのは最初の区切りの行とその直前の見出しの行だけ（値の中の線だけの行は残す。表は1つ）
        if not removed and out and re.fullmatch(r"-+(?:-\+-+)*", line.strip()):
            out.pop()
            removed = True
            continue
        out.append(line)
    return "\n".join(out)


def _scope_contains(key: str, content: str, scope: str) -> bool:
    """key が照合範囲にあるか。SOQL の証跡は値の行（_value_scope）の部分一致か、列名との完全一致
    （期待結果に項目の API 名だけを書いた TC。列名の一部〔POC と PocEndDate__c〕には当てない）。"""
    k = key.lower()
    if k in _value_scope(content, scope).lower():
        return True
    if content.lstrip("= \r\n").startswith("SOQL 証跡"):
        table = _parse_soql_table(scope)
        return bool(table) and k.strip() in [h.lower() for h in table[0]]
    return False


def _transition_hit(exp: str, content: str) -> bool:
    """前後比較の before・after の照合。SOQL の証跡は、期待が「N件」だけなら見出しの「件数 : N 件」と比べ
    （COUNT() は値の行が無いため）、「項目=値」は表の行と比べ、ほかは見出しの行を除いた範囲と比べる。"""
    scope = _result_scope(content)
    if content.lstrip("= \r\n").startswith("SOQL 証跡"):
        m_exp = re.fullmatch(r"(\d+)\s*件", exp.strip())
        if m_exp:
            m_act = re.search(r"^件数\s*:\s*(\d+)\s*件", content, re.MULTILINE)
            return bool(m_act) and m_act.group(1) == m_exp.group(1)
        table = _parse_soql_table(scope)
        pairs = _field_pairs(exp)
        if table is not None and pairs:
            hits = _table_pair_hits(table, pairs)
            if hits is not None:
                return bool(hits)
    return _scope_contains(exp, content, scope)


def _before_txts(evidence_dir: str, no: str) -> list:
    """前後比較の before の .txt（before/{No}_*.txt。サムネイルは除く）。"""
    before_dir = os.path.join(os.path.dirname(os.path.abspath(evidence_dir)), "before")
    if not os.path.isdir(before_dir):
        return []
    return [os.path.join(before_dir, fname) for fname in sorted(os.listdir(before_dir))
            if "_resized." not in fname and _tc_prefix_match(fname, no) and fname.lower().endswith(".txt")]


def _transition_expected(kiki: str) -> tuple:
    """前後比較の期待結果「before:初期値 / after:変更後値」を（before の値, after の値）に分ける（末尾の括弧書きの注記は除く）。
    区切りが全角の「／」でも分ける（分けられないと before の値に after: まで入り、before の不一致の NG〔実装の NG〕になる）。"""
    m_before_exp = re.search(r"(?:before|変更前)\s*[:：]\s*(.+?)(?:\s*[/／]\s*(?:after|変更後)\s*[:：]|$)",
                             kiki, re.IGNORECASE)
    m_after_exp  = re.search(r"(?:after|変更後)\s*[:：]\s*(.+)", kiki, re.IGNORECASE)
    exp_before = _strip_trailing_annotation(m_before_exp.group(1).strip()) if m_before_exp else ""
    exp_after  = _strip_trailing_annotation(m_after_exp.group(1).strip())  if m_after_exp  else kiki
    return exp_before, exp_after


def _judge_transition(tc: dict, after_txts: list, evidence_dir: str, before_txts: list = None,
                      check_after: bool = True) -> dict:
    """F-7: 状態遷移前後比較判定(判定方法に「前後比較」を含むケース専用)。
    before/{No}_*.txt と after/{soql|apex|screen}/{No}_*.txt を突き合わせる（before_txts を渡せばその .txt だけと比べる。
    check_after=False は before だけを比べる＝after の証跡が全部ほかの検査で判定済みのとき）。
    期待結果の形式: 「before:初期値 / after:変更後値」（例: before:未送信 / after:送信済）"""
    no = tc.get("No", "")
    kiki = tc.get("期待結果", "").strip()
    # test-spec.md 生成時に LLM がバッククォート等の markdown 記法を付与すると、
    # 証跡テキスト側には出現しないため in 比較が必ず False になり偽NGを生む（C-2）。
    kiki = re.sub(r"`+", "", kiki).strip()

    # 期待結果を before: / after: で分解
    exp_before, exp_after = _transition_expected(kiki)

    # before .txt を収集（before/ ディレクトリ）
    if before_txts is None:
        before_txts = _before_txts(evidence_dir, no)

    # after DOM .txt を確認
    after_ok = not check_after
    after_actual = ""
    if check_after:
        for fpath in after_txts:
            if exp_after and _transition_hit(exp_after, _read_text_evidence(fpath)):
                after_ok = True
                after_actual = f"after:「{exp_after[:20]}」あり"
                break
        if not after_txts:
            after_actual = "after DOM 証跡なし"
        elif not after_ok:
            after_actual = f"after:「{exp_after[:20]}」なし"

    # before DOM .txt を確認（.txt が無い場合は PNG のみ＝参考のみ・判定は after のみで行う）
    before_ok = True
    before_actual = ""
    if before_txts and exp_before:
        before_ok = False
        for fpath in before_txts:
            if _transition_hit(exp_before, _read_text_evidence(fpath)):
                before_ok = True
                before_actual = f"before:「{exp_before[:20]}」確認済"
                break
        if not before_ok:
            before_actual = f"before:「{exp_before[:20]}」なし"
    elif not before_txts and not _before_txts(evidence_dir, no):  # before の .txt はあるが全部ほかの検査で判定済み、なら出さない
        before_actual = "before DOM 未取得（PNG のみ・参考）"

    ok = after_ok and before_ok
    actual_parts = [p for p in [before_actual, after_actual] if p]
    actual = " / ".join(actual_parts) if actual_parts else "証跡不足"
    reason = ""
    if check_after and not after_txts:
        reason = "after の .txt の証跡がありません（状態遷移が未確認）"
    elif not after_ok:
        reason = f"after に「{exp_after[:30]}」が見つかりません（状態遷移が未確認）"
    elif not before_ok:
        reason = f"before に「{exp_before[:30]}」が見つかりません（初期状態が未確認）"
    # after の .txt が無い（照らす証跡が無い）のは証跡の側の不備で、実装の NG（ng_type 空）にしない
    return {"ok": ok, "actual": actual, "reason": reason, "ng_type": "" if after_txts or not check_after else "未実行"}


def _transition_results(tc: dict, kiki: str, judge_method: str, after_txts: list, evidence_dir: str,
                        before_txts: list = None, match_values: bool = True) -> list:
    """前後比較の TC の証跡ごとの判定（AND 評価に渡す）。before/after の値の照合（_judge_transition）より先に、
    judge_single_evidence と同じ検査を掛ける:
    - after・before の .txt の Salesforce エラー画面・ログイン画面（当たった証跡は値の照合に使わない）。before は、期待した
      before の値が写っていれば当てない（実装前の画面がエラー状態の TC の before〔Phase3 Before参照〕は正しい証跡）
    - after の匿名 Apex の証跡の自己検証の出力（NG項目数=）。CHECK 行は「期待={after の値}」を必ず出すため、値の照合では
      自己検証が NG でも after の値が見つかる。自己検証の出力がある証跡は自己検証の結果で判定し、値の照合に使わない
    残った after・before の .txt（DOM・SOQL・自己検証の出力が無い匿名 Apex）を before/after の値で照合する
    （after が残らなくても、before が残っていれば before だけ照合する）。before_txts を渡せば before はその .txt だけを見る。
    match_values=False は値の照合をせず、上の証跡ごとの検査の結果だけを返す（未確認・実行失敗の証跡がある TC の残りの証跡。
    値の照合は after のどれかの一致で OK にするため、未確認・実行失敗の証跡を除いた残りの照合は意味を持たない）。"""
    no = tc.get("No", "")
    exp_before, _exp_after = _transition_expected(kiki)
    results, rest, rest_before, judged_after = [], [], [], 0
    if before_txts is None:
        before_txts = _before_txts(evidence_dir, no)
    for fpath in after_txts + before_txts:
        is_after = fpath in after_txts
        content = _read_text_evidence(fpath)
        apex_code, scope, apex_last = _split_apex_evidence(content)
        r = _screen_error_result(content, kiki, apex_last)
        if r is not None and not is_after and exp_before and _transition_hit(exp_before, content):
            r = None
        if r is None and is_after and apex_last is not None:
            r = _self_check_result(content, scope, apex_code, kiki, judge_method)
        if r is not None:
            results.append(r)
            judged_after += is_after
        else:
            (rest if is_after else rest_before).append(fpath)
    if not match_values:
        return results
    if rest or not judged_after:
        results.append(_judge_transition(tc, rest, evidence_dir, rest_before))
    elif rest_before and exp_before:
        results.append(_judge_transition(tc, [], evidence_dir, rest_before, check_after=False))
    return results


def _add_other_ngs(result: dict, ngs: list, ng_types: tuple = ("",)) -> dict:
    """分類（ng_type）はそのままに、他の証跡の実装の NG（ng_type 空。ng_types で足す分類を変えられる）の理由を足す
    （TC が1つの証跡の分類で決まり、他の証跡の実装の NG が理由に出なくなるのを防ぐ）。同じ理由は1回だけ。"""
    others = [r for r in dict.fromkeys(n.get("reason") or n.get("actual", "") for n in ngs
                                       if (n.get("ng_type") or "") in ng_types)
              if r and r != result["reason"]]
    if others:
        result["reason"] = (result["reason"] or result.get("actual") or "理由の記載なし") \
            + f"（他の証跡の NG: {' / '.join(others)[:200]}）"
    return result


# AND 評価で TC の分類に採る NG の順（小さいほど先。ほかの分類は実装の NG の手前）
_NG_TYPE_RANK = {"画面エラー": 0, "未実行": 1, "証跡不正": 2, "": 4}


def _combine_results(results: list) -> dict:
    """証跡ごとの判定の AND 評価: 全証跡 OK で OK（NG > AI 判定待ち > OK の優先順位）。"""
    ng_results   = [r for r in results if r.get("ok") is False]
    skip_results = [r for r in results if r.get("ok") is None]
    ok_results   = [r for r in results if r.get("ok") is True]

    if ng_results:
        # 分類は証跡の並び順によらず、画面エラー > 未実行 > 証跡不正 > 実装の NG（ng_type 空）の順で採る（実装の NG は
        # 画面エラー・撮れていない証跡に依って起きていることがあり、自動修正に回さない。画面エラー・撮れていない証跡が
        # 直れば〔画面エラーは調べて直した後の再テストで〕、それに依らない実装の NG は次の回で ng_type 空になり自動修正に
        # 回る）。採った NG の理由に、ほかの実装の NG の理由を足す
        ng = min(ng_results, key=lambda r: _NG_TYPE_RANK.get(r.get("ng_type") or "", 3))
        actuals = " / ".join(r["actual"] for r in results)
        return _add_other_ngs({"ok": False, "actual": actuals, "reason": ng["reason"], "ng_type": ng.get("ng_type", "")},
                              [r for r in ng_results if r is not ng])

    if skip_results:
        # ok: None は AI 判定待ちとして伝播（要手動は judge_case 冒頭で返すためここには来ない）
        actuals = " / ".join(r["actual"] for r in skip_results)
        reasons = " / ".join(r.get("reason", "") for r in skip_results if r.get("reason"))
        return {"ok": None, "ai": True, "actual": actuals, "reason": reasons}

    # 全件 OK
    actuals = " / ".join(r["actual"] for r in ok_results)
    return {"ok": True, "actual": actuals, "reason": ""}


def _unconfirmed_result(unconfirmed_ng: dict, results: list) -> dict:
    """「判定: 未確認」の証跡がある TC の結果（results は残りの証跡の判定）。分類は未実行のまま（採取側が実行できなかったと
    決めた TC。自動修正に回さない）で、ほかの証跡の実装の NG と画面エラーの理由を「（他の証跡の NG: …）」で足す。
    画面エラーを分類に採らないのは、未確認の証跡〔前提のデータが作れなかった・前の回の証跡を消せなかった等〕に依って
    起きていることがあるため（前の回の証跡が残った回は、残りの証跡が前の回のもの）。再テストで未確認が無くなれば、
    残った画面エラーは _combine_results で画面エラーになる"""
    ngs = sorted((r for r in results if r.get("ok") is False),  # 画面エラーを先に（理由は 200 字で切るため）
                 key=lambda r: _NG_TYPE_RANK.get(r.get("ng_type") or "", 3))
    return _add_other_ngs(unconfirmed_ng, ngs, ("", "画面エラー"))


def _is_failed_evidence(content: str) -> bool:
    """実行に失敗した証跡か（anon_apex_runner.py の「成功    : False」〔auto-evidence-runner が前提の匿名 Apex の失敗を
    写したものを含む〕・soql_evidence.py の「SOQL 証跡（実行失敗）」）。"""
    return bool((re.search(r"^匿名 Apex 実行証跡", content, re.MULTILINE)
                 and re.search(r"^成功[ \t]*:[ \t]*False", content, re.MULTILINE))
                or re.search(r"^SOQL 証跡（実行失敗）", content, re.MULTILINE))


def _allows_before(tc: dict) -> bool:
    """after/ に証跡が無いとき before/ の証跡を拾う TC（前後比較・Phase3 Before 参照）か
    （前後比較は、拾った before/ の .txt を after の証跡にはしない）。"""
    return "前後比較" in tc.get("判定方法", "") or "Before参照" in tc.get("証跡取得", "")


def judge_case(tc: dict, evidence_path: str, evidence_dir: str = "") -> dict:
    """1テストケースを判定し {"ok": bool, "actual": str, "reason": str} を返す。
    複数証跡（分岐ラベル付き）がある場合は全証跡を AND 評価する。"""
    no = tc.get("No", "")
    kiki = tc.get("期待結果", "").strip()
    # test-spec.md 生成時に LLM がバッククォート等の markdown 記法を付与すると、
    # 証跡テキスト側には出現しないため in 比較が必ず False になり偽NGを生む（C-2）。
    kiki = re.sub(r"`+", "", kiki).strip()
    judge_method = tc.get("判定方法", "").strip()
    auto = tc.get("自動化可否", "自動").strip()
    shubetsu = tc.get("種別", tc.get("実行種別", "")).strip()

    # 要手動ケースは判定スキップ
    if "要手動" in auto:
        return {"ok": None, "actual": "要手動確認", "reason": "自動化不可・ユーザー手動確認"}

    # 対象外ケース: spec 上は自動化対象だったが、実行時に判明した正当な理由（前提状態の消失等）で
    # 自動・手動を問わずそもそも検証手段が無いケース。「要手動」（人が後で確認すればいずれ検証
    # できる）とは異なるため NG にも SKIP（要手動確認）にも倒さず、理由付きで独立集計する。
    if "対象外" in auto:
        m_reason = re.search(r"対象外\s*[（(](.+?)[）)]", auto)
        reason = m_reason.group(1).strip() if m_reason else "理由未記載"
        return {"ok": None, "actual": f"対象外（{reason}）", "reason": reason, "status_override": "対象外"}

    # 複数証跡を収集（evidence_dir が渡されていれば全ファイルを探す）
    if evidence_dir:
        all_files = find_evidence_files(evidence_dir, no, shubetsu, _allows_before(tc))
    elif evidence_path and os.path.exists(evidence_path):
        all_files = [evidence_path]
    else:
        all_files = []

    # .txt DOMスナップショットは PNG 判定の補助として使うため、単独では PNG のサブ証跡扱い
    # PNG の判定内で snap.txt を読むため、ここでは PNG のみを判定対象とし txt 単独は除外しない
    if not all_files:
        mismatch = find_prefix_mismatch_files(evidence_dir, no) if evidence_dir else []
        if mismatch:
            sample = os.path.basename(mismatch[0])
            return {"ok": False, "actual": "",
                    "reason": f"証跡ファイルの命名が No 列（{no}）とプレフィックス不一致の疑い（例: {sample}）。"
                               "証跡採取エージェントの命名規約（{No}_接頭辞、TC- を剥がしたり付け足したりしない）を確認してください",
                    "ng_type": "命名不一致"}
        return {"ok": False, "actual": "", "reason": f"証跡ファイルが見つかりません (No: {no})", "ng_type": "未実行"}

    # 「判定: 未確認」の証跡（auto-evidence-runner 3-3b・実行できなかった TC の扱い、ui-evidence-runner が付ける）は
    # 期待との不一致（実装バグ）ではないため、判定方法によらず TC を未実行に倒す（自動修正ループに入れない）。
    # 他の証跡の NG は未確認の証跡に依存して起きていることがある（データを作る匿名 Apex が動かなかった等）ので、
    # 分類は未実行のまま、下で残りの証跡を判定して実装の NG・画面エラーの理由を足す（_unconfirmed_result）。
    # 前後比較の TC は before/ の .txt も見る（before の SOQL を取れなかったとき、auto-evidence-runner は before の証跡の末尾に足す）
    transition = "前後比較" in judge_method and bool(evidence_dir)
    before_txts = _before_txts(evidence_dir, no) if transition else []
    unconfirmed = {}
    for fpath in list(dict.fromkeys(all_files + before_txts)):
        if fpath.lower().endswith(".txt"):
            m_unconfirmed = _UNCONFIRMED_RE.search(_read_text_evidence(fpath))
            if m_unconfirmed:
                unconfirmed[fpath] = m_unconfirmed.group(1).strip().strip(" -—–（）()")
    unconfirmed_ng = {"ok": False, "actual": "未確認", "reason": next(iter(unconfirmed.values()), ""), "ng_type": "未実行"}

    # F-7: 状態遷移前後比較（before/after DOM テキストを突き合わせる）
    if unconfirmed and "前後比較" in judge_method and not transition:
        return unconfirmed_ng
    if transition:
        # after/ に証跡が無く before/ から拾った証跡（find_evidence_files の allow_before）は after の証跡にしない
        before_dir = os.path.normcase(os.path.join(os.path.dirname(os.path.abspath(evidence_dir)), "before"))
        after_files = [f for f in all_files if os.path.normcase(os.path.dirname(os.path.abspath(f))) != before_dir]
        after_txts = [f for f in after_files if f.lower().endswith(".txt")]
        results = []
        # after の PNG: 撮れているか（1000B 未満・画像として開けない → 証跡不正）。対の .txt（DOM）が無い PNG は画面を機械で
        # 照合できないので AI 判定（judge_single_evidence と同じ。値の照合は after の .txt のどれかの一致で OK にするため、
        # 複合種別〔UI + SOQL 等〕で画面の証跡が撮れていなくても、ほかの証跡の値で OK になるのを防ぐ）。
        # 対の .txt が未確認の PNG は見ない（前後比較でない TC と同じ）
        for fpath in after_files:
            if not fpath.lower().endswith(".png"):
                continue
            snap = re.sub(r"\.png$", ".txt", fpath, flags=re.IGNORECASE)
            if snap in unconfirmed:
                continue
            try:
                r = judge_single_evidence(fpath, kiki, judge_method, no) if not os.path.exists(snap) else _png_file_result(fpath)
            except Exception:
                if not unconfirmed:  # 未確認の TC の残りは理由に足すためだけに判定するので、例外でも未実行で返す
                    raise
                continue
            if r is not None:
                results.append(r)
        # 実行に失敗した証跡（_is_failed_evidence。before/ の .txt を含む）があれば、その証跡（複数なら全部を AND 評価）で
        # 判定する（前後比較の値の照合は after のどれかの一致で OK にするため、変更が取り消されて値が変わらない TC を OK に
        # しないよう、一致を見る前に返す）。未確認・実行失敗の証跡がある TC の残りの証跡は、値の照合をせず証跡ごとの検査
        # （エラー画面・ログイン画面・自己検証）だけを掛けて AND 評価・理由に入れる
        rest_after = [f for f in after_txts if f not in unconfirmed]
        rest_before = [f for f in before_txts if f not in unconfirmed]
        failed = [f for f in rest_after + rest_before if _is_failed_evidence(_read_text_evidence(f))]
        if unconfirmed or failed:
            try:
                results += [judge_single_evidence(f, kiki, judge_method, no) for f in failed]
                results += _transition_results(tc, kiki, judge_method, [f for f in rest_after if f not in failed],
                                               evidence_dir, [f for f in rest_before if f not in failed], match_values=False)
                if not after_txts:  # after の .txt が無い（未実行）は、before の実行失敗の証跡があっても落とさない
                    results.append(_judge_transition(tc, [], evidence_dir, []))
            except Exception:
                if not unconfirmed:  # 未確認の TC の残りは理由に足すためだけに判定するので、例外でも未実行で返す
                    raise
            return _unconfirmed_result(unconfirmed_ng, results) if unconfirmed else _combine_results(results)
        return _combine_results(results + _transition_results(tc, kiki, judge_method, after_txts, evidence_dir))

    # PNG は内部で同名の .txt（DOM スナップショット）を参照して判定するため、
    # そのペア txt は除外する。ただしそれ以外の txt（複合種別 "UI + SOQL" 等で
    # PNG と共存する SOQL/AnonApex 証跡）は取りこぼさず判定対象に加える
    # （旧: PNG があれば txt を丸ごと除外しており、共存する他種別の証跡が無評価のまま
    # AND 判定から漏れていた）
    png_files = [f for f in all_files if f.lower().endswith(".png")]
    txt_files = [f for f in all_files if f.lower().endswith(".txt")]
    paired_txt = {re.sub(r'\.png$', '.txt', p, flags=re.IGNORECASE) for p in png_files}
    extra_txt_files = [f for f in txt_files if f not in paired_txt]
    judge_targets = [f for f in png_files + extra_txt_files
                     if f not in unconfirmed and re.sub(r'\.png$', '.txt', f, flags=re.IGNORECASE) not in unconfirmed]

    # 複合種別で証跡ごとに期待値が異なる場合（例: "UI:xxx / SOQL:yyy"）は種別別に振り分ける。
    # 通常の単一期待結果（分岐ラベル "→" 形式含む）は {} が返り、従来どおり kiki 全文を共通適用する。
    kiki_by_shubetsu = _parse_kiki_by_shubetsu(kiki)

    results = []
    for fpath in judge_targets:
        kiki_for_file = kiki
        if kiki_by_shubetsu:
            dirname = os.path.basename(os.path.dirname(fpath))
            candidate_labels = _SUBDIR_SHUBETSU_LABELS.get(dirname, [])
            matched = next((kiki_by_shubetsu[l] for l in candidate_labels if l in kiki_by_shubetsu), None)
            if matched is None:
                # 種別ラベルが特定できない/kiki 側に該当ラベルが無い証跡は、無関係な他種別の
                # 期待値を誤適用せず、かつ空文字フォールバックによる無条件OK化も避ける
                # （C-2: 未検証のまま偽OKになっていた）。AI 判定に回す。
                results.append(_ai_pending(
                    f"証跡 {os.path.basename(fpath)} の種別ラベルを期待結果から特定できません。"
                    "期待結果全体の意図に照らしてこの証跡を判定してください",
                    "AI判定待ち（期待値の割当なし）"))
                continue
            kiki_for_file = matched
        try:
            r = judge_single_evidence(fpath, kiki_for_file, judge_method, no)
        except Exception:
            if not unconfirmed:  # 未確認の TC の残りは理由に足すためだけに判定するので、例外でも未実行で返す
                raise
            continue
        results.append(r)

    if unconfirmed:
        return _unconfirmed_result(unconfirmed_ng, results)

    if not results:
        return {"ok": False, "actual": "", "reason": f"判定可能な証跡ファイルがありません (No: {no})", "ng_type": "未実行"}

    return _combine_results(results)


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="テストケースの OK/NG 判定（対応記録.xlsx は廃止済み。証跡はエビデンス.xlsx に集約）")
    parser.add_argument("--issue-id", required=True, dest="issue_id")
    parser.add_argument("--spec", required=True, help="test-spec.md のパス")
    parser.add_argument("--evidence-dir", required=True, dest="evidence_dir",
                        help="証跡ファイルの after/ ディレクトリ")
    parser.add_argument("--out", default="", help="判定結果 JSON の出力パス（省略時は stdout）")
    parser.add_argument("--prev", default="", dest="prev_json",
                        help="前回判定 JSON（差分再実行時に前回 OK を流用する）")
    args = parser.parse_args()

    # 読めない spec は判定せず exit 2（exit 1 は「NG あり」。--out は書かない＝前回の判定結果を退避・上書きしない）
    try:
        test_cases, err = parse_test_spec(args.spec), "No 列のある表に TC の行がありません"
    except (OSError, UnicodeDecodeError) as e:
        test_cases, err = [], str(e)
    if not test_cases:
        print(f"[FATAL] test-spec.md からテストケースを読めません（{err}）: {args.spec}", file=sys.stderr)
        sys.exit(2)
    _set_spec_nos(tc.get("No", "").strip() for tc in test_cases)

    # 前回判定の読み込み（差分再実行用）
    prev_results = {}
    if args.prev_json and os.path.exists(args.prev_json):
        try:
            prev_data = json.loads(Path(args.prev_json).read_text(encoding="utf-8"))
            for r in prev_data.get("results", []):
                if r.get("status") == "OK":
                    prev_results[r["no"]] = r
            print(f"[INFO] 前回判定を読み込み: OK={len(prev_results)} 件を流用")
        except Exception as e:
            print(f"[WARN] 前回判定 JSON の読み込み失敗: {e}（全件再実行）")

    results = []
    ng_list = []
    skip_list = []
    taigaigai_list = []
    ai_list = []

    for tc in test_cases:
        no = tc.get("No", "")
        shubetsu = tc.get("種別", tc.get("実行種別", "")).strip()
        current_fp = evidence_fingerprint(args.evidence_dir, no, shubetsu, _allows_before(tc))
        spec_sig = spec_signature(tc)

        # 差分再実行: 前回 OK の TC は流用。ただし証跡ファイルが前回判定後に更新されている場合は
        # NG → OK の化け（stale reuse）を防ぐため流用せず再判定する。
        if no in prev_results:
            prev = prev_results[no]
            prev_fp = prev.get("evidence_mtime")
            if prev.get("spec_sig") != spec_sig:
                print(f"[RE-JUDGE] {no}: {tc.get('観点', '')} → 期待結果・判定方法が前回から変わっているため再判定します")
            elif any(w in tc.get("自動化可否", "") for w in ("要手動", "対象外")):
                # auto-evidence-runner は実行しないので撮り直されず、流用すると前回 OK のまま残り、resolve_target_tcs.py が
                # 前回の状態と今の自動化可否の食い違いで毎回差分対象に入れる
                print(f"[RE-JUDGE] {no}: {tc.get('観点', '')} → 自動化可否が要手動・対象外のため再判定します")
            elif prev_fp is not None and current_fp is not None and current_fp <= prev_fp:
                # row_sig の無い前回の結果（row_sig を足す前）は今の行で撮ったものとして足す（撮り直しの判定は次の回から効く）
                prev.setdefault("row_sig", row_signature(tc))
                results.append(prev)
                print(f"[REUSE] {no}: {tc.get('観点', '')} → 前回OK流用 ({prev.get('actual', '')})")
                continue
            else:
                print(f"[RE-JUDGE] {no}: {tc.get('観点', '')} → 証跡ファイルが前回判定後に更新されているため再判定します")

        evidence_path = find_evidence_file(args.evidence_dir, no, shubetsu, _allows_before(tc))
        judgment = judge_case(tc, evidence_path, evidence_dir=args.evidence_dir)

        ok = judgment["ok"]
        actual = judgment["actual"]
        reason = judgment["reason"]
        ng_type = judgment.get("ng_type", "")

        if judgment.get("status_override") == "対象外":
            status = "対象外"
            taigaigai_list.append({"no": no, "label": tc.get("観点", ""), "reason": reason})
            xlsx_value = actual
        elif ok is None and judgment.get("ai"):
            status = "AI判定"
            ai_list.append({
                "no": no,
                "label": tc.get("観点", ""),
                "reason": reason,
                "expected": tc.get("期待結果", ""),
                "judge_method": tc.get("判定方法", ""),
                "shubetsu": shubetsu,
                # 前後比較の TC は before/ の .txt も渡す（find_evidence_files は after が空のときしか before/ を拾わない）
                "evidence_files": list(dict.fromkeys(
                    find_evidence_files(args.evidence_dir, no, shubetsu, _allows_before(tc))
                    + (_before_txts(args.evidence_dir, no) if "前後比較" in tc.get("判定方法", "") else []))),
            })
            xlsx_value = "AI判定待ち"
        elif ok is None:
            status = "SKIP"
            skip_list.append(no)
            xlsx_value = "要手動確認"
        elif ok:
            status = "OK"
            xlsx_value = f"OK"
        else:
            status = "NG"
            ng_list.append({"no": no, "label": tc.get("観点", ""), "reason": reason, "ng_type": ng_type})
            xlsx_value = f"NG: {reason}" if reason else "NG"

        results.append({
            "no": no,
            "label": tc.get("観点", ""),
            "status": status,
            "actual": actual,
            "reason": reason,
            "ng_type": ng_type if status == "NG" else "",
            "evidence": evidence_path,
            "evidence_mtime": current_fp,
            "spec_sig": spec_sig,
            "row_sig": row_signature(tc),
        })

        # xlsx H 列更新: テスト・検証シートは廃止済みのため行わない（エビデンスはエビデンス.xlsx に集約）

        icon = {"OK": "[OK]", "NG": "[NG]", "SKIP": "[--]", "対象外": "[NA]", "AI判定": "[AI]"}[status]
        print(f"{icon} {no}: {tc.get('観点', '')} → {actual}" + (f" ({reason})" if reason else ""))

    # サマリー
    ok_count = sum(1 for r in results if r["status"] == "OK")
    ng_count = len(ng_list)
    skip_count = len(skip_list)
    taigaigai_count = len(taigaigai_list)
    ai_count = len(ai_list)
    print(f"\n判定サマリー: OK={ok_count} / NG={ng_count} / AI判定待ち={ai_count} / 要手動={skip_count} / 対象外={taigaigai_count} / 合計={len(results)}")
    if ai_count:
        print("[INFO] AI判定待ちの TC があります。/test Phase D-2 で証跡と期待結果を読んで判定し、apply_ai_judgment.py で反映してください")

    output = {
        "ok": ok_count,
        "ng": ng_count,
        "ai_pending": ai_count,
        "ai_judged_count": sum(1 for r in results if r.get("ai_judged")),  # 前回 AI 判定で OK にして流用した TC
        "skip": skip_count,
        "taigaigai": taigaigai_count,
        "total": len(results),
        "ng_list": ng_list,
        "ai_list": ai_list,
        "skip_list": skip_list,
        "taigaigai_list": taigaigai_list,
        "results": results,
    }

    if args.out:
        _archive_previous_round(args.out)
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        Path(args.out).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] 判定結果を保存: {args.out}")
    else:
        print(json.dumps(output, ensure_ascii=False, indent=2))

    # NG があれば exit 1
    if ng_count > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
