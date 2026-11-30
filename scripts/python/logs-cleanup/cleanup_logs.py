"""終わった課題の作業場（docs/logs/{課題キー}/）を、完了から決まった日数（既定 90 日）たったら消す。

/backlog の開始時（Phase 0）に呼ぶ。作業場は Git に入らない（途中のファイル・証跡・本番データの CSV・PC ごとの状態）。
課題の正式な記録は docs/knowledge/cases/{課題キー}.md（Git に入る）、証跡は共有フォルダにあるので、消しても記録は失われない。

使い方（プロジェクトのルートで）:
    python scripts/python/logs-cleanup/cleanup_logs.py --exclude {今の課題キー}
    python scripts/python/logs-cleanup/cleanup_logs.py --dry-run     # 消す対象と、残す課題とその理由を出す（消さない）
    python scripts/python/logs-cleanup/cleanup_logs.py --days 30     # 日数を今回だけ変える

日数: docs/.backlog_config.yml（各自の設定。Git に入らない）の logs_keep_days（既定 90。0 で片付けない）。--days がそれより優先。

消すのは、次の全てに当たる課題の作業場だけ（1つでも当たらなければ残す）:
    1. フォルダ名が課題キーの形（GF-12 など）で、リンク（ジャンクション）でない
    2. --exclude の課題でない（今から対応する課題）
    3. 完了の日がある: cases の「完了の仕上げ: {日付}」（/close）か、release-log.md の最後の「手順書生成:」より後の
       「リリース終了: {日時}」（/release の終わり）。両方あれば遅い方
       - release-log.md の最後の「手順書生成:」より後に「リリース終了:」が無い（本番のリリースの途中）→ 残す
       - prod-release-issue.md がある（本番の差し戻しの途中）→ 残す
    4. 完了の日から日数以上たち、作業場のどのファイルもその日数のあいだ変わっていない（完了の後に再対応を始めた課題を消さない）
    5. cases の「## 対応履歴」に行が1つ以上ある
    6. 作業場の対応の控え（effort-drafts.json）に、cases にまだ書いていないものが無い

出力は1行（消した件数と課題キー）。消せなかったものは [WARN] の行を足す。
終了コード: 0 … 消した／消すものが無い／止めている　1 … 消せなかったものがある　2 … 使い方の誤り
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import sys
import time
from datetime import date
from pathlib import Path

DEFAULT_DAYS = 90
KEY = re.compile(r"^[A-Z][A-Z0-9_]*-\d+$")
DATE = re.compile(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})")
CLOSE_MARK = re.compile(r"^完了の仕上げ:\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2})", re.MULTILINE)
PLAN_LINE = re.compile(r"^\s*(?:[-*]\s*)?手順書生成:")
END_LINE = re.compile(r"^\s*(?:[-*]\s*)?リリース終了:\s*(.*)$")
REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT（Windows のジャンクション・シンボリックリンク）


def _to_date(text: str) -> date | None:
    m = DATE.search(text)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _is_link(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return True  # 読めないものは触らない
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def keep_days(project: Path, override: int | None) -> tuple[int | None, str]:
    """(日数, 止めた理由)。日数が None なら片付けない。"""
    if override is not None:
        return override, ""
    text = _read(project / "docs" / ".backlog_config.yml")
    if text is None:
        return DEFAULT_DAYS, ""
    m = re.search(r"^logs_keep_days:\s*(.*?)\s*(?:#.*)?$", text, re.MULTILINE)
    if not m:
        return DEFAULT_DAYS, ""
    raw = m.group(1).strip().strip("'\"")
    if not raw.isdigit():
        return None, f"[WARN] docs/.backlog_config.yml の logs_keep_days が 0 以上の整数ではありません（{raw}）。片付けを止めました"
    return int(raw), ""


def _history_rows(cases_text: str) -> int:
    lines = cases_text.splitlines()
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == "## 対応履歴")
    except StopIteration:
        return 0
    rows = 0
    seen_sep = False
    for ln in lines[start + 1:]:
        s = ln.strip()
        if s.startswith("## "):
            break
        if not s.startswith("|"):
            continue
        if re.fullmatch(r"\|[\s:|-]+\|", s):
            seen_sep = True
            continue
        if seen_sep:
            rows += 1
    return rows


def _release_state(ws: Path) -> tuple[bool, date | None]:
    """(本番のリリースの途中か, 最後のリリース終了の日)。"""
    text = _read(ws / "release-log.md")
    if text is None:
        return False, None
    lines = text.splitlines()
    last_plan = max((i for i, ln in enumerate(lines) if PLAN_LINE.match(ln)), default=-1)
    ended: date | None = None
    for ln in lines[last_plan + 1:]:
        m = END_LINE.match(ln)
        if m:
            ended = _to_date(m.group(1)) or ended
    if last_plan >= 0 and ended is None:
        return True, None
    return False, ended


def _newest_mtime(ws: Path) -> float:
    newest = os.lstat(ws).st_mtime
    for root, dirs, files in os.walk(ws, followlinks=False):
        for name in dirs + files:
            try:
                newest = max(newest, os.lstat(os.path.join(root, name)).st_mtime)
            except OSError:
                pass
    return newest


def _unwritten_drafts(ws: Path) -> int | None:
    p = ws / "effort-drafts.json"
    if not p.exists():
        return 0
    text = _read(p)
    try:
        items = json.loads(text or "")["items"]
        return sum(1 for i in items if not i.get("written"))
    except (ValueError, KeyError, TypeError):
        return None  # 読めない控えは、書いていないものがあるとみなす


def judge(project: Path, key: str, days: int, today: date, now: float) -> tuple[bool, str]:
    """(消してよいか, 残す理由)。"""
    ws = project / "docs" / "logs" / key
    if _is_link(ws):
        return False, "リンク"
    if (ws / "prod-release-issue.md").exists():
        return False, "本番の差し戻しの途中"
    in_release, release_end = _release_state(ws)
    if in_release:
        return False, "本番のリリースの途中"
    cases_text = _read(project / "docs" / "knowledge" / "cases" / f"{key}.md")
    if cases_text is None:
        return False, "cases が無い"
    closes = [_to_date(m.group(1)) for m in CLOSE_MARK.finditer(cases_text)]
    done = max([d for d in closes + [release_end] if d], default=None)
    if done is None:
        return False, "完了の印が無い"
    if (today - done).days < days:
        return False, "完了から日数がたっていない"
    if now - _newest_mtime(ws) < days * 86400:
        return False, "最近変わったファイルがある"
    if _history_rows(cases_text) == 0:
        return False, "cases の対応履歴が空"
    unwritten = _unwritten_drafts(ws)
    if unwritten != 0:
        return False, "cases に書いていない対応の控えがある"
    return True, ""


def _remove(path: Path) -> str:
    def _retry(func, p, _exc):  # 読み取り専用のファイルは書けるようにしてからもう一度
        os.chmod(p, stat.S_IWRITE)
        func(p)

    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=_retry)
        else:
            shutil.rmtree(path, onerror=_retry)
    except OSError as e:
        return str(e)
    return "残っています" if path.exists() else ""


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    args = list(argv[1:])
    dry_run = "--dry-run" in args
    excludes: set[str] = set()
    override: int | None = None
    project = Path.cwd()
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--dry-run":
            i += 1
        elif a in ("--exclude", "--days", "--project-dir") and i + 1 < len(args):
            v = args[i + 1]
            if a == "--exclude":
                excludes.add(v)
            elif a == "--days":
                if not v.isdigit():
                    print(f"[ERROR] --days は 0 以上の整数: {v}", file=sys.stderr)
                    return 2
                override = int(v)
            else:
                project = Path(v)
            i += 2
        else:
            print(__doc__)
            return 2

    days, stopped = keep_days(project, override)
    if days is None:
        print(stopped)
        return 0
    if days == 0:
        print("作業場の片付け: 止めています（docs/.backlog_config.yml の logs_keep_days: 0）")
        return 0

    logs = project / "docs" / "logs"
    found = [p.name for p in logs.iterdir() if KEY.match(p.name) and p.is_dir()] if logs.is_dir() else []
    keys = sorted(found, key=lambda k: (k.rsplit("-", 1)[0], int(k.rsplit("-", 1)[1])))
    today, now = date.today(), time.time()
    targets, kept = [], []
    for k in keys:
        ok, why = (False, "今から対応する課題") if k in excludes else judge(project, k, days, today, now)
        (targets if ok else kept).append(k if ok else (k, why))

    if dry_run:
        names = "・".join(targets) or "なし"
        print(f"作業場の片付け（試し・消していません）: 完了から{days}日を過ぎた課題 {len(targets)}件（{names}）")
        for k, why in kept:
            print(f"  残す: {k}（{why}）")
        return 0
    if not targets:
        print(f"作業場の片付け: 消すものはありません（完了から{days}日）")
        return 0

    failed = []
    removed = []
    for k in targets:
        err = _remove(logs / k)
        (failed if err else removed).append((k, err))
    if removed:
        print(f"作業場の片付け: 完了から{days}日を過ぎた課題の作業場を{len(removed)}件消しました（{'・'.join(k for k, _ in removed)}）")
    else:
        print("作業場の片付け: 消せませんでした")
    for k, err in failed:
        print(f"[WARN] {k} の作業場を消せませんでした（{err}）。docs/logs/{k} を手で消してください")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
