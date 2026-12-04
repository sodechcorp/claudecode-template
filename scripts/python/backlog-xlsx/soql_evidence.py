# -*- coding: utf-8 -*-
"""backlog-xlsx / soql_evidence.py
SOQL を Sandbox で実行し、結果を証跡テキストファイルとして保存する。

Usage:
    python soql_evidence.py \\
      --alias <sandbox-alias> \\
      --query "SELECT Id, Name FROM Account LIMIT 10" \\
      --out /path/to/evidence/after/soql/TC-001_account.txt \\
      --no TC-001 --label "取引先件数確認"

    # 複数クエリを一括実行する場合（--queries-file）
    python soql_evidence.py \\
      --alias <sandbox-alias> \\
      --queries-file /path/to/test-spec.md \\
      --out-dir /path/to/evidence/after/soql/
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from simple_salesforce import Salesforce
from simple_salesforce.exceptions import SalesforceError
import requests

from _common import parse_test_spec


# sf CLI のフルパス解決（Windows で "sf" が .CMD の場合、shell=False の
# subprocess.run は PATHEXT を自動解決せず FileNotFoundError になるため、
# shutil.which で解決したフルパスを使う（クロスプラットフォームで安全）。
SF_BIN = shutil.which("sf") or "sf"


# ── sandbox 判定 ─────────────────────────────────────────────────────────────

def _write_sandbox_cache(cache_path: str, alias: str, instance_url: str = ""):
    """Sandbox確認済みの結果をキャッシュする（is_sandbox=True の場合のみ呼ぶ）。
    本関数はこのスクリプト自身の sf org display 呼び出しを省略するためではない
    （access_token の取得に毎回この呼び出しが必要なため省略不可・accessTokenは
    キャッシュしない）。/test 1回の実行内で anon_apex_runner.py の
    Sandbox判定を省略させるための書き込み専用キャッシュ（実測11～20秒重複の一部を解消）。
    書き込み失敗は本処理を止めない。
    """
    if not cache_path:
        return
    try:
        Path(cache_path).parent.mkdir(parents=True, exist_ok=True)
        Path(cache_path).write_text(
            json.dumps({"alias": alias, "is_sandbox": True, "instance_url": instance_url,
                        "checked_at": time.time()}, ensure_ascii=False),
            encoding="utf-8"
        )
    except Exception:
        pass


def assert_sandbox(alias: str, cache_path: str = "") -> tuple:
    """alias が Sandbox であることを確認する。本番なら SystemExit。
    (alias, access_token, instance_url, api_version) を返す（sf org display 1回分の
    応答から REST 直叫び用の認証情報・API バージョンも併せて取り出す。SOQL 1件ごとの
    sf プロセス起動を避けるため、以降の SOQL 実行はこれらを使って simple_salesforce
    経由の REST API 呼び出しに切り替える）。

    `cache_path` 指定時: access_token 取得のため `sf org display` は毎回実施するが
    （キャッシュ省略不可）、成功後に is_sandbox=True の結果を書き込み、
    anon_apex_runner.py がこの呼び出しを省略できるようにする。
    """
    if not alias:
        result = subprocess.run(
            [SF_BIN, "config", "get", "target-org", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        try:
            alias = json.loads(result.stdout)["result"][0]["value"]
        except (json.JSONDecodeError, KeyError, IndexError):
            raise SystemExit("[FATAL] target-org が設定されていません。--alias を指定してください。")
        if not alias:
            raise SystemExit("[FATAL] target-org が設定されていません。--alias を指定してください。")

    result = subprocess.run(
        [SF_BIN, "org", "display", "--target-org", alias, "--json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    try:
        org_info = json.loads(result.stdout)["result"]
        # Sandbox かは組織から直接読む（org display は CLI のバージョンにより isSandbox を
        # 返さない。CLI の控えの値〔sf org list の isSandbox〕は今の組織と食い違った例がある）。
        q = subprocess.run(
            [SF_BIN, "data", "query", "--target-org", alias,
             "--query", "SELECT IsSandbox FROM Organization", "--result-format", "json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        q_data = json.loads(q.stdout)
        is_sandbox = q_data["result"]["records"][0]["IsSandbox"] is True
    except (json.JSONDecodeError, KeyError, IndexError):
        raise SystemExit(f"[FATAL] Sandbox 確認に失敗 ({alias})（org display か IsSandbox の問い合わせ）。")

    if not is_sandbox:
        raise SystemExit(
            f"[FATAL] 接続先が Sandbox ではありません ({alias})。\n"
            "        本番組織への SOQL 実行は禁止されています。"
        )

    try:
        access_token = org_info["accessToken"]
        instance_url = org_info["instanceUrl"]
    except KeyError:
        raise SystemExit(
            f"[FATAL] org display の応答に accessToken/instanceUrl がありません ({alias})。\n"
            "        sf CLI のバージョンを確認してください。"
        )
    # apiVersion も同じ応答から取得する。simple_salesforce のデフォルト API
    # バージョン（59.0 固定）は sf CLI が実際に使う組織の API バージョンより
    # 古く固定されているため、明示的に揃えないと sf CLI 実行時と異なる挙動に
    # なりうる（新しい標準項目の非対応・将来の廃止バージョン化リスク等）。
    api_version = org_info.get("apiVersion", "")
    _write_sandbox_cache(cache_path, alias, instance_url)
    return alias, access_token, instance_url, api_version


# ── SOQL 実行 ────────────────────────────────────────────────────────────────

def run_soql(access_token: str, instance_url: str, api_version: str, query: str, tooling: bool = False) -> dict:
    """SOQL を REST API 経由（simple_salesforce）で実行して JSON 結果を返す。
    sf CLI を都度起動する旧実装（クエリ1件ごとに sf プロセス1個・Node.js起動
    オーバーヘッドが件数分累積）を廃止し、assert_sandbox で1回だけ取得した
    access_token/instance_url/api_version を使い回して REST を直接叩く。
    api_version は sf org display の応答値をそのまま使う（simple_salesforce の
    デフォルト API バージョンは 59.0 固定で古く、指定しないと sf CLI 実行時と
    ズレるため）。取得できなかった場合のみ simple_salesforce 側の既定値に委ねる。
    Salesforce クライアントは呼び出しごとに新規生成する（requests.Session は
    スレッド間共有せず、ThreadPoolExecutor 並列実行時の競合を避けるため）。
    生成コストは _generate_headers のみでネットワーク往復を伴わないため軽量。
    エラー時は SystemExit（メッセージ形式は旧実装の "[FATAL] SOQL 実行失敗: ..." を維持し、
    run_queries_parallel の REQUEST_LIMIT/429 検出との互換性を保つ）。
    """
    kwargs = {"session_id": access_token, "instance_url": instance_url}
    if api_version:
        kwargs["version"] = api_version
    try:
        sf = Salesforce(**kwargs)
        # query_all は totalSize を取れたレコードの数で返し、COUNT() の件数が常に 0 になるため、1ページ目の totalSize を使う
        # tooling: CustomField・GlobalValueSet 等の Tooling API にしか無いオブジェクト（_TOOLING_RE）は /tooling/query で引く
        result = sf.toolingexecute("query/?" + urlencode({"q": query})) if tooling else sf.query(query)
        total, records = result.get("totalSize"), list(result.get("records", []))
        while not result.get("done", True):
            result = sf.query_more(result["nextRecordsUrl"], identifier_is_url=True)
            records += result.get("records", [])
        result = {"totalSize": total, "done": True, "records": records}
    except SalesforceError as e:
        raise SystemExit(f"[FATAL] SOQL 実行失敗 (status={e.status}): {e}")
    except requests.exceptions.RequestException as e:
        raise SystemExit(f"[FATAL] SOQL 実行失敗（通信エラー）: {e}")
    return {"status": 0, "result": result}


# ── 証跡テキスト生成 ─────────────────────────────────────────────────────────

def to_text_evidence(data: dict, out_path: str, query: str, label: str = "", no: str = "") -> int:
    """SOQL 結果を人間可読テキストとして保存し、件数を返す。"""
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    result = data.get("result", {})
    records = result.get("records", [])
    total = result.get("totalSize", len(records))

    lines = []
    lines.append("=" * 60)
    lines.append(f"SOQL 証跡")
    lines.append(f"No      : {no}" if no else "")
    lines.append(f"観点    : {label}" if label else "")
    lines.append(f"実行日時: {ts}")
    lines.append(f"クエリ  : {query}")
    lines.append(f"件数    : {total} 件")
    lines.append("=" * 60)
    # judge_results.py の「含む」判定・F-5 照合は「実際の値:」セクション内のみを
    # 検索スコープにする設計（test-pattern-map.md 参照）。このマーカーが無いと
    # 上のクエリ文字列まで含めた全文検索にフォールバックし、期待値がクエリ文言に
    # 偶然一致するだけで誤 OK になり得るため、レコード結果の直前に必ず置く。
    lines.append("実際の値:")

    records = _expand_value_set(records)
    if records:
        # ヘッダー行
        keys = [k for k in records[0].keys() if k != "attributes"]
        col_widths = {k: max(len(k), max((len(str(r.get(k, ""))) for r in records), default=0)) for k in keys}
        header = " | ".join(k.ljust(col_widths[k]) for k in keys)
        sep = "-+-".join("-" * col_widths[k] for k in keys)
        lines.append(header)
        lines.append(sep)
        for rec in records:
            row = " | ".join(str(rec.get(k, "")).ljust(col_widths[k]) for k in keys)
            lines.append(row)
    else:
        lines.append("（レコードなし）")

    lines.append("")
    text = "\n".join(l for l in lines if l is not None)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    Path(out_path).write_text(text, encoding="utf-8")
    print(f"[OK] SOQL 証跡を保存: {out_path} ({total} 件)")
    return total


def write_failure_evidence(out_path: str, query: str, label: str = "", no: str = "", error: str = "") -> None:
    """SOQL 実行が SystemExit（Sandbox外接続・API エラー・通信エラー等）か想定外の例外で失敗した場合の
    証跡テキストを保存する。to_text_evidence に到達しない異常系でも証跡 txt 自体は
    必ず生成し、judge_results.py が「証跡ファイルが見つかりません」
    （ng_type: 未実行 = 再テストのみで対応可）と誤判定しないようにする。
    「判定: NG — ...」行は judge_results.py の構造化証跡パースで最優先参照され、
    ng_type なし（= test.md 側で実装バグ扱い）で確実に NG 判定される。実装起因でない
    失敗（テスト側のクエリの誤り・通信エラー等）は auto-evidence-runner の「実行できなかった
    TC の扱い」が直して再実行するか「判定: 未確認」を足し、実装の自動修正に回さない。
    """
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    reason = re.sub(r"\s+", " ", error).strip()[:200]

    lines = []
    lines.append("=" * 60)
    lines.append("SOQL 証跡（実行失敗）")
    lines.append(f"No      : {no}" if no else "")
    lines.append(f"観点    : {label}" if label else "")
    lines.append(f"実行日時: {ts}")
    lines.append(f"クエリ  : {query}")
    lines.append("=" * 60)
    lines.append("実際の値:")
    lines.append("--- エラー内容 ---")
    lines.append(error or "（エラー詳細なし）")
    lines.append("")
    lines.append(f"判定: NG — {reason}")
    lines.append("")

    text = "\n".join(l for l in lines if l is not None)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    Path(out_path).write_text(text, encoding="utf-8")
    print(f"[NG] SOQL 実行失敗証跡を保存: {out_path}")


# ── queries-file パーサ（test-spec.md の SOQL 行を抽出） ─────────────────────

_SELECT_RE = re.compile(r"(?<![A-Za-z0-9_])SELECT\s", re.IGNORECASE)  # \b は「にSELECT」の日本語の直後に当たらない
_SOQL_CONT_RE = re.compile(r"(?<![A-Za-z0-9_])(?:AND|OR|WHERE|ORDER\s+BY|GROUP\s+BY|HAVING|LIMIT|OFFSET)\s+[A-Za-z0-9_'(:]",
                           re.IGNORECASE)
_PLACEHOLDER_RE = re.compile(r"\{[^{}]+\}")


# Tooling API でしか引けないオブジェクト（通常の /query では INVALID_TYPE）。実行アクションに --use-tooling-api があるときも Tooling で引く
_TOOLING_RE = re.compile(r"\bFROM\s+(?:CustomField|CustomObject|GlobalValueSet|StandardValueSet|ValidationRule|FlowDefinition|Flow|Layout)\b", re.IGNORECASE)


def _expand_value_set(records: list) -> list:
    """Tooling API の Metadata 列（入れ子の dict）に選択リストの値の配列があるレコードは、値ごとの行
    （valueName・label・isActive。ほかの列はそのまま）に展開する（含む・完全一致・項目=値で照合できるように）。"""
    out = []
    for rec in records:
        md = rec.get("Metadata")
        values = None
        if isinstance(md, dict):
            vsd = ((md.get("valueSet") or {}).get("valueSetDefinition") or {})
            values = vsd.get("value") or md.get("customValue") or md.get("standardValue")
        if not isinstance(values, list):
            out.append(rec)
            continue
        base = {k: v for k, v in rec.items() if k != "Metadata"}
        for v in values:
            v = v or {}
            out.append({**base, "valueName": v.get("valueName") or v.get("fullName"), "label": v.get("label"),
                        "isActive": v.get("isActive")})
    return out


def _extract_soql(action: str) -> str:
    """実行アクションのセルから SOQL を1文取り出す。SELECT から、文字列リテラル（'…'）の外で最初に出る
    ` " と ASCII 以外の文字（「を実行」等の文・全角の括弧）の手前までを SOQL とする（バッククォートで囲んだ形・
    sf data query -q "…" の形・後ろに文が続く形で、閉じの記号や文をクエリに入れない）。
    残りに別の SELECT 文があるとき・区切りの後ろが SOQL の続き（AND・ORDER BY 等）のときは、1文だけ・条件を削って
    実行しないよう、従来どおり最初の SELECT からセルの末尾までを返す（実行に失敗し、auto-evidence-runner の
    「実行できなかった TC の扱い」に回る）。"""
    m = _SELECT_RE.search(action)
    if not m:
        return action
    i = j = m.start()
    in_literal = False
    while j < len(action):
        c = action[j]
        if in_literal:
            if c == "\\":
                j += 2
                continue
            if c == "'":
                in_literal = False
        elif c == "'":
            in_literal = True
        elif c in "`\"" or ord(c) > 0x7F:
            break
        j += 1
    # 残りに別の SELECT 文がある・区切りの後ろが SOQL の続き（AND・ORDER BY 等）のときは、条件を黙って落とさない
    if _SELECT_RE.search(action, j) or _SOQL_CONT_RE.search(action, j):
        return action[i:]
    return action[i:j].strip().rstrip(";").strip()


def parse_queries_from_spec(spec_path: str) -> list:
    """test-spec.md の "No" 列を持つテストケース一覧テーブルから 種別=SOQL の行を抽出する。
    テーブル選択は _common.parse_test_spec に統一する（C-3: 独自実装は最初に見つけた
    テーブルで走査を打ち切るため、spec 冒頭に前提条件テーブル等があると本来の
    TC 一覧テーブルへ到達できず SOQL を1件も抽出できなかった）。
    返り値: [{"no": "TC-001", "label": "...", "query": "SELECT ..."}]
    """
    rows = parse_test_spec(spec_path)

    queries = []
    for row in rows:
        # 種別列の表記ゆれに対応。複合種別（例 "UI + SOQL"）は "+" 区切りで分割し
        # 部分一致で判定する（C-4: 完全一致だと複合TCがSOQL実行から丸ごと落ちていた）。
        shubetsu = row.get("種別", row.get("実行種別", "")).strip()
        shubetsu_parts = [p.strip().upper() for p in re.split(r"\s*\+\s*", shubetsu)]
        if "SOQL" not in shubetsu_parts:
            continue
        action = row.get("実行アクション", row.get("確認手順", "")).strip()
        query = _extract_soql(action)
        queries.append({
            "no": row.get("No", "").strip(),
            "label": row.get("観点", row.get("確認観点", "")).strip(),
            "query": query,
            "tooling": bool(re.search(r"(?:^|\s)(?:--use-tooling-api|-t)(?=[\s`\"'）)]|$)", action)) or bool(_TOOLING_RE.search(query)),
            "auto": row.get("自動化可否", "自動").strip(),
        })
    return queries


# ── 並列実行ヘルパー ──────────────────────────────────────────────────────────

def run_one_soql_case(access_token: str, instance_url: str, api_version: str,
                      q: dict, out_dir: str) -> dict:
    """1 SOQL ケースを実行し証跡保存する。ThreadPoolExecutor から呼ぶ純関数。
    返り値: {"no","label","ok":bool,"count":int|None,"out":str,"error":str}
    """
    fname = f"{q['no']}_{re.sub(r'[^\w]', '_', q['label'])[:30]}.txt"
    out_path = os.path.join(out_dir, fname)
    try:
        if _PLACEHOLDER_RE.search(q["query"]):  # テキスト項目の '{…}' は実行が通って0件になるため、実行しない
            raise SystemExit(f"[FATAL] SOQL 実行失敗: クエリに差し込み値（{_PLACEHOLDER_RE.search(q['query']).group(0)}）が残っている")
        data = run_soql(access_token, instance_url, api_version, q["query"], q.get("tooling", False))
        total = to_text_evidence(data, out_path, q["query"], q["label"], q["no"])
        return {"no": q["no"], "label": q["label"], "ok": True,
                "count": total, "out": out_path, "error": ""}
    except (SystemExit, Exception) as e:  # 想定外の例外（応答の形の異常・証跡を書けない等）も、この TC の失敗にして続ける
        error_msg = str(e) if isinstance(e, SystemExit) else f"[FATAL] スクリプトの例外: {type(e).__name__}: {e}"
        try:
            write_failure_evidence(out_path, q["query"], q["label"], q["no"], error_msg)
        except Exception as e2:
            error_msg += f"（失敗の証跡も書けない: {type(e2).__name__}: {e2}）"
        return {"no": q["no"], "label": q["label"], "ok": False,
                "count": None, "out": out_path, "error": error_msg}


def run_queries_parallel(access_token: str, instance_url: str, api_version: str,
                         queries: list, out_dir: str,
                         max_workers: int = 4,
                         target_tc: set = None) -> list:
    """SOQL ケース群を並列実行する。
    - target_tc が指定された場合、含まれない TC はスキップ（差分再実行）。
    - 要手動ケースはスキップ。
    - max_workers <= 1 で完全逐次（後方互換・--serial フォールバック）。
    - API 制限エラー（REQUEST_LIMIT_EXCEEDED / 429）を検出して警告する。
    - assert_sandbox は呼び出し元（main）で1回だけ実施済みの前提。
    返り値: ケースごとの結果 dict リスト（No 昇順）。
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    targets = []
    for q in queries:
        if any(w in q.get("auto", "") for w in ("要手動", "対象外")):
            # auto-evidence-runner.md Step 1: 要手動・対象外は証跡取得をスキップ（judge_results.py も証跡を見ずに SKIP・対象外にする）
            print(f"[SKIP] {q['no']}: 要手動・対象外のためスキップ")
            continue
        if target_tc is not None and q["no"] not in target_tc:
            print(f"[SKIP] {q['no']}: 差分対象外（前回の証跡を流用）")
            continue
        targets.append(q)

    if not targets:
        return []

    results = []
    limit_errors = []

    if max_workers <= 1:
        for q in targets:
            r = run_one_soql_case(access_token, instance_url, api_version, q, out_dir)
            results.append(r)
            if not r["ok"] and ("REQUEST_LIMIT" in r["error"] or "429" in r["error"]):
                limit_errors.append(r["no"])
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futs = {ex.submit(run_one_soql_case, access_token, instance_url, api_version, q, out_dir): q
                    for q in targets}
            for fut in as_completed(futs):
                r = fut.result()
                results.append(r)
                if not r["ok"] and ("REQUEST_LIMIT" in r["error"] or "429" in r["error"]):
                    limit_errors.append(r["no"])

    if limit_errors:
        print(f"[WARN] API 制限エラーが発生しました（{limit_errors}）。"
              " --serial オプションで逐次実行に切り替えてください。")

    return sorted(results, key=lambda r: r["no"])


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="SOQL を Sandbox で実行し証跡 txt を保存する")
    parser.add_argument("--alias", default="", help="Sandbox org alias（省略時は target-org を使用）")
    parser.add_argument("--query", default="", help="実行する SOQL 文（単発実行）")
    parser.add_argument("--out", default="", help="証跡ファイルの出力パス（単発実行）")
    parser.add_argument("--no", default="", dest="tc_no", help="テストケース番号（TC-001 等）")
    parser.add_argument("--label", default="", help="テスト観点ラベル")
    parser.add_argument("--queries-file", default="", dest="queries_file",
                        help="test-spec.md のパス（SOQL 行を一括実行）")
    parser.add_argument("--out-dir", default="", dest="out_dir",
                        help="--queries-file 使用時の証跡ファイル出力ディレクトリ")
    parser.add_argument("--max-workers", type=int, default=4, dest="max_workers",
                        help="--queries-file 一括実行時の並列 worker 数（デフォルト 4）")
    parser.add_argument("--serial", action="store_true",
                        help="--queries-file 一括実行を強制的に逐次で実行（--max-workers を 1 に上書き）")
    parser.add_argument("--target-tc", default="", dest="target_tc",
                        help="差分再実行対象の TC 番号カンマ区切り（例: TC-003,TC-011）。省略時は全件")
    parser.add_argument("--sandbox-cache", default="", dest="sandbox_cache",
                        help="Sandbox確認結果の書き込み先キャッシュファイルパス（省略時は書き込まない）。"
                             "access_token取得のため本スクリプト自身の sf org display は省略しない")
    args = parser.parse_args()

    # Sandbox 確認はループ前に1回だけ実施。同じ sf org display 応答から
    # REST 直叫び用の access_token/instance_url/api_version も取得する（SOQL
    # 1件ごとに sf プロセスを起動しないため、以降のクエリ実行はこれらを使い回す）。
    alias, access_token, instance_url, api_version = assert_sandbox(args.alias, args.sandbox_cache)

    if args.queries_file:
        # 一括実行（並列 or 逐次）
        if not args.out_dir:
            print("[ERROR] --queries-file 使用時は --out-dir が必須です。")
            sys.exit(1)
        queries = parse_queries_from_spec(args.queries_file)
        if not queries:
            print("[WARN] test-spec.md に SOQL 種別のテストケースが見つかりませんでした。")
            return
        max_workers = 1 if args.serial else args.max_workers
        target_tc = (set(t.strip() for t in args.target_tc.split(",") if t.strip())
                     if args.target_tc else None)
        mode = "逐次" if max_workers <= 1 else f"並列 (max_workers={max_workers})"
        print(f"[INFO] {len(queries)} 件の SOQL テストケースを{mode}で実行します。")
        results = run_queries_parallel(access_token, instance_url, api_version, queries, args.out_dir,
                                       max_workers=max_workers, target_tc=target_tc)
        ng_count = sum(1 for r in results if not r["ok"])
        if ng_count:
            print(f"[WARN] {ng_count} 件の SOQL ケースでエラーが発生しました。")
            for r in results:
                if not r["ok"]:
                    print(f"  [NG] {r['no']} ({r['label']}): {r['error']}")
    else:
        # 単発実行
        if not args.query:
            print("[ERROR] --query または --queries-file が必要です。")
            sys.exit(1)
        if not args.out:
            print("[ERROR] --out が必要です。")
            sys.exit(1)
        data = run_soql(access_token, instance_url, api_version, args.query, bool(_TOOLING_RE.search(args.query)))
        to_text_evidence(data, args.out, args.query, args.label, args.tc_no)


if __name__ == "__main__":
    main()
