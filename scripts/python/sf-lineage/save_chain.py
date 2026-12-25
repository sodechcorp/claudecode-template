"""保存時の暗黙の連鎖（試作の段階3）: 「このオブジェクトのレコードを保存すると、何が動き、どこへ波及するか」を地図から出す。

Salesforce の実行順序（Apex 開発者ガイド「Triggers and Order of Execution」）のうち、静的に分かるものを「起こり得る」連鎖として出す:
- 保存で動くもの: 入力規則（有効なものはすべて再評価）・before/after のトリガー・レコードトリガーフロー・プロセスビルダー・ワークフロールール・重複ルール
- ワークフローの項目自動更新 → 同じレコードの update のトリガーがもう1回動く（ワークフローのルールの即時のアクションから呼ばれるものだけ。時間トリガーから呼ばれるもの〔時刻が来てから動く〕と承認プロセスから呼ばれるもの〔保存では動かない〕は別に出す）
- 積み上げ集計・他オブジェクトを更新するワークフロー → 親のレコードの保存（親でも同じことが起きる）
- フロー・Apex の作成・更新・削除 → 書き込んだオブジェクトの保存
使い方: python save_chain.py <参照の層の出力フォルダ> <Apex の段階2の出力フォルダ> Obj__c [--depth 3]
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict

ON_SAVE_TYPES = ("ApexTrigger", "Flow", "WorkflowRule", "ValidationRule", "DuplicateRule", "AssignmentRule")
APPROVAL_FU: dict[str, set] = defaultdict(set)   # obj -> {(項目自動更新, 承認プロセス)}（保存では動かない）
TIMED_FU: dict[str, set] = defaultdict(set)      # obj -> {(項目自動更新, ワークフローのルール)}（時間トリガー。時刻が来てから動く）
RAW: dict[tuple, str] = {}   # (種類, 表示の名前) -> 元の名前


def load(paths):
    refs = []
    for p in paths:
        if os.path.exists(p):
            refs += [json.loads(l) for l in open(p, encoding="utf-8")]
    return refs


def side_effects(refs) -> dict:
    """部品ごとの、組織の外に出る動き（メール・外部呼び出し・イベント）。呼ぶクラス・フローの分も3段まで足す。"""
    direct = defaultdict(set)
    calls = defaultdict(set)
    for r in refs:
        k = (r["src_type"], r["src_name"])
        if r["src_type"] == "ApexTest":
            continue
        if r["role"] in ("send_email", "callout", "async"):
            direct[k].add("✉メール" if r["role"] == "send_email" else "⏱非同期" if r["role"] == "async"
                          else "⇄外部呼び出し" if "外部" in r["target"] else "⇄イベント発行")
        elif r["role"] == "call" and r["target"].startswith("EmailAlert:"):
            direct[k].add("✉メール")
        elif r["role"] == "call" and r["tkind"] in ("class", "flow"):
            calls[k].add(("ApexClass" if r["tkind"] == "class" else "Flow", r["target"]))
    out = {}
    for k in set(direct) | set(calls):
        seen, frontier, eff = {k}, [k], set(direct.get(k, set()))
        for _ in range(3):
            nxt = []
            for c in frontier:
                for t in calls.get(c, set()):
                    if t not in seen:
                        seen.add(t)
                        eff |= direct.get(t, set())
                        nxt.append(t)
            frontier = nxt
        if eff:
            out[k] = eff
    return out


def build(refs, fields):
    on_save = defaultdict(set)      # obj -> {(種類, 名前)}
    writes_obj = defaultdict(set)   # (種類, 名前) -> {書き込むオブジェクト}
    eff = side_effects(refs)

    def mark(st, sn):
        e = eff.get((st, sn))
        return f" {'・'.join(sorted(e))}" if e else ""
    # 項目自動更新は、ワークフローのルールの即時のアクションから呼ばれるものだけが保存で動く。時間トリガーから呼ばれるものは時刻が来てから、
    # 承認プロセスから呼ばれるものは申請・承認・却下・取り下げのときに動く
    fu_by_rule = {r["target"].split(":", 1)[1] for r in refs
                  if r["src_type"] == "WorkflowRule" and r["role"] == "call" and r["target"].startswith("WorkflowFieldUpdate:")
                  and r.get("via") != "時間ベース"}
    for r in refs:   # 時間トリガーの項目自動更新は、保存と同時ではなく指定の時刻が来てから動く
        if (r["src_type"] == "WorkflowRule" and r["role"] == "call" and r["target"].startswith("WorkflowFieldUpdate:")
                and r.get("via") == "時間ベース"):
            fu = r["target"].split(":", 1)[1]
            TIMED_FU[fu.split(".", 1)[0]].add((fu, r["src_name"]))
    for r in refs:
        if r["src_type"] == "ApprovalProcess" and r["role"] == "call" and r["target"].startswith("WorkflowFieldUpdate:"):
            fu = r["target"].split(":", 1)[1]
            APPROVAL_FU[fu.split(".", 1)[0]].add((fu, r["src_name"]))
    for r in refs:
        st, sn = r["src_type"], r["src_name"]
        if r["tkind"] == "object" and r["role"] == "trigger_on" and st in ON_SAVE_TYPES:
            label = sn
            if st == "Flow" and r.get("via"):
                ttype, rtype, order = (r["via"].split("|") + ["", "", ""])[:3]
                phase = {"RecordBeforeSave": "保存前", "RecordAfterSave": "保存後", "RecordBeforeDelete": "削除前"}.get(ttype, ttype)
                label = f"{sn}〔{phase}{'・' + rtype if rtype else ''}{'・順番' + order if order else ''}〕"
            label += mark(st, sn)
            RAW[(st, label)] = sn   # 表示の名前 → 元の名前（書き込み先を引くため）
            on_save[r["target"]].add((st, label))
        if st == "ValidationRule":
            on_save[sn.split(".", 1)[0]].add((st, sn))
        if st == "DuplicateRule":
            on_save[sn.split(".", 1)[0]].add((st, sn))
        if (r["tkind"] == "object" and (r["role"] == "write" or r["role"].startswith("dml_"))
                and st in ("Flow", "ApexClass", "ApexTrigger")):
            writes_obj[(st, sn)].add(r["target"])
        if st == "WorkflowFieldUpdate" and r["role"] == "write" and r["tkind"] == "field":
            writes_obj[(st, sn)].add(r["target"].split(".", 1)[0])
            if sn in fu_by_rule:
                on_save[sn.split(".", 1)[0]].add((st, sn))
    # 積み上げ集計: 子の保存 → 親の保存
    rollup_parent = defaultdict(set)  # 子 -> {(親, 集計項目)}
    for obj, fs in fields.items():
        for f, info in fs.items():
            if info.get("summaryOperation"):
                pass
    for r in refs:
        if r["src_type"] == "CustomField" and r["role"] == "summary":
            parent = r["src_name"].split(".", 1)[0]
            child = r["target"].split(".", 1)[0]
            if child != parent:
                rollup_parent[child].add((parent, r["src_name"]))
    return on_save, writes_obj, rollup_parent


def chain(obj, on_save, writes_obj, rollup_parent, depth, seen=None, indent=""):
    seen = seen or set()
    lines = []
    if obj in seen or depth < 0:
        return lines
    seen.add(obj)
    autos = sorted(on_save.get(obj, set()))
    lines.append(f"{indent}■ {obj} を保存すると動くもの（{len(autos)}）")
    groups = defaultdict(list)
    for st, sn in autos:
        groups[st].append(sn)
    for st in ON_SAVE_TYPES + ("WorkflowFieldUpdate",):
        if groups.get(st):
            lines.append(f"{indent}  - {st}: " + ", ".join(sorted(set(groups[st]))))
    if groups.get("WorkflowFieldUpdate"):
        lines.append(f"{indent}  ※ ワークフローの項目自動更新があるので、update のトリガーがもう1回動く（公式の実行順序）")
    if TIMED_FU.get(obj):
        lines.append(f"{indent}  ※ 保存と同時ではなく、時間トリガーの時刻が来てから動く項目自動更新（⏱。その時刻に別の更新として、書き込む先のレコードの update で動くものが動く）: "
                     + ", ".join(sorted(f"{fu}〔{rule}〕" for fu, rule in TIMED_FU[obj])))
    if APPROVAL_FU.get(obj):
        lines.append(f"{indent}  ※ 保存では動かないが、承認プロセスの申請・承認・却下・取り下げで動く項目自動更新: "
                     + ", ".join(sorted(f"{fu}〔{ap}〕" for fu, ap in APPROVAL_FU[obj])))
    nexts = set()
    for st, sn in autos:
        for o2 in writes_obj.get((st, RAW.get((st, sn), sn)), set()):
            if o2 != obj:
                nexts.add((o2, f"{st}:{sn} が書き込む"))
    for fu, rule in TIMED_FU.get(obj, set()):   # 時間トリガーの項目自動更新も、時刻が来てから書き込む先へ波及する
        for o2 in writes_obj.get(("WorkflowFieldUpdate", fu), set()):
            if o2 != obj:
                nexts.add((o2, f"時間トリガーの WorkflowFieldUpdate:{fu}〔{rule}〕が時刻が来てから書き込む ⏱"))
    for parent, fld in rollup_parent.get(obj, set()):
        nexts.add((parent, f"積み上げ集計 {fld}"))
    for o2, why in sorted(nexts):
        lines.append(f"{indent}  → {o2}（{why}）")
        lines += chain(o2, on_save, writes_obj, rollup_parent, depth - 1, seen, indent + "    ")
    return lines


def main() -> None:
    args = sys.argv[1:]
    depth = 3
    if "--depth" in args:
        i = args.index("--depth")
        depth = int(args[i + 1])
        del args[i:i + 2]
    out1, out2, obj = args[0], args[1], args[2]
    refs = load([os.path.join(out1, "refs.jsonl"), os.path.join(out2, "refs_apex.jsonl")])
    fields = json.load(open(os.path.join(out1, "fields.json"), encoding="utf-8"))
    on_save, writes_obj, rollup_parent = build(refs, fields)
    print("\n".join(chain(obj, on_save, writes_obj, rollup_parent, depth)))


if __name__ == "__main__":
    main()
