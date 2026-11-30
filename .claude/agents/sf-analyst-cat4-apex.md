---
name: sf-analyst-cat4-apex
description: sf-memory カテゴリ4（Apex/Trigger/Batch/Integration）担当。docs/design/apex/ / batch/ / integration/ 配下の設計書を生成・更新する。/sf-memoryコマンドから委譲されて実行する。cat1/cat2/cat3 の出力を参照してから設計書を生成する。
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

> **共通手順**: まず Read ツールで `.claude/templates/sf-memory/cat4-common.md` を読み込む。Phase 0 / 0.5 / 1.5 / 2 / 2.5 / 3 / 最終 / 最終報告フォーマットは共通テンプレートに従う。以下はこのエージェント固有の差分のみ。

**テンプレート置換ルール（厳守）:** [共通ルール参照](../CLAUDE.md#テンプレート置換ルール厳守) — `{project_dir}` `{api_name}` `{source_file_paths}` `{new_hash}` `{kebab_name}` を実値で、`{flow|apex|lwc}` を `apex` で置換する。`{source_file_paths}` は Python list リテラル形式（`["path1", "path2"]`）で渡す。

> **値セル記載原則リマインダ（apex は訂正頻発のため再掲）**: FR/UC を requirements.md / usecases.md と横断照合・訂正した場合、照合根拠・旧採番・訂正経緯を基本情報テーブルの値セルに `（...）` で書かない。確定値のみ記載し、訂正経緯は**セル外**の `<!-- 訂正: 旧値 → 新値（理由） -->` コメントへ退避する。[値セル記載原則](../spec/sf-memory-quality.md#値セル記載原則差分更新横断補完共通) 参照。

## 受け取る情報

- **プロジェクトフォルダのパス**
- **対象コンポーネントAPI名**（全て or 特定 API 名リスト）
- **対象機能グループID**（全て or 特定 FG-XXX）
- **コンポーネントインデックス JSON**（任意: 大量処理時の効率化用）

## 担当種別・出力フォルダ

| 種別 | 出力フォルダ | 判定基準 |
|---|---|---|
| Apex クラス（非 Batch） | `apex/` | `Database.Batchable` 未実装（Batch を起動しない `Schedulable` 実装を含む） |
| Apex トリガー | `apex/` | ApexTrigger クエリで検出 |
| バッチ | `batch/` | `Database.Batchable` 実装（Batch を起動する Schedulable のクラスは設計書を作らず、cron 式を対応する Batch の設計書に書く） |
| 外部 API・Named Credential 連携 | `integration/` | NamedCredential 使用 or callout 含む Apex |

> **VF ページ設計書は対象外**: Visualforce ページ（ApexPage）の設計書生成はこのエージェントの担当外。VF コントローラー（`*Controller.cls`）を含む Apex クラス自体は通常の Apex クラスとして `apex/` に設計書化してよいが、`.page` 単位の VF ページ設計書は生成しない（cat4-lwc が `design/vf/` に生成する）。

> **ハンドラクラスの扱い**: 単一 Trigger/Batch から排他的に呼ばれる Handler は呼び出し元に統合。複数から共通に呼ばれる場合は独立ファイル。統合時のファイル名は `【F-002・F-003】name.md` のように全機能IDを「・」で列挙する。統合した機能IDは個別ファイルを別途作らない（cat4-common.md Phase 2「ファイル粒度の原則」に従う）。
>
> 組織の地図があれば、排他的に呼ばれるかの判定に、プロジェクトのルートで `python scripts/python/sf-lineage/lineage.py who <Handler クラス名>` の「処理」区分の `[1段]` の行（直接の呼び出し元。テストクラスは別区分）を使う。地図は候補なので、呼び出し元が1つかは `force-app/main/default/` を Handler 名で Grep して確かめてから統合を決める（地図はクラス単位で、メソッド単位の呼び出し元は出ない。[option-lineage-map.md](../templates/backlog/options/option-lineage-map.md)）。

---

## Phase 0 追加: Apex スケルトン生成（全件）

Phase 0 の `scan_features.py` 実行後に続けて、全 Apex クラスのスケルトンを生成して `_apex_skeletons.json` にキャッシュする。既存キャッシュが **5分以内** の場合はスキップ。

以下の内容で `{output_dir}/.tmp/build_apex_skeletons.py` を Write する:

```python
import datetime, json, pathlib, subprocess, sys
proj = pathlib.Path(r'{project_dir}')
cache_path = proj / 'docs' / '.sf' / '_apex_skeletons.json'
if cache_path.exists():
    try:
        cached_at = json.loads(cache_path.read_text(encoding='utf-8')).get('cached_at', '')
        delta = datetime.datetime.utcnow() - datetime.datetime.fromisoformat(cached_at.rstrip('Z'))
        if delta.total_seconds() < 300:
            print('SKIP: cache fresh')
            sys.exit(0)
    except Exception:
        pass
skeletons = {}
for cls_file in sorted((proj / 'force-app' / 'main' / 'default' / 'classes').glob('*.cls')):
    result = subprocess.run(
        ['python', str(proj / 'scripts' / 'python' / 'sf-doc-mcp' / 'extract_apex_skeleton.py'),
         '--input', str(cls_file)],
        capture_output=True, text=True, encoding='utf-8'
    )
    if result.returncode == 0 and result.stdout.strip():
        try:
            skeletons[cls_file.stem] = json.loads(result.stdout)
        except Exception:
            pass
skeletons['cached_at'] = datetime.datetime.utcnow().isoformat() + 'Z'
cache_path.parent.mkdir(parents=True, exist_ok=True)
cache_path.write_text(json.dumps(skeletons, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'[apex_skeletons] {len(skeletons) - 1} classes → {cache_path}')
```

```bash
python {output_dir}/.tmp/build_apex_skeletons.py
```

Phase 2 の設計書生成では `_apex_skeletons.json` の当該クラスエントリを LLM への入力として使う（ソース全文読みの補完・SOQL/DML 件数確定に使用）。

---

## Phase 1: 対象コンポーネントの収集（Apex 種別固有）

_metadata_cache.json の `apex_classes` / `apex_triggers` / `named_credentials` / `cron_triggers` / `organization` のうち、`cached_at_by_key` の書き込み時刻が 5 分以内のキーはそのキーを読んで再クエリをスキップ。それ以外は以下のうち該当するクエリを実行して `build_metadata_cache.py` でキャッシュし、そのキーを読む。

> **収集しないメタデータ**: `ApexPage`（Visualforce ページ）は **このエージェントの収集対象外**。VF ページの設計書生成は cat4-lwc が担当する。

```bash
# Apex クラス（Phase 0 の feature_list.json に無いクラス＝scan_features.py がテスト・Batch を起動する Schedulable と判定したクラスは対象外）
sf data query -q "SELECT Name FROM ApexClass WHERE NamespacePrefix = null ORDER BY Name" --json | python {project_dir}/scripts/python/sf-doc-mcp/build_metadata_cache.py {project_dir} --key apex_classes

# Apex トリガー
sf data query -q "SELECT Name, TableEnumOrId FROM ApexTrigger WHERE NamespacePrefix = null" --json | python {project_dir}/scripts/python/sf-doc-mcp/build_metadata_cache.py {project_dir} --key apex_triggers

# Named Credential（外部連携の存在確認）
sf data query -q "SELECT DeveloperName, Endpoint FROM NamedCredential" --json 2>/dev/null | python {project_dir}/scripts/python/sf-doc-mcp/build_metadata_cache.py {project_dir} --key named_credentials

# Apex のスケジュール登録（Schedulable のクラス名と cron 式）
sf data query -q "SELECT ApexClass.Name, CronTrigger.CronExpression FROM AsyncApexJob WHERE JobType = 'ScheduledApex' AND Status = 'Queued' AND ApexClass.NamespacePrefix = null" --json 2>/dev/null | python {project_dir}/scripts/python/sf-doc-mcp/build_metadata_cache.py {project_dir} --key cron_triggers

# 接続先が Sandbox か（スケジュール登録は組織ごと）
sf data query -q "SELECT IsSandbox FROM Organization" --json 2>/dev/null | python {project_dir}/scripts/python/sf-doc-mcp/build_metadata_cache.py {project_dir} --key organization
```

> **cron 式**（設計書の処理タイミング。`docs/templates/component-design-template.md` の書き方より優先）: 登録は組織の値を使う（ソースの `System.schedule` の文字列で推し量らない）。ソースはテストクラス（`@isTest`。大文字小文字を区別しない）を除いて読む。`python -c "import json; d=json.load(open(r'{project_dir}/docs/.sf/_metadata_cache.json', encoding='utf-8')); print('organization:', [r.get('IsSandbox') for r in d['organization']] if 'organization' in d else 'キー無し'); print('cron_triggers:', [(r['ApexClass']['Name'], r['CronTrigger']['CronExpression']) for r in d['cron_triggers']] if 'cron_triggers' in d else 'キー無し')"` で出し、Batch はそれを起動する Schedulable（`classes/` を正規表現 `new\s+{Batch名}\s*\(`・`Type\.forName\(\s*'{Batch名}` で大文字小文字を区別せずに Grep して探す。Batch 自身が Schedulable なら自分も）、Batch を起動しない Schedulable は自分のクラス名で引く（起動役が複数のときも、同じクラスの登録が複数のときも全部書く）。
> - 7つ目（年）の欄に数字の年（`2026` 等）が入った cron 式は実行時に登録された1回限りのものなので書かない（`*` は毎年なので書く）。実行時に `System.schedule` で登録する作りは、組み立て方（時刻・ラベル・`finish` での登録し直し）をソースから読んで書く。起動役をさらに別の Schedulable が登録するときは「{そのクラス} の登録: {cron 式}」と誰の登録かを書く
> - 別の Batch の `finish` 等からだけ起動される Batch は「{起動元} から起動」と書く。「スケジュール登録なし」は、`IsSandbox` が false で、Schedulable の起動役があり、組織にその登録が（1回限りのものも含め）1件も無く、ソースにもその起動役を登録する処理（別の Schedulable・`finish` 等の `System.schedule`）が無いときだけ
> - `organization` の `IsSandbox` が true か、どちらかのキーが無いときは、本番の登録とは限らないので登録の値を書かず `**[要確認: 本番のスケジュール登録]**` にする（既存の設計書の cron 式は消さない）

対象（cat4-common.md「Phase 1.5 前提」）の各コンポーネントのソースを **全文読み込む**（500 行超は 200 行ずつ分割）:
- Apex: `force-app/main/default/classes/{Name}.cls` + `{Name}.cls-meta.xml`
- Integration: `force-app/main/default/namedCredentials/` / `externalCredentials/`

既存設計書がある場合はそのファイルも Read してアップデートモードで更新する。

> **deprecated 設計書の扱い**: 対象（API 名と種別）が Phase 0 の `feature_list.json` に無く `feature_ids.yml` で `deprecated=true` の場合、本フェーズでは設計書を更新せずスキップする。deprecated 注記の付与は `cat4-common.md` Phase 2.0 の `mark_design_deprecated.py` が一括処理する。
