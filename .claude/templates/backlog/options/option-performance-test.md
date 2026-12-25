# option-performance-test

## 何をするか

応答時間・大量データ時の動作・ガバナ制限余裕を確認するパフォーマンステストを実施する。

## 実行手順

1. パフォーマンスが問題になりうるシナリオを確認する:
   - 一覧表示・レポート（大量件数の描画）
   - バッチ処理・バルク処理（大量 DML）
   - 複雑な SOQL（多数の結合・条件）

   対象オブジェクトの件数を本番と Sandbox で並べる（本番は investigation.md の「データ量分析」「本番データ参照」の件数、無ければ本番で COUNT。`option-prod-select-reference` 準拠・許可不要）。Sandbox が本番より桁で少ないとき、または本番を読めないときは、大量件数のシナリオの判定に `[要確認: 本番データ未確認]` を付ける（Sandbox の件数で測った値は、本番の件数での時間・ガバナ使用量を表さない）。

2. Sandbox でパフォーマンス計測を実施する。Phase 5 は dry-run で変更したコードが Sandbox に無いので、Phase 5 では計測せず、出力の計測値を「未計測（dry-run）」にする（`/test` にも計測の工程は無い。件数から見て目安を超えうるシナリオは backlog-tester Step 0b「オプションで見つけた問題の扱い」の派生事項に出し〔コードを読んで確かめた欠陥（ループの中の SOQL 等）は手順 3.〕、計測が要るときは Sandbox にデプロイした後に次のとおり測る）。Apex のログの取り方は [option-apex-debug-log.md](option-apex-debug-log.md) の Step 1 の 1.（Sandbox 判定）と Step 2〜5 のとおり（Step 4 の「重要箇所を抽出」は不具合調査のイベントを先頭 100 行で切るので、代わりに `grep -E "[|](EXECUTION_STARTED|EXECUTION_FINISHED|SOQL_EXECUTE_BEGIN|SOQL_EXECUTE_END|USER_DEBUG)|Maximum CPU time|Number of SOQL queries" {ログ}` で読む）。Step 1 の 2. の既存ログは変更前の処理のログなので計測値に使わない。TraceFlag・DebugLevel を Tooling API で置き、計測する処理は Tooling API の executeAnonymous で実行し、終わったら TraceFlag を片付ける。`sf apex run` で実行したログはレベルが `APEX_CODE,DEBUG;APEX_PROFILING,INFO` に固定され `SOQL_EXECUTE_BEGIN`・`SOQL_EXECUTE_END` が出ないので、SOQL 1件ごとの行数・時間には使わない〔1 トランザクションの SOQL の総件数・CPU 時間は `LIMIT_USAGE_FOR_NS` に出るので読める〕。

   **Apex 実行時間**（計測値はログを取りながらの値。Step 2 の DebugLevel は ApexCode・Database が FINEST で、時間を伸ばしうる）:
   - 通常処理: 経過時間（DB の待ちを含む）。準備（テストデータの作成等）が無ければ `EXECUTION_STARTED` から `EXECUTION_FINISHED` までの行の括弧のナノ秒の差、準備があれば処理の直前・直後の `System.currentTimeMillis()` の差を `System.debug` で出した値。目安 < 1 秒
   - バッチ処理: execute 1回の CPU 時間（DML・SOQL の DB の時間を含まない）。`Database.executeBatch` は非同期で別のログになり、Step 3 でも実行しないので、匿名 Apex から `new {バッチクラス}().execute(null, {scope の件数〔既定 200〕のレコードのリスト})` と直接呼んで同じトランザクションで測る（Step 3 の実行前の確認と rollback のとおり。execute が BatchableContext を使うなどで直接呼べないときは「未計測（{理由}）」）。計測値は execute の直前・直後の `Limits.getCpuTime()` の差を `System.debug` で出した値（`LIMIT_USAGE_FOR_NS` の `Maximum CPU time` は準備の保存で動くトリガー・フローの分も含む）。匿名 Apex は同期の上限（`out of 10000`）で動き、超えると止まる（計測値は「≥ 10,000 ms（同期の上限で停止）」で NG）。目安 < 10,000 ms（非同期のバッチの上限は 60,000 ms）

   **SOQL 件数・ガバナ使用量**:
   - 総件数は `Number of SOQL queries`、1件ごとの行数・時間は `SOQL_EXECUTE_BEGIN`・`SOQL_EXECUTE_END` の行（時間は括弧のナノ秒の差）
   - 1 トランザクション内の SOQL 総件数（上限 100）の余裕を確認

   **LWC ロード時間**:
   - ブラウザの開発ツールで Network タブでの応答時間を確認
   - 目安: 画面ロード < 3 秒

3. 問題を発見した場合は、[backlog-tester.md](../../../agents/backlog-tester.md) Step 0b「オプションで見つけた問題の扱い」の範囲で実装を直す:
   - SOQL 最適化（インデックス・WHERE 条件改善）
   - キャッシュ活用（カスタム設定・Custom Metadata の事前ロード）

## 出力

test-report.md に追記（手順1で要確認になったシナリオの判定には `[要確認: 本番データ未確認]` を添える）:

## パフォーマンステスト結果

対象の件数（オブジェクトごとに1行）: {オブジェクト名} 本番 {N} 件（読めなければ「未確認」）/ Sandbox {N} 件

| シナリオ | 計測値 | 目安値 | 判定 | 対応 |
|---|---|---|---|---|
| Apex 実行時間（通常処理。経過時間） | {N} ms | < 1000 ms | OK / NG | {修正内容} |
| CPU 時間（バッチ処理。execute 1回） | {N} ms | < 10000 ms（非同期の上限 60000 ms） | OK / NG | {修正内容} |
| SOQL 件数 | {N} / 100 | < 80 | OK / NG | ... |
| LWC ロード | {N} ms | < 3000 ms | OK / NG | ... |

計測しなかった行（Phase 5 の dry-run を含む）は、計測値を「未計測（{理由}）」、判定を「—」にする。
