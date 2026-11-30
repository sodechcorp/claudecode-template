"""migrate_records.py — 課題の記録を新しい形（1課題1ファイル＝docs/knowledge/cases/{課題キー}.md・索引は cases から作る）に移す。

/upgrade のあとに1回（effort-log.md は PC ごとのファイルなので、メンバーごとに自分の PC で1回）。古い版のメンバーがあとから
decisions.md に課題のエントリを書いた・自分の PC に effort-log.md が残っている、などで移すものが出たら、もう一度流せばそれだけを移す。

使い方（プロジェクトのルートで）:
    python scripts/python/docs-sync/migrate_records.py --check                 # 移行が要るかだけ出す（何も変えない）
    python scripts/python/docs-sync/migrate_records.py --dry-run               # 何をするかを出す（何も変えない）
    python scripts/python/docs-sync/migrate_records.py                         # 移す（コミット・送信はしない）
    python scripts/python/docs-sync/migrate_records.py --restore {控えのフォルダ}  # 移す前に戻す（移したあとに手で直したファイルは戻さず、名前を出す）

すること（2回目からは、移すものが無いので何もしない）:
    1. 控えを取る: docs/decisions.md・docs/knowledge/・docs/logs/effort-log.md を docs/logs/_records-backup-{日時}/ に写す（docs/logs/ は Git に入らない）。
       終わったら（途中で止まっても）、変えたファイルの一覧（manifest.json）を控えに書く（--restore が使う）
    2. docs/decisions.md の課題のエントリ（見出し `## …` の先頭の課題キー。`## GF-12: …`・`## GF-327 追加要望: …`・`## GF-12・GF-13: …`、
       先頭に無ければ末尾の括弧の中 `## 2026-05-01: … (GF-12)`）を、その課題の cases の「## 調査・検討の経緯」の末尾に
       `### decisions.md から移した記録: {見出し}` として本文ごと移す（cases が無ければ作る）。decisions.md からは消す。
       見出しの途中で名前が出ただけの課題（「GF-372 と同時リリース」など）には写さない。課題キーの無いエントリと、`# ` の見出し・前書きは残す。
       同じ見出しの記録が cases に既にあれば、本文が同じなら足さず、違えば「（同じ見出しの別の記録・{日付}）」を付けて別に足す（消さない）。
       古い書式のコメント（課題ごとのエントリを書かせる「記録テンプレート」）は、今の書式のコメントに置き換える
    3. 今の索引（case-index.md）の行の値（症状・根本原因・採用方針・教訓・対象・用語・作業の型・工数・種別）を、その課題の cases の見出し部分に足す
       （値がある項目は変えない。12列・11列の行は列の位置、旧8列の行〔日付・課題ID・種別・症状・対象・方針・関連用語・工数〕はその並び）
    4. docs/logs/effort-log.md の見込み工数を、その課題の cases の見出し部分に `見込み工数:` として足す（ファイルの中のすべての表を読む。範囲は中央の値）。
       読めなかった行（列の数が見出しと違う・見込みの列が無い・値が読めない・同じ課題の行が2つ以上・cases が無い）を理由ごとに数え、
       1行でもあれば effort-log.md を消さずに docs/logs/effort-log.migrated.md に名前を変えて残す（全部移せたときだけ消す）
    5. docs/knowledge/cases/_README.md が古い決まり（重要案件だけ・既存はスキップ など）なら、テンプレートの雛形に置き換える
    6. 索引を cases から作り直す（scripts/python/effort/cases_index.py build。cases の無い古い行・表の外の文は残す）
    7. 変わったファイル（git status・git diff --stat）を出す。確かめてから python scripts/python/docs-sync/docs_sync.py "記録の形の移行" で送る
課題キーとみなすのは、cases・索引・docs/logs/ のフォルダ名に出てくるプロジェクトキー（`-` より前）のものだけ（FR-036・TC-005 などの採番を課題と取り違えない）。
手がかりが1つも無い案件では、decisions.md のエントリは移さない。
終了コード: 0 … 済み・移すものが無い / 3 … 戻すときに、移したあとで変わったファイルがあった / 4 … 途中で止まった / 5 … 読めないファイルがある / 2 … 使い方の誤り
"""

from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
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
EFFORT_KEPT = pathlib.Path("docs/logs/effort-log.migrated.md")
README = pathlib.Path("docs/knowledge/cases/_README.md")
README_TEMPLATE = pathlib.Path(".claude/templates/docs-scaffold/knowledge/cases/_README.md")
CASES = cases_index.CASES
INDEX = cases_index.INDEX
KEY = cases_index.KEY
# 数字の番号の課題キー（PLN-2ra88m3h の PLN-2 のように、数字の後ろに英数字が続くものは当てない）
NUM_KEY = r"[A-Z][A-Z0-9_]+-\d+(?![0-9A-Za-z])"
OLD_COMMENT = re.compile(r"<!--\s*記録の書式:[^>]*\{issueID\}[^>]*-->")
NEW_COMMENT = ("<!-- 記録の書式: .claude/templates/common/knowledge-reflux-formats.md §decisions.md"
               "（見出しは `## {件名}（{YYYY-MM-DD}）`。課題キーを見出しに入れない。課題の判断・経緯は docs/knowledge/cases/{課題キー}.md） -->")
NEW_PREAMBLE_1 = "保守・開発で下した判断のうち、**課題に紐づかないもの**（案件全体の決めごと・課題番号の無い会話や調査で決めたこと）とその根拠を記録する。"
NEW_PREAMBLE_2 = "課題ごとの判断・経緯は `docs/knowledge/cases/{課題キー}.md`（1課題1ファイル）に書く。"
# 古い雛形の前書き（課題ごとに書き足させる言い方）→ 今の言い方
OLD_PREAMBLE = {
    "保守・開発で下した判断とその根拠を記録する。": [NEW_PREAMBLE_1],
    "次回以降の保守で「なぜこうなっているか」を即座に把握するためのもの。": [NEW_PREAMBLE_2],
    "保守・開発における方針確定の判断根拠を記録する。`/backlog` 完了時に最上部へ降順で追記する。": [NEW_PREAMBLE_1 + "  ", NEW_PREAMBLE_2],
    "保守・開発の判断根拠を記録するファイル。`/backlog` 完了時に自動追記。": [NEW_PREAMBLE_1 + "  ", NEW_PREAMBLE_2],
}
MOVED = "### decisions.md から移した記録: "
SECTIONS = ["## TL;DR", "## 症状・要件", "## 調査・検討の経緯", "## 採用方針", "## 却下案・代替案", "## 教訓・再発防止", "## 対応履歴", "## 関連リンク"]
SEP = r"\s*[・/、,，]\s*"


# ---------------------------------------------------------------- 課題キー

def known_keys() -> set[str]:
    keys = set(cases_index.case_files())
    idx = cases_index.parse_index(INDEX)
    keys.update(idx["keys"])
    keys.update(idx["all_keys"])
    logs = pathlib.Path("docs/logs")
    if logs.is_dir():
        keys.update(p.name for p in logs.iterdir() if p.is_dir() and KEY.fullmatch(p.name))
    return keys


def key_pattern(prefixes: set[str], known: set[str]) -> re.Pattern | None:
    if not prefixes:
        return None
    alnum = sorted((k for k in known if not re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+", k)), key=len, reverse=True)
    parts = [r"(?:" + "|".join(re.escape(p) for p in sorted(prefixes, key=len, reverse=True)) + r")-\d+(?![0-9A-Za-z])"]
    if alnum:
        parts.insert(0, "|".join(re.escape(k) + r"(?![0-9A-Za-z])" for k in alnum))
    return re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(parts) + r")")


def entry_keys(heading: str, pat: re.Pattern | None) -> list[str]:
    """見出しの先頭の課題キー（`GF-12・GF-13: …` は両方）。先頭に無ければ末尾の括弧の中。途中で名前が出ただけの課題は入れない。"""
    if pat is None:
        return []
    h = re.sub(r"^\d{4}-\d{2}-\d{2}\s*[:：]?\s*", "", heading.strip())
    out: list[str] = []
    pos = 0
    while True:
        m = pat.match(h, pos)
        if not m:
            break
        if m.group(0) not in out:
            out.append(m.group(0))
        pos = m.end()
        s = re.match(SEP, h[pos:])
        if not s or not pat.match(h, pos + s.end()):
            break
        pos += s.end()
    if out:
        return out
    tail = re.search(r"[（(]([^（）()]*)[）)]\s*$", h)
    if tail:
        for m in pat.finditer(tail.group(1)):
            if m.group(0) not in out:
                out.append(m.group(0))
    return out


# ---------------------------------------------------------------- decisions.md

def split_segments(text: str):
    """decisions.md を [("text", [行]) | ("entry", 見出し, [本文の行])] に分ける。`# ` の見出しはエントリを閉じ、次の `## ` までを前書きとして残す。"""
    segs: list = [("text", [])]
    in_comment = False
    for line in text.splitlines():
        s = line.strip()
        if not in_comment and line.startswith("## "):
            segs.append(("entry", line[3:].strip(), []))
            continue
        if not in_comment and line.startswith("# "):
            segs.append(("text", [line]))
            continue
        if s.startswith("<!--") and "-->" not in s:
            in_comment = True
        elif in_comment and "-->" in s:
            in_comment = False
        segs[-1][-1].append(line)
    return segs


def old_template_comment(lines: list[str]) -> list[tuple[int, int]]:
    """課題ごとのエントリを書かせる古い書式のコメントの範囲 [(開始, 終わり+1)]。"""
    out, i = [], 0
    while i < len(lines):
        s = lines[i].strip()
        if OLD_COMMENT.search(s):
            out.append((i, i + 1))
        elif s.startswith("<!--") and ("記録テンプレート" in s or "記録の書式" in s) and "-->" not in s:
            j = i + 1
            while j < len(lines) and "-->" not in lines[j]:
                j += 1
            blockt = "\n".join(lines[i:j + 1])
            if "[課題ID]" in blockt or "{issueID}" in blockt or "課題ID" in blockt:
                out.append((i, j + 1))
            i = j
        i += 1
    return out


def rewrite_text_segment(lines: list[str], put_comment: bool) -> tuple[list[str], bool]:
    """前書きの古い書式のコメントを今のものに・古い決まり文句を今の言い方に。今の書式のコメントを置いたら True。"""
    out = list(lines)
    placed = False
    for a, b in reversed(old_template_comment(out)):
        out[a:b] = [] if placed else [NEW_COMMENT]
        placed = True
    rewritten: list[str] = []
    for l in out:
        new = OLD_PREAMBLE.get(l.rstrip())
        if new is None:
            rewritten.append(l)
        elif len(new) == 1:
            rewritten.append(new[0] + ("  " if l.endswith("  ") else ""))
        else:
            rewritten.extend(new)
    out = rewritten
    if put_comment and not placed and not any(NEW_COMMENT in l for l in out):
        while out and not out[-1].strip():
            out.pop()
        out += ["", NEW_COMMENT, ""]
        placed = True
    return out, placed


def trim(body: list[str]) -> list[str]:
    b = list(body)
    while b and (not b[-1].strip() or b[-1].strip() == "---"):
        b.pop()
    while b and not b[0].strip():
        b.pop(0)
    return b


def title_of(heading: str, keys: list[str]) -> str:
    t = re.sub(r"^\d{4}-\d{2}-\d{2}\s*[:：]?\s*", "", heading.strip())
    for _ in range(len(keys) + 1):
        hit = False
        for k in keys:
            if t.startswith(k):
                t = t[len(k):]
                t = re.sub(r"^" + SEP, "", t)
                hit = True
        if not hit:
            break
    t = t.strip()

    def drop_tail(s: str) -> str:
        # 末尾の、日付か課題キーを含む括弧（「（2026-11-18）」「（GF-12）」）を外す
        return re.sub(r"\s*[（(][^（）()]*(?:\d{4}-\d{2}-\d{2}|[A-Z][A-Z0-9_]+-\d+)[^（）()]*[）)]\s*$", "", s).strip()

    paren = re.match(r"^[（(]([^（）()]*)[）)]\s*[:：]\s*(.+)$", t)
    if paren:
        # `GF-12（追加依頼）: 件名` → 「件名（追加依頼）」
        t = f"{drop_tail(paren.group(2))}（{paren.group(1).strip()}）"
    else:
        t = drop_tail(re.sub(r"^[:：]\s*", "", t))
    return t.strip() or heading


def field_from(body: list[str], names: list[str]) -> str | None:
    for line in body:
        s = line.strip().lstrip("-").strip().replace("**", "")
        for n in names:
            if s.startswith(n):
                v = re.split(r"[:：]", s, maxsplit=1)[1].strip() if re.match(rf"{n}\s*[:：]", s) else ""
                if v:
                    return v
    return None


def short(v: str, limit: int) -> str:
    return v if len(v) <= limit else v[: limit - 1] + "…"


def block(heading: str, body: list[str]) -> list[str]:
    return ["", MOVED + heading] + trim(body)


def moved_blocks(lines: list[str]) -> list[tuple[str, list[str]]]:
    """cases の中の、移した記録の小節 [(見出し, 本文)]（見出しの「（同じ見出しの別の記録・…）」は外して比べる）。"""
    out = []
    for i, l in enumerate(lines):
        if l.strip().startswith(MOVED.strip()):
            h = l.strip()[len(MOVED.strip()):].strip()
            h = re.sub(r"（同じ見出しの別の記録・\d{4}-\d{2}-\d{2}）$", "", h).strip()
            j = i + 1
            while j < len(lines) and not lines[j].startswith(("## ", "### ")):
                j += 1
            out.append((h, trim(lines[i + 1:j])))
    return out


def insert_into_case(text: str, eol: str, heading: str, body: list[str], today: str) -> str:
    lines = text.splitlines()
    same = [b for h, b in moved_blocks(lines) if h == heading.strip()]
    if any(b == trim(body) for b in same):
        return text  # 同じ記録は足さない（2回目の実行）
    head = heading if not same else f"{heading}（同じ見出しの別の記録・{today}）"
    add = block(head, body)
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


def new_case(key: str, heading: str, body: list[str], today: str, keys: list[str]) -> str:
    date = re.search(r"\d{4}-\d{2}-\d{2}", heading)
    made = date.group(0) if date else today
    policy = field_from(body, ["採用方針", "判断", "対応方針"])
    lesson = field_from(body, ["再発防止策", "再発防止・注意点", "再発防止", "注意事項"])
    head = [f"# {key}: {title_of(heading, keys)}", "", f"生成日: {made} / 更新日: {made} / データソース: decisions.md から移した記録", "種別: -"]
    if policy:
        head.append(f"採用方針: {short(policy, 40)}")
    if lesson:
        head.append(f"教訓: {short(lesson, 40)}")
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


# ---------------------------------------------------------------- effort-log

def effort_records(files: dict) -> tuple[dict, collections.Counter, list[str]]:
    """effort-log.md のすべての表から {課題キー: [見込み]} と、移せない行の理由ごとの数・移せる行の課題キー。"""
    unread: collections.Counter = collections.Counter()
    if not EFFORT_LOG.exists():
        return {}, unread, []
    text, _ = cases_index.read_text(EFFORT_LOG)
    lines = text.splitlines()
    headers: list[list[str]] = []
    rows: list[tuple[list[str], list[str] | None]] = []
    in_comment = False
    cur = None
    for i, line in enumerate(lines):
        s = line.strip()
        if in_comment:
            if "-->" in s:
                in_comment = False
            continue
        if s.startswith("<!--"):
            if "-->" not in s:
                in_comment = True
            continue
        if not s.startswith("|"):
            continue
        c = cases_index.cells(s)
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if "課題ID" in c and nxt.startswith("|") and cases_index._is_sep(nxt):
            cur = c
            headers.append(c)
            continue
        if cases_index._is_sep(s):
            continue
        if any(KEY.fullmatch(x) for x in c):
            rows.append((c, cur))
    out: dict[str, list[str]] = {}
    for c, head in rows:
        cand = [head] if head and len(head) == len(c) else [h for h in headers if len(h) == len(c)]
        if not cand:
            unread["列の数が見出しと違う"] += 1
            continue
        h = cand[0]
        ki = h.index("課題ID")
        if not KEY.fullmatch(c[ki]):
            unread["課題キーの列が違う"] += 1
            continue
        ei = next((j for j, x in enumerate(h) if x.startswith("見込み")), None)
        if ei is None:
            unread["見込みの列が無い"] += 1
            continue
        v = c[ei].strip()
        if v in ("", "-"):
            continue  # 見込みが空（移すものが無い）
        out.setdefault(c[ki], []).append(v)
    ok = []
    for key, vals in out.items():
        if len(vals) > 1:
            unread["同じ課題の行が2つ以上"] += len(vals)
        elif key not in files:
            unread["cases が無い"] += 1
        elif not cases_index.estimate(vals[0]):
            unread["値が読めない"] += 1
        else:
            ok.append(key)
    return out, unread, ok


def estimate_text(v: str) -> str:
    e = cases_index.estimate(v)
    return f"{e:g}h"


# ---------------------------------------------------------------- 要るか

def readme_old() -> bool:
    if not README.exists() or not README_TEMPLATE.exists():
        return False
    first = README_TEMPLATE.read_bytes().decode("utf-8-sig").splitlines()[:1]
    return cases_index.read_text(README)[0].splitlines()[:1] != first


def plan(pat):
    moves, keep = [], []
    segs = []
    if DECISIONS.exists():
        text, _ = cases_index.read_text(DECISIONS)
        segs = split_segments(text)
        for seg in segs:
            if seg[0] == "entry":
                keys = entry_keys(seg[1], pat)
                (moves if keys else keep).append((seg[1], seg[2], keys))
    return moves, keep, segs


def needs(pat) -> list[str]:
    reasons = []
    moves, _, segs = plan(pat)
    if moves:
        reasons.append(f"decisions_entries {len(moves)}")
    if any(seg[0] == "text" and old_template_comment(seg[1]) for seg in segs):
        reasons.append("decisions_old_comment")
    if any(seg[0] == "text" and any(l.rstrip() in OLD_PREAMBLE for l in seg[1]) for seg in segs):
        reasons.append("decisions_old_preamble")
    if EFFORT_LOG.exists():
        reasons.append("effort_log")
    files = cases_index.case_files()
    idx = cases_index.parse_index(INDEX)
    if INDEX.exists():
        if not idx["generated"]:
            reasons.append("index_not_generated")
    elif files:
        reasons.append("index_missing")
    if readme_old():
        reasons.append("cases_readme_old")
    return reasons


# ---------------------------------------------------------------- 控えと戻し方

def sha(path: pathlib.Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def tracked_paths(backup: pathlib.Path) -> dict[str, pathlib.Path]:
    """作業ツリーのパス → 控えのパス（移行が触りうるもの全部）。"""
    m = {DECISIONS.as_posix(): backup / "decisions.md",
         EFFORT_LOG.as_posix(): backup / "effort-log.md",
         EFFORT_KEPT.as_posix(): backup / "effort-log.migrated.md"}
    for base in (KNOWLEDGE, backup / "knowledge"):
        if base.is_dir():
            for p in base.rglob("*"):
                if p.is_file():
                    rel = p.relative_to(base).as_posix()
                    m[(KNOWLEDGE / rel).as_posix()] = backup / "knowledge" / rel
    return m


def write_manifest(backup: pathlib.Path) -> None:
    files = {}
    for cur, bk in tracked_paths(backup).items():
        before, after = sha(bk), sha(pathlib.Path(cur))
        if before != after:
            files[cur] = {"before": before, "after": after}
    (backup / "manifest.json").write_text(json.dumps({"files": files}, ensure_ascii=False, indent=1), encoding="utf-8")


def restore(backup: pathlib.Path) -> int:
    mf = backup / "manifest.json"
    if not mf.exists():
        print(f"[migrate_records] 控えに manifest.json がありません（{backup.as_posix()}）。戻せません")
        return 2
    files = json.loads(mf.read_text(encoding="utf-8"))["files"]
    paths = tracked_paths(backup)
    done, skipped, changed = 0, 0, []
    for cur, h in sorted(files.items()):
        p = pathlib.Path(cur)
        now = sha(p)
        if now == h["before"]:
            skipped += 1
            continue
        if now != h["after"]:
            changed.append(cur)
            continue
        if h["before"] is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(paths[cur], p)
        done += 1
    print(f"[migrate_records] 戻した {done} 件・すでに元のまま {skipped} 件・移したあとに変わったので戻さなかった {len(changed)} 件")
    for c in changed[:20]:
        print(f"  changed: {c}")
    return 3 if changed else 0


# ---------------------------------------------------------------- 移す

def run_cases_index(cmd: list[str], values: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE.parent / "effort" / "cases_index.py")] + cmd,
                          input=json.dumps(values, ensure_ascii=False) if values is not None else None,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def run_set(values: dict, only_missing: bool = True) -> None:
    if not values:
        return
    p = run_cases_index(["set"] + (["--only-missing"] if only_missing else []), values)
    if p.returncode != 0:
        raise RuntimeError(p.stdout + p.stderr)


def migrate(pat, reasons: list[str], backup: pathlib.Path) -> int:
    today = datetime.date.today().isoformat()
    moves, keep, segs = plan(pat)

    # 2. decisions.md
    created, appended = [], []
    if DECISIONS.exists() and (moves or "decisions_old_comment" in reasons or "decisions_old_preamble" in reasons):
        CASES.mkdir(parents=True, exist_ok=True)
        for heading, body, keys in moves:
            for key in keys:
                path = cases_index.case_files().get(key) or CASES / f"{key}.md"
                if path.exists():
                    text, eol = cases_index.read_text(path)
                    new = insert_into_case(text, eol, heading, body, today)
                    if new != text:
                        path.write_bytes(new.encode("utf-8"))
                        appended.append(key)
                else:
                    path.write_bytes(new_case(key, heading, body, today, keys).encode("utf-8"))
                    created.append(key)
        _, eol = cases_index.read_text(DECISIONS)
        moved = {id(m[1]) for m in moves}
        out: list[str] = []
        comment_placed = False
        # 今の書式のコメントは、中身のある最初の前書き（`# ` の題と前書き）の末尾に置く
        first_text = next((n for n, seg in enumerate(segs) if seg[0] == "text" and any(l.strip() for l in seg[1])), None)
        for n, seg in enumerate(segs):
            if seg[0] == "text":
                lines, placed = rewrite_text_segment(seg[1], put_comment=(n == first_text and not comment_placed))
                comment_placed = comment_placed or placed
                out += lines
            elif id(seg[2]) not in moved:
                out += ["## " + seg[1]] + seg[2]
        if not comment_placed and not any(NEW_COMMENT in l for l in out):
            # 前書きが無い（先頭がエントリ）: `# ` の見出しの下、無ければ先頭に置く
            at = next((i + 1 for i, l in enumerate(out) if l.startswith("# ")), 0)
            out[at:at] = ["", NEW_COMMENT, ""] if at else [NEW_COMMENT, ""]
        while out and not out[0].strip():
            out.pop(0)
        while out and not out[-1].strip():
            out.pop()
        DECISIONS.write_bytes((eol.join(out) + eol).encode("utf-8"))

    # 3. 索引の行の値を cases の見出し部分へ
    files = cases_index.case_files()
    values = {}
    for c, _ in cases_index.parse_index(INDEX)["rows"]:
        if len(c) < 2 or not KEY.fullmatch(c[1]) or c[1] not in files or c[1] in values:
            continue
        v = dict(cases_index.old_values(c))
        if "実績工数" in v:
            hv = v["実績工数"]
            if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", hv):
                v["実績工数"] = hv + "h"
            elif not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?h", hv):
                del v["実績工数"]
        if v:
            values[c[1]] = v
    run_set(values)

    # 4. effort-log の見込み工数を cases へ
    effort, unread, ok = effort_records(files)
    run_set({k: {"見込み工数": estimate_text(effort[k][0])} for k in ok})
    effort_note = "なし"
    if EFFORT_LOG.exists():
        if unread:
            EFFORT_LOG.replace(EFFORT_KEPT)
            effort_note = (f"見込み工数を足した {len(ok)} 件・移せなかった行 {sum(unread.values())} 件（"
                           + "・".join(f"{k} {v}" for k, v in unread.items())
                           + f"）→ 消さずに {EFFORT_KEPT.as_posix()} に名前を変えて残した")
        else:
            EFFORT_LOG.unlink()
            effort_note = f"見込み工数を足した {len(ok)} 件・全部移せたので effort-log.md は消した"

    # 5. cases/_README.md
    readme = "そのまま"
    if readme_old():
        shutil.copy2(README_TEMPLATE, README)
        readme = "テンプレートの雛形に置き換えた"

    # 6. 索引を作り直す
    b = run_cases_index(["build"])

    print(f"[migrate_records] 控え: {backup.as_posix()}")
    print(f"[migrate_records] decisions.md: 移したエントリ {len(moves)} 件（残した {len(keep)} 件）・cases に足した {len(set(appended))} 件・作った cases {len(created)} 件")
    print(f"[migrate_records] 索引の値を cases の見出し部分に足した課題 {len(values)} 件")
    print(f"[migrate_records] effort-log.md: {effort_note}")
    print(f"[migrate_records] cases/_README.md: {readme}")
    if b.returncode != 0:
        print(f"[migrate_records] [WARN] 索引を作り直せませんでした（{(b.stdout + b.stderr).strip()[:300]}）。索引は元のまま")
    else:
        print("[migrate_records] 索引: " + " / ".join(l for l in b.stdout.splitlines() if l.startswith(("index:", "rows:", "kept_text_lines:", "unreadable:"))))
    st = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--short", "--", "docs"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    ds = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--stat", "--", "docs"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if st.returncode == 0:
        print("[migrate_records] 変わったファイル（git status --short -- docs）:")
        print(st.stdout.rstrip() or "  なし")
        print(ds.stdout.rstrip())
    print('[migrate_records] 確かめてから送ってください: python scripts/python/docs-sync/docs_sync.py "記録の形の移行"')
    print(f"[migrate_records] 戻すとき: python scripts/python/docs-sync/migrate_records.py --restore {backup.as_posix()}")
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", metavar="BACKUP")
    args = ap.parse_args(argv[1:])
    if not pathlib.Path("docs").is_dir():
        print("[migrate_records] docs/ がありません（プロジェクトのルートで実行してください）")
        return 2
    if args.restore:
        return restore(pathlib.Path(args.restore))
    try:
        known = known_keys()
        pat = key_pattern({k.rsplit("-", 1)[0] for k in known}, known)
        reasons = needs(pat)
    except cases_index.Unreadable as e:
        if args.check:
            print(f"needed: unknown (unreadable: {e})")
        else:
            print(f"[migrate_records] 読めないファイルがあります（{e}）。UTF-8 で保存し直してから実行してください")
        return 5
    if args.check:
        print(f"needed: {'yes' if reasons else 'no'}" + (f" ({', '.join(reasons)})" if reasons else ""))
        return 0
    if not reasons:
        print("[migrate_records] 移すものはありません（移行済み）")
        return 0
    if pat is None:
        print("[migrate_records] 課題キーの手がかり（cases・索引・docs/logs の課題のフォルダ）が無いので、decisions.md のエントリは移しません")

    if args.dry_run:
        moves, keep, _ = plan(pat)
        files = cases_index.case_files()
        to_create = sorted({k for _, _, ks in moves for k in ks if k not in files})
        _, unread, ok = effort_records(files)
        print(f"[migrate_records] dry-run: 移す decisions のエントリ {len(moves)} 件（残す {len(keep)} 件）・作る cases {len(to_create)} 件"
              f"・effort-log の見込みを足す {len(ok)} 件（移せない行 {sum(unread.values())} 件）・理由 {', '.join(reasons)}")
        for k in to_create[:20]:
            print(f"  new: docs/knowledge/cases/{k}.md")
        return 0

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = pathlib.Path("docs/logs") / f"_records-backup-{stamp}"
    n = 2
    while backup.exists():  # 同じ秒に2回流したとき、前の控えに重ねない
        backup = pathlib.Path("docs/logs") / f"_records-backup-{stamp}-{n}"
        n += 1
    backup.mkdir(parents=True)
    if DECISIONS.exists():
        shutil.copy2(DECISIONS, backup / "decisions.md")
    if KNOWLEDGE.is_dir():
        shutil.copytree(KNOWLEDGE, backup / "knowledge")
    if EFFORT_LOG.exists():
        shutil.copy2(EFFORT_LOG, backup / "effort-log.md")
    if EFFORT_KEPT.exists():
        shutil.copy2(EFFORT_KEPT, backup / "effort-log.migrated.md")
    try:
        return migrate(pat, reasons, backup)
    except Exception as e:  # noqa: BLE001 — 何で止まっても、控えと戻し方を出す
        print(f"[migrate_records] 途中で止まりました（{type(e).__name__}: {str(e)[:300]}）")
        print(f"[migrate_records] 戻すとき: python scripts/python/docs-sync/migrate_records.py --restore {backup.as_posix()}")
        return 4
    finally:
        write_manifest(backup)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
