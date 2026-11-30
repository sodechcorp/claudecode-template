"""migrate_records.py — 課題の記録を新しい形（1課題1ファイル＝docs/knowledge/cases/{課題キー}.md・索引は cases から作る）に移す。/upgrade のあとに1回だけ。

使い方（プロジェクトのルートで）:
    python scripts/python/docs-sync/migrate_records.py --check     # 移行が要るかだけ出す（何も変えない）
    python scripts/python/docs-sync/migrate_records.py --dry-run   # 何をするかを出す（何も変えない）
    python scripts/python/docs-sync/migrate_records.py             # 移す（コミット・送信はしない）

すること（2回目からは、移すものが無いので何もしない）:
    1. 控えを取る: docs/decisions.md・docs/knowledge/・docs/logs/effort-log.md を docs/logs/_records-backup-{日時}/ に写す（docs/logs/ は Git に入らない）
    2. docs/decisions.md の課題のエントリ（見出し `## …` に課題キーを単語として含むもの。`## GF-12: …`・`## GF-327 追加要望: …`・
       旧形式 `## 2026-05-01: … (GF-12)`・1つの見出しに複数の課題キーがあるものも）を、その課題の cases の「## 調査・検討の経緯」の末尾に
       `### decisions.md から移した記録: {見出し}` として本文ごと移す（cases が無ければ作る）。decisions.md からは消す。課題キーの無いエントリは残す
    3. 今の索引（case-index.md）の行の値（症状・根本原因・採用方針・教訓・対象・用語・作業の型・工数）を、その課題の cases の見出し部分に足す（値がある項目は変えない）
    4. docs/logs/effort-log.md の見込み工数を、その課題の cases の見出し部分に `見込み工数:` として足す（同じ課題の行が2つ以上・cases の無い課題は足さず、数を出す）。そのあと effort-log.md を消す
    5. 索引を cases から作り直す（scripts/python/effort/cases_index.py build。cases の無い古い行は残す）
    6. 変わったファイル（git status・git diff --stat）を出す。確かめてから python scripts/python/docs-sync/docs_sync.py "記録の形の移行" で送る
課題キーとみなすのは、cases・索引・docs/logs/ のフォルダ名に出てくるプロジェクトキー（`-` より前）のものだけ（FR-036・TC-005 などの採番を課題と取り違えない）。
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "effort"))
import cases_index  # noqa: E402

DECISIONS = pathlib.Path("docs/decisions.md")
KNOWLEDGE = pathlib.Path("docs/knowledge")
EFFORT_LOG = pathlib.Path("docs/logs/effort-log.md")
CASES = cases_index.CASES
INDEX = cases_index.INDEX
KEY_IN_TEXT = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]+-\d+)(?![0-9])")
OLD_COMMENT = re.compile(r"<!--\s*記録の書式:[^>]*\{issueID\}[^>]*-->")
NEW_COMMENT = ("<!-- 記録の書式: .claude/templates/common/knowledge-reflux-formats.md §decisions.md"
               "（見出しは `## {件名}（{YYYY-MM-DD}）`。課題キーを見出しに入れない。課題の判断・経緯は docs/knowledge/cases/{課題キー}.md） -->")
MOVED = "### decisions.md から移した記録: "
SECTIONS = ["## TL;DR", "## 症状・要件", "## 調査・検討の経緯", "## 採用方針", "## 却下案・代替案", "## 教訓・再発防止", "## 対応履歴", "## 関連リンク"]
INDEX_FIELDS = {3: "症状", 4: "根本原因", 5: "採用方針", 6: "教訓", 7: "対象", 8: "用語", 9: "実績工数", 11: "作業の型", 2: "種別"}


def known_prefixes() -> set[str]:
    keys = set(cases_index.case_files())
    keys.update(c[1] for c, _ in cases_index.table_rows(INDEX) if len(c) > 1 and cases_index.KEY.fullmatch(c[1]))
    logs = pathlib.Path("docs/logs")
    if logs.is_dir():
        keys.update(p.name for p in logs.iterdir() if p.is_dir() and cases_index.KEY.fullmatch(p.name))
    return {k.rsplit("-", 1)[0] for k in keys}


def split_entries(text: str):
    """decisions.md を（前書きの行, [(見出し, 本文の行)]）に分ける。"""
    lines = text.splitlines()
    first = next((i for i, l in enumerate(lines) if l.startswith("## ")), len(lines))
    entries, cur = [], None
    for line in lines[first:]:
        if line.startswith("## "):
            cur = (line[3:].strip(), [])
            entries.append(cur)
        else:
            cur[1].append(line)
    return lines[:first], entries


def entry_keys(heading: str, prefixes: set[str]) -> list[str]:
    out = []
    for k in KEY_IN_TEXT.findall(heading):
        if (not prefixes or k.rsplit("-", 1)[0] in prefixes) and k not in out:
            out.append(k)
    return out


def trim(body: list[str]) -> list[str]:
    b = list(body)
    while b and (not b[-1].strip() or b[-1].strip() == "---"):
        b.pop()
    while b and not b[0].strip():
        b.pop(0)
    return b


def title_of(heading: str, keys: list[str]) -> str:
    t = re.sub(r"^\d{4}-\d{2}-\d{2}\s*[:：]\s*", "", heading)
    t = re.sub(r"^(?:[A-Z][A-Z0-9_]+-\d+\s*[/・、,]?\s*)+[:：]?\s*", "", t)
    t = re.sub(r"\s*[（(][^（）()]*(?:\d{4}-\d{2}-\d{2}|[A-Z][A-Z0-9_]+-\d+)[^（）()]*[）)]\s*$", "", t)
    return t.strip() or heading


def field_from(body: list[str], names: list[str], limit: int) -> str | None:
    for line in body:
        s = line.strip().lstrip("-").strip().replace("**", "")
        for n in names:
            if s.startswith(n):
                v = re.split(r"[:：]", s, maxsplit=1)[1].strip() if re.match(rf"{n}\s*[:：]", s) else ""
                if v:
                    return v if len(v) <= limit else v[: limit - 1] + "…"
    return None


def block(heading: str, body: list[str]) -> list[str]:
    return ["", MOVED + heading] + trim(body)


def insert_into_case(text: str, eol: str, heading: str, body: list[str]) -> str:
    lines = text.splitlines()
    if any(l.strip() == (MOVED + heading).strip() for l in lines):
        return text
    add = block(heading, body)
    idx = next((i for i, l in enumerate(lines) if l.strip() == "## 調査・検討の経緯"), None)
    if idx is not None:
        end = next((j for j in range(idx + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
        while end > idx + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = add
    else:
        later = SECTIONS[SECTIONS.index("## 調査・検討の経緯") + 1:]
        at = next((i for i, l in enumerate(lines) if l.strip() in later), len(lines))
        lines[at:at] = ["## 調査・検討の経緯"] + add + [""]
    return eol.join(lines) + eol


def new_case(key: str, heading: str, body: list[str], today: str) -> str:
    date = re.search(r"\d{4}-\d{2}-\d{2}", heading)
    made = date.group(0) if date else today
    policy = field_from(body, ["採用方針", "判断"], 40)
    lesson = field_from(body, ["再発防止策", "再発防止・注意点", "再発防止"], 40)
    head = [f"# {key}: {title_of(heading, [key])}", "", f"生成日: {made} / 更新日: {made} / データソース: decisions.md から移した記録", "種別: -"]
    if policy:
        head.append(f"採用方針: {policy}")
    if lesson:
        head.append(f"教訓: {lesson}")
    lines = head + [
        "",
        "## TL;DR",
        f"docs/decisions.md の記録（{made}）から移した。中身は「## 調査・検討の経緯」の移した記録のとおり。",
        "",
        "## 症状・要件",
        "なし（decisions.md から移した記録のみ）",
        "",
        "## 調査・検討の経緯",
    ] + block(heading, body) + [
        "",
        "## 採用方針",
        policy or "「## 調査・検討の経緯」の移した記録を参照",
        "",
        "## 却下案・代替案",
        "なし（decisions.md から移した記録のみ）",
        "",
        "## 教訓・再発防止",
        lesson or "なし（decisions.md から移した記録のみ）",
        "",
        "## 対応履歴",
        "| 日付 | 何をしたか | 結果 | 時間 |",
        "|---|---|---|---|",
        "",
        "## 関連リンク",
        f"- Backlog: （{key} で Backlog 検索）",
    ]
    return "\n".join(lines) + "\n"


def effort_rows():
    if not EFFORT_LOG.exists():
        return {}
    rows = cases_index.table_rows(EFFORT_LOG)
    text, _ = cases_index.read_text(EFFORT_LOG)
    head = next((cases_index.cells(l) for l in text.splitlines() if l.lstrip().startswith("|") and "課題ID" in cases_index.cells(l)), [])
    try:
        ki = head.index("課題ID")
    except ValueError:
        return {}
    ei = next((i for i, h in enumerate(head) if h.startswith("見込み")), None)
    out: dict[str, list[str]] = {}
    for c, _ in rows:
        if len(c) != len(head) or ei is None or not cases_index.KEY.fullmatch(c[ki] if ki < len(c) else ""):
            continue
        out.setdefault(c[ki], []).append(c[ei])
    return out


def run_set(values: dict, only_missing: bool = True) -> None:
    if not values:
        return
    p = subprocess.run([sys.executable, str(HERE.parent / "effort" / "cases_index.py"), "set"] + (["--only-missing"] if only_missing else []),
                       input=json.dumps(values, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        raise RuntimeError(p.stdout + p.stderr)


def plan(prefixes: set[str]):
    moves, keep = [], []
    if DECISIONS.exists():
        text, _ = cases_index.read_text(DECISIONS)
        pre, entries = split_entries(text)
        for heading, body in entries:
            keys = entry_keys(heading, prefixes)
            (moves if keys else keep).append((heading, body, keys))
    return moves, keep


def needs(prefixes: set[str]) -> list[str]:
    reasons = []
    moves, _ = plan(prefixes)
    if moves:
        reasons.append(f"decisions_entries {len(moves)}")
    if EFFORT_LOG.exists():
        reasons.append("effort_log")
    files = cases_index.case_files()
    if INDEX.exists():
        if cases_index.MARKER not in cases_index.read_text(INDEX)[0]:
            reasons.append("index_not_generated")
    elif files:
        reasons.append("index_missing")
    return reasons


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv[1:])
    if not pathlib.Path("docs").is_dir():
        print("[migrate_records] docs/ がありません（プロジェクトのルートで実行してください）")
        return 2
    prefixes = known_prefixes()
    reasons = needs(prefixes)
    if args.check:
        print(f"needed: {'yes' if reasons else 'no'}" + (f" ({', '.join(reasons)})" if reasons else ""))
        return 0
    if not reasons:
        print("[migrate_records] 移すものはありません（移行済み）")
        return 0

    today = datetime.date.today().isoformat()
    moves, keep = plan(prefixes)
    effort = effort_rows()
    files = cases_index.case_files()
    to_create = sorted({k for _, _, ks in moves for k in ks if k not in files})
    if args.dry_run:
        print(f"[migrate_records] dry-run: 移す decisions のエントリ {len(moves)} 件（残す {len(keep)} 件）・作る cases {len(to_create)} 件"
              f"・effort-log の課題 {len(effort)} 件・理由 {', '.join(reasons)}")
        for k in to_create[:20]:
            print(f"  new: docs/knowledge/cases/{k}.md")
        return 0

    # 1. 控え
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = pathlib.Path("docs/logs") / f"_records-backup-{stamp}"
    backup.mkdir(parents=True, exist_ok=True)
    if DECISIONS.exists():
        shutil.copy2(DECISIONS, backup / "decisions.md")
    if KNOWLEDGE.is_dir():
        shutil.copytree(KNOWLEDGE, backup / "knowledge")
    if EFFORT_LOG.exists():
        shutil.copy2(EFFORT_LOG, backup / "effort-log.md")

    # 2. decisions.md の課題のエントリを cases へ
    created, appended = [], []
    if moves:
        CASES.mkdir(parents=True, exist_ok=True)
        for heading, body, keys in moves:
            for key in keys:
                path = cases_index.case_files().get(key) or CASES / f"{key}.md"
                if path.exists():
                    text, eol = cases_index.read_text(path)
                    new = insert_into_case(text, eol, heading, body)
                    if new != text:
                        path.write_bytes(new.encode("utf-8"))
                        appended.append(key)
                else:
                    path.write_bytes(new_case(key, heading, body, today).encode("utf-8"))
                    created.append(key)
        text, eol = cases_index.read_text(DECISIONS)
        pre, _ = split_entries(text)
        if any(OLD_COMMENT.search(l) for l in pre):
            pre = [NEW_COMMENT if OLD_COMMENT.search(l) else l for l in pre]
        elif not any(NEW_COMMENT in l for l in pre):
            while pre and not pre[-1].strip():
                pre.pop()
            pre = pre + ["", NEW_COMMENT, ""]
        out = pre
        for heading, body, _ in keep:
            out = out + ["## " + heading] + body
        while out and not out[-1].strip():
            out.pop()
        DECISIONS.write_bytes((eol.join(out) + eol).encode("utf-8"))

    # 3. 索引の行の値を cases の見出し部分へ
    files = cases_index.case_files()
    values = {}
    for c, _ in cases_index.table_rows(INDEX):
        if len(c) < 11 or not cases_index.KEY.fullmatch(c[1]) or c[1] not in files or c[1] in values:
            continue
        v = {}
        for i, name in INDEX_FIELDS.items():
            if i < len(c) and c[i] and c[i] != "-":
                v[name] = (c[i] + "h") if name == "実績工数" and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", c[i]) else c[i]
        if "実績工数" in v and not v["実績工数"].endswith("h"):
            del v["実績工数"]
        if v:
            values[c[1]] = v
    run_set(values)

    # 4. effort-log の見込み工数を cases へ
    est, multi, nocase = {}, [], []
    for key, ests in effort.items():
        if len(ests) > 1:
            multi.append(key)
        elif key not in files:
            nocase.append(key)
        elif cases_index.estimate(ests[0]):
            est[key] = {"見込み工数": ests[0] if ests[0].endswith("h") else ests[0] + "h"}
    run_set(est)
    if EFFORT_LOG.exists():
        EFFORT_LOG.unlink()

    # 5. 索引を作り直す
    b = subprocess.run([sys.executable, str(HERE.parent / "effort" / "cases_index.py"), "build"], capture_output=True, text=True, encoding="utf-8")

    print(f"[migrate_records] 控え: {backup.as_posix()}")
    print(f"[migrate_records] decisions.md: 移したエントリ {len(moves)} 件（残した {len(keep)} 件）・cases に足した {len(set(appended))} 件・作った cases {len(created)} 件")
    print(f"[migrate_records] 索引の値を cases の見出し部分に足した課題 {len(values)} 件")
    if (backup / "effort-log.md").exists():
        print(f"[migrate_records] effort-log.md: 見込み工数を足した {len(est)} 件・同じ課題の行が2つ以上で足さなかった {len(multi)} 件"
              f"・cases の無い課題 {len(nocase)} 件（控えに残した）・effort-log.md は消した")
    else:
        print("[migrate_records] effort-log.md: なし")
    print("[migrate_records] 索引: " + " / ".join(l for l in b.stdout.splitlines() if l.startswith(("index:", "rows:"))))
    st = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--short", "--", "docs"], capture_output=True, text=True, encoding="utf-8")
    ds = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--stat", "--", "docs"], capture_output=True, text=True, encoding="utf-8")
    if st.returncode == 0:
        print("[migrate_records] 変わったファイル（git status --short -- docs）:")
        print(st.stdout.rstrip() or "  なし")
        print(ds.stdout.rstrip())
    print('[migrate_records] 確かめてから送ってください: python scripts/python/docs-sync/docs_sync.py "記録の形の移行"（戻すときは控えから写し戻す）')
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except RuntimeError as e:
        print(f"[migrate_records] 途中で止まりました（{str(e)[:300]}）。控えは docs/logs/_records-backup-* にあります")
        sys.exit(4)
