"""案件の記録（/git-sync と同じ範囲の docs/ とルートの CLAUDE.md）を Git に自動で送る（/git-sync の代わり）。

使い方（プロジェクトのルートで）:
    python scripts/python/docs-sync/docs_sync.py "{何の記録か}"     # 例: "backlog GF-12 の記録"（先頭に / を付けない。Git Bash がパスに書き換える）
    python scripts/python/docs-sync/docs_sync.py --dry-run "{…}"   # 何をするかだけ出す（コミット・取り込み・送信をしない）
    python scripts/python/docs-sync/docs_sync.py --migration-confirmed "記録の形の移行"   # 移行（migrate_records.py）の差分を確かめたあとに送る

先に確かめること（当てはまれば何もしない）:
    - 取り込み・rebase・cherry-pick の途中、または競合したままのファイルがある → 3（解消してから）
    - 記録の形の移行（migrate_records.py）を流したあと、まだ確かめていない（docs/logs/_records-migration-pending.json がある）→ 4。
      差分を確かめたら --migration-confirmed を付けて送る（送れたら印を消す。送り先が無い案件では、送るものが無いので確かめ済みとして印だけ消す）。
      戻すなら migrate_records.py --restore

すること（force は使わない）:
    0. 索引（docs/knowledge/case-index.md）を cases から作り直す（scripts/python/effort/cases_index.py build。送り先が無くても行う〔コミットはしない〕）。
       作り直すと今の索引の課題キー・表の外の文・古い行の値が欠ける場合、build は書かずに止まる（索引は元のまま。記録はそのまま送る）。
       移す前の形の索引（印の無いもの）は build が変えない（変えるのは migrate_records.py だけ）
    1. 対象（下の TARGETS。/git-sync が同期していた範囲と同じで、増やさない。docs/logs/・docs/.sf/・docs/.backlog_config.yml などの
       個人・作業場のファイルは入れない）だけを add・commit する。ほかのファイルは触らない。送り先が無ければコミットもしない
    2. 送り先（今のブランチの upstream）から取り込む（git fetch → git merge。本物の3者マージ）。
       行を積み上げる表（decisions.md・case-index.md・pitfalls.md など）は merge=union で、両方の行を残す
       （.git/info/attributes に書く。リポジトリのファイルは増やさない）。取り込んだら索引を作り直し、変わればコミットする
       （ほかの人の cases が入るため。union で残った同じ課題の行もここで1行になる。コミットは索引のファイルだけ）
    3. 送る（git push）。ほかの人が先に送って断られたら、もう一度だけ 2 から
    4. 記録の形の移行（scripts/python/docs-sync/migrate_records.py --check）が要れば、1行で知らせる（古い版のメンバーが書いた decisions.md の
       課題のエントリが入ってきた・この PC に effort-log.md が残っている など。移すのは本人が migrate_records.py を流したとき）
止まるとき（勝手に上書きしない。終了コードと1行の理由を出す）:
    0 … 送った／送るものがない
    3 … 取り込みで競合した、または手元の未保存の変更とぶつかった → 取り込みを取りやめて元に戻す（手元のコミットは残る）。
        取り込みの途中・競合したままのファイルがあった（何もしていない）
    4 … 送らなかった（送り先が無い〔コミットもしない〕・detached HEAD・移行の確認待ち〔コミットもしない〕・
        docs 以外のまだ送っていないコミットがある・送信に失敗した）。コミットしたかどうかは出力の1行のとおり
    2 … 使い方の誤り・Git のリポジトリでない
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

# /git-sync（廃止）の「全文同期型」と「積み上げ同期型」の表と同じ範囲
TARGETS = [
    "CLAUDE.md",
    "docs/_README.md",
    "docs/overview",
    "docs/requirements",
    "docs/flow",
    "docs/catalog",
    "docs/architecture",
    "docs/design",
    "docs/data",
    "docs/decisions.md",
    "docs/knowledge/sf-standard.md",
    "docs/knowledge/case-index.md",
    "docs/knowledge/pitfalls.md",
    "docs/knowledge/cases",
    "docs/knowledge/effort-calibration.md",
    "docs/knowledge/global-calibration.md",
    "docs/knowledge/global-pitfalls.md",
    "docs/knowledge/test-prerequisites.md",
    "docs/knowledge/archive",
]
UNION_FILES = [
    "docs/decisions.md",
    "docs/knowledge/case-index.md",
    "docs/knowledge/pitfalls.md",
    "docs/knowledge/global-pitfalls.md",
    "docs/knowledge/test-prerequisites.md",
    "docs/knowledge/archive/*.md",
]
MARK = "# docs_sync.py: 行を積み上げる表は両方の行を残す"
INDEX_FILE = "docs/knowledge/case-index.md"
INDEX_SCRIPT = Path(__file__).resolve().parent.parent / "effort" / "cases_index.py"
MIGRATE_SCRIPT = Path(__file__).resolve().parent / "migrate_records.py"
PENDING = Path("docs/logs/_records-migration-pending.json")  # migrate_records.py が置く（確かめるまで送らない）


def in_progress() -> str:
    """取り込み・rebase などの途中か、競合したままのファイルがあれば、その名前。無ければ空。"""
    for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
        p = git("rev-parse", "--git-path", name)
        if p.returncode == 0 and Path(p.stdout.strip()).exists():
            return name
    if git("ls-files", "-u").stdout.strip():
        return "競合したままのファイル"
    return ""


def git(*args: str, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", "-c", "core.quotepath=false", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip() or p.stdout.strip()}")
    return p


def in_scope(path: str) -> bool:
    return any(path == t or path.startswith(t + "/") for t in TARGETS)


def ensure_union_attributes() -> None:
    common = Path(git("rev-parse", "--git-common-dir", check=True).stdout.strip())
    attrs = common / "info" / "attributes"
    text = attrs.read_text(encoding="utf-8") if attrs.exists() else ""
    if MARK in text:
        return
    attrs.parent.mkdir(parents=True, exist_ok=True)
    lines = [MARK] + [f"{f} merge=union" for f in UNION_FILES]
    sep = "" if not text or text.endswith("\n") else "\n"
    attrs.write_text(text + sep + "\n".join(lines) + "\n", encoding="utf-8")


_told_not_converted = False


def rebuild_index(dry: bool = False) -> str:
    """索引を cases から作り直す（cases_index.py が無い古い版・失敗しても、送るのは止めない）。戻り値は build の index: の値（written・unchanged など）。

    build は、作り直すと今の索引の課題キー・表の外の文・古い行の値が欠けるときは書かずに 3 で終わる（索引は元のまま）。そのときは知らせて続ける。
    移す前の形の索引は変えない（not_converted。知らせは1回の実行で1度だけ）。
    """
    global _told_not_converted
    if not INDEX_SCRIPT.exists() or not Path("docs/knowledge/cases").is_dir():
        return ""
    p = subprocess.run([sys.executable, str(INDEX_SCRIPT), "build"] + (["--dry-run"] if dry else []),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print(f"[docs_sync] [WARN] 索引を作り直せませんでした（{(p.stdout + p.stderr).strip()[:300]}）。索引は元のまま、記録はそのまま続けます")
        return "failed"
    status = ""
    for line in p.stdout.splitlines():
        if line.startswith("index:"):
            status = line.split(":", 1)[1].strip()
    for line in p.stdout.splitlines():
        if line.startswith("unreadable:") or (line.startswith("notice:") and status != "not_converted"):
            print(f"[docs_sync] {line}")
    if status == "not_converted" and not _told_not_converted:
        _told_not_converted = True
        print("[docs_sync] 索引はまだ移す前の形なので、作り直していません（形を変えるのは記録の形の移行。下の知らせのとおり migrate_records.py で）")
    return status


def migrate_notice() -> None:
    """記録の形の移行が要れば1行で知らせる（移すのは本人。ここでは何も変えない）。"""
    if not MIGRATE_SCRIPT.exists():
        return
    p = subprocess.run([sys.executable, str(MIGRATE_SCRIPT), "--check"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout.strip().splitlines() or [""])[-1]
    why = out.split(":", 1)[1].strip() if ":" in out else ""
    why = why.split(" ", 1)[1].strip(" ()") if " " in why else ""
    if out.startswith("needed: yes"):
        print(f"[docs_sync] 記録の形の移行が要ります（{why}）。python scripts/python/docs-sync/migrate_records.py を実行し、差分を確かめてから送ってください")
    elif out.startswith("needed: unknown"):
        print(f"[docs_sync] [WARN] 記録の形の移行が要るかを確かめられませんでした（{why}）。python scripts/python/docs-sync/migrate_records.py --check で確かめてください")


def done_migration(confirmed: bool) -> None:
    """移行を確かめて送れたら、確認待ちの印を消す。"""
    if confirmed and PENDING.exists():
        PENDING.unlink()
        print("[docs_sync] 記録の形の移行を送りました（確認待ちの印を消しました）")


def merge_upstream(upstream: str) -> tuple[int, str]:
    """取り込む。競合・ぶつかりは取りやめて元に戻す。"""
    f = git("fetch", "--quiet")
    if f.returncode != 0:
        return 4, f"送り先から取得できませんでした（{f.stderr.strip()[:200]}）。手元のコミットは残っています"
    behind = git("rev-list", "--count", f"HEAD..{upstream}").stdout.strip()
    if behind in ("", "0"):
        return 0, ""
    incoming = [p for p in git("diff", "--name-only", f"HEAD...{upstream}").stdout.splitlines() if p.strip()]
    m = git("merge", "--no-edit", upstream)
    if m.returncode != 0:
        conflicted = [p for p in git("diff", "--name-only", "--diff-filter=U").stdout.splitlines() if p.strip()]
        if git("rev-parse", "-q", "--verify", "MERGE_HEAD").returncode == 0:
            git("merge", "--abort")
        what = "、".join(conflicted[:10]) if conflicted else (m.stderr.strip().splitlines() or [""])[0][:200]
        return 3, f"ほかの人の変更とぶつかったので取り込みを取りやめました（{what}）。手元のコミットは残っています。解消してから送ってください"
    others = [p for p in incoming if not in_scope(p)]
    note = f"ほかの人の docs 以外の変更も {len(others)} 件取り込みました（例: {others[0]}）" if others else ""
    return 0, note


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    args = argv[1:]
    dry = "--dry-run" in args
    confirmed = "--migration-confirmed" in args
    args = [a for a in args if a not in ("--dry-run", "--migration-confirmed")]
    reason = args[0].strip() if args and args[0].strip() else "記録の更新"

    if git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        print("[docs_sync] Git のリポジトリではないので送りません")
        return 2
    top = Path(git("rev-parse", "--show-toplevel", check=True).stdout.strip())
    if Path.cwd().resolve() != top.resolve():
        print(f"[docs_sync] プロジェクトのルート（{top}）で実行してください")
        return 2
    busy = in_progress()
    if busy:
        print(f"[docs_sync] 取り込みなどの途中（{busy}）なので、何もしません（コミットもしていません）。解消してから、もう一度実行してください")
        return 3
    if PENDING.exists() and not confirmed:
        try:
            bk = str(json.loads(PENDING.read_text(encoding="utf-8"))["backup"])
        except (ValueError, KeyError, TypeError, OSError):
            bk = "{控え}"  # 印が読めない（控えは docs/logs/_records-backup-* の新しいもの）
        print("[docs_sync] 記録の形の移行（migrate_records.py）の差分をまだ確かめていないので送りません（コミットもしていません）。"
              f"確かめる: git status --short -- docs と git diff --stat -- docs（コミット済みなら git diff --stat '@{{u}}...HEAD' -- docs。控え: {bk}）。"
              "よければ python scripts/python/docs-sync/docs_sync.py --migration-confirmed \"記録の形の移行\" で送る／"
              f"戻すなら python scripts/python/docs-sync/migrate_records.py --restore {bk}")
        return 4
    sym = git("symbolic-ref", "-q", "--short", "HEAD")
    branch = sym.stdout.strip()
    if sym.returncode != 0 or not branch:
        print("[docs_sync] detached HEAD のため送りません（ブランチに切り替えてから: git checkout main など）")
        return 4

    index_status = rebuild_index(dry=dry)
    existing = [t for t in TARGETS if (top / t).exists()]
    changed = [l[3:] for l in git("status", "--porcelain", "--", *existing).stdout.splitlines() if l.strip()] if existing else []
    up = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    upstream = up.stdout.strip() if up.returncode == 0 else ""

    if dry:
        idx = ("索引を作り直すと変わる" if index_status in ("written (dry-run)", "created (dry-run)")
               else "索引は変わらない" if index_status == "unchanged"
               else "索引は移す前の形なので作り直さない" if index_status == "not_converted"
               else "索引の作り直し: " + (index_status or "なし"))
        print(f"[docs_sync] dry-run: ブランチ {branch}・送り先 {upstream or '（無し）'}・コミットする変更 {len(changed)} 件・{idx}")
        for c in changed[:20]:
            print(f"  {c}")
        return 0

    if not upstream:
        note = "。索引は作り直しました（コミットはしていません）" if index_status in ("written", "created") else ""
        # origin に同じ名前のブランチがあれば、手元のコミットを送らずに決められる（無ければ --set-upstream-to は失敗するので push -u だけ）
        has_remote = git("rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}").returncode == 0
        how = (f"git branch --set-upstream-to=origin/{branch}（手元のコミットを送らずに決める）か git push -u origin {branch}" if has_remote
               else f"git push -u origin {branch}（origin に {branch} がまだ無いので --set-upstream-to は使えない）")
        print(f"[docs_sync] 送り先（upstream）が無いので送りません（コミットもしていません。決め方: {how}）{note}")
        if confirmed and PENDING.exists():
            # 送るものが無いので、確かめ済みとして印だけ消す（消さないと、この案件ではふだんの記録も索引の作り直しもずっと止まる）
            PENDING.unlink()
            print("[docs_sync] 記録の形の移行は確かめ済みにしました（確認待ちの印を消しました。送り先を決めたあと、もう一度 docs_sync を流すと送ります。"
                  "docs 以外のまだ送っていないコミットがあると 4 で止まるので、そのときは先に git push で送ってから）")
        migrate_notice()
        return 4

    if changed:
        git("add", "-A", "--", *existing, check=True)
        staged = [p for p in git("diff", "--cached", "--name-only", "--no-renames").stdout.splitlines() if p.strip()]
        outside = [p for p in staged if not in_scope(p)]
        if outside:
            # 対象の外が先に add されていた（利用者が自分で add したもの）。混ぜずに止める
            git("reset", "-q", "--", *existing)
            print(f"[docs_sync] docs 以外のファイルが add されているので送りません（{outside[0]} など）。コミットしてから、もう一度実行してください")
            return 4
        if staged:
            # 対象の外が add されていないことは上で確かめたので、パスを並べずにコミットする（並べると、ファイルが多いとコマンドが長すぎて止まる）
            git("commit", "-q", "-m", f"docs: {reason}（自動の同期）", check=True)

    ensure_union_attributes()
    notes = []
    for attempt in range(2):
        code, note = merge_upstream(upstream)
        if note:
            notes.append(note)
        if code != 0:
            print(f"[docs_sync] {note}")
            return code
        rebuild_index()
        if git("status", "--porcelain", "--", INDEX_FILE).stdout.strip():
            git("add", "--", INDEX_FILE, check=True)
            # 索引のファイルだけをコミットする（利用者が先に add したほかのファイルを巻き込まない）
            git("commit", "-q", "-m", "docs: 索引を cases から作り直す（自動の同期）", "--", INDEX_FILE, check=True)
        ahead = [l for l in git("log", "--no-merges", "--format=", "--name-only", f"{upstream}..HEAD").stdout.splitlines() if l.strip()]
        if not ahead:
            print("[docs_sync] 送るものはありません" + (f"。{'。'.join(notes)}" if notes else ""))
            done_migration(confirmed)
            migrate_notice()
            return 0
        outside = sorted({p for p in ahead if not in_scope(p)})
        if outside:
            print(f"[docs_sync] docs 以外のまだ送っていないコミットがあるので、自動では送りません（{outside[0]} など）。記録はコミット済みです。確かめてから git push してください")
            return 4
        push = git("push", "--quiet")
        if push.returncode == 0:
            print(f"[docs_sync] 送りました（{branch} → {upstream}）" + (f"。{'。'.join(notes)}" if notes else ""))
            done_migration(confirmed)
            migrate_notice()
            return 0
        if attempt == 0 and ("rejected" in push.stderr or "fetch first" in push.stderr or "non-fast-forward" in push.stderr):
            continue
        print(f"[docs_sync] 送れませんでした（{push.stderr.strip()[:200]}）。記録はコミット済みです")
        return 4
    print("[docs_sync] 送れませんでした（ほかの人が続けて送っています）。記録はコミット済みです。少しおいて、もう一度実行してください")
    return 4


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except RuntimeError as e:
        print(f"[docs_sync] 送れませんでした（{str(e)[:300]}）")
        sys.exit(4)
