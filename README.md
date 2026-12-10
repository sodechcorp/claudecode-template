# sf-claude-template

Salesforce 開発プロジェクト向けの Claude Code テンプレート。
`scripts/setup.sh` で新規プロジェクトを生成すると、本テンプレートの `.claude/` / `CLAUDE.md` / `docs/` / `scripts/` 一式がプロジェクトに展開される。

> **セットアップ・トラブルシュート・運用ガイドの詳細は社内テンプレートガイド（wiki）を参照。**

---

## ディレクトリ構成

| パス | 役割 |
|---|---|
| `.claude/agents/` | 専門エージェント定義 |
| `.claude/commands/` | スラッシュコマンド定義 |
| `.claude/settings.json` | 権限・フック設定 |
| `CLAUDE.md` | プロジェクト固有ルール（担当者名・組織 alias 等） |
| `docs/` | 設計書・要件・議事録 |
| `scripts/` | セットアップ・アップグレード・Python 補助スクリプト |

---

## スラッシュコマンド（13個）

### セットアップ系

| コマンド | 概要 | 補足 |
|---|---|---|
| `/sf-setup` | SF 組織への認証（prod / dev / skip の対話形式） | 初回のみ |
| `/setup-mcp` | GitHub・Slack・Notion 等の MCP 連携を設定 | 初回のみ |
| `/upgrade [タグ]` | 大本テンプレートから `.claude/` 配下を更新 | タグ省略で main ブランチ |

### 組織記憶系

| コマンド | 概要 | 補足 |
|---|---|---|
| `/sf-retrieve [対象]` | package.xml を生成してメタデータをローカルに取得 | |
| `/sf-memory` | 会話形式でカテゴリを選択し、組織の記憶形成を実行 | 5カテゴリ：組織概要・オブジェクト・マスタデータ・設計/機能グループ・保守履歴/工数温度感 |

### 保守・開発系

| コマンド | 概要 | 補足 |
|---|---|---|
| `/triage [課題キー]` | 保守ポータルの課題を下調べし、一次判断の案（今月対応／来月以降／お客さんに確認／回答のみ・見積・作業予定）と、質問・回答の下書き・調査メモをポータルに渡す。人に聞かず、読むだけ | 保守ポータルの起動役が起票をきっかけに自動で動かす。確定は担当者がポータルで行う。保守ポータルの MCP が要る |
| `/backlog [課題ID]` | Backlog 課題の調査 → 担当者が対応方針を決定 → 方針チェック・実装 → Sandbox 反映まで一気通貫 | 担当者の方針決定後は、問題がなければ自動で実装まで進む |
| `/test [課題ID]` | 実装後テストを全自動実行し証跡採取・OK/NG判定・エビデンスExcel出力 | `/backlog` Phase 6（Sandboxデプロイ）後に実行 |
| `/release [課題ID]` | 本番リリース準備（資材確定・最終資材での影響確認・チケット競合・ドリフト確認・差分の帰属確認・バックアップ）を read-only で行い、手順を1ステップずつ渡す。デプロイ後はリリース後確認と記録 | 本番へのデプロイ自体は担当者が行う |
| `/reply [課題キー]` | 保守ポータルの課題にお客さんのコメントが付いたときに、すぐ答えられるなら返信の下書きを渡し、整理・再調査が要るなら担当者向けの方針メモを残す（人に聞かず・送らない） | 起動役が自動で動かす。手でも可 |
| `/close [課題キー]` | 完了した課題の記録（cases）を仕上げて Git に送り、全社の Notion ナレッジに入れる価値があれば登録する（人に聞かない） | 保守ポータルの課題は起動役が完了で自動で動かす。Backlog の課題は次の `/backlog` の開始時に自動で仕上げる。手でも可 |

### ドキュメント生成系

| コマンド | 概要 | 補足 |
|---|---|---|
| `/sf-doc` | 基本設計資料（プロジェクト概要書・オブジェクト定義書）を対話形式で生成 | 上流 → 下流の順に分岐 |
| `/sf-design` | 2層設計書（詳細設計・プログラム設計）＋機能一覧を対話形式で生成 | 読者・目的に合わせて層を選択 |

#### `/sf-doc` 資料種別

| 資料 | 出力 | ソース |
|---|---|---|
| プロジェクト概要書 | Excel | `docs/overview/` `docs/requirements/` `docs/architecture/` `docs/catalog/` `docs/flow/` |
| オブジェクト定義書 | Excel | Salesforce 組織メタデータに直接接続 |

---

## クイックスタート

### 新規プロジェクトを作成する

```bash
curl -sSL https://raw.githubusercontent.com/sodechcorp/claudecode-template/main/scripts/setup.sh | bash -s プロジェクト名 /c/workspace
```

設計書生成機能（`/sf-doc` `/sf-design`）を使う場合は Python ライブラリも追加:

```bash
pip install -r scripts/python/sf-doc-mcp/requirements.txt
```

`/backlog` の影響調査で組織の地図（`scripts/python/sf-lineage`。force-app から「この項目・部品を使っている部品」「保存で動くもの」を数秒で引く）を使うために、共通の Python ライブラリも入れる（Apex の解析に `tree-sitter-language-pack` を使う。無くても XML の分は作れる）:

```bash
pip install -r scripts/python/requirements.txt
```

### 既存プロジェクトに参加する

```bash
curl -sSL https://raw.githubusercontent.com/sodechcorp/claudecode-template/main/scripts/setup.sh | bash -s フォルダ名 親ディレクトリ https://github.com/your-org/project-a.git
```

clone 後の初期化順（正本: `/sf-setup` 実行後の案内）: `/sf-setup` → `/sf-retrieve` → `CLAUDE.md` 記入 → `/setup-mcp` → `/sf-memory` → `/sf-doc`

### テンプレートの更新・Git 同期

- テンプレート更新: `/upgrade`（`.claude/` / `scripts/` のみ更新。プロジェクト固有ファイルは保護される）
- プロジェクト同期: 自動（`/backlog`・`/test`・`/release`・`/sf-memory`・`/sf-design` の終わりに `scripts/python/docs-sync/docs_sync.py` が `docs/`（設計書・知見・cases など。`logs/`・個人の設定は入れない）・`CLAUDE.md` を取り込んでから送る。索引 `docs/knowledge/case-index.md` は送る前に cases から作り直す〔`scripts/python/effort/cases_index.py`〕。手で送るときも同じスクリプトを実行する。`/git-sync` は廃止）
- 記録の形の移行: 課題の記録を1課題1ファイル（cases）にまとめる前の案件は、`/upgrade` のあとに `scripts/python/docs-sync/migrate_records.py` が、decisions.md の課題のエントリと effort-log.md の見込みを cases に移し、索引を今の形に作り直す（控えを取り、差分を見せてから `docs_sync.py --migration-confirmed "記録の形の移行"` で送る。それまで `docs_sync.py` は送らず、新しい移行も始めない〔Git に送る記録が変わらなかった移行は確認待ちにしない。送り先の無い案件では、送るものが無いので `--migration-confirmed` が印だけ消す〕。やめるときは `--restore {控え}` で戻す〔移したあとに変わったファイルがあれば何も戻さない〕）。移行の前の形の索引は、ふだんの作り直し（`docs_sync.py`・`/backlog`・cat6）では変えない。effort-log.md は PC ごとのファイルなので、メンバーごとに自分の PC で1回流す（要るときは `/upgrade` と `docs_sync.py` が「記録の形の移行が要ります」と知らせる）。移せない行のある effort-log.md は消さずに `docs/logs/effort-log.migrated.md` に残す

> セットアップ詳細・前提ツール一覧・トラブルシュートは社内テンプレートガイド（wiki）を参照。

---

## テンプレート開発者向け

`.claude/agents/` `.claude/commands/` を編集した場合、コミット前に BOM 混入チェックを実行する:

```bash
python3 scripts/check_bom.py
```

BOM (UTF-8 with BOM) が付くと YAML frontmatter が解析できず、対象ファイルはエラーも警告もなくエージェント/コマンドとして未登録になる。`scripts/upgrade.sh` も適用前に同チェックを自動実行するが、混入源はコミット前に断つこと。

`.claude/hooks/`・`.claude/settings.json`（hooks・deny）を編集した場合は、コミット前に `python3 scripts/check_hooks.py` を実行する（hook の起動の書き方・止めるべき操作が止まり通すべき操作が通るか・HEAD の版より弱まっていないか・deny の各行を hook も止めるか。食い違いがあれば exit 1）。
