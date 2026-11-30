# option-knowledge-extraction

## 何をするか

今回の課題対応で得た知見・却下案・指摘パターンを `docs/logs/{issueID}/knowledge-extraction.md` にまとめる。Phase 6 の backlog-releaser Step 3.8 が、これを課題の正式な記録 `docs/knowledge/cases/{issueKey}.md` の「## 却下案・代替案」「## 教訓・再発防止」「## 調査・検討の経緯」に入れる（課題の判断・経緯は cases だけに書く。`docs/decisions.md` には書かない — [cases-format.md](../../common/cases-format.md)）。次の担当者が同種の問題に直面した時に活用できる知識を蓄積する。

## 実行手順

1. `docs/logs/{issueID}/discussion-log.md` を Read して今 Phase の議論・指摘・却下案を確認する（存在する場合のみ）

2. `docs/logs/{issueID}/approach-plan.md` の改版履歴テーブルと「## 対応方針（結論）」「## 方針決定の経緯・根拠」を Read する

3. 以下を「次の人に役立つ知見」として列挙する:

   **設計・実装の知見**:
   - 今回判明した制約（「この処理は〇〇の理由でこうしないと動かない」）
   - Salesforce の仕様で注意が必要な挙動
   - 回避策・ベストプラクティス
   - 想定と異なった動作・調査で判明した意外な事実

   **却下された案・ユーザーが好まないパターン**:
   - discussion-log.md で却下になった案と却下理由
   - ユーザーが明示的に「違う」「そうじゃない」と言った実装パターン
   - 「一見良さそうだが NGだった」設計上の落とし穴

   **繰り返し出た指摘・確認事項**:
   - 複数 Phase で同じテーマの指摘が出た場合はそのパターン
   - 「毎回業務側に確認が必要な判断ポイント」として汎用化できるもの

   → **「1 回限りの判断」や「この課題固有の事情」は記録不要**（cases の教訓が薄まるため）

4. `docs/logs/{issueID}/knowledge-extraction.md` に**書き直す**（毎回ファイル全体を今回の内容で書く。足さない。Phase 5 FAIL → Phase 4 → Phase 5 のやり直しや `/test` の自動修正で何度実行しても、同じ知見が重ならない。discussion-log.md・approach-plan.md は対応の全体を持っているので、前の回の内容も今回の列挙に入る）:

   ```markdown
   # {issueID} 知見抽出（{YYYY-MM-DD}）

   ## 設計・実装の知見
   - {制約・仕様の注意・回避策・意外な事実}（誰が決めた・確かめたか: approach-plan.md の【お客様】【担当者】の印、implementation-plan.md の判断は「ClaudeCode の判断」〔決めた人が担当者なら「担当者回答」〕）

   ## 却下された案
   - {検討したが却下した案}: {却下理由}

   ## 繰り返し出た指摘
   - {対応中に出たユーザー指摘で再利用価値があるもの}
   ```

   中身の無い節は「なし」と書く（見出しは残す）

5. 記録したことを test-report.md（Phase 5 実行時）または最終成果物に記録する

## 出力

`docs/logs/{issueID}/knowledge-extraction.md` を書き直す + 最終成果物に追記:

## 知見抽出

- 記録件数: {N} 件（knowledge-extraction.md。Phase 6 の Step 3.8 が cases に入れる）
- 主な内容: {概要}
