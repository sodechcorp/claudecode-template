# [プロジェクト名] - プロジェクト固有ルール

> このファイルをプロジェクトフォルダの直下に「CLAUDE.md」として配置する。
> `.claude/CLAUDE.md`（共通ルール）と同時にコンテキストへ読み込まれる（Claude Code公式仕様: `./CLAUDE.md` `./.claude/CLAUDE.md` は共に project-level の auto-load 対象）。**矛盾する記述がある場合にどちらが優先されるかは公式に保証されていない**ため、本ファイルには共通ルールと矛盾する内容を書かない（数値基準を上書きするときは、優先を明記した §プロジェクト固有の品質基準 に書く）。
> 不要なセクションは削除してよい。共通ルールで十分なセクションは記載不要。

> このプロジェクトは [3 層メモリ設計](.claude/CLAUDE.md#メモリ設計3-層) に従う。
> - 共通ルール: `.claude/CLAUDE.md`
> - 個人プロファイル: ClaudeCode Auto Memory（設定不要・自動）
> - 案件固有メタデータ: `docs/`（`/sf-memory` で生成・全エージェントが消費）
>
> **業務・組織・事業・データ・税務に関わる質問は、記憶で答えず `docs/_README.md` を起点に該当ファイルを読んでから答える**（共通ルール §[確証なし時の行動原則](.claude/CLAUDE.md#確証なし時の行動原則全エージェント共通)）。
> **`docs/_README.md` が存在しない場合**: `/sf-memory` が未実行の可能性がある。「`docs/_README.md` が見当たりません。`/sf-memory` が未実行の可能性があります」と伝えた上で、[不確実マーカー](.claude/templates/common/uncertainty-marker-spec.md)（`[組織未調査]`・`[資料未確認]`・`[推定]`。付ける場面は [sf-context-load-phase0.md](.claude/templates/common/sf-context-load-phase0.md)「該当コンテキストなし」）に従って回答する。欠落していても黙って推測で答えない。

---

## Salesforce組織情報

| 環境 | org alias | 用途 | denyパターン一致 |
|---|---|---|---|
| 開発 | `project-dev` | 開発・動作確認 | — |
| ステージング | `project-stg` | テスト・検証 | — |
| 本番 | `project-prod` | 本番（Claude は書き込まない。リリースは `/release` の手順で担当者が実行） | `*prod*` ✓ |

> **接続先確認ルール**: 接続先は `SELECT IsSandbox FROM Organization` でセッション中にライブ確認する（固定値をここに書かない）。`IsSandbox` が false（取得できないときを含む）の接続時のみ DML・デプロイ・force-app 書き込みを禁止する。Sandbox 接続時は DML・テスト・デプロイ可（メールが届きうる操作の前は共通ルール §Sandbox 検証時のメール到達 の確認を通す）。

> ⚠️ denyパターン一致が ✓ でない本番 alias を設定した場合は、プロジェクト直下に `.prod-aliases`（1行1 alias、`#` コメント可）を作成しそのエイリアス名を追記すること（例: `gf-main`）。`.claude/hooks/pre-operation.js` が読み込みハードブロックに追加する。`settings.json` の deny ルールへの追記は `/upgrade` で上書きされ消えるため非推奨（`.prod-aliases` はプロジェクト固有ファイルのため `/upgrade` の対象外）。

<!-- Sandbox 検証の確認で止まらないための設定（.claude/templates/common/sandbox-alias-check.md が読む）。担当者が書く（Claude は記入しない）。使うときはコメントの外に1行ずつ書き、コメント内の行は設定として数えない:
テスト用許可メールドメイン: {自社・テスト用のドメイン。お客様のドメインは書かない}
Sandbox から呼んでよい接続先: {Sandbox 用の接続先ホスト。Slack はテスト用のワークスペース ID}
-->

---

## 命名規則

> ※ `{PREFIX}` はプロジェクト略称のプレースホルダー。実際の略称に置き換えること（例: 営業支援なら `SFA_`、受注管理なら `OM_` 等）。

| 対象 | ルール | 例 |
|---|---|---|
| カスタムオブジェクト | `PREFIX_` プレフィックス | `{PREFIX}_Order__c` |
| カスタム項目 | `PREFIX_` プレフィックス | `{PREFIX}_Status__c` |
| Apexクラス | `PREFIX` プレフィックス | `{PREFIX}OrderService` |
| LWCコンポーネント | camelCase | `{prefix}OrderList` |
| フロー | 種別_機能名 | `Screen_OrderCreate` |
| 権限セット | `PREFIX_` プレフィックス | `{PREFIX}_SalesUser` |

---

## Salesforce 権限ポリシー

> **Sandbox 内の軽微な変更は確認不要**: プロファイル・権限セットのラベル変更、既存の付与設定の調整等、Sandbox 内で完結し実害のない操作は確認を取らずに実施してよい。確認・一言連絡が必要なのは (a) 本番に関わる操作（Claude は本番に書き込まない。本番への適用は `/release` の手順で担当者が行う）、(b) 顧客への通知・メール送信を伴う操作、(c) 下記の恒久的な権限設計判断（新規権限セットの作成、その他プロファイルへの新規付与方針の決定）に限る。(c) は「止めて承認を待つ」のではなく、方針を一言伝えた上でそのまま実施してよい（問題があれば後から指摘を受けて直す）。

- **新規メタデータ（項目・オブジェクト・レコードタイプ・タブ・Apex・フロー）を作成したときは、権限・基本設定（FLS・オブジェクト権限・タブ表示・レイアウト割当・レコードタイプ割当・クラスアクセス等）を必ず確認・設定する**
  - **付与方針の詳細**: `.claude/templates/common/new-metadata-permissions-checklist.md` 参照
- **権限セット（PermissionSet）の新規作成・その他プロファイルへの新規付与方針は案件仕様に依存する設計判断のため、方針をユーザーに一言伝えてから進める**（Sandbox内でのラベル変更・既存設定の調整は確認不要）
- プロファイルの構造的再設計（既存アクセス剥奪・大規模変更）を**本番リリースに含めるかは担当者が決める**（Claude は本番に適用しない。Sandbox内での実施・検証自体は確認不要）
- （プロジェクト固有の権限ルールをここに記載）

---

## 主要カスタムオブジェクト

| オブジェクト名 | API名 | 概要 |
|---|---|---|
| | | |

---

## プロジェクト資材

| 資材 | 場所 | 生成コマンド | 生成タイミング | 備考 |
|---|---|---|---|---|
| 組織プロフィール・要件定義 | `docs/overview/` `docs/requirements/` | `/sf-memory` | プロジェクト開始時・変更時 | 組織概要・用語集・AS-IS/TO-BE・要件一覧 |
| 業務フロー・ユースケース一覧 | `docs/flow/` | `/sf-memory` | プロジェクト開始時・変更時 | 業務フロー図・スイムレーン定義 |
| システム構成図データ | `docs/architecture/` | `/sf-memory` | プロジェクト開始時・変更時 | system.json |
| オブジェクト・項目定義書（Markdown） | `docs/catalog/` | `/sf-memory` | プロジェクト開始時・オブジェクト変更時 | オブジェクト・項目構成。Claude記憶形成用 |
| オブジェクト・項目定義書（Excel/PowerPoint） | `docs/` 任意 | `/sf-doc` | 成果物提出・共有時 | 正式な成果物として提出・共有するための定義書 |
| 機能別設計書 | `docs/design/{種別}/` | `/sf-memory` | プロジェクト開始時・コンポーネント変更時 | apex/flow/batch/lwc/vf/aura/integration |
| sf-architect が作る設計書・資料（機能設計書・非機能要件・データ移行・外部システム連携など） | `docs/design/` 直下 | sf-architect | 設計時・依頼時 | 機能単位の設計書と、どのコマンドも作らない資料 |
| データ統計・マスタ | `docs/data/` | `/sf-memory` | プロジェクト開始時・変更時 | マスタデータ・テンプレート・統計・品質 |
| 変更履歴 | `docs/logs/changelog.md` | 自動 | `/backlog`・`/sf-memory` 実行時に自動追記（アドホック実装は担当が1行追記） | `/backlog`（backlog-implementer が自動追記・backlog-releaser がフォールバック追記）・`/sf-memory`（sf-org-analyst Phase 7.5 で1セッション1行に集約追記）・アドホック実装は担当（メインスレッド／assistant）が1行追記 |
| 課題の記録（1課題1ファイル） | `docs/knowledge/cases/{課題キー}.md` | 自動 | `/backlog`・`/test`・`/release`・`/close`・`/sf-memory`（cat6） | 課題の判断・経緯・対応履歴・見込み工数と実績。Git に入る。索引 `docs/knowledge/case-index.md` はここから自動で作る |
| 判断記録（課題に紐づかないもの） | `docs/decisions.md` | 担当 | 案件全体の決めごとをしたとき | 課題番号の無い判断の根拠（課題の判断は cases） |
| Salesforceメタデータ | `force-app/main/default/` | SFDX | `/sf-retrieve` 実行後（初回・定期同期） | Apexクラス・LWC・フロー等（`/sf-retrieve` 実行後に生成） |
| package.xml | `manifest/package.xml` | `/sf-retrieve` | `/sf-retrieve` 実行後 | 全量（推奨） / 個別指定の2モード（旧 standard は all に統合済み） |
| エビデンス.xlsx / test-report.md | `docs/logs/{issueID}/` ほか（エビデンス.xlsx と `evidence/before/` は `/test` Phase G が共有フォルダにもコピー） | `/test` | 実装後テスト実行時（`/backlog` Phase 5 PASS 後） | テスト証跡・スクショ・OK/NG 判定・テスト結果サマリー |

---

## 過去の判断・決定事項

<!-- 判明した設計判断・確定事項を手動で記載する -->
<!-- 例: 2026-04-01: 受注はOpportunity流用。理由: カスタムオブジェクトはライセンス上限の懸念あり。排除案: OrderManagementカスタムは追加コストで却下 -->

---

## 注意事項・地雷

<!-- 触る前に知っておくべきこと、過去にハマったことを記載 -->
<!-- 例: 2026-04-01: AccountトリガーはOrderTriggerHandlerと競合するため、isExecuting チェックが必要 -->

---

## プロジェクト固有の品質基準

このセクションに書いた基準は、共通ルール §Quality Standards「Salesforce コード全般」の数値と `.claude/spec/sf-memory-quality.md` の閾値より優先する（実装裏付け・出典確認と調査尽くしゲートは上書きしない）。

<!-- 共通ルール（.claude/CLAUDE.md）に追加・上書きしたい基準がある場合のみ記載 -->
<!-- 例: テストカバレッジ目標を95%以上とする -->
