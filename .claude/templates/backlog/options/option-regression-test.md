# option-regression-test

## 何をするか

変更によって既存機能が壊れていないかを確認するリグレッションテスト。共通コンポーネント変更・影響範囲が広い修正後に実施する。

## 実行手順

1. 変更が影響する可能性のある既存機能を特定する:
   - investigation.md「## 影響範囲」と「## スコープ」の「### スコープ内の全量読込（Phase 3）」、validation-report.md「## Step 3: 影響範囲 再走査」の追加発見した参照元（変更対象を参照している・同じ保存で動くコンポーネント）
   - 共通ユーティリティを変更した場合: そのユーティリティを使う全機能
   - **組織の地図があれば**: `python scripts/python/sf-lineage/lineage.py who <変更した部品・項目…>` の「処理」「画面・帳票」区分（呼び出し元の画面・ボタン・フロー、値を写した先・数式・積み上げで再計算される項目）と、`save <変更したオブジェクト>`（保存で動くもの・波及先）。手で操作して確かめる機能の候補にする（[option-lineage-map.md](option-lineage-map.md)）
2. 既存テストを一括実行する（dry-run のため変更後のコードで実行され、Sandbox には永続化されない。`CI=true` は進捗表示の再描画で出力が数MBに膨らむのを防ぐ。Bash の timeout は 600000 を指定し、時間切れの場合は [sf-deploy-wait.md](../_partials/sf-deploy-wait.md) で結果を取る）:
   ```bash
   CI=true sf project deploy start --dry-run --source-dir force-app --target-org {sandbox-alias} \
     --test-level RunLocalTests --concise --wait 9 \
     --coverage-formatters json-summary --results-dir docs/logs/{issueID}/coverage-regression
   ```
3. テスト結果を確認する（変更前ベースラインとの差分比較は行わない設計。Phase 3.5 の regression-guard 統合により変更前の実測記録が撤廃されたため）:
   - 全テストが PASS しているか確認する
   - 変更対象クラス・トリガーのカバレッジが基準値（75% 以上）を満たしているか確認する
4. FAIL が出た場合（2. が時間切れで成否未確認なら、関連する FAIL と同じに扱う）:
   - 変更対象・手順1で挙げたコンポーネントと関連する FAIL か確認する
   - 関連する FAIL（実装バグ、または変更でテストの期待値が古くなった）→ backlog-tester の総合判定を FAIL にして Phase 4 に差し戻す
   - 無関係な FAIL（変更前から存在する可能性）→ `[要確認] 既存FAILの可能性` として記録し、本対応スコープでは修正しない
5. 手動での UI リグレッション確認（必要な場合）:
   - 変更の影響を受ける可能性のある機能を Sandbox で実際に操作する

## 出力

test-report.md に追記:

## リグレッションテスト結果

- 全テスト実行: {N} クラス / {N} メソッド
- テスト結果: PASS {N}/{N} / FAIL {N}（関連 {N} / 無関係・要確認 {N}）
- カバレッジ: {変更対象クラス・トリガー: N%}（基準 75% 以上）
- 問題: なし / あり（{内容}）
