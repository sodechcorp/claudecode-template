# sf project deploy start の待ち時間と時間切れ

Claude が Bash で実行する Sandbox への `sf project deploy start`（dry-run・本デプロイ）は、Bash の timeout に 600000 を指定し、コマンドに `--wait 9` を付ける（Bash の時間切れより先に sf が止まり、Deploy ID を出して返る）。

出力が `Status: Client Timeout`（`The command has timed out, although the deployment is still running`）で終わったとき、または Bash の時間切れで最後の `Status:` の行が無いときは、デプロイは組織で続いている。出力の `Deploy ID: 0Af…`（Preparing の段にも出る）を使い、次を Bash の timeout 600000 で実行する。`Status:` の行が `Succeeded`・`Failed`・`Canceled` のどれでもなければ（`Client Timeout` 等）同じコマンドを繰り返す。3回（約30分）で終わらなければ、成否は未確認として失敗と同じに扱う（エラー内容は「デプロイが時間切れで成否未確認（Deploy ID）」）:

```bash
CI=true sf project deploy report --job-id {Deploy ID} --target-org <alias> --wait 9 {元のコマンドの --coverage-formatters・--results-dir・--junit をそのまま}
```

- `--use-most-recent` は使わない（PC 全体の記録から最後に始めたデプロイを選ぶため、同じ PC の別のセッションが後から始めたデプロイの結果を読む）
- `sf project deploy report` は、デプロイが失敗していても exit 0 で返る。成否は `Status:` の行で判断し、元のコマンドで成功のときだけ続けていた処理（`&& …`）は `Succeeded` を確かめてから行う
- 結果（エラー・テストの失敗・カバレッジ・junit.xml）の読み方は元のコマンドと同じ

呼び出し元（利用箇所）:
- [backlog-tester.md](../../../agents/backlog-tester.md) Step 2
- [backlog-releaser.md](../../../agents/backlog-releaser.md) §2a. Sandbox の場合（2. の dry-run・4. のデプロイ）
- [option-regression-test.md](../options/option-regression-test.md) 2.
