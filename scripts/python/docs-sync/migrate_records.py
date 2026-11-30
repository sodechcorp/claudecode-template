"""migrate_records.py — 課題の記録を新しい形（1課題1ファイル＝docs/knowledge/cases/{課題キー}.md・索引は cases から作る）に移す。

/upgrade のあとに1回（effort-log.md は PC ごとのファイルなので、メンバーごとに自分の PC で1回）。古い版のメンバーがあとから
decisions.md に課題のエントリを書いた・自分の PC に effort-log.md が残っている、などで移すものが出たら、もう一度流せばそれだけを移す。

使い方（プロジェクトのルートで）:
    python scripts/python/docs-sync/migrate_records.py --check                 # 移行が要るかだけ出す（何も変えない）
    python scripts/python/docs-sync/migrate_records.py --dry-run               # 何をするかを出す（何も変えない）
    python scripts/python/docs-sync/migrate_records.py                         # 移す（コミット・送信はしない）
    python scripts/python/docs-sync/migrate_records.py --restore {控えのフォルダ}  # 移す前に戻す（移したあとに変わったファイルが1つでもあれば、何も戻さず名前を出す）

すること（2回目からは、移すものが無いので何もしない）:
    0. 読むファイル（decisions.md・索引・archive・effort-log.md・cases）に読めないもの（UTF-8・UTF-16 でない）があれば、何も変えずに 5 で止まる
    1. 控えを取る: docs/decisions.md・docs/knowledge/・docs/logs/effort-log.md（と前の回に残した effort-log.migrated*.md）を
       docs/logs/_records-backup-{日時}/ に写す（docs/logs/ は Git に入らない）。控えを取ったら、何かを変える前に、確かめるまで docs_sync.py が
       送らないための印 docs/logs/_records-migration-pending.json を置く（強制終了で途中のまま止まっても、確かめないまま送られないように）。
       終わったら（Ctrl+C・エラーで途中で止まっても）、変えたファイルの一覧（manifest.json）を控えに書き（--restore が使う）、
       docs_sync.py が送る範囲のファイルが何も変わらなかったとき〔effort-log.md だけ・何も変わらない〕は印を外す。
       前の移行の印があるあいだは、移行を始めない（何も変えずに 6。送るか戻すかしてから流し直す）。
       古い控えは、新しい3つと30日たっていないもの・確認待ちのものを残して片付ける
    2. docs/decisions.md の課題のエントリ（見出し `## …` の先頭の課題キー。`## GF-12: …`・`## GF-327 追加要望: …`・`## GF-12・GF-13: …`、
       先頭に無ければ末尾の括弧の中〔括弧の入れ子も1つとして〕 `## 2026-05-01: … (GF-12)`）を、その課題の cases の「## 調査・検討の経緯」の末尾に
       `### decisions.md から移した記録: {見出し}` として本文ごと移す（本文の `### ` 以下の見出しは1段下げる。cases が無ければ作る）。decisions.md からは消す。
       見出しの途中で名前が出ただけの課題（「GF-372 と同時リリース」など）には写さない。課題キーの無いエントリと、`# ` の見出し・前書きは残す。
       同じ見出しの記録が cases に既にあれば、本文が同じなら足さず、違えば「（同じ見出しの別の記録・{日付}）」を付けて別に足す（消さない）。
       古い書式のコメント（課題ごとのエントリを書かせる「記録テンプレート」）は、今の書式のコメントに置き換える。
       新しく作る cases の見出し部分には、今の索引に値のある項目（採用方針・教訓など）を decisions の本文から書かない（3. で索引の値を全文で足す）
    3. 今の索引（case-index.md）の、課題ごとの最初の行（cases から作った行を除く）の値（症状・根本原因・採用方針・教訓・対象・用語・作業の型・工数・種別）を、
       その課題の cases の見出し部分に足す（値がある項目は変えない。12列・11列の行は列の位置、旧8列の行〔日付・課題ID・種別・症状・対象・方針・関連用語・工数〕はその並び）。
       同じ課題の2行目以降の行は、6. の索引にそのまま残る（cases に無い値があるかぎり消えない）。
       今の形の索引（印のあるもの）では、移す前に cases がまだ無かった課題の行だけを使う（cases のある課題の古い行は、cases と値が違うから残した行なので足さない）
    4. docs/logs/effort-log.md の見込み工数を、その課題の cases の見出し部分に `見込み工数:` として足す（ファイルの中のすべての表を読む。範囲は中央の値）。
       表の見出し・区切りを除くすべての行と表の外の文（古い雛形の前書きを除く）を、移すか、移せない理由に数える
       （列の数が見出しと違う・課題ID の欄が課題キーでない・課題ID の列が無い・見込みの列が無い・値が読めない・注記つきの値・同じ課題の行が2つ以上・cases が無い・
       cases に別の見込みがある〔ほかのメンバーが先に移した見込みと数が違う。値がある項目は変えないので足せない〕・表の外の文）。
       1つでもあれば effort-log.md を消さずに docs/logs/effort-log.migrated.md（前の回のものがあれば -2・-3 を付けた名前）に名前を変えて残す（全部移せたときだけ消す）
    5. docs/knowledge/cases/_README.md が古い決まり（重要案件だけ・既存はスキップ など）なら、テンプレートの雛形に置き換える
    6. 索引を今の形に作り直す（scripts/python/effort/cases_index.py build --convert。移す前の形の索引を変えるのはここだけ。
       cases の無い古い行・cases に無い値を持つ行・表の外の文は残す。欠けるなら書かずに止まり、移行は 4 で終わる）
    7. 変わったファイル（git status・git diff --stat）を出す。確かめてから python scripts/python/docs-sync/docs_sync.py --migration-confirmed "記録の形の移行" で送る
課題キーとみなすのは、cases・索引・docs/logs/ のフォルダ名に出てくるプロジェクトキー（`-` より前）のものだけ（FR-036・TC-005 などの採番を課題と取り違えない）。
手がかりが1つも無い案件では、decisions.md のエントリは移さない。プロジェクトキーが分かっているのに移せないエントリ（その課題の cases・索引の行・作業場が無い）は、
--check が `notice: decisions_unmatched` の行で知らせる（最後の行は必ず `needed: …`）。
--restore は、移したあとに変わったファイルが1つでもあれば何も戻さない。ただし変わったのが索引だけで、その違いが cases から作った行
（目印の題があり、その課題の cases が今もあるもの。/backlog などの作り直し。控えの形に戻しても何も失わない）だけなら戻す。
確認待ちの印は、戻した控えを指しているときだけ消す。控えに manifest.json が無い・読めない（一覧を書く前に強制終了した）ときは戻さず、
控えと違うファイルを出す（控えから写し戻す。git checkout／restore で戻すとコミットしていない記録も消える。戻したら --migration-confirmed で印を消す）。
終了コード: 0 … 済み・移すものが無い・全部戻した / 3 … 戻すときに、移したあとで変わったファイルがあった（何も戻さない） /
            4 … 途中で止まった（索引を作り直せなかったときも） / 5 … 読めないファイルがある（何も変えない） /
            6 … 前の移行が確認待ち（何も変えない。送るか戻すかしてから流し直す） / 2 … 使い方の誤り・控えが見つからない・manifest が無い／読めない（何も戻さない）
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
sys.path.insert(0, str(HERE))
import cases_index  # noqa: E402
import docs_sync  # noqa: E402  送る範囲（TARGETS）を同じ定義で見る

DECISIONS = pathlib.Path("docs/decisions.md")
KNOWLEDGE = pathlib.Path("docs/knowledge")
EFFORT_LOG = pathlib.Path("docs/logs/effort-log.md")
EFFORT_KEPT = pathlib.Path("docs/logs/effort-log.migrated.md")
README = pathlib.Path("docs/knowledge/cases/_README.md")
README_TEMPLATE = pathlib.Path(".claude/templates/docs-scaffold/knowledge/cases/_README.md")
CASES = cases_index.CASES
INDEX = cases_index.INDEX
KEY = cases_index.KEY
# 課題キーの終わり（PLN-2ra88m3h の PLN-2・PLN-4_m-j1vT の PLN-4 のように、後ろに英数字・`_`・`-英数字` が続くものは当てない）
KEY_END = r"(?![0-9A-Za-z_]|-[0-9A-Za-z])"
# 課題キーらしい語（--check の知らせ用。プロジェクトキーが分かっているものだけを数える）
LOOSE_KEY = re.compile(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]*)-[A-Za-z0-9][A-Za-z0-9_-]*")
PENDING = pathlib.Path("docs/logs/_records-migration-pending.json")
KEEP_BACKUPS = 3
BACKUP_MIN_AGE_DAYS = 30
LAST_EFFORT_NOTE = ""  # 4. で effort-log.md をどうしたか（途中で止まったときも、残した先が出るように）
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
    parts = [r"(?:" + "|".join(re.escape(p) for p in sorted(prefixes, key=len, reverse=True)) + r")-\d+" + KEY_END]
    if alnum:
        parts.insert(0, "|".join(re.escape(k) + KEY_END for k in alnum))
    return re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(parts) + r")")


def tail_group(h: str) -> str | None:
    """見出しの末尾の括弧の中身（入れ子の括弧も1つとして数える）。末尾が括弧でなければ None。"""
    s = h.rstrip()
    if not s or s[-1] not in "）)":
        return None
    depth = 0
    for i in range(len(s) - 1, -1, -1):
        ch = s[i]
        if ch in "）)":
            depth += 1
        elif ch in "（(":
            depth -= 1
            if depth == 0:
                return s[i + 1:-1]
    return None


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
    tail = tail_group(h)
    if tail:
        for m in pat.finditer(tail):
            if m.group(0) not in out:
                out.append(m.group(0))
    return out


def unmatched_keys(keep: list, prefixes: set[str], pat) -> list[str]:
    """移さずに残すエントリの見出しにある、プロジェクトキーが分かっている課題キーらしい語（cases・索引・作業場の無い課題など）。"""
    out: list[str] = []
    for heading, _, _ in keep:
        # entry_keys が見る位置（先頭・末尾の括弧の中）だけ。途中で名前が出ただけの課題は、わざと移さないので数えない
        h = re.sub(r"^\d{4}-\d{2}-\d{2}\s*[:：]?\s*", "", heading.strip())
        found = [m for m in [LOOSE_KEY.match(h)] if m]
        tail = tail_group(h)
        if tail:
            found += list(LOOSE_KEY.finditer(tail))
        for m in found:
            tok = m.group(0)
            if m.group(1) in prefixes and tok not in out and not (pat and pat.fullmatch(tok)):
                out.append(tok)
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


def demote(body: list[str]) -> list[str]:
    """本文の `### ` 以下の見出しを1段下げる（移した記録の小節 `### decisions.md から移した記録:` の中に収め、小節の区切りに見えないように）。
    コードの枠（``` ・ ~~~）の中は変えない。"""
    out, fence = [], False
    for l in body:
        s = l.lstrip()
        if s.startswith(("```", "~~~")):
            fence = not fence
            out.append(l)
            continue
        out.append("#" + l if not fence and re.match(r"#{3,}\s", l) else l)
    return out


def moved_body(body: list[str]) -> list[str]:
    return trim(demote(body))


def block(heading: str, body: list[str]) -> list[str]:
    return ["", MOVED + heading] + moved_body(body)


def moved_blocks(lines: list[str]) -> list[tuple[str, list[str]]]:
    """cases の中の、移した記録の小節 [(見出し, 本文)]（見出しの「（同じ見出しの別の記録・…）」は外して比べる）。
    小節は、次の `## `・`### `（次の移した記録を含む）の前まで（本文の見出しは移すときに `#### ` 以下に下げてある）。"""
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
    if any(b == moved_body(body) for b in same):
        return text  # 同じ記録は足さない（2回目の実行・union で同じ本文が戻ってきた）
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


def new_case(key: str, heading: str, body: list[str], today: str, keys: list[str], index_fields: set[str] | None = None) -> str:
    """decisions.md の記録から cases を作る。index_fields（今の索引のその課題の行に値がある項目）は、ここでは書かない
    （手順3 が索引の値を全文で足す。decisions の本文から40字に切った値で先に埋めると、索引の値が入らなくなる）。"""
    index_fields = index_fields or set()
    date = re.search(r"\d{4}-\d{2}-\d{2}", heading)
    made = date.group(0) if date else today
    policy = field_from(body, ["採用方針", "判断", "対応方針"])
    lesson = field_from(body, ["再発防止策", "再発防止・注意点", "再発防止", "注意事項"])
    head = [f"# {key}: {title_of(heading, keys)}", "", f"生成日: {made} / 更新日: {made} / データソース: decisions.md から移した記録", "種別: -"]
    if policy and "採用方針" not in index_fields:
        head.append(f"採用方針: {short(policy, 40)}")
    if lesson and "教訓" not in index_fields:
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

# 古い雛形の effort-log の前書き（表の外の文でも、移すものが無いので数えない）
EFFORT_BOILERPLATE = {
    "課題対応ごとの工数を記録するファイル。`/backlog` コマンドが自動更新する。",
    "課題対応ごとの工数を記録するファイル。`/backlog` Phase 6（backlog-releaser）が自動追記する。",
    "見込み: sf-effort-estimator 算出値（単一値・信頼度は approach-plan.md 参照）",
    "実績: 完了後に後埋め（`/sf-memory` 保守履歴カテゴリ等でヒアリング）",
}


def effort_records(files: dict) -> tuple[dict, collections.Counter, list[str], list[str]]:
    """effort-log.md のすべての表から {課題キー: [見込み]}・移せない行の理由ごとの数・移せる行の課題キー・移せない行の課題キー（分かるもの）。

    表の見出し・区切りの行を除く**すべての行**を、移す（課題ID の欄が課題キーそのもので見込みが読める）か、移せない理由に数える。
    表の外の文（古い雛形の前書き・見出し・HTML のコメントを除く）も、移せない行に数える（1行でもあれば effort-log.md は消さずに残す）。
    """
    unread: collections.Counter = collections.Counter()
    unread_keys: list[str] = []
    if not EFFORT_LOG.exists():
        return {}, unread, [], unread_keys
    text, _ = cases_index.read_text(EFFORT_LOG)
    lines = text.splitlines()

    def note(reason: str, c: list[str] | None = None) -> None:
        unread[reason] += 1
        for x in c or []:
            for m in LOOSE_KEY.finditer(x):
                if m.group(0) not in unread_keys:
                    unread_keys.append(m.group(0))

    headers: list[list[str]] = []
    rows: list[tuple[list[str], list[str] | None]] = []
    in_comment = False
    cur = None
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if in_comment:
            if "-->" in s:
                in_comment = False
            i += 1
            continue
        if s.startswith("<!--"):
            if "-->" not in s:
                in_comment = True
            i += 1
            continue
        if not s.startswith("|"):
            if s and not s.startswith("#") and s != "---" and s not in EFFORT_BOILERPLATE:
                note("表の外の文")
            i += 1
            continue
        c = cases_index.cells(s)
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if nxt.startswith("|") and cases_index._is_sep(nxt) and not cases_index._is_sep(s):
            # 見出しの行（「課題ID」の無い表は、見出しとして覚えるが、その表の行は移さない）
            cur = c
            headers.append(c)
            i += 2
            continue
        if cases_index._is_sep(s) or "課題ID" in c:
            i += 1
            continue  # union で重なった見出し・区切り
        rows.append((c, cur))
        i += 1
    out: dict[str, list[str]] = {}
    for c, head in rows:
        cand = [head] if head and len(head) == len(c) else [h for h in headers if len(h) == len(c) and "課題ID" in h]
        if not cand:
            note("列の数が見出しと違う", c)
            continue
        h = cand[0]
        if "課題ID" not in h:
            note("課題ID の列が無い表の行", c)
            continue
        ki = h.index("課題ID")
        if not KEY.fullmatch(c[ki]):
            note("課題ID の欄が課題キーでない", c)
            continue
        ei = next((j for j, x in enumerate(h) if x.startswith("見込み")), None)
        if ei is None:
            note("見込みの列が無い", c)
            continue
        v = c[ei].strip()
        if v in ("", "-"):
            continue  # 見込みが空（移すものが無い）
        out.setdefault(c[ki], []).append(v)
    ok = []
    for key, vals in out.items():
        if len(vals) > 1:
            unread["同じ課題の行が2つ以上"] += len(vals)
            unread_keys.append(key)
        elif key not in files:
            unread["cases が無い"] += 1
            unread_keys.append(key)
        elif re.search(r"[（(]", vals[0]):
            # 「0.5h（実装分）」のような注記つきの値は、課題全体の見込みでないことがある（実績全体と比べると当たり具合がずれる）
            unread["注記つきの値"] += 1
            unread_keys.append(key)
        elif not cases_index.estimate(vals[0]):
            unread["値が読めない"] += 1
            unread_keys.append(key)
        else:
            raw = case_estimate_text(files[key])
            if raw not in ("", "-") and case_estimate(files[key]) != cases_index.estimate(vals[0]):
                # cases に別の見込みが既にある（ほかのメンバーが先に移したもの・「未定」のように数として読めない値も）。
                # 値がある項目は変えない（set --only-missing）ので、黙って捨てずに残す
                unread["cases に別の見込みがある"] += 1
                unread_keys.append(key)
            else:
                ok.append(key)
    return out, unread, ok, unread_keys


def case_estimate_text(path: pathlib.Path) -> str:
    """cases の見出し部分の見込み工数の生の値（無い・読めなければ ""）。"""
    try:
        text, _ = cases_index.read_text(path)
    except cases_index.Unreadable:
        return ""
    return (cases_index.parse_fields(text.splitlines()).get("見込み工数") or "").strip()


def case_estimate(path: pathlib.Path) -> float | None:
    """cases の見出し部分の見込み工数（数）。無い・読めなければ None。"""
    try:
        text, _ = cases_index.read_text(path)
    except cases_index.Unreadable:
        return None
    return cases_index.estimate(cases_index.parse_fields(text.splitlines()).get("見込み工数"))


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


def kept_names(base: pathlib.Path) -> set[str]:
    """effort-log.migrated*.md の名前（前の回に残したものも）。"""
    return {p.name for p in base.glob("effort-log.migrated*.md")} if base.is_dir() else set()


def next_kept_path() -> pathlib.Path:
    """移せない行がある effort-log.md を残す先。前の回に残したもの（effort-log.migrated.md）は上書きせず、-2・-3 を付ける。"""
    p, n = EFFORT_KEPT, 2
    while p.exists():
        p = EFFORT_KEPT.with_name(f"effort-log.migrated-{n}.md")
        n += 1
    return p


def tracked_paths(backup: pathlib.Path) -> dict[str, pathlib.Path]:
    """作業ツリーのパス → 控えのパス（移行が触りうるもの全部）。"""
    m = {DECISIONS.as_posix(): backup / "decisions.md",
         EFFORT_LOG.as_posix(): backup / "effort-log.md"}
    for name in kept_names(EFFORT_LOG.parent) | kept_names(backup) | {EFFORT_KEPT.name}:
        m[(EFFORT_LOG.parent / name).as_posix()] = backup / name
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
    # 一時ファイルに書いてから置き換える（書いている途中で止まっても、途中まで書けた manifest が残らないように）
    tmp = backup / "manifest.json.tmp"
    tmp.write_text(json.dumps({"files": files}, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(backup / "manifest.json")


def pending_backup() -> str | None:
    """確認待ちの印が指す控え（印が無ければ None。印が読めなければ ""）。"""
    if not PENDING.exists():
        return None
    try:
        return str(json.loads(PENDING.read_text(encoding="utf-8"))["backup"])
    except (ValueError, KeyError, TypeError, OSError):
        return ""


def same_path(a: str, b: pathlib.Path) -> bool:
    try:
        return pathlib.Path(a).resolve() == b.resolve()
    except OSError:
        return False


def index_regenerable_only(backup: pathlib.Path) -> bool:
    """今の索引にあって控えの索引に無いものが、cases から作った行（目印のある行で、その課題の cases が今もあるもの＝build が捨てる行と同じ判定）だけか。
    それなら控えの形に戻しても何も失わない（cases は残り、次の移行で索引に載る）。目印があっても cases の無い課題の行（行を写して直したもの）は失うので戻さない。"""
    try:
        cur = cases_index.parse_index(INDEX)
        bk = cases_index.parse_index(backup / "knowledge" / INDEX.name)
    except cases_index.Unreadable:
        return False
    files = cases_index.case_files()
    bk_lines = {line.strip() for _, line in bk["rows"]}

    def regenerable(c: list[str]) -> bool:
        return cases_index.is_generated(c) and len(c) > 1 and c[1] in files

    if any(not regenerable(c) and line.strip() not in bk_lines for c, line in cur["rows"]):
        return False
    bk_text = {t.strip() for t in bk["text"]}
    return all(not t.strip() or t.strip() in bk_text for t in cur["text"])


def read_manifest(backup: pathlib.Path) -> dict | None:
    """控えの manifest.json（変えたファイルの一覧）。無い・読めない（途中で切れた）ときは None（無いのと同じに扱う）。"""
    mf = backup / "manifest.json"
    if not mf.exists():
        return None
    try:
        files = json.loads(mf.read_text(encoding="utf-8"))["files"]
    except (ValueError, KeyError, TypeError, OSError):
        return None
    return files if isinstance(files, dict) else None


def restore(backup: pathlib.Path) -> int:
    if not backup.is_dir():
        print(f"[migrate_records] 控えが見つかりません（{backup.as_posix()}）。控えは docs/logs/_records-backup-{{日時}}/ です"
              "（確認待ちの印が指す控えは python scripts/python/docs-sync/migrate_records.py --check の migration_pending の行に出ます）")
        return 2
    files = read_manifest(backup)
    if files is None:
        # 一覧を書く前に強制終了した移行（または一覧が途中で切れた）。移行が変えたものと、そのあとに変わったものを見分けられないので戻さない。
        # 代わりに、控えと違うファイルを出す（手で戻すときに見る。git checkout／restore で戻すと、コミットしていない記録まで消える）
        diffs = []
        for cur, bk in sorted(tracked_paths(backup).items()):
            before, now = sha(bk), sha(pathlib.Path(cur))
            if before != now:
                diffs.append((cur, "控えに無い（移行が作ったか、そのあとに足したもの）" if before is None else "今は無い" if now is None else "中身が違う"))
        print(f"[migrate_records] 控えに manifest.json が無い（または読めない）ので戻しません（{backup.as_posix()}。変えたファイルの一覧を書く前に強制終了した移行）")
        print(f"[migrate_records] 控えと違うファイル {len(diffs)} 件:")
        for cur, why in diffs[:30]:
            print(f"  differs: {cur}（{why}）")
        print("[migrate_records] 手で戻すなら: 上のファイルを控え（decisions.md・knowledge/・effort-log.md）から写し戻し、控えに無いものは移行が作ったものなら消す。"
              "git checkout／git restore では戻さない（コミットしていない記録も消える）。"
              "戻したら python scripts/python/docs-sync/docs_sync.py --migration-confirmed \"記録の形の移行\" で印を消す（送るものは移す前と同じ）。"
              "そのままでよければ、同じコマンドで送る")
        return 2
    paths = tracked_paths(backup)
    # 全部戻すか、何も戻さないか（一部だけ戻すと、移した記録が decisions.md からも cases からも消える）
    changed = [cur for cur, h in sorted(files.items()) if sha(pathlib.Path(cur)) not in (h["before"], h["after"])]
    index_note = ""
    if changed == [INDEX.as_posix()] and index_regenerable_only(backup):
        # 索引は作り直せるファイル。/backlog などが cases から作り直しただけなら、控えの形に戻しても何も失わない
        changed = []
        index_note = "。索引は移したあとに作り直されていましたが、違いは cases から作った行だけだったので控えの形に戻しました（移したあとに足した cases はそのまま。次に移行を流すと索引に載ります）"
    if changed:
        print(f"[migrate_records] 移したあとに変わったファイルが {len(changed)} 件あるので、何も戻しませんでした（一部だけ戻すと記録が消えるため）")
        for c in changed[:20]:
            print(f"  changed: {c}")
        print("[migrate_records] 戻すなら、変わった所を控えと見比べて手で直してください（控え: " + backup.as_posix() + "）。"
              "送ってよければ python scripts/python/docs-sync/docs_sync.py --migration-confirmed \"記録の形の移行\"")
        return 3
    done, skipped = 0, 0
    for cur, h in sorted(files.items()):
        p = pathlib.Path(cur)
        if sha(p) == h["before"]:
            skipped += 1
            continue
        if h["before"] is None:
            p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(paths[cur], p)
        done += 1
    pend = pending_backup()
    left = ""
    if pend is not None:
        if same_path(pend, backup):
            PENDING.unlink()
        else:
            # 別の控えの確認待ち（またはその印が読めない）。その移行はまだ確かめていないので、印を残す（消すと確かめないまま送られる）
            left = f"。確認待ちの移行（控え: {pend or PENDING.as_posix() + ' が読めません'}）は残っています（送るか戻すかは、その控えで）"
    print(f"[migrate_records] 戻した {done} 件・すでに元のまま {skipped} 件（この控え {backup.name} を取る前の形に戻りました）{index_note}{left}")
    return 0


# ---------------------------------------------------------------- 移す

def run_cases_index(cmd: list[str], values: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE.parent / "effort" / "cases_index.py")] + cmd,
                          input=json.dumps(values, ensure_ascii=False) if values is not None else None,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def run_set(values: dict, only_missing: bool = True) -> int:
    """cases の見出し部分に値を書く。戻り値は書き換えた cases の数（set の written:。値が既にあって変えなかったものは数えない）。"""
    if not values:
        return 0
    p = run_cases_index(["set"] + (["--only-missing"] if only_missing else []), values)
    if p.returncode != 0:
        raise RuntimeError(p.stdout + p.stderr)
    m = re.search(r"^written:\s*(\d+)", p.stdout, re.M)
    return int(m.group(1)) if m else 0


def index_values() -> dict[str, dict]:
    """今の索引の、課題ごとの最初の行（cases から作った行を除く）の値 {課題キー: {項目: 値}}。工数は `2.5h` の形にそろえる。
    今の形の索引（印のあるもの）では、cases がまだ無い課題の行だけ（cases のある課題の目印の無い行は、cases と値が違うから
    残した行＝別の回の値なので、cases に足さない）。"""
    idx = cases_index.parse_index(INDEX)
    have = set(cases_index.case_files()) if idx["generated"] else set()
    values: dict[str, dict] = {}
    for c, _ in idx["rows"]:
        if len(c) < 2 or not KEY.fullmatch(c[1]) or c[1] in values or c[1] in have or cases_index.is_generated(c):
            continue
        v = dict(cases_index.old_values(c))
        if "実績工数" in v:
            hv = v["実績工数"]
            if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", hv):
                v["実績工数"] = hv + "h"
            elif not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?h", hv):
                del v["実績工数"]
        values[c[1]] = v
    return values


def mark_pending(backup: pathlib.Path, stamp: str) -> None:
    """確かめるまで docs_sync.py が送らないための印を置く（控えを取った直後、何かを変える前に置く。強制終了しても確かめないまま送られないように）。"""
    PENDING.write_text(json.dumps({"backup": backup.as_posix(), "at": stamp}, ensure_ascii=False), encoding="utf-8")


def finish(backup: pathlib.Path, stamp: str) -> list[str]:
    """変えたファイルの一覧（manifest.json）を控えに書く。docs_sync.py が送る範囲のファイルが変わっていれば確認待ちの印を残し（無ければ置き）、
    送る範囲が何も変わらなければ（effort-log.md だけ・何も変わらない）印を外す（ふだんの記録が送られなくならないように）。
    戻り値は、送る範囲の変わったファイル。"""
    write_manifest(backup)
    files = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))["files"]
    scoped = sorted(f for f in files if docs_sync.in_scope(f))
    if scoped:
        mark_pending(backup, stamp)
    else:
        pend = pending_backup()
        if pend is not None and (not pend or same_path(pend, backup)):
            PENDING.unlink()
    return scoped


def report_end(backup: pathlib.Path, scoped: list[str], kept_note: str = "") -> None:
    """終わりの案内。最後の行は必ず「戻すとき」（upgrade.md は最後の行の --restore を使う）。
    kept_note は、effort-log.md の移せなかった行の案内（確認待ちにしないときも、この1行で伝わるように添える）。"""
    removed = prune_backups(backup)
    if removed:
        print(f"[migrate_records] 古い控えを片付けた {len(removed)} 件（新しい {KEEP_BACKUPS} つと {BACKUP_MIN_AGE_DAYS} 日たっていないものは残す）")
    if scoped:
        print('[migrate_records] 確かめてから送ってください: python scripts/python/docs-sync/docs_sync.py --migration-confirmed "記録の形の移行"'
              "（それまで docs_sync は送りません）")
    else:
        print("[migrate_records] Git に送る記録は変わっていないので、確認待ちにはしていません（ふだんの docs_sync がそのまま送ります）" + kept_note)
    print(f"[migrate_records] 戻すとき: python scripts/python/docs-sync/migrate_records.py --restore {backup.as_posix()}")


def migrate(pat, reasons: list[str], backup: pathlib.Path, prefixes: set[str], stamp: str) -> int:
    global LAST_EFFORT_NOTE
    today = datetime.date.today().isoformat()
    moves, keep, segs = plan(pat)
    idx_values = index_values()  # 3. で使う値を、2. で cases を作る前に読む（作った cases の値が索引の値を上書きしないように）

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
                    path.write_bytes(new_case(key, heading, body, today, keys, set(idx_values.get(key, {}))).encode("utf-8"))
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

    # 3. 索引の行の値を cases の見出し部分へ（値がある項目は変えない。2. で作った cases は、索引に値のある項目を空けてある）
    files = cases_index.case_files()
    values = {k: v for k, v in idx_values.items() if k in files and v}
    run_set(values)

    # 4. effort-log の見込み工数を cases へ（足した数は set が書き換えた数。cases に同じ見込みが既にあった行は数えない）
    effort, unread, ok, unread_keys = effort_records(files)
    added = run_set({k: {"見込み工数": estimate_text(effort[k][0])} for k in ok})
    effort_note, kept_note = "なし", ""
    if EFFORT_LOG.exists():
        if unread:
            kept = next_kept_path()
            EFFORT_LOG.replace(kept)
            effort_note = (f"見込み工数を足した {added} 件・移せなかった行 {sum(unread.values())} 件（"
                           + "・".join(f"{k} {v}" for k, v in unread.items())
                           + f"）→ 消さずに {kept.as_posix()} に名前を変えて残した"
                           + (f"（課題: {' '.join(unread_keys[:20])}）" if unread_keys else ""))
            kept_note = (f"。effort-log.md の移せなかった行 {sum(unread.values())} 件は {kept.as_posix()} に残した"
                         "（要るものだけ cases_index.py set で cases の「見込み工数」に書く）")
        else:
            EFFORT_LOG.unlink()
            effort_note = f"見込み工数を足した {added} 件・全部移せたので effort-log.md は消した"
    LAST_EFFORT_NOTE = effort_note if effort_note != "なし" else ""

    # 5. cases/_README.md
    readme = "そのまま"
    if readme_old():
        shutil.copy2(README_TEMPLATE, README)
        readme = "テンプレートの雛形に置き換えた"

    # 6. 索引を作り直す（移す前の形の索引を今の形に変えるのは、ここだけ）
    b = run_cases_index(["build", "--convert"])

    print(f"[migrate_records] 控え: {backup.as_posix()}")
    print(f"[migrate_records] decisions.md: 移したエントリ {len(moves)} 件（残した {len(keep)} 件）・cases に足した {len(set(appended))} 件・作った cases {len(created)} 件")
    left = unmatched_keys(keep, prefixes, pat)
    if left:
        print(f"[migrate_records] 課題キーらしいのに移さなかったエントリ {len(left)} 件（その課題の cases・索引の行・作業場が無い。"
              f"移すなら cases を作ってからもう一度流す。そのままなら decisions.md に残る）: {' '.join(left[:20])}")
    print(f"[migrate_records] 索引の値を cases の見出し部分に足した課題 {len(values)} 件")
    print(f"[migrate_records] effort-log.md: {effort_note}")
    if unread:
        print("[migrate_records] 移せなかった見込みは、要るものだけ python scripts/python/effort/cases_index.py set で cases の「見込み工数」に書く"
              "（残したファイルは控え。読む処理は無く、Git にも入らない）")
    print(f"[migrate_records] cases/_README.md: {readme}")
    build_failed = b.returncode != 0
    if build_failed:
        print(f"[migrate_records] [WARN] 索引を作り直せませんでした（{(b.stdout + b.stderr).strip()[:300]}）。索引は元のまま")
    else:
        print("[migrate_records] 索引: " + " / ".join(l for l in b.stdout.splitlines() if l.startswith(("index:", "rows:", "kept_text_lines:", "unreadable:"))))
    st = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--short", "--", "docs"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    ds = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--stat", "--", "docs"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if st.returncode == 0:
        print("[migrate_records] 変わったファイル（git status --short -- docs）:")
        print(st.stdout.rstrip() or "  なし")
        print(ds.stdout.rstrip())
    report_end(backup, finish(backup, stamp), kept_note)
    return 4 if build_failed else 0


def preflight() -> list[str]:
    """移行が読むファイルのうち、読めない（UTF-8・UTF-16 でない）もの。1つでもあれば、何も変えずに止める。"""
    bad = []
    paths = [DECISIONS, INDEX, cases_index.ARCHIVE, EFFORT_LOG, README]
    if CASES.is_dir():
        paths += sorted(p for p in CASES.glob("*.md"))
    for p in paths:
        if not p.exists():
            continue
        try:
            cases_index.read_text(p)
        except cases_index.Unreadable:
            bad.append(p.as_posix())
    return bad


def prune_backups(current: pathlib.Path) -> list[str]:
    """古い控え（docs/logs/_records-backup-*）を片付ける。新しい3つと、30日たっていないもの・今の控え・確認待ちの控えは残す。"""
    logs = pathlib.Path("docs/logs")
    keep = {current.resolve()}
    if PENDING.exists():
        try:
            keep.add(pathlib.Path(json.loads(PENDING.read_text(encoding="utf-8"))["backup"]).resolve())
        except (ValueError, KeyError, OSError):
            return []  # 確認待ちの印が読めないときは何も消さない
    dirs = sorted((p for p in logs.glob("_records-backup-*") if p.is_dir()), key=lambda p: p.name, reverse=True)
    limit = datetime.datetime.now().timestamp() - BACKUP_MIN_AGE_DAYS * 86400
    removed = []
    for p in dirs[KEEP_BACKUPS:]:
        if p.resolve() in keep or p.stat().st_mtime > limit:
            continue
        shutil.rmtree(p)
        if not p.exists():
            removed.append(p.name)
    return removed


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
    bad = preflight()
    if bad:
        if args.check:
            print(f"needed: unknown (unreadable: {' '.join(bad[:10])})")
        else:
            print(f"[migrate_records] 読めないファイルがあります（{' '.join(bad[:10])}）。何も変えていません。UTF-8 で保存し直してから実行してください")
        return 5
    try:
        known = known_keys()
        prefixes = {k.rsplit("-", 1)[0] for k in known}
        pat = key_pattern(prefixes, known)
        reasons = needs(pat)
    except cases_index.Unreadable as e:
        if args.check:
            print(f"needed: unknown (unreadable: {e})")
        else:
            print(f"[migrate_records] 読めないファイルがあります（{e}）。UTF-8 で保存し直してから実行してください")
        return 5
    if args.check:
        # 知らせの行は先に出し、最後の行は必ず needed:（upgrade.sh・docs_sync は最後の行を読む）
        left = unmatched_keys(plan(pat)[1], prefixes, pat)
        if left:
            print(f"notice: decisions_unmatched {len(left)} ({' '.join(left[:20])})")
        pend = pending_backup()
        if pend is not None:
            print(f"notice: migration_pending (控え: {pend or PENDING.as_posix() + ' が読めません'}。差分を確かめて"
                  " python scripts/python/docs-sync/docs_sync.py --migration-confirmed \"記録の形の移行\" で送る"
                  f" / python scripts/python/docs-sync/migrate_records.py --restore {pend or '{控え}'} で戻す)")
        print(f"needed: {'yes' if reasons else 'no'}" + (f" ({', '.join(reasons)})" if reasons else ""))
        return 0
    pend = pending_backup()
    if pend is not None and not args.dry_run:
        # 前の移行をまだ確かめていない。新しく移すと印が新しい控えに替わり、前の回の分が確かめないまま送られうるので、始めない
        # （終了コードは「途中で止まった」の 4 と分けて 6。読み違えて次の手順に進み、前の回の分を確かめないまま送らないように）
        print(f"[migrate_records] 前の移行が確認待ちです（控え: {pend or PENDING.as_posix() + ' が読めません'}）。何も変えていません。"
              "差分（git status --short -- docs・git diff --stat -- docs。コミット済みなら git diff --stat '@{u}...HEAD' -- docs）を確かめて送るか戻すかしてから、流し直してください")
        print('[migrate_records] 送るとき: python scripts/python/docs-sync/docs_sync.py --migration-confirmed "記録の形の移行"')
        print(f"[migrate_records] 戻すとき: python scripts/python/docs-sync/migrate_records.py --restore {pend or '{控え}'}")
        return 6
    if not reasons:
        print("[migrate_records] 移すものはありません（移行済み）")
        return 0
    if pat is None:
        print("[migrate_records] 課題キーの手がかり（cases・索引・docs/logs の課題のフォルダ）が無いので、decisions.md のエントリは移しません")

    if args.dry_run:
        moves, keep, _ = plan(pat)
        files = cases_index.case_files()
        to_create = sorted({k for _, _, ks in moves for k in ks if k not in files})
        _, unread, ok, _ = effort_records(files)
        would = [k for k in ok if case_estimate_text(files[k]) in ("", "-")]  # 本番の「足した」と同じ数え方（cases に同じ見込みが既にある行は書かない）
        print(f"[migrate_records] dry-run: 移す decisions のエントリ {len(moves)} 件（残す {len(keep)} 件）・作る cases {len(to_create)} 件"
              f"・effort-log の見込みを足す {len(would)} 件（cases に同じ見込みが既にある {len(ok) - len(would)} 件は書かない・移せない行 {sum(unread.values())} 件）・理由 {', '.join(reasons)}")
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
    for name in kept_names(EFFORT_LOG.parent):
        shutil.copy2(EFFORT_LOG.parent / name, backup / name)
    # 何かを変える前に印を置く（強制終了で途中のまま止まっても、ふだんの docs_sync が確かめないまま送らない。送る範囲が変わらなければ finish が外す）
    mark_pending(backup, stamp)
    try:
        return migrate(pat, reasons, backup, prefixes, stamp)
    except (Exception, KeyboardInterrupt) as e:  # noqa: BLE001 — 何で止まっても（Ctrl+C でも）、一覧を書いて控えと戻し方を出す
        print(f"[migrate_records] 途中で止まりました（{type(e).__name__}: {str(e)[:300]}）")
        if LAST_EFFORT_NOTE:
            print(f"[migrate_records] effort-log.md: {LAST_EFFORT_NOTE}")  # 止まる前に effort-log.md を動かしていれば、その行き先
        try:
            scoped = finish(backup, stamp)
        except Exception:  # noqa: BLE001 — 一覧を書けなくても、確かめるまで送らない側に倒す
            mark_pending(backup, stamp)
            scoped = ["?"]
        report_end(backup, scoped)
        return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv))
