"""終わった課題の作業場（docs/logs/{課題キー}/）を、完了から決まった日数（既定 90 日）たったら消す。

/backlog の開始時（Phase 0）に呼ぶ。作業場は Git に入らない（途中のファイル・証跡・本番データの CSV・PC ごとの状態）。
課題の正式な記録は docs/knowledge/cases/{課題キー}.md（Git に入る）。証跡（エビデンス.xlsx）は共有フォルダに保存した
ものだけを消す（保存していない課題は残す）。本番の画面確認の証跡（release-verification/）は共有フォルダへ自動では
写らず、実顧客のデータが写りうるので、作業場と一緒に消える（残すなら、写り込みを確かめてから手で共有フォルダへ）。

使い方（プロジェクトのルートで）:
    python scripts/python/logs-cleanup/cleanup_logs.py --exclude {今の課題キー}
    python scripts/python/logs-cleanup/cleanup_logs.py --dry-run     # 消す対象と、残す課題とその理由を出す（消さない）
    python scripts/python/logs-cleanup/cleanup_logs.py --days 30     # 日数を今回だけ変える

日数: docs/.backlog_config.yml（各自の設定。Git に入らない）の logs_keep_days（既定 90。0 で片付けない）。--days がそれより優先。
設定のファイルがあるのに UTF-8 で読めない・値が整数でないときは、片付けを止める（既定の日数に戻さない）。

消すのは、次の全てに当たる課題の作業場だけ（1つでも当たらなければ残す。読めないファイルは、残す側に倒す）:
    1. フォルダ名が課題キーの形（GF-12 など）で、リンク（ジャンクション）でない
    2. --exclude の課題でない（今から対応する課題）
    3. 完了の日がある: cases の「完了の仕上げ: {日付}」（/close）か、release-log.md の最後の「手順書生成:」より後の
       「リリース終了: {日時}」（/release の終わり）。両方あれば遅い方
       - release-log.md の最後の「手順書生成:」より後に「リリース終了:」が無い（本番のリリースの途中）→ 残す
       - release-log.md があるのに読めない → 残す
       - prod-release-issue.md がある（本番の差し戻しの途中）→ 残す
    4. 完了の日から日数以上たち、作業場のどのファイルもその日数のあいだ変わっていない
    5. 完了の後に同じ課題で再対応していない: 完了の日の翌日より後に変わったファイルが無く、cases の「## 対応履歴」に
       完了の日より後の行が無い（2回目の対応〔追加の対応・再デプロイ〕の途中の作業場を消さない）
    6. cases の「## 対応履歴」に行が1つ以上ある
    7. 作業場の対応の控え（effort-drafts.json）に、cases にまだ書いていないものが無い。保守ポータルの課題
       （investigation.md の頭書きが issue_source: portal）は、ポータルにまだ渡していないものも無い
    8. エビデンス.xlsx（{課題キー}_エビデンス.xlsx）があるなら、共有フォルダに保存した版と同じ
       （share_evidence.py が .share-evidence.json に残すハッシュと一致する）

消すときは、まず docs/logs/.trash-{課題キー} に名前を変えてから消す（使用中のファイルがあると名前を変えられないので、
途中まで消えた作業場を残さない）。前の回に消し残した .trash-{課題キー} は、次の回の初めに消す。

出力は1行（消した件数と課題キー）。消せなかったものは [WARN] の行を足す。
終了コード: 0 … 消した／消すものが無い／止めている　1 … 消せなかったものがある　2 … 使い方の誤り
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import sys
import time
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path

DEFAULT_DAYS = 90
KEY = re.compile(r"^[A-Z][A-Z0-9_]*-\d+$")
TRASH = re.compile(r"^\.trash-([A-Z][A-Z0-9_]*-\d+)$")
DATE = re.compile(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})")
CLOSE_MARK = re.compile(r"^完了の仕上げ:\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2})", re.MULTILINE)
PLAN_LINE = re.compile(r"^\s*(?:[-*]\s*)?手順書生成:")
END_LINE = re.compile(r"^\s*(?:[-*]\s*)?リリース終了:\s*(.*)$")
PORTAL = re.compile(r"^issue_source:\s*['\"]?portal['\"]?\s*(?:#.*)?$", re.MULTILINE)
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
    """UTF-8（BOM 付きも）で読む。無い・読めないときは None（呼ぶ側が、あるのに読めないかを exists() で分ける）。"""
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def keep_days(project: Path, override: int | None) -> tuple[int | None, str]:
    """(日数, 止めた理由)。日数が None なら片付けない。"""
    if override is not None:
        return override, ""
    path = project / "docs" / ".backlog_config.yml"
    if not path.exists():
        return DEFAULT_DAYS, ""
    text = _read(path)
    if text is None:
        return None, "[WARN] docs/.backlog_config.yml を UTF-8 で読めません。片付けを止めました（UTF-8 で保存し直してください）"
    m = re.search(r"^logs_keep_days:\s*(.*?)\s*(?:#.*)?$", text, re.MULTILINE)
    if not m:
        return DEFAULT_DAYS, ""
    raw = m.group(1).strip().strip("'\"")
    if not raw.isdigit():
        return None, f"[WARN] docs/.backlog_config.yml の logs_keep_days が 0 以上の整数ではありません（{raw}）。片付けを止めました"
    return int(raw), ""


def _history_dates(cases_text: str) -> list[date | None]:
    """cases の「## 対応履歴」の表の行ごとの日付（1列目。読めない日付は None）。行が無ければ空。"""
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
            first = s.strip("|").split("|", 1)[0]
            rows.append(_to_date(first))
    return rows


def _release_state(ws: Path) -> tuple[str, date | None]:
    """("ok" | "in_release" | "unreadable", 最後のリリース終了の日)。"""
    path = ws / "release-log.md"
    if not path.exists():
        return "ok", None
    text = _read(path)
    if text is None:
        return "unreadable", None
    lines = text.splitlines()
    last_plan = max((i for i, ln in enumerate(lines) if PLAN_LINE.match(ln)), default=-1)
    ended: date | None = None
    for ln in lines[last_plan + 1:]:
        m = END_LINE.match(ln)
        if m:
            ended = _to_date(m.group(1)) or ended
    if last_plan >= 0 and ended is None:
        return "in_release", None
    return "ok", ended


def _newest_mtime(ws: Path) -> float:
    """作業場の中で一番新しい更新日時。リンク（ジャンクション）の先はたどらない（リンクそのものの日時は見る）。"""
    newest = os.lstat(ws).st_mtime
    for root, dirs, files in os.walk(ws, followlinks=False):
        inner = []
        for name in dirs:
            p = os.path.join(root, name)
            try:
                newest = max(newest, os.lstat(p).st_mtime)
            except OSError:
                pass
            if not _is_link(Path(p)):
                inner.append(name)
        dirs[:] = inner
        for name in files:
            try:
                newest = max(newest, os.lstat(os.path.join(root, name)).st_mtime)
            except OSError:
                pass
    return newest


def _drafts(ws: Path) -> list[dict] | None:
    """作業場の対応の控えの items。無ければ空。読めない・形が崩れているときは None（書いていないものがあるとみなす）。"""
    path = ws / "effort-drafts.json"
    if not path.exists():
        return []
    try:
        items = json.loads(_read(path) or "")["items"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        return None
    return items


def _is_portal(ws: Path) -> bool:
    text = _read(ws / "investigation.md") or ""
    if not text.startswith("---"):
        return False
    end = text.find("\n---", 3)
    return bool(PORTAL.search(text[: end if end > 0 else len(text)]))


def _evidence_shared(ws: Path, key: str) -> bool:
    """エビデンス.xlsx が無いか、共有フォルダに保存した版（.share-evidence.json のハッシュ）と同じなら True。"""
    xlsx = ws / f"{key}_エビデンス.xlsx"
    if not xlsx.exists():
        return True
    try:
        state = json.loads(_read(ws / ".share-evidence.json") or "")
        h = hashlib.sha256()
        with open(xlsx, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except (OSError, ValueError):
        return False
    return isinstance(state, dict) and state.get("sha256") == h.hexdigest()


def judge(project: Path, key: str, days: int, today: date, now: float) -> tuple[bool, str]:
    """(消してよいか, 残す理由)。"""
    ws = project / "docs" / "logs" / key
    if _is_link(ws):
        return False, "リンク"
    if (ws / "prod-release-issue.md").exists():
        return False, "本番の差し戻しの途中"
    release, release_end = _release_state(ws)
    if release == "in_release":
        return False, "本番のリリースの途中"
    if release == "unreadable":
        return False, "release-log.md が読めない"
    cases_path = project / "docs" / "knowledge" / "cases" / f"{key}.md"
    cases_text = _read(cases_path)
    if cases_text is None:
        return False, "cases が読めない" if cases_path.exists() else "cases が無い"
    closes = [_to_date(m.group(1)) for m in CLOSE_MARK.finditer(cases_text)]
    done = max([d for d in closes + [release_end] if d], default=None)
    if done is None:
        return False, "完了の印が無い"
    if (today - done).days < days:
        return False, "完了から日数がたっていない"
    newest = _newest_mtime(ws)
    if now - newest < days * 86400:
        return False, "最近変わったファイルがある"
    # 完了の日と翌日（/close の印・/release の後始末）までの変更は許す。それより後は再対応
    if newest >= datetime.combine(done + timedelta(days=2), dtime.min).timestamp():
        return False, "完了の後に変わったファイルがある（再対応）"
    history = _history_dates(cases_text)
    if not history:
        return False, "cases の対応履歴が空"
    if any(d and d > done for d in history):
        return False, "完了の後の対応履歴がある（再対応）"
    items = _drafts(ws)
    if items is None or any(not i.get("written") for i in items):
        return False, "cases に書いていない対応の控えがある"
    if _is_portal(ws) and any(not i.get("sent") for i in items):
        return False, "保守ポータルに渡していない対応の控えがある"
    if not _evidence_shared(ws, key):
        return False, "証跡（エビデンス.xlsx）を共有フォルダに保存していない"
    return True, ""


def _rmtree(path: Path) -> str:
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


def _remove(logs: Path, key: str) -> str:
    """名前を変えてから消す。失敗の理由（空なら消せた）。"""
    trash = logs / f".trash-{key}"
    if trash.exists():
        err = _rmtree(trash)
        if err:
            return f"前の回に消し残した docs/logs/.trash-{key} を消せません（{err}）。何も消していません"
    try:
        os.rename(logs / key, trash)
    except OSError as e:
        return f"使用中のファイルがあるなどで動かせません（{e}）。何も消していません。docs/logs/{key} は元のまま"
    err = _rmtree(trash)
    if err:
        return f"{err}。docs/logs/.trash-{key} が残っています（次の回に消します）"
    return ""


def _leftovers(logs: Path) -> list[str]:
    """前の回に消し残した .trash-{課題キー} を消す。消せなかったものの [WARN] の行。"""
    warns = []
    for p in sorted(logs.iterdir()) if logs.is_dir() else []:
        if TRASH.match(p.name) and p.is_dir() and not _is_link(p):
            err = _rmtree(p)
            if err:
                warns.append(f"[WARN] 前の回に消し残した docs/logs/{p.name} を消せませんでした（{err}）。手で消してください")
    return warns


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
                if not KEY.match(v):
                    print(f"[ERROR] --exclude は課題キーの形（GF-12 など）: {v}", file=sys.stderr)
                    return 2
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

    warns = _leftovers(logs)
    failed = []
    removed = []
    for k in targets:
        err = _remove(logs, k)
        (failed if err else removed).append((k, err))
    if removed:
        print(f"作業場の片付け: 完了から{days}日を過ぎた課題の作業場を{len(removed)}件消しました（{'・'.join(k for k, _ in removed)}）")
    elif failed:
        print("作業場の片付け: 消せませんでした")
    else:
        print(f"作業場の片付け: 消すものはありません（完了から{days}日）")
    for k, err in failed:
        print(f"[WARN] {k} の作業場を消せませんでした（{err}）")
    for w in warns:
        print(w)
    return 1 if failed or warns else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
