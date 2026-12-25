# 通常経路から管理画面操作への切り替え

[backlog.md](../../commands/backlog.md) Phase 2 Step 4 の「対応形態の整合」で `{deploy_route}` を `normal` から `manual-operation` に変えるときに、main thread が行う（Phase 3・3.5 での決め直し、/test の NG・再開で Phase 2 に戻った場合、§同一セッション内の追加対応の新ラウンドで切り替わった場合も同じ）。1. は `{deploy_route}`・フロントマターを書き換える前に、2.〜5. は書き換えた後に行う。

管理画面操作の経路は Phase 3〜5 を行わない前提で作られている。通常経路の成果物が残ると、`deploy_route` を見ずに「あれば読む」読み手（/release・/close・pattern-curator・工数見積・/backlog Phase 0d）が、もう行わない計画を今の計画として読む。また、実装済みの変更が force-app と Sandbox に残り、管理画面操作の /release は force-app も本番のコードも見ないので、どこからも片付けられない。

**途中で止まったとき**: 再開で [resume-phase-routing.md](resume-phase-routing.md) の manual-operation の行がここに戻す（目印は、discussion-log.md の 2. の「開始:」の行の後に 5. の「完了:」の行が無いこと。「開始:」の前に止まったときは、resume が担当者に確かめてから戻す）。1. に当たる状態（1. を通らずに切り替えた課題）のうち、通常経路の手順書のまま途中のものは resume-phase-routing.md の先頭の行が先に止めるので、ここには来ない（その手順書で本番を変えていないもの・「（管理画面操作版）」の手順書の途中のものは来るが、本番の変更は resume の /release の分岐が先に案内し、片付けは手元のファイルしか触らない）。戻ったら、approach-plan.md「## 方針決定の経緯・根拠」に、最後の「開始」の行より後に書いた 3. の決定と一覧があればそれを使って聞き直さず（無ければ聞く）、2. の移し先を使い続け、終えたら resume の選択肢に進む。

## 1. 切り替える前の確認（本番リリースの途中なら切り替えない）

次のどれかに当たれば、/release の本番リリースが途中（手順書を作った・本番を変えた・差し戻した・ロールバックしたが、まだ終えていない）。管理画面操作の /release は通常経路の手順書も本番のコードも見ないので、`{deploy_route}` を変えずに止まり、そのことを担当者に伝える:
- `docs/logs/{issueID}/release-log.md` に「手順書生成:」の行があり、その最後の行より後に「リリース終了:」の行が無い（release-log.md や「手順書生成:」の行が無ければ当たらない）
- `docs/logs/{issueID}/prod-release-issue.md`（R{N} へ退避していない今の差し戻しの記録）がある

本番リリースの途中から管理画面操作に切り替える手順（/release でリリースをどう終えるか・その後どこから再開するか）はまだ無いので、進め方は担当者と決める（Claude は本番に書かない。③ まで終えているのに「リリース終了:」が無いだけなら、/release の「途中から再開する」で終えて記録してから、もう一度切り替えるよう添える）。止まるときは、discussion-log.md に `- {YYYY-MM-DD HH:MM} [main] 決定: 「管理画面操作への切り替えを保留（本番リリースの途中のため deploy_route は normal のまま）」` を書き、approach-plan.md「## 対応方針（結論）」の先頭に「（管理画面操作への切り替えは保留中。deploy_route は normal）」を添える（/release・/close が読む方針が、まだ切り替えていない方針と読まれないため）。この印は、のちに切り替える（1. を通る）ときか、切り替えをやめて Phase 2 Step 4 で結論を書き直すときに main thread が外す。

当たらなければ切り替えてよい（release-plan.md があっても、そのリリースは終えている）。「リリース終了:」より前の本番リリースは前のラウンドの成果として扱い、3. の対象にしない。

`docs/logs/{issueID}/` の直下に 4. の成果物も `implementation-start.md` も無ければ（通常経路の Phase 3 より前に決め直した）、2.〜5. は行わない。

## 2. 移し先を決める

`docs/logs/{issueID}/archive/normal-route-{YYYYMMDD-HHMM}/`（`archive/v{N}/` は Phase 1 完全やり直しの回数に使うので別の名前にする）を作り、discussion-log.md に `- {YYYY-MM-DD HH:MM} [main] 変更: 「通常経路からの切り替えの片付け 開始: {移し先のパス}」 理由: 「対応形態を管理画面操作に変えたため」`（[discussion-log-spec.md](discussion-log-spec.md) の書式）を書く。再入のときは、最後の「開始」の行より後に 5. の「完了」の行が無ければ、その移し先を使う。

## 3. force-app に残る変更の洗い出し

`implementation-start.md` が無ければ Phase 4 は force-app を変えていないので 4. へ。あれば、最後の本番リリースより後にこの課題で force-app を変えたファイルを挙げる（LWC・Aura はバンドルのフォルダ単位）:
- 変更・削除したファイル: `docs/logs/{issueID}/before-snapshot/` にあるもの（本番リリースの終わりに消えるので、あるのはそれより後の分）
- 作ったファイル: `find force-app -type f -newer docs/logs/{issueID}/implementation-start.md` のうち before-snapshot に無いもの。release-log.md に「リリース終了:」があれば、最後のその行から `YYYY-MM-DD HH:MM`（`/` 区切りも可）を取り出して `-newermt "{日時}"` も付ける。取り出せない（時刻が無いなど）・find の終了コードが 0 でないときは、`-newermt` を外して挙げ、全部を「要確認（前のラウンドで本番に出した可能性）」にする
- 作ったファイルは、[option-diff-review.md](options/option-diff-review.md) の「新規のファイルの照合」と同じく、implementation-plan.md「## 関連コンポーネント一覧」の変更種別「新規」の行・implementation-summary.md「## 変更を加えた資材一覧」の変更種別「新規追加」の行と照らす。当たらないもの（前から有るファイルが別の理由で新しくなった可能性もある）と、追加ラウンドがある課題で今回のラウンドの印（`【追加ラウンド{N}】`）の付いた行に当たらないものは「要確認」にする

挙げたものが無ければ 4. へ。あれば一覧を示して「実装済みの変更を force-app から戻しますか（戻す / 残す）」を担当者に聞く。「要確認」のものは別に並べ、戻すときにファイルごとに移すかを聞く（確かめていないものは移さない）。次を添える:
- 残すと、本番に出ないまま force-app（と Sandbox）に残る。ほかの課題の /release のチケット競合チェック（部品単位）にはこの課題が完了するまで出るが、完了した後はどこにも出ない。管理画面操作の /release を終えると before-snapshot が消え、残したコードを戻す写しも無くなる
- `.sandbox-deployed` があれば Sandbox にもデプロイ済みで、そのまま Phase 6 の管理画面の操作を Sandbox で確かめると、残ったコードの動きが結果に混ざる

決まったら、実行の前に、決定（戻す / 残す）・対象の一覧（要確認のものの扱いを含む）・理由を approach-plan.md「## 方針決定の経緯・根拠」に書く。

**戻す**（Phase 4 より前に実装コードを書かない決まりには当たらない。実装ではなく取り消し）:
- 戻す前に、今の force-app と before-snapshot の差を implementation-summary.md の説明と照らし、説明できない差（ほかの課題の変更など）があれば、そのファイルを戻すか担当者に確かめる
- 変更・削除したファイル: 今の force-app の版を 2. の移し先の `implemented/` に同じ相対パスで写してから（実装済みの版を残す。force-app は Git で管理しないことが多く、上書きすると戻せない）、before-snapshot から同じ相対パスで force-app に戻す。バンドルは、今のフォルダを `implemented/` の同じ相対パスへ移してから、写しのフォルダをコピーする（後から足したファイルを残さない）。再入のときは、`implemented/` に既にあるファイル・バンドルは写し直さず、force-app が既に before-snapshot と同じものは飛ばす
- 作ったファイル（要確認のものは担当者が移すとしたものだけ）: 2. の移し先の `created/` に同じ相対パスで移す（消さない）
- 移し先は作業場の片付け（`scripts/python/logs-cleanup/cleanup_logs.py`）で作業場と一緒に消えると伝える
- `.sandbox-deployed` があれば、戻した force-app の Sandbox への再デプロイと、作った資材の Sandbox からの削除は、担当者が決めて行うと伝える（Claude は Sandbox の資材を消さない）

## 4. 通常経路の成果物を移す

直下にあるものを 2. の移し先へ、次の順で移す（消さない）:
1. judgment-result*.json・.test-spec-round・.test-spec-policy・test-spec.md・release-issue*.md
2. 3. で「戻す」にしたとき・3. で挙げたものが無いとき・implementation-start.md が無いときは、implementation-start.md・implementation-summary.md・before-snapshot/・.sandbox-deployed。「残す」にしたときはこの4つを直下に残す（今の force-app・Sandbox の実態の記録で、ほかの課題の /release が `docs/logs/*/implementation-summary.md` をチケット競合チェックに読むため）
3. 最後に implementation-plan.md・validation-report.md・test-report.md

移さない: prod-release-issue*.md・release-log.md・release-plan.md・release-plan.R{N}.md（1. を通っていれば終えたリリースの記録で、本番の差し戻しの再開・/release・作業場の片付けの判定が使う）。release-plan.md が残るので、管理画面操作の /release で「本番リリース手順書は既に生成済みです」と聞かれたら「手順書を再生成する」を選ぶよう伝える。

/test の NG 修正の回数（judgment-result.R{N}.json）と Sandbox の差し戻しの回数（release-issue.R{N}.md）は、移すと 0 から数え直しになる（管理画面操作の経路では使わない。もう一度通常経路に戻したときは新しい対応として数える）。

## 5. 記録

discussion-log.md に `- {YYYY-MM-DD HH:MM} [main] 変更: 「通常経路からの切り替えの片付け 完了: {移し先のパス}（{戻した / 残した / 対象なし}）」 理由: 「対応形態を管理画面操作に変えたため」` を書く。そのあと Step 4 の「作業単位の記録」「記録後」の順に進む（再入のときは resume の選択肢に進む）。
