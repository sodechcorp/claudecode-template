# カテゴリ1 出力ファイル スキーマ定義

---

## org-profile.md

### プロジェクト基本情報テーブル（ファイル冒頭の最初の H2 として配置・必須）

下流の `generate_basic_doc.py` は表の左列キー名を一字一句で探索するため、**左列のキー名は以下の通り厳密に書くこと**:

**重要**: プロジェクト名・システム名は `sf-analyst-cat1.md` Phase 2.5 でユーザーから取得した正式名を使う。LLM が推測・自由生成することを禁止（`〜組織` `〜システム` 等の suffix を勝手に付けない）。

```markdown
## プロジェクト基本情報

| 項目 | 値 |
|---|---|
| generated_at | YYYY-MM-DD |
| プロジェクト名 | （Phase 2.5 で取得した正式プロジェクト名。例: MMPC顧客管理刷新プロジェクト / リンク Salesforce 保守開発） |
| システム名 | （Phase 2.5 で取得した正式システム名。例: MMPC顧客管理システム / リンク受注管理） |
| 開始日 | YYYY-MM-DD |
| 本番公開日 | YYYY-MM-DD |
| Salesforce Edition | Enterprise / Unlimited / Professional 等 |
| 対象業務 | （1行サマリ） |
```

`generated_at` にはファイル生成日・最終更新日（実行当日）を `YYYY-MM-DD` 書式で記入する（`feature_groups.yml` と同形式）。`generate_basic_doc.py` はこのキーを参照しないため下流処理への影響はない。

### 含める内容

- **会社・事業概要**: 業種・主要ビジネス・顧客層（推定根拠を明記。Web 由来の情報は `（出典: URL, 取得YYYY-MM-DD）` を付記）
- **利用規模**: ユーザー数・プロファイル分布（人数付き）・組織階層
- **データ構成**: カスタムオブジェクト一覧（用途・関連標準オブジェクト付き）・Mermaid ER 図（主要関係のみ）
- **カスタマイズ構成**: Apex（クラス数・テスト有無）・Flow（タイプ別件数）・外部連携（相手先・方式）
- **セキュリティ構成**: プロファイル種別・権限セット（用途付き）
- **技術的所見**: API バージョン・技術的負債・注目点
- **ステークホルダーマップ（必須・4列固定）**: `generate_basic_doc.py` は 1列目=役割 / 2列目=氏名・組織 / 3列目=担当領域 / 4列目以降=備考 として読み取る:
  ```markdown
  ## ステークホルダーマップ
  
  | 役割 | 氏名・組織 | 担当領域 | 備考 |
  |---|---|---|---|
  | 発注者 | 〇〇株式会社 / 〇〇部 | 要件定義・意思決定 | — |
  | 開発ベンダー | 〇〇社 | 保守開発全般 | — |
  ```
- **用語集（Glossary）**: プロジェクト固有の略語・業務用語
- **導入パッケージ一覧**: インストール済み管理パッケージ名・namespace・バージョン（Phase 1-4 の Tooling API クエリ結果。バージョンはここが正本——コード・コメントから推論しない）

### 追加セクション（Phase 2.6 自動抽出・取得不可時は `**[資料未確認]**` / `**[組織未調査]**` マーカー付き空欄）

以下のセクションは Phase 2.6 で資料・組織メタデータ・Web 公開情報から自動抽出した値で埋める。取得できない項目はマーカーのみ残置し、後続の解消フロー（Phase 5.5）で確認を促す。

- `**[資料未確認]**` = 読み込んだ資料に記載が見当たらない
- `**[組織未調査]**` = CLI/SOQL での組織メタデータ取得に失敗した
- Web 由来の値は `値（出典: URL, 取得YYYY-MM-DD）` の形式で記載する（専用マーカーは使わない）

```markdown
## 業務カレンダー

| 項目 | 内容 |
|---|---|
| 年度開始月 | **[資料未確認]** |
| 締日（月次・年次） | **[資料未確認]** |
| 繁忙期 | **[資料未確認]** |
| 閑散期 | **[資料未確認]** |
| SF 操作禁止期間（年次決算・システムメンテ等） | **[資料未確認]** |

## キーパーソン一覧

| 役割 | 氏名 | 問い合わせ可否 | 連絡手段・備考 |
|---|---|---|---|
| 経営層（社長・役員） | **[資料未確認]** | — | — |
| 業務部門長（部長・課長） | **[資料未確認]** | — | — |
| 現場リーダー | **[資料未確認]** | — | — |
| SF システム管理者 | **[組織未調査]** | — | — |

## 売上・組織規模

| 項目 | 値 |
|---|---|
| 年商規模（目安） | **[資料未確認]** |
| 部署数 | **[資料未確認]** |
| 営業所・拠点数 | **[資料未確認]** |
| SF アクティブユーザー数 | （Phase 1 CLI で取得） |

> Web から補完した場合の記載例: `約100億円（出典: https://example.co.jp/company, 取得2026-06-01）`

## 過去のトラブル史（地雷）

| 発生年月 | 事象概要 | 原因 | 再発防止策 |
|---|---|---|---|
| **[資料未確認]** | — | — | — |

（読み込んだ資料・docs/decisions.md・docs/knowledge/cases/ から抽出。記載がない場合はマーカーのみ）

## 対応禁止事項

- **[資料未確認]**

（読み込んだ資料・docs/decisions.md・docs/knowledge/cases/ から抽出。記載がない場合はマーカーのみ）

## 導入パッケージ一覧

| パッケージ名 | Namespace | バージョン |
|---|---|---|
| **[組織未調査]** | — | — |

（Phase 1-4 の `InstalledSubscriberPackage` Tooling API クエリ結果で埋める。取得失敗時は `**[組織未調査]**` のまま残す）
```

---

## requirements.md

### 必須見出し骨格

下流パーサーが見出し名から本文を拾うため、以下のいずれかの見出しを必ず含める:

| 用途 | 必須の見出し（いずれかを含む／部分一致でヒット） | 目安の配置 |
|---|---|---|
| 導入背景 | `## 導入背景` / `## 背景・目的` / `## 背景` | 先頭近く |
| AS-IS | `## AS-IS` / `## 現状` | 背景の直後 |
| TO-BE | `## TO-BE` / `## 目指す姿` | AS-IS の直後 |
| 対象スコープ | `## 対応スコープ` / `## 対象スコープ` / `## 対象範囲` / `## 対象業務` | スコープ定義の下 |
| 対象外スコープ | `## 対象外スコープ` / `## スコープ外` / `## 非対象` | 対象スコープの直後 |

> 例: `## 6. スコープ定義` の H2 の下に `### 6-1. 対応スコープ` `### 6-2. スコープ外` と置く形式でも可（見出しに「対応スコープ」「スコープ外」が含まれていれば認識される）。

要件番号体系: `FR-001`〜（機能要件）、`NFR-001`〜（非機能要件）

---

## system.json

### フィールド定義

| フィールド | 型 | 説明 |
|---|---|---|
| `system_name` | string | システム名 |
| `core` | object | `name`（例: "Salesforce (Sales Cloud)"）, `role`（主な役割） |
| `actors` | array | `name`, `count`（人数）, `channels[]`（利用画面・経路） |
| `external_systems` | array | `name`, `direction`(in/out/both), `protocol`(REST/SOAP/Bulk/Platform Event/File), `frequency`(リアルタイム/日次/月次等), `purpose` |
| `data_stores` | array | `name`, `purpose` |
| `touchpoints` | array | `name`, `platform`(Experience Cloud/LWC/API等), `users` |
| `notes` | array | 要確認事項 |

**重要**: `system_name` は Phase 2.5 で取得した正式名と org-profile.md の「システム名」を必ず一致させる。LLM 自由生成禁止。

### サンプル

```json
{
  "system_name": "（Phase 2.5 で確定した正式システム名 例: MMPC顧客管理システム）",
  "core": { "name": "Salesforce (Sales Cloud)", "role": "受注・契約・請求の中枢" },
  "actors": [{ "name": "営業担当", "count": 30, "channels": ["Salesforce 標準UI", "LWC受注画面"] }],
  "external_systems": [{ "name": "基幹システム", "direction": "out", "protocol": "REST", "frequency": "日次", "purpose": "受注データ連携" }],
  "data_stores": [{ "name": "Salesforce (本番)", "purpose": "全トランザクションデータ" }],
  "touchpoints": [{ "name": "受注申請画面", "platform": "LWC", "users": "営業担当" }],
  "notes": ["外部連携の認証方式が未確認"]
}
```

ソース優先順位: ①既存システム構成図（画像/PPT/Visio）→最優先で読み込み再構築 ②Named Credential/Connected App/Apex HTTP呼び出し ③org-profile・要件定義書 ④不明は `notes` に記録

外部連携は `direction` / `protocol`（方式: REST/SOAP/Bulk/Platform Event/File）/ `frequency` を**必ず全フィールドに値を入れる**。不明でも空文字・省略禁止。判定できない場合は `"[要確認]"` を入れること。

---

## usecases.md

各UCに必ず含める項目（採番規則: `UC-01` 〜 `UC-99` の 2桁ゼロ埋め固定）:
- `UC-XX` 番号と UC 名（業務担当者が普段呼んでいる名前）
- **トリガー**: 誰が何をしたら発動するか（「申込フォーム送信時」「課長が承認ボタンを押した時」等）
- **主な登場人物**: 社内/社外を区別して記載（人数の目安があれば）
- **主要オブジェクト**: 作成・更新されるオブジェクト（Lead → Opportunity → Contract の流れ等）
- **承認の有無・経路**: 承認がある場合は条件・担当者・却下時の経路まで記述
- **関連する外部連携**: 連携先システム・タイミング
- **頻度**: 1日/件、月次等（概算でよい）
- **主要な例外・エラーケース**: 資料に記載がある場合は必ず含める

ソース優先順位: ①既存業務フロー図・業務マニュアル ②Flow/Approval Process の命名・説明 ③カスタムオブジェクト名・レコードタイプ・ステータス項目値 ④Apexトリガーの対象オブジェクト

---

## swimlanes.json

### スキーマ

```json
{
  "flows": [
    {
      "id": "overall",
      "flow_type": "overall | usecase | asis | exception | dataflow",
      "title": "フロータイトル",
      "description": "概要（任意）",
      "usecase_id": "UC-XX（usecase タイプの場合）",
      "parent_usecase_id": "UC-XX（exception タイプの場合）",
      "lanes": [
        { "name": "レーン名", "type": "external_actor | internal_actor | system | external_system" }
      ],
      "steps": [
        { "id": 1, "lane": "レーン名", "title": "ステップ名", "trigger": "発動タイミング", "output": "作成/更新されるレコード・状態変化" }
      ],
      "transitions": [
        { "from": 1, "to": 2, "condition": "条件（分岐の場合のみ）" }
      ]
    }
  ]
}
```

### lanes フィールド制約（厳守）

| フィールド | 必須 | 規則 |
|---|---|---|
| `name` | ✓ | **日本語のレーン表示名**。API名・Salesforce 内部識別子（`asis_customer`・`L_SALES` 等の英字コード）は絶対禁止 |
| `type` | ✓ | `external_actor` / `internal_actor` / `system` / `external_system` の4値のみ |
| `id` | **禁止** | **lanes に `id` フィールドを追加してはならない**。steps は `lanes[].name` で参照するため不要 |

> レーンに短いコードが必要な場合も `name` を「担当営業」「顧客（法人）」等の日本語にする。
> `asis_customer` のような英字スラグは `name` にも `id` にも使わない。

### steps フィールド制約（厳守）

| フィールド | 必須 | 規則 |
|---|---|---|
| `id` | ✓ | **キー名は必ず `id`**。`order`・`step`・`seq`・`no` 等への言い換えは禁止。値は 1 始まりの整数（または文字列）で同一フロー内でユニーク |
| `lane` | ✓ | **`lanes[].name` の値を文字列でそのまま書く**。`lanes` に存在しない名前・英字スラグへの参照は禁止 |
| `title` | ✓ | **業務単位の短い名称（10〜14字目安）**。「見積書承認」「請求書発行」「車両受取・精算」のような業務操作 1件を表す。**英字・API 名・コンポーネント技術名（Aura/LWC/Apex/Flow/Batch/Trigger のクラス名・URL・英字スラグ）を一切入れず、純粋な日本語業務語のみで表現する**。バッチ時刻・コンポーネント名・データ更新詳細は title に入れず `trigger` / `output` に分離する |
| `trigger` | 推奨 | 発動タイミング（「ボタン押下時」「レコード保存時」「日次バッチ（毎朝3時）」等）。**title に混ぜず必ずこのフィールドに書く** |
| `output` | 推奨 | 作成・更新されるレコード・状態変化（「Contract__c を作成」等）。**title に混ぜず必ずこのフィールドに書く** |

> ⛔ **よくある間違い**（実際に発生したパターン）:
> - `"order": 1` → NG。`"id": 1` を使う
> - `"step": 2` → NG。`"id": 2` を使う
> - `"lane": "asis_customer"` → NG。`"lane": "顧客（法人）"` のように `lanes[].name` の日本語を使う

### transitions フィールド制約（厳守）

| 項目 | ルール |
|---|---|
| 生成 | **必須**。steps が 1件以上あるフローは transitions[] を必ず生成する。`"transitions": []`（空配列）は禁止 |
| from / to | step の `id` 値（整数または文字列）で指定する。lanes の name・id を書いてはならない |
| 網羅性 | **全 step を何らかの遷移に含める**（孤立した step を作らない） |
| 条件分岐 | 分岐がある場合は `"condition"` を記述する。単純な次ステップへの遷移は省略可 |
| レーン跨ぎ | 別レーンの step へ遷移する場合は `"cross": true` を付与する |

> ⛔ **NG 例（禁止）**: `"transitions": []` — steps があるのに空のまま出力
>
> **OK 例（直列フロー）**:
> ```json
> "transitions": [
>   { "from": 1, "to": 2 },
>   { "from": 2, "to": 3 },
>   { "from": 3, "to": 4 }
> ]
> ```
>
> **OK 例（分岐・レーン跨ぎ）**:
> ```json
> "transitions": [
>   { "from": 1, "to": 2, "condition": "承認OK", "cross": true },
>   { "from": 1, "to": 3, "condition": "差し戻し" },
>   { "from": 2, "to": 4 }
> ]
> ```

### flow_type の使い分け

| flow_type | 用途 | 必須性 |
|---|---|---|
| `overall` | プロジェクト全体の時系列俯瞰（1件） | 必須 |
| `usecase` | 各UCの詳細フロー（UCごと1件、5〜15件） | 必須（最低3件以上） |
| `asis` | SF導入前（または導入前フェーズ）の業務フロー | **必須（最低1件）** |
| `tobe` | SF導入後（現行・目指す姿）の業務フロー | **必須（最低1件）**（`asis` と対で生成） |
| `exception` | 例外・差戻し・承認却下経路 | 任意（資料に記載がある場合は必須） |
| `dataflow` | データの流れ（誰が作って誰が使うか） | 任意 |

**`asis` / `tobe` フローの生成ルール**:
- ソース: ①既存資料の旧業務フロー記述 ②`requirements.md` / `org-profile.md` の「AS-IS課題」「導入背景」「TO-BE」 ③旧システム名への言及
- レーン構成: 旧システム名（「ジーニー」「受注システム」等）、担当者を分けて表現
- 粒度: 不明な場合も推測で空白にせず、`**[推定]**` を付けて記述
- `id` は `"asis-overall"` / `"tobe-overall"` 形式を推奨
- **対の原則**: `asis` を出すなら必ず対の `tobe` も出す

### レーンの type（必須）

| type 値 | 用途 | 下流での表示グループ名 |
|---|---|---|
| `external_actor` | 社外・エンドユーザ（顧客・取引先・代理店・委託元等） | 「社外・お客様」 |
| `internal_actor` | 社内担当者（営業・CS・管理者・経理等） | 「社内担当」 |
| `system` | Salesforce 本体・Experience Cloud・自組織内システム | 「Salesforce」 |
| `external_system` | 外部連携先（Pardot・OPROARTS・基幹システム等） | 「外部システム」 |

> 固有名詞（会社名・プロジェクト名）をレーン名やグループ名に混ぜ込まないこと。下流描画ロジックは `type` のみでグループ分けする。

### 粒度のルール（最重要）

- **title は業務単位で書く**: 「見積書承認」「請求書発行」「車両受取・精算」のような **業務操作 1件 = 1 step**。Apex クラス単位・バッチジョブ単位・項目更新単位での分割は禁止（粒度が細かすぎる）
- **技術詳細は trigger / output に分離**: バッチ時刻・コンポーネント名・データ更新の具体は `trigger` `output` に書く。title に詰め込まない
- **レーンは「システム」で省略しない**: 「Salesforce」ではなく「Salesforce (ApexTrigger)」「Salesforce (Flow: 申込確認)」のように分ける
- **承認経路を必ず入れる**: 申請→承認→差戻しの分岐を描く。条件（金額・役職等）は `condition` に記載

**title の OK / NG 例**:

| 評価 | title | trigger | output |
|---|---|---|---|
| ✅ OK | 見積書承認 | 営業部長が承認ボタン押下時 | 見積書のステータスを「承認済」に更新 |
| ✅ OK | 購入ランク日次更新 | 日次バッチ（毎朝0時） | 顧客の購入ランクを更新 |
| ✅ OK | 工場ボードで作業開始 | 担当者が工場ボード画面を開く | 作業のステータスを「着手」に更新 |
| ✅ OK | LINE 友達追加 | 顧客が友達追加リンクから登録 | 顧客レコードに LINE 連携フラグを立てる |
| ✅ OK | Pardot へリード連携 | 見込客登録時 | マーケティング基盤にリード送信 |
| ❌ NG | 日次バッチ（00:00）：購入見込みランク・所有ブランド・購入回数/総額を更新／（05:00）：法定点検作成・車両ランク更新 | — | — |
| ❌ NG | WhenCreateCaseCreateTodo（Apex） | — | — |
| ❌ NG | Contract__c を作成・ステータス変更・通知メール送信 | — | — |
| ❌ NG | 工場ボード（Aura: SkyFactoryCalendar） | — | — |
| ❌ NG | LINE 友達追加URL | — | — |

> ❌ NG の理由: ①複数バッチ・複数操作を1 title に詰めている ②**技術識別子**（Apex/Aura/LWC/Flow のクラス名・API 名 `*__c`・コンポーネント名）を title に書いている（プロジェクト初参加者には意味不明な識別子） ③データ更新詳細を title に書いている（output に分離すべき）
>
> **✅ OK と ❌ NG の境界**: Pardot / LINE / GMOサイン / Reserve サイト 等の **業務固有名詞・製品名** は許容する。組織内部のメタデータ識別子（`*__c`・Apex クラス名・Aura コンポーネント名）のみ禁止する。「LINE 友達追加」は OK（LINE は業務固有名詞）、「LINE 友達追加URL」は NG（URL を機能名として使っている）。

---

## docs/knowledge/case-index.md（対応事例インデックス）

`docs/knowledge/cases/{課題キー}.md` の見出し部分から `scripts/python/effort/cases_index.py build` が作る（cat6・/backlog・/close・`docs_sync.py` が流す）。**直接書かない**。

### スキーマ・ファイル形式

列（12列。最後が「作業の型」）と作り方は [knowledge-reflux-formats.md](../common/knowledge-reflux-formats.md) §case-index.md（索引。cases から自動で作る）が正本。ここには重ねて書かない。

---

## docs/knowledge/pitfalls.md（プロジェクト固有のハマりポイント）

cat6（sf-analyst-cat6）と /backlog（backlog-releaser Step 3.6 の手順。追記は担当者の確認後に本体が行う）が生成・追記する。

### スキーマ（列定義）

| 列 | 内容 | 文字数制限 |
|---|---|---|
| 日付 | 発見日（YYYY-MM-DD） | — |
| 課題ID | 発見した際の Backlog 課題キー | — |
| カテゴリ | 問題の種別（例: LWC×Apex / 数式項目 / 権限設定 / Flow / データ移行） | — |
| 何をするとどうなるか | ハマりポイントの具体的な症状を1文で | 全角60字以内 |
| 対処・回避策 | どう対処するか・避けるかを1文で | 全角40字以内 |
| 検出方法 | 行を書いた経路（cat6: `[keyword]` / `[llm]`、backlog-releaser Step 3.6: `[discussion-log]` / `[fallback]`、手で書く行: `[manual]`） | — |

### ファイル形式

```markdown
# プロジェクト固有のハマりポイント
| 日付 | 課題ID | カテゴリ | 何をするとどうなるか（全角60字以内） | 対処・回避策（全角40字以内） | 検出方法 |
|---|---|---|---|---|---|
| 2025-03-15 | GF-341 | Flow×Apex | フロー起動前提の Apex を単独で呼ぶと必須項目バリデーションエラーが発生する | フロー経由でのみ呼び出す。Apex 直接起動時は null チェックを追加 | [discussion-log] |
```

**運用ルール**: 最新行を先頭挿入。類似度 ≥ 0.8 の既存行がある場合はスキップ（重複防止）。

---

## docs/knowledge/sf-standard.md（Salesforce 標準仕様照合表）

cat8（sf-analyst-cat8）と /backlog の option-sf-docs-verification が生成・追記する。書式（節ごとに違う表の列・冒頭の「> 最終更新:」・取得できなかった項目の `[WebFetch失敗・要手動確認]`）と差分更新のルール（既存行の値の `（更新: YYYY-MM-DD）`・手動追記の保護）の正本は [sf-analyst-cat8.md](../../agents/sf-analyst-cat8.md) Step 3・Step 4（option-sf-docs-verification の追記の仕方は [option-sf-docs-verification.md](../backlog/options/option-sf-docs-verification.md) の手順 5）。
