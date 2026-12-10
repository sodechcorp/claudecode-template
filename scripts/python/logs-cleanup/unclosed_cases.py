"""/close（完了の仕上げ）がまだの Backlog の課題を挙げる。/backlog の開始時（Phase 0）に呼ぶ。

保守ポータルの課題は、起動役（claude-runner）が完了を見て /close を自動で動かす。Backlog の課題には起動役が無いので、
/backlog を始めたときに、この PC で対応した課題のうち仕上げていないものを挙げ、完了しているものだけ /close の手順で仕上げる
（完了しているかは Backlog に聞くので、ここでは挙げるだけ）。

使い方（プロジェクトのルートで）:
    python scripts/python/logs-cleanup/unclosed_cases.py --exclude {今の課題キー}

挙げるのは、次の全てに当たる課題（作業場 docs/logs/{課題キー}/ がある課題 = この PC で対応した課題だけ）:
    1. フォルダ名が課題キーの形（GF-12 など）で、リンク（ジャンクション）でない。--exclude の課題でない
    2. 保守ポータルの課題でない（investigation.md の頭書きが issue_source: portal なら起動役が仕上げる）
    3. 本番のリリースの途中・本番の差し戻しの途中でない（release-log.md の最後の「手順書生成:」より後に「リリース終了:」が無い・
       prod-release-issue.md がある・release-log.md が読めない は外す）
    4. cases（docs/knowledge/cases/{課題キー}.md）が読めて、「## 対応履歴」に行が1つ以上ある
    5. cases に「完了の仕上げ: {日付}」が無い。あっても、それより後の日付の対応履歴の行がある（仕上げた後に再対応した）

並びは、本番のリリースを終えた課題が先（完了している見込みが高い）、その中は課題キーの順。上限 --max 件（既定 10）。
出力: 1行に1つの課題キー。無ければ何も出さない。
終了コード: 0 … 挙げた／無い　2 … 使い方の誤り
"""

from __future__ import annotations

import os
import re
import stat
import sys
from datetime import date
from pathlib import Path

KEY = re.compile(r"^[A-Z][A-Z0-9_]*-\d+$")
DATE = re.compile(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})")
CLOSE_MARK = re.compile(r"^完了の仕上げ:\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2})", re.MULTILINE)
PLAN_LINE = re.compile(r"^\s*(?:[-*]\s*)?手順書生成:")
END_LINE = re.compile(r"^\s*(?:[-*]\s*)?リリース終了:")
PORTAL = re.compile(r"^issue_source:\s*['\"]?portal['\"]?\s*(?:#.*)?$", re.MULTILINE)
REPARSE_POINT = 0x400
DEFAULT_MAX = 10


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
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def _history_dates(cases_text: str) -> list[date | None]:
    """「## 対応履歴」の表の行ごとの日付（1列目）。cleanup_logs.py と同じ読み方。"""
    lines = cases_text.splitlines()
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == "## 対応履歴")
    except StopIteration:
        return []
    rows: list[date | None] = []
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
            rows.append(_to_date(s.strip("|").split("|", 1)[0]))
    return rows


def _is_portal(ws: Path) -> bool:
    text = _read(ws / "investigation.md") or ""
    if not text.startswith("---"):
        return False
    end = text.find("\n---", 3)
    return bool(PORTAL.search(text[: end if end > 0 else len(text)]))


def _release(ws: Path) -> str:
    """"none"（リリースしていない）| "done"（最後のリリースを終えた）| "busy"（途中・差し戻し中・読めない）。"""
    if (ws / "prod-release-issue.md").exists():
        return "busy"
    path = ws / "release-log.md"
    if not path.exists():
        return "none"
    text = _read(path)
    if text is None:
        return "busy"
    lines = text.splitlines()
    last_plan = max((i for i, ln in enumerate(lines) if PLAN_LINE.match(ln)), default=-1)
    ended = any(END_LINE.match(ln) for ln in lines[last_plan + 1:])
    if last_plan >= 0 and not ended:
        return "busy"
    return "done" if ended else "none"


def candidate(project: Path, key: str) -> str | None:
    """挙げるなら "done" / "none"（リリースの状態。並びに使う）、挙げないなら None。"""
    ws = project / "docs" / "logs" / key
    if _is_link(ws) or _is_portal(ws):
        return None
    release = _release(ws)
    if release == "busy":
        return None
    cases_text = _read(project / "docs" / "knowledge" / "cases" / f"{key}.md")
    if cases_text is None:
        return None
    history = _history_dates(cases_text)
    if not history:
        return None
    closes = [d for d in (_to_date(m.group(1)) for m in CLOSE_MARK.finditer(cases_text)) if d]
    if closes and not any(d and d > max(closes) for d in history):
        return None
    return release


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    args = list(argv[1:])
    excludes: set[str] = set()
    limit = DEFAULT_MAX
    project = Path.cwd()
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--exclude", "--max", "--project-dir") and i + 1 < len(args):
            v = args[i + 1]
            if a == "--exclude":
                if not KEY.match(v):
                    print(f"[ERROR] --exclude は課題キーの形（GF-12 など）: {v}", file=sys.stderr)
                    return 2
                excludes.add(v)
            elif a == "--max":
                if not v.isdigit() or int(v) == 0:
                    print(f"[ERROR] --max は 1 以上の整数: {v}", file=sys.stderr)
                    return 2
                limit = int(v)
            else:
                project = Path(v)
            i += 2
        else:
            print(__doc__)
            return 2

    logs = project / "docs" / "logs"
    keys = [p.name for p in logs.iterdir() if KEY.match(p.name) and p.is_dir()] if logs.is_dir() else []
    found = []
    for k in keys:
        if k in excludes:
            continue
        state = candidate(project, k)
        if state:
            found.append((0 if state == "done" else 1, k.rsplit("-", 1)[0], int(k.rsplit("-", 1)[1]), k))
    for *_, k in sorted(found)[:limit]:
        print(k)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
