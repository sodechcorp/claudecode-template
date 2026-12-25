# option-cross-review

## 何をするか

権限 / FLS・副作用・類似実装整合の 3 点を一括確認する多角レビュー。実装計画を「別の視点」から見直す。

> **対象範囲**: 本オプションは Phase 3.5（実装前）で実行され、既存コード・実装計画を対象とする。Phase 4 で実際に書かれる新規コードそのものの FLS/CRUD 検証は Phase 5（backlog-tester）が担当する。

## 実行手順

### 1. 権限 / FLS 確認

実コードを Grep して以下の各観点の対応有無を確認する（Apex を含まない変更は、表のコードの行〔プロファイル / 権限セット以外の行〕を「対象外」とする）:

| 観点 | 確認内容 |
|---|---|
| プロファイル / 権限セット | 変更オブジェクトへの CRUD 権限設定（allowCreate/allowRead/allowEdit/allowDelete。追加するオブジェクトは下の「新規の項目・オブジェクト」） |
| FLS 項目レベル | `Schema.sObjectType.{Object}.fields.{Field}.isAccessible()` 等の enforcement |
| オブジェクト権限（コード） | DML 前の `Schema.sObjectType.{Object}.isCreateable()`・`isUpdateable()`・`isDeletable()` 等 |
| Apex `with sharing` | クラス宣言が `with sharing` か `without sharing` か `inherited sharing` か |
| SOQL `WITH SECURITY_ENFORCED` | クエリ単位の enforcement 有無（`WITH USER_MODE` も） |
| DML `Security.stripInaccessible` | 書き込み時のフィールドアクセス制御（`insert as user`・`AccessLevel.USER_MODE` も） |

- 新規の項目・オブジェクトを追加する場合: 付与（項目の FLS・オブジェクトの CRUD）は Phase 4 で implementer が [new-metadata-permissions-checklist.md](../../common/new-metadata-permissions-checklist.md) に従って行う。force-app・実装計画に付与がまだ無いことは懸念点・NG 項目・Phase 3 戻りにせず「Phase 4 で付与」と書く（決定方針が付与先を決めているのに計画に無いのは、必須確認0 の「抜け」）。実装計画に付与先が書かれていれば、それで必要なユーザーに足りるかを見る
- 既存の項目・オブジェクトを変更する場合と、既存の項目・オブジェクトを計画の変更で新たに読み書きする場合（追加するものは上の箇条）: 実行するユーザー（実装計画の利用者のプロファイル / 権限セット。force-app、無ければ組織で確かめる）にその FLS・CRUD があるかを確かめる。無くて、その読み書きがユーザーの権限で動く（画面・LWC の Lightning Data Service・ユーザーコンテキストのフロー・表の FLS・CRUD を強制する行〔`with sharing` 以外〕のどれか）なら、付与か扱いが実装計画にあるかを見る。無ければ要戻り（Phase 3）

### 2. 副作用確認

implementation-plan.md の副作用調査結果（backlog-planner B-2「副作用」。「副作用許容判断」の判断ポイント、または「### 判断ポイント化しなかったカテゴリ」〔0件時は「### 判断ポイントなし（全カテゴリ一意確定）」〕の「副作用」行）と、実装計画の内容を照合する:
- 実装計画で副作用が「考慮済み」となっているか
- 「抑制する」と決めた副作用が実際に抑制できる実装になっているか
- 「許容する」と決めた副作用が今も許容できるか再確認する

### 3. 類似実装整合

implementation-plan.md の実装案と、既存の類似実装を比較する:
- 命名規則・コーディングスタイルが統一されているか
- エラーハンドリングの方式が統一されているか
- 今回の実装を見た次の開発者が混乱しないか

## 出力

validation-report.md の `## Step 4: クロスレビュー` 表（[backlog-validator.md](../../../agents/backlog-validator.md) §出力形式）の各行に記録する。権限/FLS 行の確認結果には手順 1 の各観点の結果（「対象外」「Phase 4 で付与」を含む）を書く。
