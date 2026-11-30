# -*- coding: utf-8 -*-
"""backlog-xlsx / restore_originals.py
/backlog Phase 1.6（backlog-repro-runner.md 5-1・Step 6-2）で、仮説の検証で書き換える Sandbox の既存レコードの原値を
restore_H{N}.json に記録し、検証の後に原値に戻す。

Usage:
    # 5-1: 更新・作成の前に、既存レコードごとに原値を記録する（同じファイルに追記。同じ Id は項目を足す）
    python restore_originals.py record --target-org <sandbox-alias> --file {証跡保存先}/logs/restore_H{N}.json \\
      --sobject <SObject> --id <RecordId> [--fields A,B] [--auto-fields C,D] \\
      [--realtime fields|auto|both --realtime-name "<処理名>（予定のずらし幅）"]

    # 6-2: 原値に戻す
    python restore_originals.py restore --target-org <sandbox-alias> --file {証跡保存先}/logs/restore_H{N}.json \\
      --label H{N} --cleanup {証跡保存先}/logs/cleanup.txt --fields-sure 0|1 --auto-sure 0|1 \\
      [--async-writes fields|auto|both] [--unsure-on-save fields|auto|both] [--prior-settled] \\
      [--realtime fields|auto|both --realtime-name "<処理名>（予定のずらし幅）"]

restore_H{N}.json:
    {"recorded_at": "...", "records": [{"SObject": "...", "Id": "...", "fields": {...}, "auto_fields": {...}}]}
    fields: H が更新する項目（すべて原値に戻ったときだけファイルを消す）
    auto_fields: この H の保存・戻す保存で動く処理が書き込む項目（書き戻しを1回試し、戻らなければ cleanup.txt に残す）
    値は REST の問い合わせの結果のまま（型を変えない）。旧形式 {"SObject", "Id", "fields"} も1レコードとして読む。
    unsure: restore が書く印。戻した保存で動く処理（--unsure-on-save）の完了を確かめられなかった側で、次の実行も引き継ぐ（--prior-settled で外す）
    realtime: restore が書く印。実時刻の到来を待つ処理（--realtime）が書き込む側・処理名・最後の保存の後の時刻。印があればファイルを残し、
              --prior-settled でも外さない（担当者が予定時刻の後に照らして戻し、ファイルを消す）

restore の手順: 全レコードの fields の違う項目だけを戻す → （--async-writes があれば）非同期処理を待つ →
      全レコードの auto_fields の違う項目だけを fields とは別の更新で戻す → 待つ → 全レコードを照合し直す。
      更新が失敗したら1項目ずつ試す（書き込めない項目が他の項目を巻き込まないように）。
      値は REST の JSON で送る（sf data update record --values の引用符の解釈・型の変換を通さない）。
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from urllib.parse import quote

import requests

SF_BIN = shutil.which("sf") or "sf"
ASYNC_WAIT_SEC = 420  # 1回の restore で待つ合計（Bash の timeout 600000 に収める）


def connect(alias):
    r = subprocess.run([SF_BIN, "org", "display", "--target-org", alias, "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        info = json.loads(r.stdout)["result"]
        s = requests.Session()
        s.headers.update({"Authorization": "Bearer " + info["accessToken"], "Content-Type": "application/json"})
        base = info["instanceUrl"].rstrip("/") + "/services/data/v" + (info.get("apiVersion") or "62.0")
    except (json.JSONDecodeError, KeyError, TypeError):
        raise SystemExit(f"[FATAL] 組織に接続できません（{alias}）。")
    org = query(s, base, "SELECT IsSandbox FROM Organization")
    if not org or org[0].get("IsSandbox") is not True:
        raise SystemExit(f"[FATAL] 接続先が Sandbox と確かめられません（{alias}）。本番には書き込みません。")
    return s, base


def query(s, base, soql):
    """レコードの list。失敗したら None。"""
    try:
        r = s.get(base + "/query", params={"q": soql}, timeout=120)
        if r.status_code != 200:
            return None
        body = r.json()
        recs = body.get("records", [])
        while not body.get("done", True):
            r = s.get(base.split("/services/")[0] + body["nextRecordsUrl"], timeout=120)
            if r.status_code != 200:
                return None
            body = r.json()
            recs += body.get("records", [])
        return recs
    except (requests.RequestException, ValueError, KeyError):
        return None


def patch(s, base, rec, values):
    """1回で送り、失敗したら1項目ずつ送る。送れなかった項目名 → 理由（errorCode）の dict を返す。"""
    url = f"{base}/sobjects/{quote(rec['SObject'])}/{quote(rec['Id'])}"

    def send(v):
        try:
            r = s.patch(url, data=json.dumps(v, ensure_ascii=False).encode("utf-8"), timeout=120)
            if r.status_code == 204:
                return None
            try:
                return ",".join(e.get("errorCode", "") for e in r.json()) or str(r.status_code)
            except ValueError:
                return str(r.status_code)
        except requests.RequestException as e:
            return "?" + type(e).__name__  # 結果が分からない（保存されたかもしれない）

    if not values:
        return {}
    err = send(values)
    if err is None:
        return {}
    if len(values) == 1:
        return {k: err for k in values}
    out = {}
    for k, v in values.items():
        e = send({k: v})
        if e is not None:
            out[k] = e
    return out


def snapshot(s, base, recs, key):
    """Id（先頭15文字）→ {項目名の小文字: 今の値}（recs の key の項目だけ）。取れなかったレコードは入らない。"""
    out = {}
    by_obj = {}
    for x in recs:
        if x[key]:
            by_obj.setdefault(x["SObject"], []).append(x)
    for obj, xs in by_obj.items():
        names = sorted({k for x in xs for k in x[key] if k.lower() != "id"}, key=str.lower)
        got = None
        if len(xs) > 1:
            got = query(s, base, f"SELECT Id{''.join(', ' + k for k in names)} FROM {obj} WHERE Id IN ({', '.join(repr(x['Id']) for x in xs)})")
        if got is None:  # 1件ずつ（1レコードの項目の誤りで同じオブジェクトの全レコードを照合できなくしない）
            got = []
            for x in xs:
                c = "".join(", " + k for k in x[key] if k.lower() != "id")
                got += query(s, base, f"SELECT Id{c} FROM {obj} WHERE Id = '{x['Id']}'") or []
        for g in got:
            out[g["Id"][:15]] = {k.lower(): v for k, v in g.items() if k != "attributes"}
    return out


def same(cur, orig):
    """cur は問い合わせの結果（型は項目の型）、orig は記録した原値。"""
    if cur in (None, "") and orig in (None, ""):
        return True
    if isinstance(cur, bool):
        return str(cur).lower() == str(orig).lower()
    if isinstance(cur, (int, float)):
        try:
            return not isinstance(orig, bool) and float(cur) == float(orig)
        except (TypeError, ValueError):
            return False
    return isinstance(orig, str) and cur == orig


def differ(snap, rec, key):
    """原値と違う項目名の list。key の項目が無ければ []、レコードを取れなければ None。"""
    if not rec[key]:
        return []
    now = snap.get(rec["Id"][:15])
    if now is None:
        return None
    return [k for k, v in rec[key].items() if k.lower() not in now or not same(now[k.lower()], v)]


def read_text(path, errors="strict"):
    b = open(path, "rb").read()
    enc = "utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return b.decode(enc, errors)


def read_json(path):
    return json.loads(read_text(path))


def write_text(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n", errors="surrogateescape") as f:
        f.write(text)
    os.replace(tmp, path)


def load(path):
    d = read_json(path)
    if not isinstance(d, dict):
        raise ValueError("JSON がオブジェクトでない")
    recs = d["records"] if "records" in d else [d]
    if not isinstance(recs, list) or not recs:
        raise ValueError("records が空")
    for x in recs:
        if not (isinstance(x, dict) and isinstance(x.get("SObject"), str) and isinstance(x.get("Id"), str)
                and isinstance(x.get("fields", {}), dict) and isinstance(x.get("auto_fields", {}), dict)):
            raise ValueError("SObject・Id・fields・auto_fields の形が違う")
        x.setdefault("fields", {})
        x["auto_fields"] = {k: v for k, v in x.get("auto_fields", {}).items() if k not in x["fields"]}
    return d, recs


KEYS_OF = {"fields": ("fields",), "auto": ("auto_fields",), "both": ("fields", "auto_fields")}


def merge_rt(old, side, name):
    """実時刻の到来を待つ処理の印（側・処理名・since）に、今回渡された分を足す"""
    if not side:
        return dict(old)
    names = list(old.get("names", [])) + [name]
    return {"keys": sorted(set(old.get("keys", [])) | set(KEYS_OF[side])), "names": list(dict.fromkeys(names)),
            "since": old.get("since", "")}


def cmd_record(a):
    names = {"fields": [f for f in (a.fields or "").split(",") if f.strip()],
             "auto_fields": [f for f in (a.auto_fields or "").split(",") if f.strip()]}
    names = {k: [f.strip() for f in v] for k, v in names.items()}
    if not names["fields"] and not names["auto_fields"]:
        print("[ERROR] --fields か --auto-fields を指定してください")
        return 1
    s, base = connect(a.target_org)
    cols = sorted({f for v in names.values() for f in v if f.lower() != "id"}, key=str.lower)
    got = query(s, base, f"SELECT Id{''.join(', ' + c for c in cols)} FROM {a.sobject} WHERE Id = '{a.id}'")
    if not got:
        print(f"[ERROR] 原値を取得できません（{a.sobject} {a.id}。項目名・Id を確かめる）。記録していません")
        return 1
    now = {k.lower(): (k, v) for k, v in got[0].items() if k != "attributes"}
    missing = [f for v in names.values() for f in v if f.lower() not in now]
    if missing:
        print(f"[ERROR] 項目を取得できません（{' '.join(missing)}。参照先の項目は渡さず、住所などの複合項目は構成項目で渡す）。記録していません")
        return 1
    try:
        r = s.get(f"{base}/sobjects/{quote(a.sobject)}/describe", timeout=120)
        desc = {f["name"].lower(): f for f in r.json()["fields"]} if r.status_code == 200 else None
    except (requests.RequestException, ValueError, KeyError):
        desc = None
    if desc is None:
        print(f"[ERROR] {a.sobject} の項目の定義を取得できません。記録していません")
        return 1
    bad = [f for v in names.values() for f in v if desc.get(f.lower(), {}).get("type") in ("address", "location")]
    bad = list(dict.fromkeys(bad + [f for f in names["fields"] if not desc.get(f.lower(), {}).get("updateable")]))
    if bad:
        print(f"[ERROR] 戻せない項目です（{' '.join(bad)}。住所などの複合項目は構成項目で渡す。fields は接続ユーザーが更新できる項目だけ）。記録していません")
        return 1
    if os.path.exists(a.file):
        try:
            d = read_json(a.file)
        except (OSError, ValueError, UnicodeError) as e:
            print(f"[ERROR] {os.path.basename(a.file)} を読めません（{e}）。記録していません")
            return 1
        if not isinstance(d, dict) or not isinstance(d.get("records"), list):
            print(f"[ERROR] {os.path.basename(a.file)} が記録の形でない（戻していない前回の残りなら Step 6-2 で先に戻す）")
            return 1
    else:
        d = {"recorded_at": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "records": []}
    rec = next((x for x in d["records"] if x["SObject"].lower() == a.sobject.lower() and x["Id"][:15] == a.id[:15]), None)
    if rec is None:
        rec = {"SObject": a.sobject, "Id": got[0]["Id"], "fields": {}, "auto_fields": {}}
        d["records"].append(rec)
    for key, fs in names.items():
        for f in fs:
            k, v = now[f.lower()]
            # 既に記録した項目は上書きしない（変更後の値を原値にしない。auto_fields で記録済みなら、その原値を fields に移す）
            if key == "auto_fields" and k in rec["fields"]:
                continue
            if key == "fields" and k in rec["auto_fields"]:
                rec["fields"].setdefault(k, rec["auto_fields"].pop(k))
            else:
                rec[key].setdefault(k, v)
    if a.realtime:  # H の保存より前に印を書く（途中で止まっても、次の実行が印なしで消さない）
        d["realtime"] = merge_rt(d.get("realtime") or {}, a.realtime, a.realtime_name)
    os.makedirs(os.path.dirname(os.path.abspath(a.file)), exist_ok=True)
    write_text(a.file, json.dumps(d, ensure_ascii=False, indent=1))
    print(f"記録: {a.sobject} {rec['Id']} fields {len(rec['fields'])} 項目・auto_fields {len(rec['auto_fields'])} 項目")
    return 0


def wait_async(s, base, since, deadline):
    soql = ("SELECT Id FROM AsyncApexJob WHERE CreatedDate >= " + since + " AND JobType IN ('Future','Queueable','BatchApex') "
            "AND Status IN ('Holding','Queued','Preparing','Processing') LIMIT 1")
    while time.time() < deadline:
        if query(s, base, soql) == []:
            return True
        time.sleep(10)
    return False


def cmd_restore(a):
    warn = f"[WARN] 原値未復元: {a.label}（{os.path.basename(a.file)} は残す）"
    try:
        d, recs = load(a.file)
    except (OSError, ValueError, UnicodeError) as e:
        print(f"{warn}: ファイルを読めない（{e}）")
        return 1
    s, base = connect(a.target_org)
    try:
        return restore(a, s, base, d, recs, warn)
    except Exception as e:  # 途中で止まってもファイルは残す（消すのは最後に照合が一致したときだけ）
        print(f"{warn}: 途中で止まった（{type(e).__name__}）")
        return 1


def restore(a, s, base, d, recs, warn):
    recorded_at = d.get("recorded_at", "")
    # 前の実行で、戻した保存の同節 2. の処理を確かめられなかった側（unsure）は、5-0 の前回の残り（--prior-settled）でなければ引き継ぐ
    carried = [] if a.prior_settled else [k for k in d.get("unsure", []) if k in ("fields", "auto_fields")]
    sure = {"fields": a.fields_sure == "1" and "fields" not in carried, "auto_fields": a.auto_sure == "1" and "auto_fields" not in carried}
    marked = set(carried)
    keys_of = KEYS_OF
    # 実時刻の到来を待つ処理（realtime）があれば、どちらの側でもファイルを残す（原値はファイルにある）。
    # 印は --prior-settled でも外さない（担当者が予定時刻の後に records の全項目を照らして戻し、ファイルを消す）。
    # since は最後の保存の後の時刻（下で決める）
    old_rt = d.get("realtime") or {}
    rt = merge_rt(old_rt, a.realtime, a.realtime_name)
    def put_marker():
        nonlocal d, old_rt
        d = {k: v for k, v in d.items() if k not in ("SObject", "Id", "fields", "auto_fields", "realtime")}
        d.update({"records": recs, "realtime": rt})
        write_text(a.file, json.dumps(d, ensure_ascii=False, indent=1))
        old_rt = dict(rt)

    if rt != old_rt:  # 戻す保存より前に印を書く（途中で止まっても印なしで残らない）
        put_marker()
    for k in rt.get("keys", []):
        sure[k] = False
    saved = False
    lowered = keys_of.get(a.async_writes, ())
    unsure_on_save = keys_of.get(a.unsure_on_save, ())
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    deadline = time.time() + ASYNC_WAIT_SEC
    waited_out = False
    failed = {}
    for key in ("fields", "auto_fields"):
        snap = snapshot(s, base, recs, key)
        changed = False
        for x in recs:
            diff = differ(snap, x, key)
            if diff:
                if rt.get("since"):  # 保存の前に since を空にして書く（保存の後に止まっても、次の実行が自分の時刻を入れる）
                    rt["since"] = ""
                    put_marker()
                errs = patch(s, base, x, {k: x[key][k] for k in diff})
                for k, e in errs.items():
                    failed[(x["Id"][:15], k)] = e
                # 1項目でも保存できた（かもしれない）なら、その保存で動く処理がある
                changed = changed or len(errs) < len(diff) or any(e.startswith("?") for e in errs.values())
        saved = saved or changed
        if changed:
            for k in unsure_on_save:
                sure[k] = False
                marked.add(k)
        if changed and lowered and not waited_out and not wait_async(s, base, since, deadline):
            waited_out = True
            for k in lowered:
                sure[k] = False
            print("後から動く処理（future・Queueable・Batch）が待ちの間に終わらなかった")

    if rt.get("keys") and (saved or not rt.get("since")):  # 保存した（試みた）回と印を付けた最初の回だけ、最後の保存の後の時刻に進める（分は切り上げ）
        n = datetime.datetime.now()
        n = n.replace(second=0, microsecond=0) + datetime.timedelta(minutes=1) if (n.second or n.microsecond) else n
        rt["since"] = n.strftime("%Y-%m-%d %H:%M")
    snap_f, snap_a = snapshot(s, base, recs, "fields"), snapshot(s, base, recs, "auto_fields")
    ok = (sure["fields"] or not any(x["fields"] for x in recs)) and not rt.get("keys")
    tag = f"{a.label} [{recorded_at or '-'}]"
    lines = []
    for x in recs:
        fd = differ(snap_f, x, "fields")
        if fd != []:
            ok = False
            why = " ".join(k + (f"({failed[(x['Id'][:15], k)]})" if (x["Id"][:15], k) in failed else "") for k in fd) if fd else "照合できず"
            print(f"未復元: {x['SObject']} {x['Id']} {why}")
        ad = differ(snap_a, x, "auto_fields")
        if ad != []:
            why = " ".join(k + (f"({failed[(x['Id'][:15], k)]})" if (x["Id"][:15], k) in failed else "") for k in ad) if ad else "照合できず"
            lines.append(f"戻せない項目: {tag} {x['SObject']} {x['Id']} {why}")
        if not sure["auto_fields"]:
            rest = [k for k in x["auto_fields"] if not ad or k not in ad]
            if rest:
                lines.append(f"戻せたか確かめられない項目: {tag} {x['SObject']} {x['Id']} {' '.join(rest)}")
    # 同じファイル（ラベルと記録した時刻が同じ）の前回の行は今回の結果で置き換える（やり直しで戻った項目を残さない）
    prev = []
    if os.path.exists(a.cleanup):
        prev = [l for l in read_text(a.cleanup, "surrogateescape").splitlines()
                if not l.startswith((f"戻せない項目: {tag} ", f"戻せたか確かめられない項目: {tag} "))]
    if not ok and (sorted(marked) != sorted(d.get("unsure", [])) or rt != old_rt):
        d = {k: v for k, v in d.items() if k not in ("SObject", "Id", "fields", "auto_fields", "realtime")}
        d.update({"records": recs, "unsure": sorted(marked)})
        if rt.get("keys"):
            d["realtime"] = rt
        write_text(a.file, json.dumps(d, ensure_ascii=False, indent=1))
    write_text(a.cleanup, "".join(l + "\n" for l in prev + lines))
    removed = False
    if ok:
        os.remove(a.file)
        removed = not os.path.exists(a.file)
    for l in lines:
        print(l)
    if removed:
        try:
            write_text(a.cleanup, "".join(l + "\n" for l in prev + lines + [f"原値復元: {a.label} {len(recs)} 件"]))
        except OSError as e:
            print(f"原値復元: {a.label} {len(recs)} 件（{os.path.basename(a.file)} を削除。cleanup.txt に書けず: {type(e).__name__}）")
            return 0
    if not ok:
        if rt.get("keys"):
            print(f"{warn}: 実時刻の到来を待つ処理（{'・'.join(rt.get('names', [])) or '名前なし'}）が、予定時刻（保存からのずらし幅なら {rt['since']} から、"
                  f"項目基準ならその項目の値から）と遅れ（時間ベースワークフロー・プロセスビルダーは最大1時間、スケジュール済みパスは数分、そのほかは処理ごと）を過ぎるまで書き換えうる。"
                  f"担当者が要手動確認（エージェントは待たない・消さない）: その後に records の全項目（fields・auto_fields）を Sandbox の値と照らし、"
                  f"違えば戻して（戻した保存で同じ処理がまた予約されるなら、その予定も過ぎてから照らし直す）、一致したらこのファイルと"
                  f" cleanup.txt の「{tag}」の行を消す")
        else:
            print(warn + ("" if sure["fields"] else ": 後から動く処理が fields を書き換えうる"))
    elif not removed:
        print(f"[WARN] {os.path.basename(a.file)} を削除できませんでした")
    else:
        print(f"原値復元: {a.label} {len(recs)} 件（{os.path.basename(a.file)} を削除）")
    return 0


def main():
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--target-org", required=True)
    r.add_argument("--file", required=True)
    r.add_argument("--sobject", required=True)
    r.add_argument("--id", required=True)
    r.add_argument("--fields")
    r.add_argument("--auto-fields")
    r.add_argument("--realtime", choices=["fields", "auto", "both"])
    r.add_argument("--realtime-name")
    t = sub.add_parser("restore")
    t.add_argument("--target-org", required=True)
    t.add_argument("--file", required=True)
    t.add_argument("--label", required=True)
    t.add_argument("--cleanup", required=True)
    t.add_argument("--fields-sure", required=True, choices=["0", "1"])
    t.add_argument("--auto-sure", required=True, choices=["0", "1"])
    t.add_argument("--async-writes", choices=["fields", "auto", "both"])
    t.add_argument("--unsure-on-save", choices=["fields", "auto", "both"])
    t.add_argument("--prior-settled", action="store_true")
    t.add_argument("--realtime", choices=["fields", "auto", "both"])
    t.add_argument("--realtime-name")
    a = ap.parse_args()
    if bool(a.realtime) != bool(a.realtime_name):
        ap.error("--realtime と --realtime-name は一緒に渡す")
    return cmd_record(a) if a.cmd == "record" else cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
