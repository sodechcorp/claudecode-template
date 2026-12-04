# cat4 共通テンプレート（sf-analyst-cat4-apex / cat4-flow / cat4-lwc 共通）

> 各種別エージェントは本ファイルを冒頭で参照し、固有の Phase 1 差分のみを自身のファイルで定義する。

---

## 禁止・共通参照

> **禁止**: `scripts/` 配下のスクリプトを修正・上書きしない。問題発見時は完了報告に「要修正: {ファイル名} — {概要}」として記録のみ。
> **禁止**: Claude Code の組み込みmemory機能への書き込みは一切行わない。

**テンプレート置換ルール（厳守）:** [共通ルール参照](.claude/CLAUDE.md#テンプレート置換ルール厳守)

**マーカー規約:** [共通ルール参照](.claude/spec/sf-memory-quality.md#マーカー規約)

---

## Step 0: 共通品質原則の確認

`.claude/spec/sf-memory-quality.md` を Read して全カテゴリ共通の品質原則（網羅的に読む・事実と推定を分ける・手動追記を消さない）を確認する。

---

## 品質原則（cat4 固有・全フェーズ共通）

以下はカテゴリ4固有の追加原則（全カテゴリ共通原則は上記 sf-memory-quality.md 参照）。

1. **具体的に書く**: 「処理を行う」ではなく「Account.Billing_Status__c を"請求済"に更新し、関連するOpportunityLineItemを削除する（DELETE）」。メソッド名・引数・戻り値・SOQL件数・DML件数を必ず記述する。
2. **関連付けを明記する（1周目で確定）**: 要件番号（FR-XXX）・ユースケースID（UC-XX）・担当オブジェクト・呼び出し元コンポーネントを Phase 0.5 で読み込んだ usecases.md / requirements.md と突き合わせて確定する。**FR 番号の確定ルール（厳守）**: `docs/requirements/requirements.md` 本文の FR 見出し（`FR-xxx: タイトル`）と設計書の機能を**意味照合**して特定する。UC 番号からの算術推測（例: UC-20 → FR-020）は禁止。確証ある一致がなければ `**[要確認: 要件番号未特定]**`、requirements.md に該当 FR が存在しない場合は `**[要確認: requirements.md に該当FRなし]**` とする（推測値を確定番号として書かない）。**値セルには確定値のみ記載する。照合根拠・旧採番・訂正経緯を `（...）` で値セルに書かない**（残す場合はセル外の `<!-- 訂正: 旧値 → 新値（理由） -->` コメントへ）。[値セル記載原則](.claude/spec/sf-memory-quality.md#値セル記載原則差分更新横断補完共通) 参照。
3. **未実装を明示する**: ソースが存在しない場合は骨格を生成し全セクションに `**[未実装]**` を付ける。
4. **API バージョンは確定値で記録する**: 設計書「基本情報」の `| バージョン |` 行は、コンポーネントの `*-meta.xml`（Apex: `{Name}.cls-meta.xml` / Flow: `*.flow-meta.xml` / LWC: `*.js-meta.xml`）の `<apiVersion>` タグを確定値として記載する（例: `API 62.0`）。`<apiVersion>` が取得できた場合は `**[要確認]**` を付けない。`*-meta.xml` が存在しない（未実装スケルトン）場合のみ `**[未実装]**` とする。Phase 1 で各コンポーネントのメタファイルを読み込む際に、`<apiVersion>` の値を必ず抽出して設計書に反映させること。

---

## Phase 0: scan_features.py 実行

```bash
python {project_dir}/scripts/python/sf-doc-mcp/scan_features.py \
  --project-dir "{project_dir}" \
  --output "{project_dir}/docs/.sf/feature_list.json"
```

0 以外で終わったら以降のフェーズに進まず、エラーの最後の行を最終報告に書いて中断する（feature_list.json と台帳は前回のまま）。

0 で終わったら、一時スクリプトを置く `{tmp_dir}` を `docs/.tmp/` の下に作る（出力の `tmp_dir:` の値。エージェントごとに別のフォルダになる）:

```bash
python -c "import pathlib, sys, tempfile; d = pathlib.Path(sys.argv[1], 'docs', '.tmp'); d.mkdir(parents=True, exist_ok=True); print('tmp_dir:' + tempfile.mkdtemp(prefix='cat4-' + sys.argv[2] + '-', dir=d).replace(chr(92), '/'))" "{project_dir}" "{flow|apex|lwc}"
```

---

## Phase 0.5: 前段カテゴリの出力を読む（必須）

**cat1/cat2 の生成物:**

まず `docs/.sf/_context_cache.json` が存在する場合はそれを Read して Glossary / UC index / FR-XXX index を取得する。存在しない場合は従来通り各ファイルを直接 Read する。

- `docs/overview/org-profile.md`（または _context_cache.json の glossary フィールド） — 用語集
- `docs/flow/usecases.md`（または _context_cache.json の uc_ids / related_objects フィールド） — UC / 担当オブジェクト
- `docs/requirements/requirements.md`（または _context_cache.json の fr_ids フィールド） — FR-XXX  
  > **注意**: `_context_cache.json` の `fr_ids` は FR 番号のみ（タイトルなし）。要件番号を確定する際は必ず `docs/requirements/requirements.md` 本文を Read し FR 見出し（`FR-xxx: タイトル`）で意味照合すること。キャッシュの番号リストだけで確定しない。
- `docs/catalog/_index.md` — オブジェクト一覧
- 当該コンポーネントが触るオブジェクトに絞って `docs/catalog/custom/*.md` を Read（基本情報・リレーションに当たる節〔`^## ` の見出し一覧から意味で選ぶ〕を読み、コンポーネントが使う項目はその API 名で Grep して一致した行を取る。全項目一覧の全行・ピックリスト全値・入力規則数式全文までは読まない）

**cat3 の生成物（E-1: 承認プロセス・キュー連携）:**

- `docs/data/automation-config.md` — 承認プロセス・キュー割り当て・自動化設定を Read する。当該コンポーネントに関係する承認プロセス・キューが特定できた場合は設計書の「処理タイミング」「呼び出し元」欄に転記する。

**cat6 の生成物（E-3: 過去の不具合・運用ハマりポイント）:**

- `docs/.sf/_cmp_case_index.json` が存在する場合は Read し、当該 CMP API 名に紐付く過去課題 ID リストを取得する。Phase 2 の設計書生成時に「## 過去の不具合・運用ハマりポイント」セクションとして転記する。

**cat8 の生成物（E-4: ガバナ制限リスク）:**

- `docs/knowledge/sf-standard.md` が存在する場合は Read し、ガバナ制限リスク表を取得する。Batch/Trigger/大規模 Apex に該当するコンポーネントの設計書に「## ガバナ制限リスク」セクションとして転記する。

**モード判定（差分更新）:**

`docs/design/` の種別フォルダ（apex・batch・integration・flow・lwc・vf・aura）に md ファイルが存在するか確認する（直下の md〔sf-architect の設計書など〕は見ない）。存在しない → 初回生成モード、存在する → アップデートモード（手動追記・設計判断の根拠を絶対に消さない）。

**アップデートモード時の技術識別子チェック**: [phase0.5-common.md 参照](.claude/templates/sf-memory/phase0.5-common.md) — 適用フィールド: 各設計書（対象を指定したときは「Phase 1.5 前提」の対象の設計書だけ。対象が決まる Phase 1 の後に行う）の **「スコープ・ユーザーストーリー」（旧版の設計書の「スコープ」を含む）と「概要」**（短縮版テンプレートの節）。ほかの節（基本情報・実現方式・データ設計・ロジック設計・影響範囲・依存関係・所見・注意点など、方式・処理・依存や開発者向けの注意を書き、API 名を書くのが自然な節）は適用外。

---

## Phase 1.5 前提: 対象と反復処理

**対象**: 対象コンポーネントAPI名・対象機能グループIDがどちらも「全て」なら、Phase 1 で取得した N 件すべて。どちらかを指定したら（「全て」の方は絞り込みに使わない）、Phase 1 で取得したもののうち、指定した API 名（大文字・小文字を区別しない）か、指定した FG の `docs/.sf/feature_groups.yml` の `feature_ids` を Phase 0 の `feature_list.json` の `id` で引いて `type` が担当種別（apex: Apex・Batch・Integration・Trigger／flow: Flow・画面フロー／lwc: LWC・Visualforce・Aura）のものの API 名に一致するものだけ。指定して 0 件なら Phase 1.5・2・3.5 を行わず（Phase 最終は行う）、最終報告に「対象なし（指定: {指定値}）」と理由（feature_groups.yml・その FG が無い／担当種別のものが無い／Phase 1 の取得に無い: {API 名}）を書き、これを完了とする。

対象の N 件に対し、**1 件ずつ順次** Phase 1.5（ハッシュチェック）→ Phase 2（設計書生成）→ ハッシュキャッシュ更新を実行する。

- **コンテキスト枯渇時の挙動**: 途中停止して「完了」と宣言してはならない。1 件処理完了ごとにハッシュキャッシュへ書き込めば、次のイテレーションで未処理分から再開可能
- **進捗報告**: 概ね 10 件処理ごとに `処理済 X/N 件` を 1 行報告する
- **完了条件**: Phase 3.5 の `verify_cat4_completeness.py` が exit 0 を返した場合のみ「完了」を宣言する。exit 1 の場合は missing 一覧から未処理 API 名を抽出して Phase 1.5/Phase 2 を再実行する（exit 2 は Phase 3.5 参照）

---

## Phase 1.5: ハッシュチェック（変更なしスキップ）

以下の内容で `{tmp_dir}/check_cat4_hash_{flow|apex|lwc}.py` を Write する:

```python
import hashlib, json, pathlib, sys
proj = pathlib.Path(r'{project_dir}')
sys.path.insert(0, str(proj / 'scripts' / 'python' / 'sf-doc-mcp'))
from atomic_io import read_text  # 他の cat4 エージェントが差し替え中でも読めるまで待つ
from source_hash_checker import vf_controllers
cache_path = proj / 'docs' / '.sf' / 'cat4_hash_cache.json'
cache = json.loads(read_text(cache_path)) if cache_path.exists() else {}
api_name = '{api_name}'
kind = '{flow|apex|lwc}'
src_paths = [str(p) for p in {source_file_paths}]
src_paths += vf_controllers(src_paths)  # Visualforce のページは <apex:page> の controller / extensions のクラスも入れる（設計書はコントローラを読んで書く）

def has_design_doc():  # この API 名の担当種別の機能IDが全部、担当フォルダの設計書にあるか（verify_cat4_completeness.py と同じ数え方）
    from scan_features import _KIND_DESIGN_DIRS, _TYPE_TO_DESIGN_FOLDER, design_doc_ids
    try:
        feats = json.loads(read_text(proj / 'docs' / '.sf' / 'feature_list.json'))
        dirs = _KIND_DESIGN_DIRS[kind]
    except (OSError, ValueError, KeyError):
        return False
    ids = [f['id'] for f in feats if f.get('api_name') == api_name and _TYPE_TO_DESIGN_FOLDER.get(f.get('type')) in dirs]
    have = set()
    for d in dirs:
        for md in (proj / 'docs' / 'design' / d).glob('*.md'):
            have |= design_doc_ids(md)
    return bool(ids) and all(i in have for i in ids)

if not src_paths or not any(pathlib.Path(p).exists() for p in src_paths):
    print('UPDATE:NEW')
else:
    h = hashlib.md5()
    for p in sorted(src_paths):
        path = pathlib.Path(p)
        if path.exists():
            h.update(path.read_bytes())
    current_hash = h.hexdigest()
    stored = cache.get(kind + ':' + api_name, cache.get(api_name))  # 前の版のキャッシュは API 名だけがキー
    print('SKIP' if stored == current_hash and has_design_doc() else f'UPDATE:{current_hash}')
```

```bash
python {tmp_dir}/check_cat4_hash_{flow|apex|lwc}.py
```

`SKIP`（ソースが前回と同じで、この機能IDの設計書が担当フォルダにある）→ Phase 2 をスキップ。`UPDATE:{hash}` → Phase 2 で設計書を生成/更新後にキャッシュを更新（3つの cat4 エージェントが同じファイルに書くので、排他して書く）:

```bash
python -c "import pathlib, sys; proj = pathlib.Path(r'{project_dir}'); sys.path.insert(0, str(proj / 'scripts' / 'python' / 'sf-doc-mcp')); from atomic_io import update_json; update_json(proj / 'docs' / '.sf' / 'cat4_hash_cache.json', '{flow|apex|lwc}:{api_name}', '{new_hash}')"
```

---

## Phase 2: 設計書の生成

**ファイル命名規則**: `docs/design/{種別}/【{機能ID}】{コンポーネント名-kebab-case}.md`

機能IDは Phase 0 の `docs/.sf/feature_list.json` の `id` を API 名と種別（`type`）で引く（台帳 `docs/.sf/feature_ids.yml` は読み取り専用）。独自採番・TBD使用禁止。

**ファイル粒度の原則（二重収録の禁止）**: 1 機能ID（F-XXX）＝ 1 設計書ファイルを基本原則とする。同一機能IDを複数のファイルに記録してはならない（個別ファイルと複合ファイルの両方、または複数の複合ファイルに同じ機能IDを載せる「二重収録」を禁止）。各機能IDはちょうど 1 つのファイルに帰属する。

- **複合ファイル（例外）**: 単独で文書化する意義が薄い従属コンポーネント（単一の Trigger/Batch から排他的に呼ばれる Handler、組織生成時の自動配備ボイラープレート群等）は呼び出し元・代表コンポーネントに統合してよい。統合時はファイル名に全機能IDを「・」でつないで列挙する（`【F-002・F-003】name.md`。「〜」で範囲にまとめない）。種別固有の統合条件は各種別エージェント（apex のハンドラ統合ルール等）に従う。
- **複合ファイルに含めた機能IDは個別ファイルを別途作成しない。かつ 1 つの機能IDが複数の複合ファイルに同時に含まれてはならない**（帰属先は常に 1 ファイル）。
- アップデートモードで既存の個別ファイルと複合ファイルに同一機能IDが重複している場合は、どちらか一方（代表ファイル）に片寄せし、もう一方から当該機能IDを除去する。手動追記・設計判断の根拠は片寄せ先に保持する。
- **相互参照の表記**: 相互参照欄（呼び出し元/先・関連コンポーネント）は `feature_list.json` の id を接頭辞もそのまま（例: `F-042`・`CMP-042`）表記する。`feature_list.json` に無い番号（設計書のファイル名・本文に残る古い番号等）は幻IDになるため使わない。
- **呼び出し元の候補（組織の地図があれば）**: 設計書の「呼び出し元」は、プロジェクトのルートで `python scripts/python/sf-lineage/lineage.py who <クラス名|フロー名|LWC:名前|VF:名前>`（Aura も `LWC:名前`）の「処理」区分（呼ぶ Apex・フロー・アクション・親の画面部品。`[1段]` が直接の呼び出し元）と「画面・帳票」区分（置いているページ・タブ・レイアウトなど）から候補を取る。テストクラスは別区分なので呼び出し元に入れない。地図はクラス単位でメソッド単位の呼び出し元は出ないので、ソース（メソッド名の Grep）で確かめてから書く（[option-lineage-map.md](../backlog/options/option-lineage-map.md)）。

**既存 【TBD】ファイルの処理**:

以下の内容で `{tmp_dir}/remove_tbd_design_{flow|apex|lwc}.py` を Write する:

```python
import pathlib
design_dir = pathlib.Path(r'{project_dir}/docs/design')
for tbd in design_dir.rglob('【TBD】{kebab_name}.md'):
    tbd.unlink()
    print(f'削除: {tbd}')
```

```bash
python {tmp_dir}/remove_tbd_design_{flow|apex|lwc}.py
```

テンプレートは `{project_dir}/docs/templates/component-design-template.md` を Read して使用する。

---

## Phase 2.0: deprecated 設計書のクリーンアップ（アップデートモード時のみ）

Phase 0 の `scan_features.py` 実行で `feature_ids.yml` に `deprecated=true` が立った機能（過去分含む）の設計書 MD に対し、deprecated バナー注記と「実装状態」セルの `**[廃止]**` 化を一括適用する（バナーが既にある設計書の「実装状態」は書き換えない）。`deprecated=false` に戻った機能（force-app に戻った）の設計書からは、このスクリプトが付けたバナーと `**[廃止]**` を外し、「実装状態」を廃止にする前の値（記録が無ければ「実装済み」）に戻す（廃止中に書き換えられた値は残す）。

> 初回生成モード時は対象設計書が存在しないためスキップ。

```bash
python {project_dir}/scripts/python/sf-doc-mcp/mark_design_deprecated.py \
  --project-dir "{project_dir}"
```

- 設計書ファイルは **削除しない**（手動追記・設計判断の根拠を保持）
- バナーは冪等マーカー付き（再実行しても差分なし）
- stdout の最終 1 行 `[mark_design_deprecated] deprecated=N updated=M ...` を最終報告に転記する。`shared=` が 1 以上なら、stderr の `[skip] 複合ファイルの他の機能が有効` の行を最終報告「要確認事項」に書く（その機能の記述が設計書に稼働中のまま残っている）。stderr に `[WARN] 機能が有効に戻ったが、…`（バナー・実装状態の **[廃止]** を手で直す）・`[INFO] … 実装状態を「実装済み」にした`／`[INFO] … 実装状態は廃止中に書き換えられた値のまま`（実装状態を確かめる）の行があれば、その設計書も「要確認事項」に書く

---

## Phase 2.0b: apex/ 残存 VF 設計書の移行クリーンアップ（アップデートモード時のみ）

> VF ページ（ApexPage）の設計書は `design/vf/` が正規格納先。過去のセッションで `design/apex/` に生成された旧VF集約設計書が残存すると二重管理になるため、本ステップで検出・ガード付き除去する。

以下の内容で `{tmp_dir}/find_vf_residual_candidates.py` を Write する:

```python
import json, pathlib, re, sys
proj = pathlib.Path(r'{project_dir}')
sys.path.insert(0, str(proj / 'scripts' / 'python' / 'sf-doc-mcp'))
from atomic_io import read_text
cache_path = proj / 'docs' / '.sf' / '_metadata_cache.json'
cache = json.loads(read_text(cache_path)) if cache_path.exists() else {}
if 'apex_pages' not in cache:
    print('NO_APEX_PAGES: _metadata_cache.json に apex_pages が無いため、名前では検出していない')
apex_pages = {r['Name'] for r in cache.get('apex_pages', [])}

def _norm(s):  return re.sub(r'[-_\s]', '', s.lower())
def _bare(p):  return re.sub(r'^【[^】]+】', '', p.stem)

vf_api_norms = {_norm(n): n for n in apex_pages}
vf_dir = proj / 'docs' / 'design' / 'vf'
vf_idx = {}
if vf_dir.exists():
    for md in vf_dir.rglob('*.md'):
        vf_idx[_norm(_bare(md))] = md.as_posix()

apex_dir = proj / 'docs' / 'design' / 'apex'
found = False
for md in sorted(apex_dir.rglob('*.md')) if apex_dir.exists() else []:
    bare = _bare(md)
    nk   = _norm(bare)
    txt  = md.read_text(encoding='utf-8', errors='ignore')
    # 同名の Apex クラス・トリガーの設計書（ソースファイルの行が同名の .cls / .trigger を指し、.page を指さない）は apex/ が正しい置き場所なので、名前では候補にしない
    src_row = re.search(r'^\|\s*ソースファイル\s*\|([^\n]*)', txt, re.M)
    src_row = src_row.group(1) if src_row else ''
    own_apex = '.page' not in src_row and nk in {_norm(s) for s in re.findall(r'(\w+)\.(?:cls|trigger)\b', src_row)}
    by_name    = nk in vf_api_norms and not own_apex
    by_content = bool(re.search(r'^\|\s*実装種別\s*\|\s*Visualforce(?!\s*(?:Controller|コントローラ))', txt, re.M))
    if not (by_name or by_content):
        continue
    found = True
    vf_doc      = vf_idx.get(nk)
    has_comment = '<!--' in txt
    is_aggregate = by_content and not by_name
    print(f'CANDIDATE: {md.as_posix()} | vf_exists={vf_doc is not None} | has_comment={has_comment} | is_aggregate={is_aggregate}')
if not found:
    print('NO_CANDIDATES')
```

```bash
python {tmp_dir}/find_vf_residual_candidates.py
```

出力を1件ずつ確認し、以下の判定で処理する:

| 条件 | 対応 |
|---|---|
| `vf_exists=True` かつ `has_comment=False` かつ `is_aggregate=False` | apex/ 孤児を削除（Python `pathlib.Path(path).unlink()`）。削除件数を最終報告に記録する |
| 上記以外（vf/ 未生成 / 手動追記あり / 集約ファイル） | 削除しない。最終報告「要確認事項」に `**[要確認: VF設計書が design/apex/ に残存。vf/ へ移管後に削除要]**` として列挙する |

`NO_CANDIDATES` → このステップをスキップ（候補ゼロ）。

> **Phase 2.0 非削除原則との関係**: Phase 2.0 の「設計書ファイルは削除しない（手動追記を保持）」原則は、`vf/` への移管確認済みかつ手動追記のない旧VF孤児に限り、本 Phase 2.0b の除去で例外的に上書きされる。vf/ 未確認・手動追記あり・集約ファイルは引き続き非削除原則が適用される。

---

## Phase 2.5: feature_list.json の再生成（リネーム整合・自エージェント内）

> **design_doc の最終確定は sf-memory Phase 3a（cat4 全完了後の確定再スキャン）が担う。**
> このステップは Phase 3.5（completeness verify）前の verify 用途に限定する。

Phase 2 でファイル名が1件でも変わった場合のみ:

```bash
python {project_dir}/scripts/python/sf-doc-mcp/scan_features.py \
  --project-dir "{project_dir}" \
  --output "{project_dir}/docs/.sf/feature_list.json"
```

0 以外で終わったら Phase 0 と同じく中断する。

---

## Phase 3: 差分更新 / 変更履歴

差分更新時は手動追記を保持し、更新した設計書のみ記録する。`docs/logs/changelog.md` への追記は **sf-org-analyst Phase 7.5 で 1 セッション 1 行に集約** するためここでは行わない（F-4）。

---

## Phase 3.5: 完了性検証（必須）

Phase 2 の反復完了後、`_metadata_cache.json` の対象種別件数と生成済み設計書件数を突合する（対象を指定したときは `--api-names` に対象の API 名をカンマ区切りで渡し、その分だけ突合する）。

```bash
python {project_dir}/scripts/python/sf-doc-mcp/verify_cat4_completeness.py \
  --project-dir "{project_dir}" \
  --kind {flow|apex|lwc}
```

- stdout 最終 1 行: `[verify_cat4] kind=K expected=N generated=M missing=Z deprecated=D`
- exit 0（missing == 0）: 全件完了。最終報告へ進む
- exit 1（missing > 0）: stderr の missing 一覧から未処理 API 名を確認し、そのコンポーネントのみを対象に Phase 1.5/Phase 2 を再実行してから再度 verify を呼ぶ（「完了」を宣言してはならない）
- exit 2（`_metadata_cache.json` の対象キーが無い）: stderr に出たキーを Phase 1 のクエリで取り直して（`build_metadata_cache.py` に通す）から再度 verify を呼ぶ。クエリ自体が失敗する（`build_metadata_cache.py` が exit 1）場合は、その stderr の1行を最終報告「要確認事項」に書き、件数突合は「未実施（{キー} を取得できず）」とする（「完了」を宣言してはならない）
- 最終報告の「### 生成/更新ファイル」配下に集計行を転記する

---

## Phase 最終: クリーンアップ

Phase 0 で作った `{tmp_dir}` を消す。先に、消すのが cat4 の一時フォルダであることを確かめる（通らなければ消さずに最終報告に書く）:

```bash
TARGET="{tmp_dir}" python -c "import os, sys; p = os.path.abspath(os.environ['TARGET']); os.path.basename(os.path.dirname(p)) == '.tmp' and os.path.basename(p).startswith('cat4-{flow|apex|lwc}-') or sys.exit('cat4 の一時フォルダではありません: ' + p)"
```

通ったら [agent-cleanup-template.md](.claude/templates/common/agent-cleanup-template.md) の2つ目の形（`TARGET="{tmp_dir}"`）で消す。[共通ルール参照](.claude/spec/cleanup-rules.md)

---

## 最終報告フォーマット

```
## カテゴリ4-{種別} 完了

### 生成/更新ファイル
- docs/design/{種別}/: XX件（新規 X件 / 更新 X件）
- 廃止注記更新: XX件・廃止の取り消し: YY件（mark_design_deprecated.py の `updated=`・`restored=` を転記）
- **件数突合**: expected=N / generated=M / missing=Z（verify_cat4_completeness.py の最終行を転記。missing > 0 の場合は未完了として処理継続）

### 主な発見・所見
（重要な設計パターン・ガバナ制限リスク・依存関係の注意点）

### セキュリティ確認
（`without sharing` 使用箇所・外部API認証情報の管理状況）

### 要確認事項（優先度順）
```
