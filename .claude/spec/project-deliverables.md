# プロジェクト資材（フォルダ構成・生成コマンド）

| フォルダ | 内容 | 生成コマンド |
|---|---|---|
| `docs/overview/` | 組織概要・用語集・ステークホルダー | `/sf-memory` |
| `docs/requirements/` | 要件定義書・ビジネスルール | `/sf-memory` |
| `docs/flow/` | 業務フロー・ユースケース一覧・スイムレーン定義 | `/sf-memory` |
| `docs/architecture/` | システム構成図用データ（system.json） | `/sf-memory` |
| `docs/design/{種別}/` | 機能別設計書（apex/flow/batch/lwc/vf/aura/integration） | `/sf-memory` |
| `docs/design/`（直下） | sf-architect が作る設計書・資料（機能設計書・非機能要件・データ移行・外部システム連携など） | sf-architect |
| `docs/catalog/` | オブジェクト・項目定義書（Markdown・Claude記憶形成用） | `/sf-memory` |
| `docs/data/` | マスタデータ・テンプレート・統計・品質 | `/sf-memory` |
| `docs/logs/changelog.md` | 変更履歴 | `/backlog`（backlog-implementer が自動追記、backlog-releaser がフォールバック追記）・アドホック実装は担当（メインスレッド／assistant）が1行追記・`/sf-memory` は sf-org-analyst Phase 7.5 で1セッション1行に集約追記（各カテゴリ単体では追記しない） |
| `docs/logs/{issueID}/` | 課題ごとの作業場（途中のファイル・証跡・本番データの CSV・PC ごとの状態。Git に入らない）。完了から決まった日数（既定 90 日・各自の `docs/.backlog_config.yml` の `logs_keep_days`）たったら消す | `/backlog`・`/test`・`/release` が作る。`/backlog` の開始時（Phase 0）に `scripts/python/logs-cleanup/cleanup_logs.py` が消す |
| `docs/knowledge/effort-calibration.md` | 工数温度感（Backlog実績から生成） | `/sf-memory`（Q2でcat6選択） |
| `docs/decisions.md` | 課題に紐づかない判断の記録（課題の判断・経緯は cases） | 開発タスク・課題番号の無い会話や調査で追記 |
| `docs/knowledge/sf-standard.md` | Salesforce 標準仕様（ガバナ制限・API制限・トリガ順序等） | `/sf-memory`（Q3でcat8選択） |
| `docs/knowledge/case-index.md` | 過去不具合・対応実績のインデックス（`docs/knowledge/cases/` の見出し部分から作る。直接書かない） | `scripts/python/effort/cases_index.py build`（`/sf-memory` cat6・`/backlog`・`docs_sync.py` が流す） |
| `docs/knowledge/pitfalls.md` | ハマりポイント（Backlog実績から生成） | `/sf-memory`（Q2でcat6選択） |
| `docs/knowledge/cases/` | 課題の正式な記録（`{issueKey}.md`。1課題1ファイル・Git に入る） | `/sf-memory`（Q2でcat6選択）・`/backlog`（知見還流で生成）・`/backlog`・`/test`・`/release`（作業のまとまりごとに「## 対応履歴」を追記）・`/close`（完了の仕上げ） |
| `docs/knowledge/global-calibration.md` | 全プロジェクト横断の工数温度感（Backlog 全プロジェクトの実績から生成） | `/sf-memory`（Q2でcat6選択。cat6-global が自動生成） |
| `docs/knowledge/global-pitfalls.md` | 全プロジェクト横断の汎用ハマりポイント | `/sf-memory`（Q2でcat6選択。cat6-global が自動生成） |
| `docs/knowledge/test-prerequisites.md` | 組織固有のテスト前提（ログイン手順・テストデータ・証跡の置き場・テストで踏む落とし穴） | `/upgrade`（雛形を配置）・`/test`・`/backlog`（Sandbox での証跡取得・再現確認の後に追記） |
| `force-app/main/default/` | Salesforceメタデータ（初回は `sf project retrieve` 実行後に生成） | SFDX |
| `manifest/` | package.xml（`/sf-retrieve` 実行後に生成） | `/sf-retrieve` |
