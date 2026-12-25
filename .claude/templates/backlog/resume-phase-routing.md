# 途中フェーズからの再開ルーティング

`docs/logs/{issueID}/` 配下の既存成果物の有無に応じて再開可能フェーズをテキストで列挙して選択を促す:

**`prod-release-issue.md` が存在する場合（本番リリース段階の差し戻し。`release-issue.md` より優先して判定し、存在すればこちらのみ処理する〔下の「差し戻し先が実装起因の失敗で、…」の行の例外を除く〕。両方存在する場合、`release-issue.md` は Sandbox 段階で既に解消済みの過去記録のため案内対象にしない〔その例外を除く〕）**: 本ファイルの他の分岐と異なり `/backlog` 内のフェーズではなく別コマンド（`/release`）への案内になるため、末尾の「選択されたフェーズの該当節へ進む」の対象にせずここで完結させる〔下の「差し戻し先が実装起因の失敗で、…」の行の例外を除く〕:
- `prod-release-issue.md` を Read し、記録されている差し戻し先（本番固有の失敗／実装起因の失敗／操作手順・方針の誤り。前の2つは release-preparer.md Phase 5 Step 2/3 の切り分けと同じ区分、3つ目は管理画面操作版）を確認する
- **差し戻し先が記録されていない**（release-preparer.md 7-4 の「それ以外」、release.md Step 5 の画面確認・③ の担当者確認の NG が作り、Step 5 の「不要・出し直す」で戻り先をまだ書いていない記録。「不要・受け入れ」で ③ の途中のものを含む。終えたリリースの記録は release.md Step 5 の「リリース終了:」と release-preparer.md Phase 5 の手順書の作り直しで R{N} へ退避される）: 本番リリースの途中のため、「`/release {issueID}` を再起動し、「途中から再開する」を選んでください（release.md の続き〔ロールバックの要否の確認・ロールバック手順・③ の担当者確認〕から進みます）」と案内する。`/backlog` の再開は行わない
- **差し戻し先が実装起因の失敗で、`investigation.md` の `deploy_route` が `manual-operation` でなく、`validation-report.md` の「## 総合判定」が「再検証待ち」「Phase 3（実装方針）に戻る」「Phase 2 に戻る」のどれか、または `test-report.md` の `/test` の判定（下の「`test-report.md` の判定の読み方」の行のとおり、`## テスト結果:` の見出しより後の最初の `### 総合判定` の次の行。`## テスト結果:` が無ければ Phase 5 の判定。ファイルの中で先にあるスモーク確認結果の判定を読まない）が `PASS`・`条件付きPASS` で始まらない**（差し戻しを受けて Phase 3・3.5 をやり直している、Phase 4 を始めた〔`再テスト待ち`〕、Phase 5・`/test` が NG を出した）: この節の残りの行は当てはめず（最後の行の差し戻し回数の確認は行う）、下の「上のどちらにも当たらない場合」の分岐から判定する（その前の `release-log.md` の確認は行わない）。下の分岐で `release-issue.md` の行まで進むときは、その現象・差し戻し理由を添えて本番の差し戻しより後の Sandbox のリリースの差し戻しかを担当者に確かめ、前のもの（解消済み）なら無いものとして判定する。下の分岐で選択肢を出すときは（選択肢を出さずに `/test` の続きを行う行でも先に）prod-release-issue.md の差し戻し理由を1行添え、`/test` の再実行・Phase 6（再デプロイだけ）の推奨は付けない（その差し戻しをまだ直していなければ、その旨を添える）
- **本番固有の失敗**（org drift・権限不足・API バージョン不整合等）: 「原因を解消した上で `/release {issueID}` を再実行してください（release-preparer が資材マニフェスト・ドリフト確認を再チェックします）」と案内する。`/backlog` の再開は行わない
- **実装起因の失敗**（デプロイ対象コード自体のロジック・カバレッジ不足等）: 「Phase 4（実装修正）から / 中止 のどれにしますか？」と確認する。選択後は Phase 4 実施 → 完了後 `/test {issueID}` → `/release {issueID}` の順で再実施するよう案内する
- **操作手順・方針の誤り**（管理画面操作版。操作ステップの抜け・誤り、管理画面の操作では要求を満たせない等）: 「Phase 6（操作手順の作り直し）から / Phase 2（対応方針）から / 中止 のどれにしますか？」と確認する（`investigation.md` の `deploy_route` が `manual-operation` でなければ〔`/release` の「操作だけで進める」で作った手順書〕、Phase 6 の代わりに「変更記録（と implementation-plan.md「## データ移行計画」）の操作の記述を直して `/release {issueID}` を再実行」を選択肢にし、選ばれたらそう案内して `/backlog` の再開は行わない）。選択後は prod-release-issue.md の差し戻し理由を踏まえて該当 Phase から進める（Phase 2 で通常経路に変われば `/test` も要るため、`/release {issueID}` までの案内は `/backlog` の完了報告に従う）
- 分岐を提示する前に `docs/logs/{issueID}/` 配下の `prod-release-issue.R{N}.md` の最大回次番号 N（＝本番リリースからの過去の差し戻し回数。欠番があってもファイル数ではなく最大値を基準にする）を確認する。現在の `prod-release-issue.md`（今回分）を含めた通算差し戻し回数（N から差し戻し先が記録されていない R の数を引き、今回分を足した数。受け入れ等で差し戻さなかった記録は数えない）が4回目以上に達している場合は「本番リリースの差し戻しが繰り返されています。業務担当者との打ち合わせを推奨します」を添えて提示する

**`prod-release-issue.md` が無く、`release-log.md` の最後の「手順書生成:」行より後に本番変更の記録（定義は [release-preparer.md](../../agents/release-preparer.md) Phase 4 冒頭）があり、その後に「リリース終了:」が無い場合**（`/release` の引き渡しの途中で本番が変わっている。Step 4 の6. の管理画面操作・データ更新のエラーでロールバック手順を渡している途中、② の途中、Phase 7・③ の途中等）: 「`/release {issueID}` を再起動し、「途中から再開する」を選んでください（release-log.md の最後の記録の続きから進みます）」と案内し、`/backlog` の再開は行わない（本番が変わる前〔dry-run のエラーの切り分け待ち等〕は下の分岐へ進む）

上のどちらにも当たらない場合、以下の分岐（いずれも `/backlog` 内のフェーズへの再開）に進む:

- `validation-report.md` の「## 総合判定」が「再検証待ち」「Phase 3（実装方針）に戻る」「Phase 2 に戻る」のどれか（Phase 3・3.5 を始めた後で Phase 3.5 の判定が出ていない、または Phase 3.5・Phase 5・`/test` の差し戻しで戻ると決まった後で Phase 3 を始めていない。`release-issue.md`・`test-report.md` があっても下の行より先にこちら） → 再検証待ちは「Phase 3.5（実装前検証）から / Phase 3（実装方針）から / 中止 のどれにしますか？」、それ以外は総合判定と理由（`/test` の差し戻しなら discussion-log.md の戻り理由も）を添えて「Phase 2（対応方針の決定）から / Phase 3（実装方針）から / 中止 のどれにしますか？」（判定に「（/test の NG」が付いていれば「Phase 3.5（今の計画のまま再判定）から」も出し、選んだら /test の判断と違うと考える担当者の理由を discussion-log.md に `[user → main] 指摘:` で書いてから進む。`investigation.md` のフロントマターの `deploy_route` が `manual-operation` ならこの行は飛ばす）
- `investigation.md` のフロントマターの `deploy_route` が `manual-operation` で `approach-plan.md` 存在（Phase 3〜5 を行わない。`release-issue.md`・`test-report.md`・`validation-report.md`・`implementation-plan.md` は通常経路だったときの古い記録なので、あっても下の行より先にこちら） → `manual-operation-steps.md` があれば「Phase 6（管理画面操作の引き渡しの続き）から / Phase 6（管理画面操作手順の作成からやり直し。backlog-releaser の完了報告が出ていない・手順が誤っていた場合）から / Phase 2（対応方針の決定）から / 中止 のどれにしますか？」、無ければ「Phase 6（管理画面操作手順の作成）から / Phase 2（対応方針の決定）から / 中止 のどれにしますか？」（Phase 6 の前に、approach-plan.md の「## 方針決定の経緯・根拠」に [backlog.md](../../commands/backlog.md) Phase 2 の末尾の `manual-operation` の簡易の方針チェックの記録が無ければ先に行い、問題があれば担当者に伝えて止まる）。引き渡しの続きは、manual-operation-steps.md の「操作ステップ」のうち Sandbox で終えたステップ・飛ばしたステップを担当者に確かめてから、backlog.md Phase 6 の「管理画面操作手順書（2b）がある場合」を接続先の確認から行い、タスク化するときに終えた・飛ばしたステップを completed にして、残りの先頭から渡す（残りが無ければ確認事項から。確認事項・ドキュメント更新通知・`/release` の案内・締め〔締めが最後〕も同じ節のとおり。releaser の知見の確認〔backlog-releaser.md §3.6 の 3.・§3.9 の Step C〕は、ドキュメント更新通知の後・`/release` の案内の前に、本体が §3.6 のスキップ判定と 1.〜3.・§3.9 のスキップ判定と Step A〜C を行って出す〔前の会話で答えを受けていれば、pitfalls は類似判定で重ならず、全社共有は印で聞き直さない〕）
- `release-issue.md` 存在 → まず `release-issue.md` を Read し、記録されている差し戻し先 Phase（Phase 4 または Phase 5）を確認したうえで選択肢を出す（**Sandbox リリース段階〔backlog-releaser.md〕の差し戻し専用。本番リリース段階〔release-preparer.md〕の差し戻しは上記 `prod-release-issue.md` を参照**）:
  - 差し戻し先が Phase 4（実装ロジック起因の挙動不良・原因の切り分けが困難） → release-issue.md の差し戻し理由を1行添えて「Phase 4（実装修正）から / Phase 5（スモーク確認）から / Phase 6（リリース）から再試行 / 中止 のどれにしますか？」
  - 差し戻し先が Phase 5（デプロイ失敗等・dry-run で検知可能な問題） → 「Phase 5（スモーク確認）から / Phase 6（リリース）から再試行 / 中止 のどれにしますか？」
  - 分岐を提示する前に `docs/logs/{issueID}/` 配下の `release-issue.R{N}.md` の最大回次番号 N（＝ Phase 6 からの過去の差し戻し回数。欠番があってもファイル数ではなく最大値を基準にする）を確認する。現在の `release-issue.md`（今回分）を含めた通算差し戻し回数（N + 今回分）が4回目以上に達している場合は「Phase 6 からの差し戻しが繰り返されています。業務担当者との打ち合わせを推奨します」を添えて提示する。
  - 選択後: 把握済みの差し戻し理由・現象・ログを踏まえて該当フェーズを実施する
- `test-report.md` の判定の読み方（下の `test-report.md` の行に共通）: test-report.md には2種類の判定がある。`/test` の判定＝`## テスト結果:` の見出しより後の最初の `### 総合判定` の次の行。Phase 5 の判定＝`## スモーク確認結果` の見出しより後の最初の `### 総合判定` の次の行（backlog-tester が書く。`/test` の Phase F が test-report.md を作り直すと消え、そのあと Phase 4・5 をやり直すと足される）。下の行の「`### 総合判定` の直後の行」は `/test` の判定を指す（行の選択肢と `judgment-result.json` の見方は `/test` の結果のためのもの）。`## テスト結果:` が無い（`/test` をまだしていない）ときは下の `/test` の判定の行を当てはめず、Phase 5 の判定で「Phase 5 の判定で振り分ける」の行を当てはめる
- `test-report.md` 存在 **かつ** `### 総合判定` の直後の行が `FAIL` で始まる → 「Phase 4（/test NG 修正）から / Phase 6（再デプロイだけ。今の force-app を Sandbox にデプロイしていない場合）から / `/test {issueID}` を再実行（実装・設定・方針を直さない NG だけの場合）/ 中止 のどれにしますか？」（`judgment-result.json` の `ng_list` の `ng_type` が `未実行`・`証跡不正`・`命名不一致` だけで、`未実行` の `reason` に「他の証跡の NG」または「アンカー「…」が…見つからず」を含むものが無ければ `/test` の再実行を推奨として添える（アンカー未検出は、再実行の前に証跡を見る。test.md「NG があった場合の差し戻し」手順1 の表）。`/test` の再実行を選んだ場合は `/backlog` を再開せず、`/test {issueID}` の起動〔test-spec.md を直す TC があれば直してから〕を案内して終える）
  - 分岐を提示する前に `test-fail-routing.md §ループ上限` のループ回次を確認する（`docs/logs/{issueID}/` 配下の `judgment-result.R{N}.json` の最大回次番号 N = これまでの NG 修正回数。欠番があってもファイル数ではなく最大値を基準にする）。既に上限（3回）に達している場合は「差し戻し上限に達しています。業務担当者との打ち合わせを推奨します」を添えて提示する。
  - 選択後: Phase 4 で修正 → Phase 5（dry-run）→ Phase 6（Sandbox 再デプロイ）→ `/test` 再実行（Phase 6 を選んだ場合は Phase 6 → `/test` 再実行）
- `test-report.md` 存在 **かつ** `### 総合判定` の直後の行が `条件付きPASS` で始まる → 「追加ラウンド（test-report.md の「## 受入基準再確認」の後付け要件・未対応を新しい情報にして、[backlog.md §同一セッション内の追加対応](../../commands/backlog.md#同一セッション内の追加対応ルールの常駐化) の新ラウンドとして進める）/ Phase 6（リリース、要確認を許容して進める）から / 中止 のどれにしますか？」
- `test-report.md` 存在 **かつ** `### 総合判定` の直後の行が `PASS` で始まる → 「Phase 6（リリース）から再試行 / 中止 のどれにしますか？」
- `test-report.md` 存在 **かつ** `### 総合判定` の直後の行が `AI判定待ちあり` で始まる → `/test` の AI 判定（Phase D-2）が完了していない。[test.md](../../commands/test.md) の Phase D-2 から Phase G まで（D-2・E・F・F-1・F-2・G）だけを、`docs/logs/{issueID}/.test-context.json` の値で実施し、test.md の「完了報告フォーマット」で報告して終える（`/test` 全体は再実行しない。`/backlog` の再開は行わない。`.test-context.json` が無ければ `/test {issueID}` の再実行を案内する）
- `test-report.md` 存在 **かつ** `### 総合判定` の直後の行が `受入基準再確認待ち` で始まる → `/test` の受入基準再確認が完了していない。[test.md](../../commands/test.md) の「Phase F-1: 受入基準再確認」と「Phase G: 証跡を共有フォルダへ保存」（共有フォルダが既に同じ内容なら書き込まない）だけを `{log_dir}`=`docs/logs/{issueID}`・`{judgment_path}`=`docs/logs/{issueID}/judgment-result.json`・`{project_dir}`=プロジェクトルートで実施し、test.md の「完了報告フォーマット」で報告して終える（`/test` 全体の再実行は不要。`/backlog` の再開は行わない。Backlog に接続できず完了できない場合は理由を提示して止まる）
- `test-report.md` 存在 **かつ** `### 総合判定` の直後の行が `再テスト待ち` で始まる（Phase 4 で再実装を始めた、または /test が途中で止まった） → Phase 5 の判定があり `再テスト待ち` 以外なら（Phase 4 で再実装した後に Phase 5 を終えた）、その値で下の「Phase 5 の判定で振り分ける」の行を当てはめる（上の `/test` の FAIL／条件付きPASS／PASS の行は当てはめない）。それ以外は「Phase 4（実装）から / Phase 5（スモーク確認）から / `/test {issueID}` を再実行（再実装していない場合）/ 中止 のどれにしますか？」（`/test` の再実行を選んだ場合は `/backlog` を再開せず、`/test {issueID}` の起動を案内して終える）
- **Phase 5 の判定で振り分ける**（`## テスト結果:` が無いとき、または上の `再テスト待ち` の行から）: `FAIL` → スモーク確認結果の NG 原因を1行添えて「Phase 4（Phase 5 の NG 修正）から / Phase 5（スモーク確認）から再実行 / 中止 のどれにしますか？」（NG 原因が「計画修正が必要（Phase 3 戻り）」の場合は、Phase 5 が validation-report.md を「Phase 3（実装方針）に戻る」に書き換えているので、上の validation-report.md の行が先に当たる）／`条件付きPASS` → 「Phase 4（テスト追加）から / Phase 6（カバレッジ未検証を承知で本デプロイ）から / 中止 のどれにしますか？」／`PASS` → 「Phase 6（リリース）から再試行 / 中止 のどれにしますか？」（`docs/logs/{issueID}/.sandbox-deployed` があり、その後 force-app が変わっていない〔Phase 6 のデプロイまで済んだ。[test.md](../../commands/test.md) Phase A 手順3.5 と同じ確かめ方。`/test` は始めに test-report.md を書き換えるので、`/test` が途中で止まった再開でも崩れないよう test-report.md との新旧では比べない〕ときは「`/test {issueID}` を実行」を先頭に足す。選んだ場合は `/backlog` を再開せず、`/test {issueID}` の起動を案内して終える）／`再テスト待ち`（Phase 4 で再実装を始め、Phase 5 を終えていない） → 「Phase 4（実装）から / Phase 5（スモーク確認）から / 中止 のどれにしますか？」
- `validation-report.md` 存在（test-report.md なし） → 「## 総合判定」を確認してから提示する:
  - 「Phase 4（実装）へ進んでよい」→ 「Phase 4（実装）から / Phase 3.5（実装前検証）から / 中止 のどれにしますか？」
  - 「技術確認待ち」→ 総合判定と理由を添えて「Phase 2（対応方針の決定）から / Phase 3（実装方針）から / 中止 のどれにしますか？」（判定が Phase 4 以外のまま実装に入らない。理由が「未確定あり」〔`## 必須確認（計画間整合・改版履歴）` の「Q 答え未確定の有無」が `未確定あり: …`〕なら、その判断ポイントを添えて「回答して Phase 3.5 から〔[backlog.md](../../commands/backlog.md) Phase 3.5 の表の「技術確認待ち」の行のとおり回答を反映して再実行〕/ Phase 2（対応方針の決定）から / 中止 のどれにしますか？」。理由が「regression-guard 未実行」「エビデンス結果未受領」〔validation-report.md の Step 2-3・Step 5 の記録〕で「未確定あり」が無ければ「Phase 3.5（実装前検証を Step A・B からやり直す）から / Phase 3（実装方針）から / 中止 のどれにしますか？」）
- `implementation-plan.md` 存在（validation-report.md なし） → 「Phase 3.5（実装前検証）から / Phase 3（実装方針確定）から / 中止 のどれにしますか？」
- `approach-plan.md` 存在（implementation-plan.md なし） → 「Phase 3（実装方針）から / Phase 2（対応方針の決定）から / 中止 のどれにしますか？」
- `investigation.md` のみ存在 → `investigation.md` フロントマターの `issue_type` を確認し、以下の通り選択肢を提示する:
  - フロントマターに `issue_type` が無い（Phase 1 完了時に書き込まれるため、調査途中で中断したファイル） → 「Phase 1 から再調査 / 中止 のどれにしますか？」
  - `issue_type` = `バグ` → 「Phase 1.6（Sandbox 仮説検証）から / 中止 のどれにしますか？」（hypothesis-verification.md の「## 結論」の本文が `集計前` の1行でなく〔backlog-repro-runner.md Step 5-0 が実行の始めに書き、Step 8 が置き換える〕、その採用候補仮説・除外仮説・検証不可の行に investigation.md の H 番号が全てあるとき〔最後の Phase 1.6 が結論の集計まで終わり、その後に仮説を足していない〕は、Phase 1.6 を実行せずに、「## 結論」の件数で [phase1-6-sandbox-verification.md](phase1-6-sandbox-verification.md) の「Phase 1.6 完了後の分岐」を当てはめる。② ③ は「Phase 2（対応方針確定）から / 中止 のどれにしますか？」〔③ でその行の retrieve・ユーザーへの確認が要る仮説があり、`docs/logs/{issueID}/repro/org-retrieve/` の中身でも investigation.md の「## 業務側からの追加情報」でもまだ確かめられていなければ、Phase 2 の前にそれを行う〕、④ はその行から続ける。ただし discussion-log.md の改版履歴で、最後の `Phase1-完全やり直し` の行より後の最後の `Phase1.6-仮説検証` の行の理由にある H 番号の集合が、「## 結論」の採用候補仮説・除外仮説・検証不可の行の H 番号の集合と同じなら（どちらも範囲は展開し、順序は問わない。行が無い・H 番号の無い古い行は一致しないとみなす）、④ と決めて回数の行を足した後に止まっているので、行は足さない。このとき investigation.md に「## 仮説補充結果（Phase 1 再入）」が無ければ〔再入が仮説を足す前に止まった〕phase1-6-sandbox-verification.md の「Phase 1 再入（仮説補充）の起動方法」から続け、あれば〔再入が新仮説なしで返った〕再入を起動せず、④ の「仮説が尽きている可能性があります…」から担当者に聞く）
  - `issue_type` = `問い合わせ` → 「Phase 2（対応方針確定）から / 中止 のどれにしますか？」
  - `issue_type` = `追加要望` / `その他` → 「Phase 2（対応方針確定）から / 中止 のどれにしますか？」

選択されたフェーズの該当節へ進む。前フェーズの成果物は再生成せず保持する。

### Phase 5/6 から Phase 1 完全やり直し

Phase 5 または Phase 6 で根本的な問題（原因誤特定・スコープ根本見直し等）が発覚し、Phase 1 からの再調査が必要な場合:

1. **既存成果物のアーカイブ**:
   - `docs/logs/{issueID}/` 配下の全 MD を `docs/logs/{issueID}/archive/v{N}/` に移動する
   - `N` は既存の `archive/v*/` の最大番号 + 1（初回は v1。欠番があってもフォルダ数ではなく最大値を基準にする）
   - `docs/logs/{issueID}/discussion-log.md` はアーカイブせず残存させ、「v{N} やり直し理由: {理由}」と、改版履歴に `Phase1-完全やり直し` の行（[discussion-log-spec.md](discussion-log-spec.md) の書式。通算回次は N）を追記してから続行

2. **Phase 1 から再起動**:
   - /backlog コマンドを再起動し、「既存 investigation.md が見当たらない場合の新規フロー」として Phase 1 から実施
   - やり直し理由は discussion-log.md に記録済みのため、investigator は冒頭で discussion-log.md を Read して経緯を把握してから調査を開始する

3. **ループ上限への影響**:
   - 今回の N が 2 以上（通算で Phase 1 完全やり直しが 2 回以上）なら、ユーザーに「課題の根本的な見直しが必要な可能性があります」と案内してから続行する
