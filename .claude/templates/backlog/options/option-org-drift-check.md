# option-org-drift-check

## 何をするか

本番組織の状態が、今回リリースするメタデータの想定と乖離していないか（ドリフト）を **3段階（Tier0: 実体差分 → Tier1: 軽量スキャン → Tier2: 深掘り）** で確認する。ドリフトには方向が2つあり、検知手段が異なる:

- **本番が新しすぎる**（自分たちの知らないところで誰かが本番を直接触った）→ Tier1（資材マニフェスト対象の更新日時/更新者スキャン）→ Tier2（疑わしいものだけ実体取得して diff）
- **本番が古すぎる**（未リリース積み残し。今回の資材マニフェストに漏れているコンポーネントが本番に未反映のまま）→ **Tier0**（資材マニフェストに依存せず、UAT/本番の実体を直接比較）

Tier1/2 は release-preparer Phase 1 で確定した資材マニフェストに載っているコンポーネントしか検査しない。そのためマニフェスト自体に漏れがある場合（実例: GF-368 — 親 LWC のみが資材化され、参照される子コンポーネントの旧版が本番に残置。子は今回のコミット差分に含まれないためマニフェストに現れず、Tier1/2 の検査対象にすら入らなかった。本番だけ旧版のまま9日間・申込31件全てで必須項目が保存されず気づかれなかった）は Tier1/2 単独では検知できない。**Tier0 はマニフェストとは独立にスコープを決定して UAT/本番を直接比較することで、この穴を塞ぐ。**

**本番に対しては read-only のみ**（Tooling API の SELECT・`sf org list metadata`・`force-app/` 以外への retrieve のみ。`force-app/` への取得・書き込みは一切行わない）。[prod-readonly-check.md](../../common/prod-readonly-check.md) を先に実施してから本オプションを実行する。**Tier 0 のみ UAT（Sandbox）との比較を伴うため、[sandbox-alias-check.md](../../common/sandbox-alias-check.md) で Sandbox 接続（`$SF_ALIAS`）も確認する**（Tier 1/2 は本番のみで完結するため不要）。

## 実行手順

### Tier 0: 環境間実体差分チェック（マニフェスト非依存・最優先）

> **検査対象の範囲（重要）**: Tier 0 の実体比較は **LWC（LightningComponentResource）/ Aura（AuraDefinition）/ Apex クラス / Apex トリガー / Visualforce（ApexPage・ApexComponent）の5種**に対応する（Tooling API で本文が取得できる種別に限定されるため。Aura と Visualforce は ASNO-44 で足した。外していたため、開発環境と本番の Aura の差〔変更セットに入れ忘れた部品〕を検知できなかった）。Flow・カスタム項目・レイアウト等それ以外の種別の未リリース積み残しは Tier 0 では検知できない。これらは Tier 1（`sf org list metadata` の最終更新日時/更新者比較。資材マニフェストに載っている種別のみが対象）でカバーする。Tier 1 も資材マニフェスト外のコンポーネント（今回のマニフェストに現れない積み残し）は検知対象外である点に留意する（`/release` では release-preparer Phase 1 の 2c〔開発環境で変わった部品の棚卸し〕がこれを補う）。

release-preparer Phase 1 のマニフェスト確定を待たず、以下の手順でスコープを独自に決定してから実施する（Phase 1 内で先出し実行される場合もある。詳細: release-preparer.md Phase 1）。

**1. 対象スコープを次の和集合で確定する（全量比較はしない）**:
1. release-preparer Phase 1 で確定した資材マニフェスト
2. マニフェスト対象と**同一 LWC バンドル**、および**相互に参照し合うコンポーネント**（組織の地図があれば、`python scripts/python/sf-lineage/lineage.py who LWC:<名前>` で親（それを埋め込む・開く部品）、`lineage.py uses LWC:<名前>` で子・呼ぶ Apex が出る。文章からの抜き出しより漏れと雑音が少ない。[option-lineage-map.md](option-lineage-map.md)）（親が子を `modal.open({...})` / `<c-child prop=…>` で呼ぶ関係。実例: preCheck ⇄ preCheckModal）。特定方法: マニフェスト対象 LWC の `.js`/`.html` を Grep し、`import ... from 'c/{other}'` のインポート文・`<c-{kebab-case}` タグ・`{Something}Modal.open(` 等の呼び出しパターンから、参照先/参照元の LWC バンドルを双方向に洗い出してスコープへ追加する
3. [unreleased-component-scan.md](../_partials/unreleased-component-scan.md) の手順で暫定候補リストを抽出してスコープへ追加する（release-preparer Phase 1 1a-1/2a-1 で抽出済みの場合はそれを再利用し、再走査しない）
4. マニフェストの Apex クラスを使う Aura・LWC・Visualforce（組織の地図があれば `cd "{project_dir}" && python scripts/python/sf-lineage/lineage.py who {クラス名}`、無ければ force-app を `controller="{クラス名}"`・`@salesforce/apex/{クラス名}.`・`extensions=` で Grep）。Apex の取得項目を変えたのに表示する部品を入れ忘れた場合、その部品は開発環境と本番で中身が違うので、ここで見つかる（ASNO-44）

**2. UAT（Sandbox）と本番の双方から Tooling API 経由で実体を取得する**（`$SF_ALIAS` = [sandbox-alias-check.md](../../common/sandbox-alias-check.md) で確認済みの Sandbox/UAT エイリアス、`$PROD_ALIAS` = [prod-readonly-check.md](../../common/prod-readonly-check.md) で確認済みの本番エイリアス。`force-app/` への retrieve は行わない。取得結果は一時ディレクトリ `{tmp_dir}/org-drift-tier0/` に保存し、比較にのみ使う）:
```bash
cd "{project_dir}" && mkdir -p "{tmp_dir}/org-drift-tier0"
# LWC（LightningComponentResource は Tooling API のみで取得可能。Source にコンポーネント本文が入る）
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Source, FilePath FROM LightningComponentResource WHERE LightningComponentBundle.DeveloperName = '{バンドル名}' AND LightningComponentBundle.NamespacePrefix = null" --target-org "$SF_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{バンドル名}.lwc.uat.json"
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Source, FilePath FROM LightningComponentResource WHERE LightningComponentBundle.DeveloperName = '{バンドル名}' AND LightningComponentBundle.NamespacePrefix = null" --target-org "$PROD_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{バンドル名}.lwc.prod.json"
# Apex クラス（Body は Tooling API のみで取得可能）
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Body FROM ApexClass WHERE Name = '{クラス名}' AND NamespacePrefix = null" --target-org "$SF_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{クラス名}.cls.uat.json"
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Body FROM ApexClass WHERE Name = '{クラス名}' AND NamespacePrefix = null" --target-org "$PROD_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{クラス名}.cls.prod.json"
# Apex トリガー
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Body FROM ApexTrigger WHERE Name = '{トリガー名}' AND NamespacePrefix = null" --target-org "$SF_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{トリガー名}.trigger.uat.json"
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Body FROM ApexTrigger WHERE Name = '{トリガー名}' AND NamespacePrefix = null" --target-org "$PROD_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{トリガー名}.trigger.prod.json"
```
> フィールド名・リレーション名がエラーになる場合は `sf sobject describe --sobject LightningComponentResource --use-tooling-api --target-org "$SF_ALIAS"` で実際のスキーマを確認してから再実行する（API バージョン差異の可能性）。
> 名前空間の条件（`NamespacePrefix = null`）は、管理パッケージに同じ名前の部品があると2件返り、手順3 が後の1件だけで比べてしまうため（管理パッケージの Apex・Aura の本文は `(hidden)` で返る）。組織に名前空間がある（`sfdx-project.json` の `namespace` が空でない）場合は `= null` を `= '{名前空間}'` にする。保存名に種別（`.lwc.`・`.cls.`・`.trigger.`・`.aura.`・`.page.`・`.component.`）を入れるのは、同じ名前で種別が違う部品（LWC `preCheck` と Apex クラス `PreCheck` など。Windows のファイル名は大文字・小文字を区別しない）が上書きし合わないため。

Aura と Visualforce も同じように取る（Aura は1つのバンドルに部品・コントローラー・ヘルパー等の複数の定義があるので、`DefType` ごとに比べる）:
```bash
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT DefType, Source FROM AuraDefinition WHERE AuraDefinitionBundle.DeveloperName = '{バンドル名}' AND AuraDefinitionBundle.NamespacePrefix = null" --target-org "$SF_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{バンドル名}.aura.uat.json"
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT DefType, Source FROM AuraDefinition WHERE AuraDefinitionBundle.DeveloperName = '{バンドル名}' AND AuraDefinitionBundle.NamespacePrefix = null" --target-org "$PROD_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{バンドル名}.aura.prod.json"
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Markup FROM ApexPage WHERE Name = '{ページ名}' AND NamespacePrefix = null" --target-org "$SF_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{ページ名}.page.uat.json"
cd "{project_dir}" && sf data query --use-tooling-api -q "SELECT Markup FROM ApexPage WHERE Name = '{ページ名}' AND NamespacePrefix = null" --target-org "$PROD_ALIAS" --json > "{tmp_dir}/org-drift-tier0/{ページ名}.page.prod.json"
```
（Visualforce コンポーネントは `ApexPage` を `ApexComponent` に、保存先の `.page.` を `.component.` に替える〔同じ名前のページと上書きし合わないため〕。比べ方は LWC と同じく、空白をそろえて一致するか）

**3. UAT側・本番側の `Source` / `Body` / `Markup` を比較する**（`{対象}` は手順2の保存名の `.uat.json`・`.prod.json` より前。例: `{バンドル名}.lwc`・`{クラス名}.cls`・`{バンドル名}.aura`）:
```bash
cd "{project_dir}" && python -c "import json,sys,difflib,re; R=lambda f: {(r.get('FilePath') or r.get('DefType') or '(本文)'): (r.get('Source') or r.get('Body') or r.get('Markup') or '') for r in json.load(open(f,encoding='utf-8'))['result']['records']}; N=lambda s: [re.sub('[ \t]+',' ',l).strip(' \t') for l in s.splitlines() if l.strip(' \t')]; u,p=R(sys.argv[1]),R(sys.argv[2]); d=[k for k in sorted(set(u)|set(p)) if (k in u)!=(k in p) or N(u.get(k,''))!=N(p.get(k,''))]; print('どちらにも無い' if not (u or p) else 'UAT のみ存在' if not p else '本番のみ存在' if not u else '内容相違' if d else '一致'); [print('\n'.join(difflib.unified_diff(N(p.get(k,'')),N(u.get(k,'')),'本番 '+k,'UAT '+k,n=0,lineterm=''))) for k in d if u and p]" "{tmp_dir}/org-drift-tier0/{対象}.uat.json" "{tmp_dir}/org-drift-tier0/{対象}.prod.json"
```
1行目が比較結果（一致 / UAT のみ存在 / 本番のみ存在 / 内容相違 / どちらにも無い）。内容相違なら続けて、ファイル（LWC は FilePath、Aura は DefType）ごとの差を、半角スペース・タブをそろえた行で出す（`-` が本番、`+` が UAT）。4. の「UAT 側の差分が今回のリリース対象の変更を含むか」はこの差で見る。`KeyError: 'result'`・`JSONDecodeError` で止まったら手順2 の取得が失敗しているので、UAT・本番の両方の JSON の message（ファイルが空なら、手順2 のそのコマンドを `>` 以降を外して実行したときのエラー）を見て取り直す。

**4. 差分の意味を判定する**（本判定は手順2で実体取得できた LWC / Aura / Apex クラス / Apex トリガー / Visualforce の5種のみに適用する。それ以外の種別の候補がスコープに含まれていた場合、実体取得できないため Tier0 では判定不可＝Tier1 の更新日時比較に委ねる）:
| 判定 | 条件 |
|---|---|
| 今回のリリース対象 | 資材マニフェストに同じ種別・名前で含まれる（以下の判定より優先） |
| **未リリース積み残し（最重要警告）** | UAT に存在するコンポーネントが本番に存在しない |
| **未リリース積み残しの疑い（最重要警告）** | UAT と本番で内容が異なり、UAT 側の差分が今回のリリース対象の変更を含む/含みうる |
| 他者変更あり・要確認 | UAT と本番で内容が異なる（本番にのみ存在する場合を含む）が、差分が今回のリリース内容と無関係（Tier1/2 の観点と合流） |
| 要確認（どちらの組織にも無い） | どちらにも無いのに force-app に在る（同じ種別・名前で在るとき〔release-preparer.md Phase 1 2a-3 と同じ場所〕と、Tier 0 で比べる別の種別のフォルダにだけ同じ名前が在り、その種別・名前が手順1 の対象に無いとき。問い合わせの種別・名前・名前空間の条件〔手順2 の注記〕の誤りを疑い、force-app のフォルダ〔種別〕・名前どおりに取り直して判定し直す〔表には取り直した種別で書き、元の種別を添える。例: `AuraDefinitionBundle:X`（`LightningComponentBundle:X` から取り直し）。2a の候補なら release-preparer.md 2a-3 の分類も取り直した種別でやり直す〕。それでも無ければこの判定のまま記録する） |
| 差分なし | UAT と本番が一致（どちらにも無く、上の要確認に当たらない場合を含む） |

**5. 「未リリース積み残し」「未リリース積み残しの疑い」が1件でもある場合**、release-plan.md 冒頭に最重要警告として記録する。**Tier0 で見つかったコンポーネントを資材マニフェストへ自動追加しない**（誤検知・スコープ外の可能性があるため）。完了報告で「マニフェストに含めるべきか」をユーザーに明示的に確認する。

**6. 一時ディレクトリ `{tmp_dir}/org-drift-tier0/` は release-preparer「Phase 最終: クリーンアップ」で削除される**（[cleanup-rules.md](../../../spec/cleanup-rules.md) 準拠。本 Step 単体では削除しない。Phase 1 で前倒し実行された場合も含め、release-plan.md 生成の後、完了報告の前にまとめて削除するため）。

### Tier 1: 軽量スキャン（全リリース対象コンポーネントに実施）

> **release-preparer Phase 2 の mtime 判定禁止規定との違い（重要）**: Phase 2 は「ファイルの更新日時」（ローカル `force-app/` の mtime。`git checkout`・エディタの保存操作だけで内容が変わらなくても更新される）を差分判定に使わないと明記しているが、これはローカル Git 管理下ファイル特有の誤検知リスクへの対策であり、本 Tier 1 が参照する Salesforce 組織側の `lastModifiedDate`（メタデータ API が記録する組織側の保存時刻。ローカルの checkout/editor 操作では変化しない）とは対象・発生メカニズムが異なるため抵触しない。ただし本 Tier 1 の「痕跡なし → Tier 2 スキップ」判定は `lastModifiedDate` のみに基づき実体 diff で裏取りしないため、「本番側で更新されたが `lastModifiedDate` に反映されない」ケースは検知できない残存リスクがある（Tier 0 がマニフェスト外の積み残しを検知できないのと同種の、既知の限界として運用する）。

1. release-preparer Phase 1 で確定した資材マニフェスト（API 名一覧）を用意する
2. 本番組織のメタデータ一覧を取得し、更新日時・更新者を確認する:
   ```bash
   sf org list metadata --metadata-type ApexClass --target-org "$PROD_ALIAS" --json
   sf org list metadata --metadata-type Flow --target-org "$PROD_ALIAS" --json
   # リリース対象に含まれる種別のみ実行（全種別を舐めない）
   ```
   **一覧に出ない資材**: フォルダに入る種別（Report・Dashboard・EmailTemplate・Document）は `--folder '{フォルダ名}'`（API 名の最後の「/」より前）を付ける（付けないと0件。シングルクォートで囲む。囲まないと `unfiled$public` の `$public` がシェルで消えて0件）。標準項目（`Account.Industry` 等）と StandardValueSet はどう指定しても一覧に出ないので、本番に在るものとして扱い、一覧で最終更新日時を判定せず、痕跡ありとして扱う。**一覧を取れなかったとき**: 一覧に名前が無いことを「本番に無い」「本番で変わっていない」の根拠にしてよいのは、その種類（フォルダ型はそのフォルダ）の一覧がエラー無く取れたとき（JSON の `status` が 0。0件はその種類が本番に無いとして扱う）だけにする。一覧はファイルに出して `status` と名前を Grep で確かめ（画面に出すと長い一覧が切れる）、`status` が 0 以外か JSON として読めなければ1回取り直し、それでも取れなければその種類の資材を「一覧を取れず」（本番にあるか・最終更新日時が分からない）とする。Tier 1 では「一覧を取れず」の変更・削除の資材を痕跡ありとして扱う。新規の資材・バックアップの扱いは release-preparer Phase 4 の3.、引き渡し時の最新確認は `release.md` Step 4 の4.、リリース後確認は release-preparer Phase 7 の2.・4. に従い、決まりの無い箇所でも「一覧を取れず」を「無い」「変わっていない」と読まない
3. **base コミット日時が確定できる場合**（release-preparer Phase 1 で通常の `git diff` パスを使った場合。1a フォールバック未使用）: 出力の `lastModifiedDate` / `lastModifiedByName` を確認し、以下のいずれかに該当するコンポーネントを「痕跡あり」としてマークする:
   - 最終更新日が **base コミット日時（release-preparer Phase 1 で特定した差分起点）より後**
   - 最終更新者が **今回のリリース担当者・実装者以外**
   **base コミット日時が確定できない場合**（release-preparer Phase 1 で 1a フォールバックを使った標準経路。`.gitignore` 対象のため git diff ベースの base コミットが存在しない）: 上記の日時比較は行わず、資材マニフェストの全コンポーネントを「痕跡あり」として扱う（安全側フォールバック。見逃しより誤検知〔Tier 2 での無駄な深掘り〕を許容する）
4. 痕跡なしのコンポーネントは Tier 2 をスキップして「ドリフトなし」と記録する（上記フォールバック時は全件が痕跡ありのため本項は適用されない）
5. **組織の地図があれば `modified` で一度に取る**: `python scripts/python/sf-lineage/lineage.py modified --target-org "$PROD_ALIAS" --target-org "$SF_ALIAS"`（両方とも読み取りだけ）で、主な種類の一覧を一度に取る（`modified` が取る種類〔scripts/python/sf-lineage/modified.py の TYPES〕に限り手順2の種類ごとの取得の代わりにもなる。それ以外の種類は手順2で取る。出力に「本番で取れなかった種類（…）」が出た種類は代わりにせず、手順2でその種類を取り直し〔出力の種類は地図の種類なので、`LWC`・`Aura`・`Visualforce`・`Label`・`Tab` は `LightningComponentBundle`・`AuraDefinitionBundle`・`ApexPage`・`CustomLabel`・`CustomTab` に直して渡す〕、それでも取れなければその種類の変更・削除の資材を痕跡ありとして扱う）。資材の外の漏れ（Sandbox のほうが本番より新しい部品・Sandbox にだけある部品）は、ここでは Tier 0 のスコープに足さない（Tier 0 は Tier 1 より前に済んでいて、足しても比べられない）。release-preparer Phase 1 の 2c（`modified --full` で取る同じ種類の一覧を資材マニフェストと突き合わせ、資材の Apex クラスを使う部品・資材の項目を参照する部品を最重要警告にする）と option-deployment-dependency-check.md の 2.（資材の部品が使う部品）で扱う。以後 `who` の出力に本番と Sandbox の最終更新が付く（[option-lineage-map.md](option-lineage-map.md)）

### Tier 2: 深掘り（Tier 1 で痕跡ありのコンポーネントのみ）

1. 痕跡ありコンポーネントのみを対象に、本番の現行資材を用意する（**`force-app/` には絶対に取得しない**）。`/release` では release-preparer Phase 4 の4. が資材マニフェストのうち本番に存在する資材を取得済み（本番変更の記録がない場合は `docs/logs/{issueID}/rollback-backup/`、ある場合は `{tmp_dir}/prod-drift-check/`）のため、**それがあればそのファイルを使い、改めて取得しない**（4. で取れなかった資材も取り直さず、release-preparer Phase 4 の5. のとおり「未実施（取得できず）・要確認」とする。取得済みのファイルを使う場合は下記 2. の diff を「その取得先内の該当ファイル」と「`docs/logs/{issueID}/release-snapshot/` 内の該当ファイル」の比較に読み替える。プロファイル・翻訳は release-preparer.md Phase 1 の 2b の比べ方。**4. の削除は行わない**）。無い場合のみ一時ディレクトリへ取得する（取得先の実際のパスは Glob で確認してから diff する）:
   ```bash
   cd "{project_dir}" && mkdir -p "{tmp_dir}/prod-drift-check"
   cd "{project_dir}" && sf project retrieve start --metadata "ApexClass:{クラス名}" --target-org "$PROD_ALIAS" --output-dir "{tmp_dir}/prod-drift-check" --json
   ```
2. 取得結果と現在の `force-app/` 配下の該当ファイルを diff する:
   ```bash
   cd "{project_dir}" && diff "{tmp_dir}/prod-drift-check/classes/{クラス名}.cls" "force-app/main/default/classes/{クラス名}.cls"
   ```
3. diff のうち、今回のリリースの変更で説明できない差（`/release` では release-preparer Phase 4 の6. で「本番の変更を上書きする疑い」とした差。以下と出力の「差分」はこの差を指す）を評価する:
   - **差分なし**: 誰かが触ったが、今回のリリースの変更以外に差が無い → 「痕跡あるが実害なし」
   - **差分あり かつ 今回のリリース内容と非干渉**（無関係な別ロジックの変更）: 「他者変更あり・要確認（リリースで上書きする点をユーザーに警告）」
   - **差分あり かつ 今回のリリース内容と重なる**（同一メソッド・同一項目）: 「競合・要人間判断」（最重要警告）
4. 一時ディレクトリ `{tmp_dir}/prod-drift-check` を、release-preparer.md「Phase 最終: クリーンアップ」のコマンドを `TARGETS="prod-drift-check"` にして削除する（`{tmp_dir}` は project_dir 配下のため、[cleanup-rules.md](../../../spec/cleanup-rules.md) の project_dir 配下の削除に従う）。**1. で release-preparer Phase 4 の4. の取得先を使った場合は削除しない**（`rollback-backup` はロールバック用のバックアップ、`prod-drift-check` は release-preparer の6. でも使うため。後者は release-preparer の 8.・Phase 最終で削除される）

## 出力

`docs/logs/{issueID}/release-plan.md`「## 本番環境ドリフト確認」セクションに追記:

```markdown
## 本番環境ドリフト確認

### Tier 0（環境間実体差分・マニフェスト非依存。検査対象は LWC / Aura / Apex クラス / Apex トリガー / Visualforce のみ。それ以外の種別は Tier 1 の更新日時比較でのみカバー）
| コンポーネント | 検査方式 | スコープ根拠 | UAT/本番 比較結果 | 判定 |
|---|---|---|---|---|
| {種別:名前}（種別は Metadata API の名前） | Tier0 実体比較 | マニフェスト / 変更記録 / 参照関係 / cases | 一致 / UAT のみ存在 / 本番のみ存在 / 内容相違 / どちらにも無い / 未比較（Sandbox未接続） | 差分なし / 未リリース積み残し / 未リリース積み残しの疑い / 他者変更あり・要確認 / 要確認（どちらの組織にも無い） / 今回のリリース対象 / 未実施（Sandbox未接続） |

### Tier 1（軽量スキャン）
| コンポーネント | 最終更新日 | 最終更新者 | 痕跡 |
|---|---|---|---|
| {種別:名前} | {日時} | {更新者} | あり / なし |

### Tier 2（深掘り・痕跡ありのみ）
| コンポーネント | diff 結果 | 判定 |
|---|---|---|
| {種別:名前} | 差分なし / 差分あり / 未実施（取得できず） | 実害なし / 要確認 / 競合・要人間判断 |

総合判定: ドリフトなし・リリース可 / 未リリース積み残しあり（リリース対象への追加要確認） / 要確認あり（内容: {詳細}） / 競合あり（リリース中断推奨） / Tier 0未実施のため要確認（Sandbox未接続）
```

**「未リリース積み残し」「未リリース積み残しの疑い」「競合・要人間判断」のいずれかが1件でもある場合**: release-plan.md 生成は継続するが、手順書冒頭とデプロイコマンド直前に警告ブロックを挿入し、完了報告でユーザーに明示的に伝える。デプロイの実行可否・マニフェストへの追加要否はユーザー判断（エージェントは判断しない）。
