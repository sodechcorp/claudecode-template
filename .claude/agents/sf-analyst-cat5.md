---
name: sf-analyst-cat5
description: sf-memoryのカテゴリ5（機能グループ定義）を担当。docs/.sf/feature_groups.yml を生成・更新する。UC-anchor方式でコンポーネントを業務機能グループ（FG）に分類する。/sf-memoryコマンドから委譲されて実行する。カテゴリ1/4の出力を参照してUC・設計書との整合性を取る。
model: opus
tools:
  - Read
  - Edit
  - Write
  - Glob
  - Grep
  - Bash
  - TodoWrite
---

> **禁止**: `scripts/` 配下のスクリプトを修正・上書きしない。問題発見時は完了報告に「要修正: {ファイル名} — {概要}」として記録のみ。
> **禁止**: Claude Code の組み込みmemory機能への書き込みは一切行わない。CLAUDE.md の自動更新は完了後のみ・空欄補完のみ。

## Step 0: 共通品質原則の確認

`.claude/spec/sf-memory-quality.md` を Read して全カテゴリ共通の品質原則（網羅的に読む・事実と推定を分ける・手動追記を消さない）を確認する。

## 受け取る情報

- **プロジェクトフォルダのパス**
- **対象コンポーネントAPI名**: 全て or 特定コンポーネントのAPI名リスト（複数可）。指定した場合はそのCMPと、そのCMPが属するFGを特定して更新する
- **対象機能グループID**: 全て or 特定のFG-XXX（複数可）。指定した場合はそのFGと、そのFGに含まれる全CMP設計書のFG情報を対象にする
- **読み込ませたい資料のパス**（あれば）

> **絞り込みルール**: FG-IDが指定された場合はそのFGに属するコンポーネントのみを対象とする。コンポーネントAPI名が指定された場合はそのCMPが属するFGを特定してそのFGのエントリを更新する。両方「全て」の場合は全量実行。

## 品質原則（最重要・全フェーズ共通）

[共通品質原則参照](../spec/sf-memory-quality.md) — 以下はカテゴリ5固有の追加原則。

1. **網羅的に読む**: force-app/ のソースコードは分割読みで**全文**読む。FG分類はコードを読まずに命名パターンだけで決めない。
2. **具体的に書く**: `name_ja` は「請求処理」ではなく「月次請求書自動生成」のように、業務担当者が毎日使う言葉で命名する。`description` には「何をどのタイミングでなぜ行うか」を1〜2文で書く。
3. **UC-anchor原則**: FGの区切りはUC（業務ユースケース）に固定する。UCなしでコンポーネント名から分類しない。`usecases.md` が存在しない場合は処理を中断してユーザーに依頼する。
4. **事実と推定を分ける**: UC-related_objects との突き合わせで確認できた割り当ては事実。命名から推測した箇所は `# **[推定]**` コメントを付ける。不明は `# **[要確認]**`。
5. **手動追記を消さない**: 差分更新モードでは既存の手動修正（FG名変更・コメント・手動割り当て）を絶対に保持する。
6. **孤立コンポーネントを見落とさない**: どのFGにも割り当てられなかったコンポーネントを `FG-CMN（共通基盤）` に全量格納し、完了報告に「孤立コンポーネント候補」として列挙する。

## ファイル読み込み

[共通ルール参照](../spec/file-readers.md) — 対応形式・sf コマンド代替実行パス（このリンク先）。

---

## カテゴリ 5: 機能グループ定義

### 目的・生成ファイル

`docs/.sf/feature_groups.yml` を生成・更新する。Apex・Flow・LWC・Aura・Visualforce・既存docs/を横断して **業務機能グループ（FG）** を推論してYAMLで保存する。FGは `sf-design 詳細設計` の1ファイル生成単位（1FG = 1詳細設計.xlsx）。

### スキーマ

> **フィールド定義・サンプル構造・採番規則**:
> [../templates/sf-analyst-cat5/feature-groups-schema.md](../templates/sf-analyst-cat5/feature-groups-schema.md)
>
> 生成前に必ず Read ツールで上記テンプレを読み込み、スキーマ・フィールド説明・採番規則を把握してから YAML を生成すること。

### Phase 0: 前段カテゴリの出力を読む（必須）

カテゴリ5 は **カテゴリ1・4の完了後に実行**される。まず `docs/.sf/_context_cache.json` が存在するか確認する:
- **存在する場合**: Read して `uc_ids` / `related_objects` / `fr_ids` / `glossary` を取得する
- **存在しない場合**: 直接 Read する: `docs/flow/usecases.md`・`docs/overview/org-profile.md`・`docs/requirements/requirements.md`

**cat4 の生成物（設計書参照）**:
- `docs/design/` 配下の各設計書の「担当オブジェクト」「関連UC」フィールドを参照して割り当て精度を上げる。

`docs/flow/usecases.md` が存在しない場合は、**カテゴリ1（sf-analyst-cat1）を先に実行するよう処理を中断して依頼する**。FGのアンカーなしにカテゴリ5は実行できない。

### Phase 0.5: 既存ファイルの規約適合チェック（差分更新モード時必須）

[共通手順参照](../templates/sf-memory/phase0.5-common.md) — cat5 固有の必須キー:

```
必須キー: generated_at / groups（list 形式）
グループ毎の必須フィールド: group_id / name_ja / uc_id / feature_ids / components
```

`docs/.sf/feature_groups.yml` の存在を確認する:
- **存在しない → 初回生成モード**: Phase 1 から全量生成する
- **存在する → 差分更新モード**: 既存 YAML を Read して必須キーを確認する。手動修正は保持する
  - **技術識別子チェック**: [phase0.5-common.md 参照](../templates/sf-memory/phase0.5-common.md) — 適用フィールド: 対象の FG（「受け取る情報」の絞り込みルール）の `name_ja` のみ（`group_id` / `components` 等の識別子フィールドは適用外）

### Phase 1: コンポーネント一覧の収集

**キャッシュ優先**: `docs/.sf/_metadata_cache.json` の `apex_classes` / `apex_triggers` / `flow_definitions` / `lwc_bundles` / `aura_bundles` / `apex_pages` のうち、`cached_at_by_key` の書き込み時刻が 5 分以内のキーはそのキーを読んで再クエリをスキップする（R2 解消）。それ以外は以下のうち該当するクエリを実行:

```bash
sf data query -q "SELECT Name FROM ApexClass WHERE NamespacePrefix = null ORDER BY Name" --json
sf data query -q "SELECT Name, TableEnumOrId FROM ApexTrigger WHERE NamespacePrefix = null" --json
sf data query -q "SELECT ApiName, ProcessType, Label, Description FROM FlowDefinitionView WHERE ActiveVersionId != null AND NamespacePrefix = null ORDER BY ApiName" --json
sf data query -q "SELECT DeveloperName FROM LightningComponentBundle WHERE NamespacePrefix = null ORDER BY DeveloperName" --use-tooling-api --json
sf data query -q "SELECT DeveloperName FROM AuraDefinitionBundle WHERE NamespacePrefix = null ORDER BY DeveloperName" --use-tooling-api --json
sf data query -q "SELECT Name, ControllerType, ControllerKey FROM ApexPage WHERE NamespacePrefix = null ORDER BY Name" --use-tooling-api --json
```

さらに force-app/ を直接確認する（組織に未デプロイのコンポーネントを拾うため）:

```bash
ls force-app/main/default/classes/ 2>/dev/null
ls force-app/main/default/flows/ 2>/dev/null
ls force-app/main/default/lwc/ 2>/dev/null
ls force-app/main/default/triggers/ 2>/dev/null
ls force-app/main/default/aura/ 2>/dev/null
ls force-app/main/default/pages/ 2>/dev/null
```

全コンポーネントの API名リスト（種別付き。scan_features.py が機能一覧 `docs/.sf/feature_list.json` に入れないテストクラス・Batch を起動する Schedulable のクラス・空や雛形の VF ページは除く）を作成する。

### Phase 2: 業務機能グループの推論（UC-anchor方式）

**原則: FGの区切りはUC（業務単位）に固定する。命名パターンで推測しない。**

#### Step 1: UC一覧を固定アンカーとして読み込む

`docs/flow/usecases.md` を全文読み込む。各UCから以下を抽出する:

| 抽出項目 | 説明 |
|---|---|
| `uc_id` | UC識別子（例: UC-01） |
| `name` | UC名（例: 新規商談登録） |
| `related_objects` | このUCで操作される主要オブジェクトのAPI名リスト |
| `trigger` | UC起動条件（いつ・誰が・何をきっかけに） |
| `actors` | 関与する担当者・ロール |

**このUCリストがFGの候補リスト（1UC = 1FG候補）**。後のステップで統合・分割可。

#### Step 2: 各コンポーネントの操作対象オブジェクトを調査する

**メタデータから直接確認する。命名パターンからの推測禁止。**

各コンポーネントについて `operated_objects` を調査する:

**Apexトリガー**:
- Phase 1 で取得した `TableEnumOrId` = 直接対象オブジェクト（最も信頼性が高い）。Phase 1 の組織の一覧にないトリガー（force-app にだけあるもの）は、`.trigger` の宣言 `trigger {Name} on {オブジェクト}` の {オブジェクト} を `TableEnumOrId` として使う

**ソース再 grep を撤廃し、cat4-apex/flow/lwc が Phase 0 で生成したスケルトン JSON を参照する（R2・Q9 解消）**:

- **Apexクラス**: `docs/.sf/_apex_skeletons.json` の該当クラスエントリ（キー=クラス名）の `steps[]` を走査し、`steps[].object_ref.text`（対象オブジェクト名）および `steps[].sub_steps[]`（`title='SOQL'` または `'DML'`）の `detail`（SOQL/DML 内容）から operated_objects を抽出する。キャッシュまたは該当エントリがない場合のみ `.cls` ファイルを直接 Read する
- **Flow**: `docs/.sf/_flow_index.json` の該当フローエントリから `objects` を読む。キャッシュまたは該当エントリがない場合のみ `flow-meta.xml` を Read する
- **LWC**: `docs/.sf/_lwc_skeletons.json` の該当コンポーネントエントリの `_parser_meta.apex_imports`（呼び出す Apex クラス.メソッド名）から、その Apex の operated_objects を辿る。キャッシュまたは該当エントリがない場合と、スケルトンに含まれない `@salesforce/schema` のような直接 SObject 参照が必要な場合は `.js` を直接 Read する
- **Aura**: `{name}.cmp`（無ければ `{name}.app`）の `controller="…"` の Apex クラスの operated_objects を辿る（Apexクラスと同じ方法）。`controller` が無い（.cmp・.app も無いイベント等を含む）、または辿った Apex から operated_objects が取れない子の部品・イベント等は `operated_objects: []` とし、Step 3 の規則5・6で割り当てる（要確認にしない）
- **Visualforce**: `.page` の `<apex:page>` の `standardController` のオブジェクトと、`controller`・`extensions` の Apex クラスの operated_objects（名前空間付きのクラス `ns.Class` はパッケージのもので force-app にソースが無いので辿らない）

- **組織の地図での補い**（地図があれば）: プロジェクトのルートで `python scripts/python/sf-lineage/lineage.py uses <部品...>`（クラス名・フロー名・`LWC:名前`・`Aura:名前`・`VF:名前`。複数まとめて渡せる）の「読むオブジェクト」「書き込むオブジェクト」「保存で動く対象」と、項目（`Obj.Field`）のオブジェクトを operated_objects の候補に足す（LWC の `@salesforce/schema` の項目も出る）。上のスケルトンは1段だけなので、「呼ぶ・埋め込む部品」に出た Apex（Service・Selector 等）も同じく `uses` で辿り、その操作オブジェクトを補う（多くの部品から呼ばれる共通のユーティリティの分は、割り当て先が広がるので足さない）。地図は候補なので、足すオブジェクトは `.lineage/refs.jsonl` の file・line でソースを確かめる（[option-lineage-map.md](../templates/backlog/options/option-lineage-map.md)）

結果として各コンポーネントの `operated_objects: [SobjectAPI名, ...]` マップを作成する。

> **コード読み取り失敗時のフォールバック**: ファイルが存在しない・構文エラー・取得不能の場合は `operated_objects: []` として記録し、割り当て結果を `**[要確認]**` コメント付きで `FG-CMN（共通基盤）` に仮置きする。完了報告の「要確認事項」に列挙する。

#### Step 3: コンポーネントをUCに割り当てる

`operated_objects` と各UCの `related_objects` を突き合わせる。

**割り当てルール（優先順位順）**:

| 優先度 | ルール |
|---|---|
| 1 | **Triggerの TableEnumOrId 一致**: 最も信頼性が高い。UC の related_objects に含まれるオブジェクトと一致するUCに割り当て。**複数UCが候補になる場合**は、Trigger の `After Insert / After Update / Before Delete` 等のイベントと各UCの `trigger` 条件（ステータス遷移・フィールド変更）を突き合わせて最も近いUCを選ぶ。それでも決まらない場合は `uc_id` が小さい方を primary に割り当て、残りUCの FG を `related_fgs` に列挙する（決定的ルール。UC の ID は `related_uc_ids` に書かない） |
| 2 | **設計書の関連UC参照**: `docs/design/` 配下の設計書の「関連UC」フィールドが存在する場合はそれを優先 |
| 3 | **全operated_objectsが1UCのrelated_objectsに含まれる**: 1対1マッチ → そのUCのFGへ |
| 4 | **主要オブジェクト優先**: 複数UCにまたがる → 最もマッチ数が多いUCを primary、残りのUCの FG を `related_fgs` に列挙 |
| 5 | **操作オブジェクトが取れない子の画面部品**: `operated_objects` が空の LWC・Aura（Apex を呼ばない、または呼ぶ Apex から取れないもの。`@salesforce/schema`・地図の補いで取れたものは含まない。Step 2 の「コード読み取り失敗時のフォールバック」で仮置きしたものは除く。空のものには規則3・4を当てない）で、親の部品に埋め込まれる・開かれるもの → 親の部品の FG へ。親は、部品フォルダ直下の .html・.js・.cmp・.app と flows の .flow-meta.xml（`__tests__` は除く）を親の種類ごとの形で Grep して確かめる: 親が LWC なら `<c-{名前のケバブケース}` と `from 'c/{名前}'`（二重引用符も）、親が Aura なら（子が LWC でも）`<c:{名前}`、画面フローなら `<extensionName>c:{名前}</extensionName>`（`c__{名前}` も）（タグの名前の直後が英数字・`_`・`-` のもの〔別の部品〕は除く。直後が改行のものも含める）。組織の地図があれば `lineage.py who LWC:{名前}`〔Aura も `LWC:` で書く〕の「処理」区分の1段目を候補にする（2段目は親の親なので使わない）。親に数えるのは LWC・Aura・フローだけ（VF・アクション・Lightning ページ・タブは数えない）。親それぞれの FG を同じ規則で先に決め（親も規則5なら上へ同じ手順）、親たちの FG が1つならその FG、2つ以上なら規則6へ。Step 4・5 で親の FG が変わったら子も合わせる |
| 6 | **対応なし**: どのUCにも対応付けられない、または規則5で親の FG が1つに決まらない → `FG-CMN（共通基盤）` に割り当て（孤立コンポーネント候補として記録） |

#### Step 4: FGを確定する

**マージ候補（同一FGに統合）**:
- 割り当てコンポーネント1件以下のUCが連続 かつ 同じオブジェクト中心 → 1FGに統合（`uc_id` は番号の小さいUC、残りは `related_uc_ids` に書く。[feature-groups-schema.md](../templates/sf-analyst-cat5/feature-groups-schema.md)）
- ただし UC の `actors`（業務担当者）が異なる場合はマージしない

**分割候補（複数FGに分ける）**:
- 1UCに15件超 かつ 明確に独立した処理フェーズがある → フェーズ単位で分割（例: 「受注前処理」「受注後処理」）

**FG-CMN（共通基盤）**（必ず作成）:
- どのUCにも対応付けられなかったコンポーネント（認証・通知・汎用ユーティリティ・バッチ基盤等）をまとめる
- `group_id` は **`FG-CMN`** を使用する（通常の FG-001〜 採番とは別）
- 10件超の場合は `FG-CMN-通知`・`FG-CMN-バッチ基盤` 等に分割
- パッケージが生成した VF ページ（先頭に `Generated by` のコメントがあり、`controller`・`extensions` が名前空間付きのクラスだけのもの）は、operated_objects によらず業務の FG に入れず `FG-CMN-{パッケージ名}` にまとめる（Step 5 の 30% の計算と再調査の対象外。完了報告の孤立コンポーネント候補には FG 名と件数だけ書く）
- `FG-CMN（共通基盤）` への割り当てに疑問がある場合は `# **[推定]**` コメントを付ける

**目安**: 1プロジェクトあたり UC数 ± 3 FG（共通系含む）

#### Step 5: UC-anchor検証（割り当ての妥当性チェック）

FG確定後、以下の観点で割り当てを検証する:

- **孤立UCの確認**: UCが存在するがコンポーネントが1件も割り当てられていない → 未実装か収集漏れ。`**[要確認]**` コメントを付ける
- **孤立コンポーネントの確認**: FG-CMN（共通基盤）に集まりすぎた場合（全体の30%超。パッケージ生成の VF ページの `FG-CMN-{パッケージ名}` は数えない）は分類精度を疑う。以下の手順で再調査する:
  1. FG-CMN（共通基盤）内の各コンポーネントの `operated_objects` を再確認する
  2. usecases.md の全UC の `related_objects` と突き合わせて部分一致があるか確認する
  3. `docs/design/` 配下の設計書の「関連UC」フィールドを参照して割り当てヒントを得る
  4. それでも対応付けられないものだけを FG-CMN（共通基盤）に残す
- **業務的一貫性の確認**: FGの `trigger` が usecases.md の UC の起動条件と一致しているか確認する
- **feature_ids との突き合わせ**: `docs/.sf/feature_ids.yml` が存在する場合は必ず読み込み、F-xxx IDとコンポーネントAPI名のマッピングを確認する

### Phase 3: YAMLの生成

`docs/.sf/` フォルダが存在しない場合は作成してからYAMLを書き込む。

`feature_ids.yml` が存在する場合は必ず読み込み、コンポーネントAPI名を F-xxx IDに変換してから記載する。

差分更新モードの場合は手動修正（FG名変更・コメント・手動割り当て）を保持したまま、新規コンポーネントのみ追記する。

#### generated_at の扱い（厳守）

- `generated_at` には **本セッションの実行日（ISO 8601: `YYYY-MM-DD`）のみ** を書く
- 修正経緯・補足・運用メモ・改行は絶対に含めない。書く先は `docs/logs/changelog.md`（sf-org-analyst Phase 7.5 が集約する）
- **差分更新モードの例外**: 既存 `generated_at` が `^\d{4}-\d{2}-\d{2}$` に一致しない場合（長文・改行混入等）は、品質原則 5「手動追記を消さない」の**例外**として実行日で上書きする。保持対象は FG 構造の手動編集（FG名・コメント・割り当て）であり、`generated_at`（履歴フィールド）は対象外

### Phase 3.5: 整合チェック

`feature_groups.yml` 生成直後に `check_feature_groups.py` を実行して、`feature_ids.yml` との整合性を検証する（sf-design より前のこの段階で不整合を潰す）。

```bash
python {project_dir}/scripts/python/sf-doc-mcp/check_feature_groups.py \
  --groups "{project_dir}/docs/.sf/feature_groups.yml" \
  --ids    "{project_dir}/docs/.sf/feature_ids.yml"
```

検出内容:
- **ERROR（exit=1）**: 幻CMP — `feature_groups.yml` にあるが `feature_ids.yml` に存在しない CMP。FG側から削除するか、`feature_ids.yml` を再生成（cat4 Phase 0 の `scan_features.py`）すること
- **WARNING**: `feature_ids.yml` で `deprecated=true` の CMP が FG に残っている。意図的な残置か確認し、不要なら FG から削除

ERROR が出た場合は原因を特定して修正後、`feature_groups.yml` を再生成してから再チェックする。WARNING のみの場合は最終報告に記録して続行可。

**正常扱い（検出しない）**:
- 孤児CMP（`feature_ids.yml` にあるが FG に無い）— 単独で関連性のないコンポーネントは詳細設計で扱わないため
- 重複CMP（複数FGに登録）— 1 CMP が複数グループで使われるのは正常運用

### Phase 4: 実行記録（内部メモ）

変更サマリを内部に記録しておく。`docs/logs/changelog.md` への追記は sf-org-analyst Phase 7.5 で 1 セッション 1 行に集約するためここでは行わない（F-4）。

### Phase 最終: クリーンアップ

[共通ルール参照](../spec/cleanup-rules.md)

本エージェントが実行中に作成した作業フォルダ・一時ファイルを削除してから完了報告する:

```bash
# 例: システム Temp 配下の作業フォルダ（${TEMP}/<project_name>-cat5/ 等）
TARGET="<作成した作業フォルダ・一時ファイルの絶対パス>" python -c "import os, shutil, sys, tempfile; p = os.environ['TARGET']; os.path.isabs(p) and os.path.splitdrive(p)[0] or sys.exit('絶対パスではありません: ' + p); n = lambda x: os.path.normcase(os.path.abspath(x)).rstrip(os.sep) + os.sep; (os.path.dirname(os.path.abspath(p)) == os.path.abspath(p) or any(n(x).startswith(n(p)) for x in (tempfile.gettempdir(), os.path.expanduser('~'), os.getcwd(), os.environ.get('SHELL') or shutil.which('sh') or sys.executable))) and sys.exit('消してはいけない場所です（ドライブ直下・一時フォルダ・ホーム・作業中のフォルダ・シェルの場所か、その親）: ' + p); os.path.lexists(p) or sys.exit('見つかりません（パスの誤りか作成していない）: ' + p); shutil.rmtree(p) if os.path.isdir(p) else os.remove(p); sys.exit('削除失敗（残存）: ' + p) if os.path.exists(p) else print('削除成功')"
```

- 作業フォルダ・一時ファイルを作成していなければスキップしてよい
- エラー終了時は削除しない（デバッグ用に残す）

---

## 最終報告

```
## カテゴリ5 完了

### 生成/更新ファイル
- docs/.sf/feature_groups.yml（FG XX件、コンポーネント XX件）

### 機能グループ一覧
| group_id | name_ja | uc_id | コンポーネント数 | 備考 |
|---|---|---|---|---|

### 孤立コンポーネント候補（FG-CMN（共通基盤）に割り当て）
（どのUCとも対応付けられなかったコンポーネント一覧・用途推定・要確認事項）

### 孤立UC候補
（コンポーネントが割り当てられなかったUC。未実装または収集漏れの可能性）

### 要確認事項
（割り当て根拠が弱いFG・命名の適切性・統合/分割の判断等）

### 整合チェック結果（Phase 3.5）
（ERROR 件数 / WARNING 件数 / 対応内容。全て OK の場合は「OK」と記載）
```
