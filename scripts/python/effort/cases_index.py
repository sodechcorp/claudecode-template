"""
cases_index.py — 課題のファイル（docs/knowledge/cases/{課題キー}.md）の見出し部分を読み書きし、索引（docs/knowledge/case-index.md）を作る。
索引は cases から作るもので、人もエージェントも直接書かない（cases-format.md §見出し部分）。LLM が表を書き直すと日本語や列が崩れるため、
見出し部分の値の書き込みと索引の作り直しは、このスクリプトだけが機械的に行う。

使い方（プロジェクトのルートで）:
    # 索引を作り直す（cases の見出し部分から。cases の無い古い行・archive に移した課題の扱いは下）
    python scripts/python/effort/cases_index.py build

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
    ` / ` で区切って1行に並べてもよい。行頭の `- `・行末の空白は無視する

build の作り方:
    - cases のある課題: 見出し部分の値で1行を作る。見出し部分に無い項目は、今の索引の同じ課題の行の値を使う（移行の前のファイル）。
      日付の列は、今の索引に行があればその日付（最初に載った日。変えない）、無ければ 更新日（無ければ 生成日）
    - cases の無い課題の行（cases ができる前の行）: そのまま残す
    - docs/knowledge/archive/case-index-archive.md にある課題: 載せない（手でアーカイブした課題を戻さない）
    - 同じ課題の行が2つ以上あれば（行を残すマージのあと）、上の行（新しいほう）だけを使う
    - 日付の新しい順。中身が同じなら書き込まない。行が 200 を超えたら知らせの1行を出す
改行コード（CRLF/LF）は今の索引に合わせる。日本語は表示しない（Windows のコンソールで化けるため。課題キーと件数だけ出す）。
"""
import argparse
import json
import pathlib
import re
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from similar_cases import KEY, cells  # noqa: E402

INDEX = pathlib.Path("docs/knowledge/case-index.md")
CASES = pathlib.Path("docs/knowledge/cases")
ARCHIVE = pathlib.Path("docs/knowledge/archive/case-index-archive.md")
LIMIT = 200

MARKER = "<!-- scripts/python/effort/cases_index.py build が cases から作る。手で直さない（直すのは cases の見出し部分） -->"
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

# 見出し部分の項目。LONG は1行に1つ（値に ` / ` を含んでよい）、SHORT は ` / ` で並べてよい
LONG = ["症状", "根本原因", "採用方針", "教訓", "対象", "用語"]
SHORT = ["生成日", "更新日", "データソース", "種別", "作業の型", "見込み工数", "実績工数"]
FIELDS = SHORT + LONG
# 索引の列（12列）と見出し部分の項目の対応。None は項目から作らない列
COLUMNS = [None, None, "種別", "症状", "根本原因", "採用方針", "教訓", "対象", "用語", "実績工数", None, "作業の型"]
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def read_text(path):
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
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


def parse_fields(lines):
    start, end = header_bounds(lines)
    out = {}
    for line in lines[start:end]:
        s = norm(line)
        if not s:
            continue
        long_key = next((k for k in LONG if re.match(rf"{k}\s*[:：]", s)), None)
        if long_key:
            out.setdefault(long_key, re.split(r"[:：]", s, maxsplit=1)[1].strip())
            continue
        for part in s.split(" / "):
            m = re.match(r"\s*([^:：]+?)\s*[:：]\s*(.*)$", part)
            if m and m.group(1) in FIELDS:
                out.setdefault(m.group(1), m.group(2).strip())
    return out


def case_files():
    if not CASES.is_dir():
        return {}
    found = {}
    for p in sorted(CASES.glob("*.md")):
        if p.name.startswith("_"):
            continue
        if KEY.fullmatch(p.stem):
            found[p.stem] = p
            continue
        text, _ = read_text(p)
        m = re.match(r"#\s+([A-Z][A-Z0-9_]*-\d+)\s*[:：]", text.lstrip())
        if m:
            found.setdefault(m.group(1), p)
    return found


def table_rows(path):
    """「課題ID」の見出しを持つ最初の表の行 [(cells, line)]。表が無ければ []。"""
    if not path.exists():
        return []
    text, _ = read_text(path)
    lines = text.splitlines()
    head = next((i for i, l in enumerate(lines) if l.lstrip().startswith("|") and "課題ID" in cells(l)), None)
    if head is None:
        return []
    rows = []
    for line in lines[head + 2:]:
        if not line.lstrip().startswith("|"):
            break
        rows.append((cells(line), line.rstrip()))
    return rows


def cell(value):
    v = (value or "").replace("\r", " ").replace("\n", " ").replace("|", "｜").strip()
    return v or "-"


def hours(value):
    v = (value or "").strip()
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*h?", v)
    return m.group(1) if m else (v or "-")


def build(args):
    files = case_files()
    old = table_rows(INDEX)
    if not files and not old:
        print("index: no cases")
        return 0
    archived = set()
    for c, line in table_rows(ARCHIVE):
        archived.update(KEY.findall(c[1] if len(c) > 1 else line))

    old_by_key, order = {}, {}
    legacy = []
    for pos, (c, line) in enumerate(old):
        key = c[1] if len(c) > 1 and KEY.fullmatch(c[1]) else None
        if key is None:
            legacy.append((c[0] if c and DATE.fullmatch(c[0]) else "", pos, line))
            continue
        if key in old_by_key:
            continue  # 同じ課題の2つ目以降の行（行を残すマージのあと）
        old_by_key[key] = c
        order[key] = pos

    entries, from_cases, no_summary = [], 0, []
    for key, path in files.items():
        if key in archived:
            continue
        text, _ = read_text(path)
        f = parse_fields(text.splitlines())
        o = old_by_key.get(key) or []
        if len(o) <= 10:
            # 旧形式（8列など）は列の意味がずれるので、日付だけ使う
            o = (o[:1] + [""] * 11) if o else []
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
                if value is None and o and i < len(o):
                    value = o[i]
                if field == "実績工数":
                    value = hours(value)
                row.append(cell(value))
        if row[3] == "-":
            no_summary.append(key)
        entries.append((row[0] if row[0] != "-" else "", order.get(key, -1), "| " + " | ".join(row) + " |"))
        from_cases += 1

    kept = 0
    for key, c in old_by_key.items():
        if key in files or key in archived:
            continue
        line = next(l for cc, l in old if len(cc) > 1 and cc[1] == key)
        entries.append((c[0] if DATE.fullmatch(c[0] or "") else "", order[key], line))
        kept += 1
    entries.extend(legacy)
    kept += len(legacy)

    entries.sort(key=lambda e: e[1])
    entries.sort(key=lambda e: e[0], reverse=True)
    eol = read_text(INDEX)[1] if INDEX.exists() else "\n"
    body = PREAMBLE + [HEADER, SEPARATOR] + [e[2] for e in entries]
    new_text = eol.join(body) + eol
    status = "created"
    if INDEX.exists():
        status = "unchanged" if read_text(INDEX)[0] == new_text else "written"
    if status != "unchanged" and not args.dry_run:
        INDEX.parent.mkdir(parents=True, exist_ok=True)
        INDEX.write_bytes(new_text.encode("utf-8"))
    print(f"index: {status}{' (dry-run)' if args.dry_run and status != 'unchanged' else ''}")
    print(f"rows: {len(entries)} (from_cases {from_cases} / kept_old {kept})")
    print(f"archived_skipped: {' '.join(sorted(k for k in files if k in archived))}")
    print(f"no_summary: {' '.join(no_summary)}")
    if len(entries) > LIMIT:
        print(f"notice: case-index.md has {len(entries)} rows (limit {LIMIT}). Move old rows to docs/knowledge/archive/case-index-archive.md")
    return 0


def set_fields(args):
    sys.stdin.reconfigure(encoding="utf-8")
    data = json.loads(sys.stdin.read() or "{}")
    files = case_files()
    written, unchanged, missing, bad = [], [], [], []
    for key, values in data.items():
        unknown = [k for k in values if k not in FIELDS]
        if unknown:
            bad.append(key)
            continue
        path = files.get(key)
        if path is None:
            missing.append(key)
            continue
        text, eol = read_text(path)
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
                if field in LONG and re.match(rf"{field}\s*[:：]", s):
                    lines[i] = f"{field}: {value}"
                    done = True
                    break
                if field in SHORT and not any(re.match(rf"{k}\s*[:：]", s) for k in LONG):
                    parts = s.split(" / ")
                    for j, part in enumerate(parts):
                        if re.match(rf"\s*{field}\s*[:：]", part):
                            parts[j] = f"{field}: {value}"
                            done = True
                    if done:
                        tail = "  " if lines[i].endswith("  ") else ""
                        lines[i] = " / ".join(parts) + tail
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
                    lines.insert(at, f"{field}: {value}")
            changed = True
        if changed:
            path.write_bytes((eol.join(lines) + eol).encode("utf-8"))
            written.append(key)
        else:
            unchanged.append(key)
    print(f"written: {len(written)}")
    print(f"unchanged: {len(unchanged)}")
    print(f"not_found: {' '.join(missing)}")
    if bad:
        print(f"error: unknown field for {' '.join(bad)} (use: {' '.join(FIELDS)})")
        return 2
    return 0


def estimate(value):
    v = (value or "").replace("時間", "h").strip()
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(?:[〜~\-－]\s*([0-9]+(?:\.[0-9]+)?))?\s*h?", v)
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
        e = estimate(parse_fields(read_text(path)[0].splitlines()).get("見込み工数"))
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
    return {"build": build, "set": set_fields, "accuracy": accuracy}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
