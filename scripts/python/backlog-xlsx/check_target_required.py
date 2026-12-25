# -*- coding: utf-8 -*-
"""backlog-xlsx / check_target_required.py
test.md Phase B のバックストップ自己チェック。
test-spec-builder.md Step 3 軸0（エビデンスの UI TC の「確認ポイント（着眼点）」列に
target= が付記されているかの自己チェック）の抜け漏れを、オーケストレータ側からも
検知できるようにする。

test-spec.md を読み、種別に UI を含むエビデンスの TC（観点の末尾が「（エビデンス）」）のうち
「確認ポイント（着眼点）」列に target= が付記されていない TC 番号をカンマ区切りで標準出力に
返す（0件なら空文字）。エビデンスの印が1件も無い spec（印を付ける前の版）は UI の全 TC を見る。
テストケースを読めない spec は exit 2（Phase C に進ませない）。
No が `TC-{数字}` で列の数がテストケース一覧の表の列の数から2を引いた数以上の行（任意の列を省いた行も拾う）のうち、parse_test_spec が読む表（No 列のある
最初の表）の外にあって読まれない TC があれば、その No を標準エラーに出して exit 3（追加ラウンドの書き足しで
表の外に出た行に気づくため。改版の対応表・除外した TC の表は列が少ないので数えない）。

Usage:
    python check_target_required.py --spec /path/to/test-spec.md
"""

import argparse
import re
import sys

from pathlib import Path

from _common import parse_test_spec

_TC_LINE = re.compile(r"^\s*\|\s*(TC-[0-9]+)\s*\|")


def _is_evidence(row: dict) -> bool:
    return bool(re.search(r"[（(]エビデンス[）)]", row.get("観点") or ""))


def check_target_required(rows: list) -> list:
    # 赤枠を付けるのはエビデンスの TC だけ（ほかの UI TC は画面の文字で機械照合し、スクショは貼らない）
    marked = any(_is_evidence(r) for r in rows)
    missing = []
    for r in rows:
        if "UI" not in (r.get("種別") or ""):
            continue
        if marked and not _is_evidence(r):
            continue
        checkpoint = r.get("確認ポイント（着眼点）") or ""
        if "target=" not in checkpoint:
            missing.append(r.get("No", ""))
    return missing


def main():
    parser = argparse.ArgumentParser(description="target= 必須ルールのバックストップ自己チェック")
    parser.add_argument("--spec", required=True, help="test-spec.md のパス")
    args = parser.parse_args()
    try:
        rows, err = parse_test_spec(args.spec), "No 列のある表に TC の行がありません"
    except (OSError, UnicodeDecodeError) as e:
        rows, err = [], str(e)
    if not rows:
        print(f"[FATAL] test-spec.md からテストケースを読めません（{err}）: {args.spec}", file=sys.stderr)
        sys.exit(2)
    print(",".join(check_target_required(rows)))
    read = {(r.get("No") or "").strip() for r in rows}
    ncols = max(len(r) for r in rows)
    outside = []
    for line in Path(args.spec).read_text(encoding="utf-8").splitlines():
        m = _TC_LINE.match(line)
        if not m or m.group(1) in read or m.group(1) in outside:
            continue
        if len(re.split(r"(?<!\\)\|", line.strip().strip("|"))) >= ncols - 2:
            outside.append(m.group(1))
    if outside:
        print(f"[FATAL] テストケース一覧の表の外にあり読まれない TC: {','.join(outside)}", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
