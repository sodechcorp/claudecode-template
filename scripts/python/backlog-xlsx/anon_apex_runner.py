# -*- coding: utf-8 -*-
"""backlog-xlsx / anon_apex_runner.py
匿名 Apex を Sandbox で実行し、debug ログから結果を抽出する。
テストデータの作成・Flow 起動にも使用する。

Usage（実行）:
    python anon_apex_runner.py run \\
      --alias <sandbox-alias> \\
      --apex-file /path/to/anon.apex \\
      --out /path/to/evidence/after/apex/TC-002_apex.txt \\
      --no TC-002 --label "Flow 起動確認"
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


# sf CLI のフルパス解決（Windows で "sf" が .CMD の場合、shell=False の
# subprocess.run は PATHEXT を自動解決せず FileNotFoundError になるため、
# shutil.which で解決したフルパスを使う（クロスプラットフォームで安全）。
SF_BIN = shutil.which("sf") or "sf"


# ── sandbox 判定（soql_evidence.py と同一ロジック） ────────────────────────

_SANDBOX_CACHE_TTL_SEC = 300  # docs/.sf/ の既存メタデータキャッシュ（cat1/cat5）と同じ「5分以内」基準


def _read_sandbox_cache(cache_path: str, alias: str):
    """キャッシュが有効（alias一致・is_sandbox=True・5分以内）なら経過秒数を返す。
    それ以外（不在・パース失敗・alias不一致・期限切れ・is_sandbox=False）は None
    （＝実チェックにフォールバック。フェイルクローズ）。accessToken 等の認証情報は
    一切保持しない（is_sandbox 判定結果のみ）。
    """
    if not cache_path:
        return None
    try:
        d = json.loads(Path(cache_path).read_text(encoding="utf-8"))
        age = time.time() - float(d.get("checked_at", 0))
        if d.get("alias") == alias and d.get("is_sandbox") is True and 0 <= age <= _SANDBOX_CACHE_TTL_SEC:
            return age
    except Exception:
        pass
    return None


def _write_sandbox_cache(cache_path: str, alias: str, instance_url: str = ""):
    """Sandbox確認済みの結果をキャッシュする（is_sandbox=True の場合のみ呼ぶ）。
    書き込み失敗（権限・ディスク等）は本処理を止めない（キャッシュは高速化のみが目的で、
    安全判定そのものはこの関数を通らずとも成立している）。accessToken は書き込まない。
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


def assert_sandbox(alias: str, cache_path: str = "") -> str:
    """alias が Sandbox であることを確認する。本番なら SystemExit。確定した alias を返す。

    `cache_path` 指定時（run-batch 経由・/test の Phase C 内でのみ使用）: 直前に
    test.md / auto-evidence-runner.md Step0 / soql_evidence.py のいずれかが実施した
    確認結果が5分以内・同一alias で残っていれば `sf org display` を省略する
    （/test 1回の実行内でのSandbox判定4重化の削減。実測11～20秒重複の一部を解消）。
    キャッシュが無い・古い・alias不一致の場合は必ず以下の実チェックを行う。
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

    cache_age = _read_sandbox_cache(cache_path, alias)
    if cache_age is not None:
        print(f"OK: Sandbox 接続確認済み（キャッシュ再利用: {int(cache_age)}秒前に確認, alias={alias}）",
              file=sys.stderr)
        return alias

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
            "        本番組織への匿名 Apex 実行は禁止されています。"
        )
    _write_sandbox_cache(cache_path, alias, org_info.get("instanceUrl", "") if isinstance(org_info, dict) else "")
    return alias


# ── 匿名 Apex 実行 ───────────────────────────────────────────────────────────

def run_anonymous(alias: str, apex_file: str) -> dict:
    """sf apex run --file を実行し JSON 結果を返す。失敗時は SystemExit。"""
    result = subprocess.run(
        [SF_BIN, "apex", "run", "--target-org", alias, "--file", apex_file, "--json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise SystemExit(
            f"[FATAL] Apex run レスポンスの JSON パース失敗:\n{result.stdout[:500]}"
        )

    # sf CLI は成功時 {"status":0,"result":{...}} だが、実行時例外・コンパイルエラー時は
    # {"name":...,"exitCode":1,"data":{...}} という別形状の JSON を返すことがある。
    # 両方を正規化して同じ dict 構造（{"result": {...}}）に揃える。
    if "result" not in data and "data" in data:
        data = {"result": data["data"]}

    # status 非 0 またはコンパイルエラー
    apex_result = data.get("result", {})
    if apex_result.get("compiled") is False:
        errs = apex_result.get("compileProblem", "（コンパイルエラー詳細なし）")
        raise SystemExit(f"[FATAL] Apex コンパイルエラー:\n{errs}")
    if apex_result.get("success") is False:
        # スタックトレースも残す（例外がテストの匿名 Apex の行〔AnonymousBlock〕か実装のクラス・トリガーの中かを
        # auto-evidence-runner「実行できなかった TC の扱い」が見分けるため）
        exc = "\n".join(x for x in (apex_result.get("exceptionMessage", ""),
                                    apex_result.get("exceptionStackTrace", "")) if x)
        raise SystemExit(f"[FATAL] Apex 実行時例外:\n{exc}")
    if apex_result.get("success") is not True:
        # result/success キー欠落など想定外の形状（malformed/truncated response 等）。
        # フェイルクローズし、「実行できていない証跡」が [OK] として生成されるのを防ぐ（C-2 修正）。
        raise SystemExit(
            f"[FATAL] Apex run レスポンスが想定外の形状です（result/success キー欠落）:\n{result.stdout[:500]}"
        )
    return data


def extract_debug_output(apex_result: dict) -> list:
    """debug ログから System.debug 出力を抽出して行リストを返す。
    debug ログはメッセージの | を &#124; にして出す（& < > 等はそのまま）ので、System.debug に書いた形に戻す
    （CHECK|・CREATED_RECORD| の目印を judge_results.py・auto-evidence-runner が | で探すため）。"""
    log = apex_result.get("result", {}).get("logs", "") or ""
    lines = []
    for line in log.splitlines():
        # ログ形式: timestamp|USER_DEBUG|[1]|DEBUG|...
        m = re.search(r"\|USER_DEBUG\|\[\d+\]\|DEBUG\|(.+)$", line)
        if m:
            lines.append(m.group(1).strip().replace("&#124;", "|"))
    return lines


def to_text_evidence(apex_result: dict, out_path: str, label: str = "", no: str = "", apex_code: str = "") -> None:
    """Apex 実行結果を証跡テキストとして保存する。"""
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    result = apex_result.get("result", {})
    debug_lines = extract_debug_output(apex_result)

    lines = []
    lines.append("=" * 60)
    lines.append("匿名 Apex 実行証跡")
    if no:
        lines.append(f"No      : {no}")
    if label:
        lines.append(f"観点    : {label}")
    lines.append(f"実行日時: {ts}")
    lines.append(f"成功    : {result.get('success', '?')}")
    lines.append("=" * 60)

    if apex_code:
        lines.append("--- 実行コード ---")
        lines.append(apex_code[:2000])  # 長すぎる場合は先頭 2000 文字
        if len(apex_code) > 2000:
            # judge_results.py は実行コードの catch で AI 判定に回すため、省いた部分の catch 句も書き出す
            omitted_catches = [re.sub(r"\s+", " ", m.group(0)) for m in re.finditer(r"\bcatch\s*\([^)]*\)", apex_code, re.IGNORECASE)
                               if m.end() > 2000]
            lines.append(f"// （先頭 2000 文字。省いた {len(apex_code) - 2000} 文字の catch 句: "
                         f"{' '.join(omitted_catches) if omitted_catches else 'なし'}）")
        lines.append("")

    # judge_results.py の _split_apex_evidence は各回の「--- 実行コード ---」〜「実際の値:」を実行コード、
    # 「--- System.debug 出力 ---」から次の回の見出しの手前まで（3-3b で足した2回目の分も）を照合範囲として集める。
    # 「--- System.debug 出力 ---」が無いと実行コードまで照合範囲に入り（コードに書いた期待値で誤 OK）、
    # 「実際の値:」が無いと実行コードを取り出せず catch の検出が効かないため、この2行を debug 出力の直前に必ず置く。
    lines.append("実際の値:")
    lines.append("--- System.debug 出力 ---")
    if debug_lines:
        lines.extend(debug_lines)
    else:
        lines.append("（debug 出力なし）")
    lines.append("")

    out_path = safe_out_path(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    print(f"[OK] Apex 証跡を保存: {out_path}")


def write_failure_evidence(out_path: str, label: str = "", no: str = "", error: str = "") -> None:
    """匿名 Apex 実行が SystemExit（コンパイルエラー・実行時例外・レスポンス異常等）か想定外の例外で
    失敗した場合の証跡テキストを保存する。to_text_evidence に到達しない異常系でも
    証跡 txt 自体は必ず生成し、judge_results.py が「証跡ファイルが見つかりません」
    （ng_type: 未実行 = 再テストのみで対応可）と誤判定しないようにする。
    「判定: NG — ...」行は judge_results.py の構造化証跡パースで最優先参照され、
    ng_type なし（= test.md 側で実装バグ扱い）で確実に NG 判定される。実装起因でない
    失敗（テスト側のコードの誤り・通信エラー等）は auto-evidence-runner の「実行できなかった
    TC の扱い」が直して再実行するか「判定: 未確認」を足し、実装の自動修正に回さない。
    """
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    reason = re.sub(r"\s+", " ", error).strip()[:200]

    lines = []
    lines.append("=" * 60)
    lines.append("匿名 Apex 実行証跡（実行失敗）")
    if no:
        lines.append(f"No      : {no}")
    if label:
        lines.append(f"観点    : {label}")
    lines.append(f"実行日時: {ts}")
    lines.append("成功    : False")
    lines.append("=" * 60)
    lines.append("実際の値:")
    lines.append("--- エラー内容 ---")
    lines.append(error or "（エラー詳細なし）")
    lines.append("")
    lines.append(f"判定: NG — {reason}")
    lines.append("")

    out_path = safe_out_path(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    Path(out_path).write_text("\n".join(lines), encoding="utf-8")
    print(f"[NG] Apex 実行失敗証跡を保存: {out_path}")


# ── 証跡の出力名 ──────────────────────────────────────────────────────────────

# Windows のファイル名に使えない文字（制御文字を含む）。「:」は書けてしまい、手前までの名前の拡張子の無い
# ファイル（代替データストリーム）になって judge_results.py が .txt として拾えない。ほかは書き込みが OSError になる
_BAD_NAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def safe_out_path(out_path: str) -> str:
    """出力パスのファイル名の部分（ディレクトリは除く）の Windows で使えない文字を _ に置き換える。
    名前の末尾の空白・ピリオドも除く（Windows が黙って削る）。置き換えが無ければそのまま返す"""
    name = re.split(r"[\\/]", out_path)[-1]  # os.path.split は「a:b.txt」を a: のドライブと読むので使わない
    stem, ext = os.path.splitext(name)
    if _BAD_NAME_CHARS.search(ext):  # 「比率0.5:1」等で .5:1 を拡張子と読んだときは、名前全体を置き換える
        stem, ext = name, ""
    new = (_BAD_NAME_CHARS.sub("_", stem).rstrip(" .") + ext).rstrip(" .")
    return out_path[:len(out_path) - len(name)] + new if new != name else out_path


def sanitize_case_outs(cases: list) -> list:
    """cases の out を safe_out_path で置き換え、置き換えた (no, 元, 後) の一覧を返す"""
    changed = []
    for c in cases:
        new = safe_out_path(c["out"])
        if new != c["out"]:
            changed.append((c["no"], c["out"], new))
            c["out"] = new
    return changed


# ── 一括並列実行（run-batch サブコマンド） ───────────────────────────────────

def run_one_anon_case(alias: str, case: dict) -> dict:
    """1 AnonApex ケースを実行し証跡保存する。ThreadPoolExecutor から呼ぶ純関数。
    case = {"no": str, "label": str, "apex_file": str, "out": str}
    返り値: {"no","label","ok":bool,"out":str,"error":str}
    """
    try:
        apex_code = Path(case["apex_file"]).read_text(encoding="utf-8")
        data = run_anonymous(alias, case["apex_file"])
        to_text_evidence(data, case["out"], case["label"], case["no"], apex_code)
        r = data.get("result", {})
        return {"no": case["no"], "label": case["label"], "ok": True,
                "out": case["out"], "error": "",
                "compiled": r.get("compiled"), "success": r.get("success")}
    except (SystemExit, Exception) as e:  # 想定外の例外（sf が見つからない・証跡を書けない等）も、この TC の失敗にして続ける
        error_msg = str(e) if isinstance(e, SystemExit) else f"[FATAL] スクリプトの例外: {type(e).__name__}: {e}"
        try:
            write_failure_evidence(case["out"], case["label"], case["no"], error_msg)
        except Exception as e2:
            error_msg += f"（失敗の証跡も書けない: {type(e2).__name__}: {e2}）"
        return {"no": case["no"], "label": case["label"], "ok": False,
                "out": case["out"], "error": error_msg,
                "compiled": None, "success": None}


def run_batch_parallel(alias: str, cases: list, max_workers: int = 3,
                       serial_nos: set = None) -> list:
    """AnonApex ケース群を並列実行する。
    - serial_nos に含まれる TC（データ競合懸念）は並列対象外にし、
      並列バッチ完了後に逐次実行する。
    - max_workers <= 1 で全逐次（--serial フォールバック）。
    - rollbackケース（Savepoint/rollback）はトランザクションローカルなので並列安全。
    - 永続化ケースは AUTOTEST_{issueID}_{TC_No}_ プレフィックスで論理分離される前提。
    - 同一既存レコードを複数 TC が触る場合は serial_nos に列挙して逐次化すること。
    - ガバナ制限エラー（ConcurrentPerOrgLongTxn / REQUEST_LIMIT）を検出して警告する。
    - assert_sandbox は呼び出し元で1回だけ実施済みの前提。
    返り値: ケースごとの結果 dict リスト（No 昇順）。
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    serial_nos = serial_nos or set()
    parallel_cases = [c for c in cases if c["no"] not in serial_nos]
    serial_cases = [c for c in cases if c["no"] in serial_nos]

    results = []
    limit_errors = []

    if max_workers <= 1:
        for c in cases:
            r = run_one_anon_case(alias, c)
            results.append(r)
            if not r["ok"] and ("ConcurrentPerOrgLongTxn" in r["error"] or
                                "REQUEST_LIMIT" in r["error"]):
                limit_errors.append(r["no"])
    else:
        # 並列バッチ（競合懸念のない TC）
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futs = {ex.submit(run_one_anon_case, alias, c): c for c in parallel_cases}
            for fut in as_completed(futs):
                r = fut.result()
                results.append(r)
                if not r["ok"] and ("ConcurrentPerOrgLongTxn" in r["error"] or
                                    "REQUEST_LIMIT" in r["error"]):
                    limit_errors.append(r["no"])
        # 競合懸念 TC を並列バッチ完了後に逐次実行
        for c in serial_cases:
            r = run_one_anon_case(alias, c)
            results.append(r)
            if not r["ok"] and ("ConcurrentPerOrgLongTxn" in r["error"] or
                                "REQUEST_LIMIT" in r["error"]):
                limit_errors.append(r["no"])

    if limit_errors:
        print(f"[WARN] ガバナ制限エラーが発生しました（{limit_errors}）。"
              " --serial オプションで逐次実行に切り替えてください。")

    return sorted(results, key=lambda r: r["no"])


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="匿名 Apex の実行")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    # run サブコマンド
    p_run = sub.add_parser("run", help="匿名 Apex を実行し証跡を保存する")
    p_run.add_argument("--alias", default="", help="Sandbox org alias")
    p_run.add_argument("--apex-file", required=True, dest="apex_file",
                       help="実行する .apex ファイルのパス")
    p_run.add_argument("--out", required=True, help="証跡ファイルの出力パス")
    p_run.add_argument("--no", default="", dest="tc_no", help="テストケース番号（TC-001 等）")
    p_run.add_argument("--label", default="", help="テスト観点ラベル")

    # run-batch サブコマンド（並列一括実行）
    p_batch = sub.add_parser("run-batch", help="複数の匿名 Apex を一括実行する（並列対応）")
    p_batch.add_argument("--alias", default="", help="Sandbox org alias")
    p_batch.add_argument("--cases-file", required=True, dest="cases_file",
                         help='実行ケース定義 JSON ファイル（[{"no","label","apex_file","out"},...] 形式）')
    p_batch.add_argument("--max-workers", type=int, default=3, dest="max_workers",
                         help="並列 worker 数（デフォルト 3）")
    p_batch.add_argument("--serial", action="store_true",
                         help="強制的に逐次実行（ガバナ競合時のフォールバック用）")
    p_batch.add_argument("--serial-nos", default="", dest="serial_nos",
                         help="逐次実行に寄せる TC 番号カンマ区切り（同一既存レコード競合懸念 TC）")
    p_batch.add_argument("--sandbox-cache", default="", dest="sandbox_cache",
                         help="Sandbox判定キャッシュのファイルパス（省略時はキャッシュ無効・毎回 sf org display を実施）。"
                              "/test の auto-evidence-runner から run-batch 実行時のみ渡される")

    args = parser.parse_args()
    # run サブコマンドには --sandbox-cache が無いため getattr で安全にデフォルト化
    try:  # Sandbox 確認はループ前に1回だけ実施。失敗は exit 3（run-batch の「NG あり」の exit 1 と分ける）
        alias = assert_sandbox(args.alias, getattr(args, "sandbox_cache", ""))
    except SystemExit as e:
        print(e, file=sys.stderr)
        sys.exit(3)
    except Exception as e:
        print(f"[FATAL] Sandbox 確認中に想定外のエラー: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(3)

    if args.subcommand == "run":
        out = safe_out_path(args.out)
        if out != args.out:
            print(f"[WARN] 証跡の出力名に Windows で使えない文字があるため置き換えました: {args.out} → {out}")
        args.out = out
        apex_code = Path(args.apex_file).read_text(encoding="utf-8")
        data = run_anonymous(alias, args.apex_file)
        to_text_evidence(data, args.out, args.label, args.tc_no, apex_code)

    elif args.subcommand == "run-batch":
        try:  # 実行の前に cases と各 apex_file を確かめる（読めないまま途中で落ちると exit 1＝「NG あり」と区別できない）
            cases = json.loads(Path(args.cases_file).read_text(encoding="utf-8"))
            for c in cases:
                c["no"], c["label"], c["out"]
                if not isinstance(c["out"], str):
                    raise TypeError(f"{c['no']} の out が文字列でない")
                Path(c["apex_file"]).read_text(encoding="utf-8")
        except (OSError, ValueError, TypeError, KeyError) as e:
            print(f"[ERROR] {args.cases_file}（または apex_file）を読み込めません: {type(e).__name__}: {e}", file=sys.stderr)
            sys.exit(2)
        changed = sanitize_case_outs(cases)
        if changed:
            # 後で out を読む手順（3-3b の2回目の追記・判定: 未確認 の追記）が同じ名前を使うよう、cases ファイルも書き換える
            try:
                Path(args.cases_file).write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError as e:
                print(f"[ERROR] 置き換えた out を {args.cases_file} に書き戻せません: {type(e).__name__}: {e}", file=sys.stderr)
                sys.exit(2)
            for no, old, new in changed:
                print(f"[WARN] {no}: 証跡の出力名に Windows で使えない文字があるため置き換え、{args.cases_file} の out も"
                      f"書き換えました: {old} → {new}")
        serial_nos = (set(t.strip() for t in args.serial_nos.split(",") if t.strip())
                      if args.serial_nos else set())
        max_workers = 1 if args.serial else args.max_workers
        mode = "逐次" if max_workers <= 1 else f"並列 (max_workers={max_workers})"
        print(f"[INFO] {len(cases)} 件の AnonApex ケースを{mode}で実行します。")
        results = run_batch_parallel(alias, cases, max_workers=max_workers,
                                     serial_nos=serial_nos)
        ng_count = sum(1 for r in results if not r["ok"])
        print(f"[INFO] run-batch 完了: {len(results)} 件実行 / NG {ng_count} 件")
        if ng_count:
            for r in results:
                if not r["ok"]:
                    print(f"  [NG] {r['no']} ({r['label']}): {r['error']}")
            sys.exit(1)


if __name__ == "__main__":
    main()
