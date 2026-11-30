# Quality Gate（品質ゲート）— 詳細手順

作業完了前に担当エージェントのセルフレビュー → チェック担当の自動レビューを実行する。対象・起動条件は下表を参照（任意起動と明記された行は既定 OFF）。

## ゲート定義

| 作業の種類 | 実行エージェント | チェック担当 | チェック内容 |
|---|---|---|---|
| 設計書・要件定義書 | sf-architect | **reviewer** | 整合性・スコープ・受入基準の明確性・依頼との一致 |
| Apex / LWC / Flow / 権限・設定変更 実装（保守課題） | backlog-implementer | **backlog-validator**（Phase 3.5） | 担当者が決めた方針で課題が解決するか（決定方針のチェック・最重要）・コード品質・ガバナ制限・権限/FLS・テストカバレッジ／regression-guard で影響再走査 |
| force-app 直接変更（宣言的メタデータのみ・アドホック実装、/backlog 未経由。Apex/LWC/Flow/トリガー/バッチのコーディングは対象外 → `/backlog` 必須） | メインスレッド／assistant | **reviewer**（§軽微修正の4条件を満たす場合はスキップ可） | メタデータ品質・権限/FLS・スコープ整合性 |
| プログラム設計 JSON 生成（/sf-design、任意起動） | sf-design-step2 | **reviewer** | 生成した設計 JSON の整合性・スコープ・プレースホルダ残存・責務記述の妥当性 |

> `/sf-design` は中間設計 JSON（`*_design.json`）に対する任意 reviewer ゲートを持つ（既定 OFF・ユーザーが明示要求した場合のみ実行。詳細は `sf-design-step2.md` Phase 5.5）。`/sf-doc`・`/sf-memory` 等は reviewer ゲートを持たず、各 writer が読む品質の基準（`/sf-doc` は生成前ゲートの `templates/sf-doc/self-review-checklist.md`、`/sf-memory` は `sf-memory-quality.md`）が品質を担保する設計。生成物そのものの内容検証は、概要書（overview）は `check_sf_doc_overview.py`、オブジェクト定義書（objects）は `verify-obj-xlsx-output.py`（オブジェクト数突き合わせ）で、いずれも非ブロッキング post-check として対応済み。詳細は `self-review-checklist.md` §チェック後を参照。

## ゲートの動作

1. 担当エージェントが作業を完了
2. 自動的にチェック担当エージェントの基準でレビューを実行
3. **reviewer が Critical 指摘を1件以上出した場合**、`Task(subagent_type="finding-verifier")` で指摘の反証検証を行う（誤検知の除外。詳細は [finding-verifier.md](../agents/finding-verifier.md)）。渡す情報は Critical 指摘一覧＋対象ファイルパス。`REJECTED` 判定の指摘はユーザー提示から除外し、`CONFIRMED`/`PLAUSIBLE` のみ次のステップに進める。CONFIRMED/REJECTED の件数は完了報告に記録する（除外が本物の Critical を消していないか人間が事後確認できるようにするため）。Critical 0件（Warning/Info のみ）の場合は起動しない。**finding-verifier が起動失敗・タイムアウト等で結果を返さなかった場合は fail-open とし、全 Critical 指摘をそのまま提示する**（完了報告に「反証検証: 実行不可（未検証）」と明記。検証できないことを理由に指摘を握りつぶさない）
4. 問題あり: 問題点一覧 → 修正案提示 → ユーザー確認（reviewer / finding-verifier は指摘のみ。修正は担当エージェントが行う）
5. 問題なし: 「品質チェック通過」で完了

## 例外

- ユーザーが明示的に「レビュー不要」「スキップして」と指示した場合
- §軽微修正の4条件を全て満たす軽微修正
- 調査・デバッグ作業の途中経過

### 軽微修正の4条件（単一ソース）

以下の全条件を満たす修正を「軽微修正」とする。他ファイルからはこの節を `quality-gate.md §軽微修正の4条件` として参照する（本節が正規定義。他ファイルでの再定義・転記はしない）。

- ロジック変更なし
- 公開 API 変更なし
- データアクセス変更なし
- 権限・可視性・アクセス制御の変更なし
