"""
cases_index.py — 課題のファイル（docs/knowledge/cases/{課題キー}.md）の見出し部分を読み書きし、索引（docs/knowledge/case-index.md）を作る。
索引は cases から作るもので、人もエージェントも直接書かない（cases-format.md §見出し部分）。LLM が表を書き直すと日本語や列が崩れるため、
見出し部分の値の書き込みと索引の作り直しは、このスクリプトだけが機械的に行う。

使い方（プロジェクトのルートで）:
    # 索引を作り直す（cases の見出し部分から。cases の無い古い行・archive に移した課題の扱いは下）
    python scripts/python/effort/cases_index.py build [--dry-run]

    # 見出し部分の値を書く。標準入力は {課題キー: {項目: 値}} の JSON。--only-missing なら、既に値がある項目は変えない
    python scripts/python/effort/cases_index.py set [--only-missing] <<'EOF'
    {"GF-123": {"実績工数": "2.5h", "作業の型": "既存の一部を少し変える"}}
    EOF

    # 見積の当たり具合（sf-analyst-cat6 Step 7.5）。標準入力は {課題キー: 実績の時間} の JSON（Backlog の actualHours）
    python scripts/python/effort/cases_index.py accuracy <<'EOF'
    {"GF-123": 2.5, "GF-124": 7}
    EOF

見出し部分（タイトル行の下から最初の `## ` の前まで）の書き方（cases-format.md §見出し部分 が正本）:
    1行に1項目（`項目: 値`）。短い項目（生成日・更新日・データソース・種別・作業の型・見込み工数・実績工数）は
    ` / ` で区切って1行に並べてもよい（全角の `／`・空白なしの `/` も区切りとして読む。区切るのは、次に短い項目の名前と `:` が続くときだけ）。
    行頭の `- `・行末の空白は無視する。古い形の表（`| 項目 | 内容 |` の2列）も読む（`関連用語` は 用語、`対象コンポーネント` は 対象 として）

build の作り方:
    - 今の索引は、ファイルの中のすべての表を読む（最初の表だけではない）。「課題ID」の見出しを持つ表と、見出しの無い表のうち
      2列目が課題キーの行を、索引の行として扱う。ほかの表・本文（注記・機能領域別の節など）は、表の下の
      「移す前の索引にあった文」にそのまま残す（古い雛形の決まり文句・HTML のコメントは残さない）
    - cases のある課題: 見出し部分の値で1行を作る。見出し部分に無い項目は、今の索引の同じ課題の行の値を使う
      （移行の前のファイル。12列・11列の行は列の位置で、旧8列の行〔日付・課題ID・種別・症状・対象・方針・関連用語・工数〕はその並びで）。
      日付の列は、今の索引に行があればその日付（最初に載った日。変えない）、無ければ 更新日（無ければ 生成日）
    - cases の無い課題の行（cases ができる前の行）: そのまま残す。同じ課題の行が2つ以上あれば、中身の違う行はすべて残す（同じ行は1つ）
    - docs/knowledge/archive/case-index-archive.md にある課題（ファイルの中のどの表の行でも）: 載せない（手でアーカイブした課題を戻さない）
    - 日付の新しい順。中身が同じなら書き込まない。行が 200 を超えたら知らせの1行を出す
    - 書く前の確かめ: 今の索引にある課題キーがすべて新しい表か archive にあり、残すべき文がすべて新しいファイルにあることを確かめる。
      欠けていれば書かずに終了コード 3（何も消さない）
    - 読めない cases（UTF-8・UTF-16 以外）は飛ばして名前を出す（ほかの課題の作り直しは続ける。その課題の古い行があれば残す）
改行コード（CRLF/LF）は今の索引に合わせる。日本語は表示しない（Windows のコンソールで化けるため。課題キーと件数だけ出す）。
"""
import argparse
import json
import pathlib
import re
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from similar_cases import cells  # noqa: E402

INDEX = pathlib.Path("docs/knowledge/case-index.md")
CASES = pathlib.Path("docs/knowledge/cases")
ARCHIVE = pathlib.Path("docs/knowledge/archive/case-index-archive.md")
LIMIT = 200

# 課題キー: 数字の番号（GF-123）か、小文字か数字を含む英数字（AiInside の PLN-2ra88m3h）。GF-XXX のような雛形の書き方は当てない
KEY = re.compile(r"[A-Z][A-Z0-9_]*-(?:\d+|(?=[A-Za-z0-9]*[a-z0-9])[A-Za-z0-9]+)")

MARKER = "<!-- scripts/python/effort/cases_index.py build が cases から作る。手で直さない（直すのは cases の見出し部分） -->"
KEPT_MARKER = "<!-- cases_index.py: 下は移す前の索引にあった表の外の文（そのまま残す。課題の行は上の表へ移した） -->"
KEPT_HEADING = "## 移す前の索引にあった文"
PREAMBLE = [
    "# 対応事例インデックス",
    "",
    "症状 × 対象 × 採用方針 の1行索引。中身の正本は `docs/knowledge/cases/{課題キー}.md`（1課題1ファイル）で、この表はその見出し部分から作る。",
    "cases の無い古い行（cases ができる前の行）はそのまま残る。",
    MARKER,
    "",
]
HEADER = ("| 日付 | 課題ID | 種別 | 症状/要件（60字） | 根本原因（60字） | 採用方針（40字） | 教訓（40字） "
          "| 対象コンポーネント | 関連用語 | 工数(h) | 詳細 | 作業の型 |")
SEPARATOR = "|" + "---|" * 12
# 古い雛形の決まり文句（今の決まりと食い違うので、移す前の文として残さない）
BOILERPLATE = {
    "# 対応事例インデックス",
    "症状 × 対象オブジェクト・コンポーネント × 採用方針 の1行索引。",
    "`docs/decisions.md` の完全な記録に対する高速検索用。",
    "---",
    PREAMBLE[2],
    PREAMBLE[3],
    KEPT_HEADING,
}
BOILERPLATE_RE = re.compile(r"^\*\*更新\*\*\s*[:：].*(自動追記|自動で追記)")

# 見出し部分の項目。LONG は1行に1つ（値に ` / ` を含んでよい）、SHORT は ` / ` で並べてよい
LONG = ["症状", "根本原因", "採用方針", "教訓", "対象", "用語"]
SHORT = ["生成日", "更新日", "データソース", "種別", "作業の型", "見込み工数", "実績工数"]
FIELDS = SHORT + LONG
ALIASES = {"関連用語": "用語", "対象コンポーネント": "対象", "症状/要件": "症状", "症状・要件": "症状"}
SHORT_SPLIT = re.compile(r"\s*[／/]\s*(?=(?:" + "|".join(SHORT) + r")\s*[:：])")
# 索引の列（12列）と見出し部分の項目の対応。None は項目から作らない列
COLUMNS = [None, None, "種別", "症状", "根本原因", "採用方針", "教訓", "対象", "用語", "実績工数", None, "作業の型"]
# 旧8列（similar_cases.py の定義: 日付・課題ID・種別・症状・対象・方針・関連用語・工数）
OLD8 = {2: "種別", 3: "症状", 4: "対象", 5: "採用方針", 6: "用語", 7: "実績工数"}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
SEP_CELL = re.compile(r":?-{2,}:?")


class Unreadable(Exception):
    pass


def read_text(path):
    """UTF-8（BOM 付きも）と UTF-16（BOM 付き）を読む。ほかは Unreadable。"""
    raw = path.read_bytes()
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        else:
            text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise Unreadable(f"{path.as_posix()} は UTF-8 ではありません") from e
    eol = "\r\n" if "\r\n" in text else "\n"
    return text, eol


def header_bounds(lines):
    """タイトル行の次の行から、最初の `## ` の前まで（行番号の範囲）。"""
    start = next((i + 1 for i, l in enumerate(lines) if l.startswith("# ")), 0)
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    return start, end


def norm(line):
    s = line.strip()
    return s[2:].strip() if s.startswith("- ") else s


def field_name(name):
    name = name.strip().replace("**", "")
    name = ALIASES.get(name, name)
    return name if name in FIELDS else None


def split_short(s):
    return SHORT_SPLIT.split(s)


def parse_fields(lines):
    start, end = header_bounds(lines)
    out = {}
    for line in lines[start:end]:
        s = norm(line)
        if not s:
            continue
        if s.startswith("|"):
            c = cells(s)
            if len(c) == 2 and field_name(c[0]) and not SEP_CELL.fullmatch(c[1] or ""):
                out.setdefault(field_name(c[0]), c[1].strip())
            continue
        long_key = next((k for k in LONG if re.match(rf"{k}\s*[:：]", s)), None)
        if long_key:
            out.setdefault(long_key, re.split(r"[:：]", s, maxsplit=1)[1].strip())
            continue
        for part in split_short(s):
            m = re.match(r"\s*([^:：]+?)\s*[:：]\s*(.*)$", part)
            if m and m.group(1) in FIELDS:
                out.setdefault(m.group(1), m.group(2).strip())
    return out


def case_files(unreadable=None):
    """{課題キー: パス}。読めないファイルは unreadable（list）に名前を足して飛ばす。"""
    if not CASES.is_dir():
        return {}
    found = {}
    for p in sorted(CASES.glob("*.md")):
        if p.name.startswith("_"):
            continue
        if KEY.fullmatch(p.stem):
            found[p.stem] = p
            continue
        try:
            text, _ = read_text(p)
        except Unreadable:
            if unreadable is not None:
                unreadable.append(p.name)
            continue
        m = re.match(r"#\s+(" + KEY.pattern + r")\s*[:：]", text.lstrip())
        if m:
            found.setdefault(m.group(1), p)
    return found


def _is_sep(line):
    c = cells(line)
    return bool(c) and all(SEP_CELL.fullmatch(x or "") for x in c)


def parse_index(path):
    """索引（や archive）を読む。

    戻り値 dict:
      rows:   [(cells, line)]  索引の行（「課題ID」の見出しを持つ表の行と、見出しの無い表のうち2列目が課題キーの行。ファイルの順）
      keys:   rows のうち2列目が課題キーのものの課題キー（集合）
      text:   表の外の文と、索引でない表（行ごと。HTML のコメント・古い雛形の決まり文句は除く）
      all_keys: ファイルの中のどの表の行でも、2列目が課題キーのもの（archive 用）
    """
    out = {"rows": [], "keys": set(), "text": [], "all_keys": set(), "exists": path.exists(), "generated": False}
    if not path.exists():
        return out
    text, _ = read_text(path)
    out["generated"] = MARKER in text
    lines = text.splitlines()
    in_comment = False
    i = 0
    kept = []
    while i < len(lines):
        line = lines[i]
        s = line.strip()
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
            if s in BOILERPLATE or BOILERPLATE_RE.match(s):
                i += 1
                continue
            kept.append(line.rstrip())
            i += 1
            continue
        # 表のかたまり
        block = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            block.append(lines[i].rstrip())
            i += 1
        has_header = len(block) >= 2 and _is_sep(block[1])
        for b in block:
            c = cells(b)
            if len(c) > 1 and KEY.fullmatch(c[1]):
                out["all_keys"].add(c[1])
        if has_header and "課題ID" in cells(block[0]):
            for b in block[2:]:
                c = cells(b)
                if _is_sep(b) or "課題ID" in c:
                    continue  # union で重なった見出し・区切りの行（11列・12列など列の数に関係なく、行として扱わない）
                out["rows"].append((c, b))
            continue
        if not has_header:
            key_rows = [b for b in block if len(cells(b)) > 1 and KEY.fullmatch(cells(b)[1])]
            if key_rows:
                for b in block:
                    c = cells(b)
                    if len(c) > 1 and KEY.fullmatch(c[1]):
                        out["rows"].append((c, b))
                    elif not _is_sep(b) and "課題ID" not in c:
                        kept.append(b)
                continue
        kept.extend(block)
    out["keys"] = {c[1] for c, _ in out["rows"] if len(c) > 1 and KEY.fullmatch(c[1])}
    # 前後の空行と、続く空行を詰める
    collapsed = []
    for line in kept:
        if not line.strip() and (not collapsed or not collapsed[-1].strip()):
            continue
        collapsed.append(line)
    while collapsed and not collapsed[-1].strip():
        collapsed.pop()
    out["text"] = collapsed
    return out


def table_rows(path):
    """索引の行 [(cells, line)]（parse_index の rows。互換のため残す）。"""
    return parse_index(path)["rows"]


def cell(value):
    v = (value or "").replace("\r", " ").replace("\n", " ").replace("|", "｜").strip()
    return v or "-"


def hours(value):
    v = (value or "").strip()
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*h?", v)
    return m.group(1) if m else (v or "-")


def old_values(c):
    """古い索引の行のセルから {項目: 値}。12列・11列は列の位置、旧8列はその並び。ほかの形は値を使わない。"""
    if len(c) >= 11:
        return {f: c[i] for i, f in enumerate(COLUMNS) if f and i < len(c) and c[i] not in ("", "-")}
    if len(c) == 8:
        return {f: c[i] for i, f in OLD8.items() if c[i] not in ("", "-")}
    return {}


def build(args):
    unreadable = []
    files = case_files(unreadable)
    old = parse_index(INDEX)
    if not files and not old["rows"] and (not old["exists"] or old["generated"]) and not old["text"]:
        print("index: no cases")
        return 0
    archived = parse_index(ARCHIVE)["all_keys"]

    first_by_key, order = {}, {}
    no_case_rows = []
    for pos, (c, line) in enumerate(old["rows"]):
        key = c[1] if len(c) > 1 and KEY.fullmatch(c[1]) else None
        if key is not None and key not in first_by_key:
            first_by_key[key] = c
            order[key] = pos
        no_case_rows.append((key, pos, c, line))

    entries, from_cases, no_summary = [], 0, []
    unread_cases = []
    for key, path in files.items():
        if key in archived:
            continue
        try:
            text, _ = read_text(path)
        except Unreadable:
            unread_cases.append(key)
            continue
        f = parse_fields(text.splitlines())
        o = first_by_key.get(key) or []
        ov = old_values(o)
        row = []
        for i, field in enumerate(COLUMNS):
            if i == 0:
                d = o[0] if o and DATE.fullmatch(o[0] or "") else (f.get("更新日") or f.get("生成日") or "")
                m = DATE.search(d or "")
                row.append(m.group(0) if m else "-")
            elif i == 1:
                row.append(key)
            elif i == 10:
                row.append(f"[cases/{path.name}](cases/{path.name})")
            else:
                value = f.get(field)
                if value is None:
                    value = ov.get(field)
                if field == "実績工数":
                    value = hours(value)
                row.append(cell(value))
        if row[3] == "-":
            no_summary.append(key)
        entries.append((row[0] if row[0] != "-" else "", order.get(key, -1), "| " + " | ".join(row) + " |"))
        from_cases += 1

    made = {k for k in files if k not in archived and k not in unread_cases}
    kept, seen = 0, set()
    for key, pos, c, line in no_case_rows:
        if key in made or (key is not None and key in archived):
            continue
        if line.strip() in seen:
            continue  # 同じ行（union で重なったもの）は1つ
        seen.add(line.strip())
        entries.append((c[0] if c and DATE.fullmatch(c[0] or "") else "", pos, line))
        kept += 1

    entries.sort(key=lambda e: e[1])
    entries.sort(key=lambda e: e[0], reverse=True)
    eol = read_text(INDEX)[1] if INDEX.exists() else "\n"
    body = PREAMBLE + [HEADER, SEPARATOR] + [e[2] for e in entries]
    if old["text"]:
        body += ["", KEPT_HEADING, KEPT_MARKER, ""] + old["text"]
    new_text = eol.join(body) + eol

    # 書く前の確かめ（課題キーと残す文が、新しいファイルか archive にあるか）
    new = parse_index_text(new_text)
    lost_keys = sorted(k for k in old["keys"] if k not in new["keys"] and k not in archived)
    new_lines = {l.strip() for l in new_text.splitlines()}
    lost_text = [t for t in old["text"] if t.strip() and t.strip() not in new_lines]
    if lost_keys or lost_text:
        print(f"error: refusing to write (lost keys {len(lost_keys)}: {' '.join(lost_keys[:10])} / lost text lines {len(lost_text)})")
        return 3

    status = "created"
    if INDEX.exists():
        status = "unchanged" if read_text(INDEX)[0] == new_text else "written"
    if status != "unchanged" and not args.dry_run:
        INDEX.parent.mkdir(parents=True, exist_ok=True)
        INDEX.write_bytes(new_text.encode("utf-8"))
    print(f"index: {status}{' (dry-run)' if args.dry_run and status != 'unchanged' else ''}")
    print(f"rows: {len(entries)} (from_cases {from_cases} / kept_old {kept})")
    print(f"kept_text_lines: {len([t for t in old['text'] if t.strip()])}")
    print(f"archived_skipped: {' '.join(sorted(k for k in files if k in archived))}")
    print(f"no_summary: {' '.join(no_summary)}")
    if unreadable or unread_cases:
        print(f"unreadable: {' '.join(unreadable + unread_cases)}")
    if len(entries) > LIMIT:
        print(f"notice: case-index.md has {len(entries)} rows (limit {LIMIT}). Move old rows to docs/knowledge/archive/case-index-archive.md")
    return 0


def parse_index_text(text):
    """作ったばかりの索引の中身を parse_index と同じ読み方で読む（書く前の確かめ用）。"""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "case-index.md"
        p.write_bytes(text.encode("utf-8"))
        return parse_index(p)


def _set_line_part(line, field, value):
    """`項目: 値` を ` / ` で並べた行の、field の部分だけを書き換える。書き換えたら新しい行、無ければ None。"""
    s = norm(line)
    if not s or s.startswith("|") or any(re.match(rf"{k}\s*[:：]", s) for k in LONG):
        return None
    parts = split_short(s)
    hit = False
    for j, part in enumerate(parts):
        if re.match(rf"\s*{field}\s*[:：]", part):
            parts[j] = f"{field}: {value}"
            hit = True
    if not hit:
        return None
    prefix = "- " if line.strip().startswith("- ") else ""
    tail = "  " if line.endswith("  ") else ""
    return prefix + " / ".join(p.strip() for p in parts) + tail


def set_fields(args):
    sys.stdin.reconfigure(encoding="utf-8")
    data = json.loads(sys.stdin.read() or "{}")
    unreadable = []
    files = case_files(unreadable)
    written, unchanged, missing, bad, unread = [], [], [], [], []
    for key, values in data.items():
        unknown = [k for k in values if k not in FIELDS]
        if unknown:
            bad.append(key)
            continue
        path = files.get(key)
        if path is None:
            missing.append(key)
            continue
        try:
            text, eol = read_text(path)
        except Unreadable:
            unread.append(key)
            continue
        utf16 = path.read_bytes().startswith((b"\xff\xfe", b"\xfe\xff"))
        lines = text.splitlines()
        current = parse_fields(lines)
        changed = False
        for field, value in values.items():
            value = str(value).replace("\r", " ").replace("\n", " ").strip()
            if field in current and (current[field] == value or (args.only_missing and current[field] not in ("", "-"))):
                continue
            start, end = header_bounds(lines)
            done = False
            for i in range(start, end):
                s = norm(lines[i])
                if s.startswith("|"):
                    c = cells(s)
                    if len(c) == 2 and field_name(c[0]) == field:
                        lines[i] = f"| {c[0]} | {value.replace('|', '｜')} |"
                        done = True
                        break
                    continue
                if field in LONG and re.match(rf"{field}\s*[:：]", s):
                    lines[i] = f"{field}: {value}"
                    done = True
                    break
                if field in SHORT:
                    new_line = _set_line_part(lines[i], field, value)
                    if new_line is not None:
                        lines[i] = new_line
                        done = True
                        break
            if not done:
                at = end
                while at > start and not lines[at - 1].strip():
                    at -= 1
                if at == start:
                    # 見出し部分が空（タイトルのすぐ下が `## `、または空行だけ）: タイトルの下に空行をはさんで入れる
                    if start < end:
                        lines[start + 1:start + 1] = [f"{field}: {value}", ""]
                    else:
                        lines[start:start] = ["", f"{field}: {value}", ""]
                else:
                    add = [f"{field}: {value}"]
                    if lines[at - 1].strip().startswith("|"):
                        add = [""] + add  # 表の直後に入れると表の行に見えるので、空行をはさむ
                    lines[at:at] = add
            current = parse_fields(lines)
            changed = True
        if changed:
            data_out = eol.join(lines) + eol
            path.write_bytes(data_out.encode("utf-16") if utf16 else data_out.encode("utf-8"))
            written.append(key)
        else:
            unchanged.append(key)
    print(f"written: {len(written)}")
    print(f"unchanged: {len(unchanged)}")
    print(f"not_found: {' '.join(missing)}")
    if unread:
        print(f"unreadable: {' '.join(unread)}")
    if bad:
        print(f"error: unknown field for {' '.join(bad)} (use: {' '.join(FIELDS)})")
        return 2
    return 3 if unread else 0


def estimate(value):
    v = re.sub(r"[（(][^）)]*[）)]", "", (value or "")).replace("時間", "h").strip()
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*h?\s*(?:[〜~\-－]\s*([0-9]+(?:\.[0-9]+)?))?\s*h?", v)
    if not m:
        return None
    lo = float(m.group(1))
    hi = float(m.group(2)) if m.group(2) else lo
    return (lo + hi) / 2


def accuracy(args):
    sys.stdin.reconfigure(encoding="utf-8")
    actual = json.loads(sys.stdin.read() or "{}")
    files = case_files()
    ratios, under, over, no_estimate = [], 0, 0, 0
    for key, path in files.items():
        a = actual.get(key)
        if not isinstance(a, (int, float)) or a <= 0:
            continue
        try:
            e = estimate(parse_fields(read_text(path)[0].splitlines()).get("見込み工数"))
        except Unreadable:
            e = None
        if not e:
            no_estimate += 1
            continue
        ratios.append(a / e)
        under += a >= 1.5 * e
        over += e >= 1.5 * a
    print(f"n: {len(ratios)}")
    print(f"median: {round(statistics.median(ratios), 2) if ratios else '-'}")
    print(f"actual_ge_1.5x_estimate: {under}")
    print(f"estimate_ge_1.5x_actual: {over}")
    print(f"no_estimate: {no_estimate}")
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("set")
    s.add_argument("--only-missing", action="store_true")
    sub.add_parser("accuracy")
    args = ap.parse_args()
    try:
        return {"build": build, "set": set_fields, "accuracy": accuracy}[args.cmd](args)
    except Unreadable as e:
        print(f"error: unreadable ({e})")
        return 3


if __name__ == "__main__":
    sys.exit(main())
