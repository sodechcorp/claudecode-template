# -*- coding: utf-8 -*-
"""backlog-xlsx / resolve_target_tcs.py
test.md Phase C 冒頭（差分再実行モードの判定）から抽出した差分対象 TC 算出ロジック。
inline-script-hygiene.md のルール（`python -c` は単一物理行限定・多行ロジックは .py 化）に
従い、if/try-except を含む多行ロジックを本スクリプトへ切り出した。

前回の judgment-result.json と test-spec.md を突き合わせ、今回再実行すべき TC 番号
（今の自動化可否が自動の TC: 前回 NG ∪ 前回 SKIP・対象外 ∪ 前回結果に存在しない新規 TC ∪ 前回の判定後に行を書き換えた TC
〔spec_sig の無い旧版の判定結果は全 TC。row_sig の無い判定結果は期待結果・判定方法・種別だけで見る〕。
今の自動化可否が要手動・対象外の TC: 前回の状態が今と合わない TC〔要手動なのに前回 SKIP でない・対象外なのに前回 対象外でない。新規を含む〕と、row_sig のある判定結果で行を書き換えた TC〔判定結果の理由・観点を今の行にするため〕）
をカンマ区切りで標準出力に返す。

Usage:
    python resolve_target_tcs.py \
      --judgment /path/to/judgment-result.json \
      --spec /path/to/test-spec.md
"""

import argparse
import json

from _common import parse_test_spec, row_signature, spec_signature


def resolve_target_tcs(judgment_path: str, spec_path: str) -> str:
    d = json.load(open(judgment_path, encoding="utf-8"))
    prev = {r["no"]: r.get("status") for r in d.get("results", [])}
    prev_sig = {r["no"]: (r.get("spec_sig"), r.get("row_sig")) for r in d.get("results", [])}
    try:
        spec_tcs = parse_test_spec(spec_path)
        spec_nos = [tc.get("No", "") for tc in spec_tcs]
        # 前回の証跡は書き換え前の行で撮られている（行のどの列も証跡の作り方に効く）。
        # spec_sig の無い旧版の判定結果は書き換えを確かめられないため撮り直す（judge_results.py も再判定する）。
        # row_sig の無い判定結果（row_sig を足す前）は期待結果・判定方法・種別だけで見る（judge_results.py が流用時に row_sig を足す）
        def _changed(tc):
            sig, row = prev_sig.get(tc.get("No", ""), (None, None))
            return sig != spec_signature(tc) or (row is not None and row != row_signature(tc))
        changed = {tc.get("No", "") for tc in spec_tcs if _changed(tc)}
        row_changed = {tc.get("No", "") for tc in spec_tcs
                       if prev_sig.get(tc.get("No", ""), (None, None))[1] not in (None, row_signature(tc))}
        # 今の自動化可否が要手動・対象外の TC は証跡を撮らない（auto-evidence-runner.md Step 1）。前回の状態が今と合う TC（要手動 → 前回 SKIP、
        # 対象外 → 前回 対象外。judge_results.py と同じく要手動を先に見る）は入れない（撮るものが無いのに回次だけ進み、
        # AI判定だけ残った回が test.md Phase C の Phase D-2 から続ける条件に入らないため）。合わない TC（自動から書き換えた・
        # 要手動と対象外を入れ替えた・要手動・対象外で足した新規）と、row_sig のある判定結果で行を書き換えた TC は判定し直すために入れる
        # （差分対象が空だと Phase D を飛ばし、前回の判定〔状態・理由・観点〕が残るため。judge_results.py が今の row_sig を書くので次の回から外れる）。
        # 前回 SKIP・対象外で今は自動の TC（要手動・対象外から自動に戻した TC）は、row_sig の無い判定結果でも撮る
        manual = {tc.get("No", ""): ("SKIP" if "要手動" in tc.get("自動化可否", "") else "対象外")
                  for tc in spec_tcs if any(w in tc.get("自動化可否", "") for w in ("要手動", "対象外"))}
    except Exception:
        spec_nos = list(prev.keys())
        changed = set()
        row_changed = set()
        manual = {no: "対象外" for no, st in prev.items() if st == "対象外"}
    target = [no for no in spec_nos
              if ((prev.get(no, "NEW") != manual[no] or no in row_changed) if no in manual
                  else (prev.get(no, "NEW") in ("NG", "SKIP", "対象外", "NEW") or no in changed))]
    return ",".join(target)


def main():
    parser = argparse.ArgumentParser(description="差分再実行対象 TC の算出")
    parser.add_argument("--judgment", required=True, help="judgment-result.json のパス")
    parser.add_argument("--spec", required=True, help="test-spec.md のパス")
    args = parser.parse_args()
    print(resolve_target_tcs(args.judgment, args.spec))


if __name__ == "__main__":
    main()
