# option-apex-debug-log

## 何をするか

Apex デバッグログを取得・解析し、バグの発生箇所・例外内容・実行時の変数値を特定する。「コードを読んだだけでは分岐到達を確認できない」「エラー/例外が出ているが発生箇所が不明」「処理が走っているかどうか不明」なケースで実行時挙動を直接確認する。

## 実行手順

一時ファイル（再現用の匿名 Apex・取得したログ）は `{tmp_dir}`（`docs/logs/{issueID}/.tmp`。[backlog-investigator.md](../../../agents/backlog-investigator.md)「ミッション」）に置く（[tmp-file-rules.md](../../common/tmp-file-rules.md)）。無ければ最初に `mkdir -p "{tmp_dir}"` で作る（`>` での保存はフォルダを作らない）。

### Step 1: 前提確認

1. Sandbox 接続を確認する: [sandbox-alias-check.md](../../common/sandbox-alias-check.md) の「Sandbox 判定」を `SF_ALIAS` に `<sandbox-alias>` を入れて行い、OK であること。FATAL（本番・確認できない）では Step 2 以降（TraceFlag 設定・再現）を実行しない
   ```bash
   sf org display --target-org <sandbox-alias> --json
   ```
   - 接続ユーザーの `username` を読む（Step 2 で使う）
   - alias が不明な場合: `sf config list --json` で `target-org` を確認する
   
2. 既存ログの確認（直近ログがあれば再現前に取得を試みる）。症状が出た組織で見る:
   ```bash
   sf apex log list --target-org <症状が出た組織の alias> --json
   ```
   - 課題の発生時刻に近いログがあれば `sf apex log get --log-id <logId> --target-org <同じ alias> > {tmp_dir}/apex_debug.log` で取得 → Step 4 の「重要箇所を抽出」から解析する
   - 関係するログがなければ Step 2 へ。Step 3 の匿名 Apex で再現できない症状・Step 3 の参照先で実行しないもの（未試行とするもの）なら Step 2 以降は行わない（バグは Phase 1.6 が画面で再現し、操作ユーザの Apex ログも取る）

### Step 2: TraceFlag 設定（ログ有効化）

Step 3 の匿名 Apex を実行する接続ユーザー（Step 1 の `sf org display` の `username`）に TraceFlag を設定する。TraceFlag・DebugLevel は Tooling API のオブジェクトのため `--use-tooling-api` を付ける:

```bash
# 接続ユーザーのIDを取得
sf data query --query "SELECT Id, Name, Username FROM User WHERE Username = '<接続ユーザーの username>' LIMIT 1" \
  --target-org <sandbox-alias> --json

# DebugLevel は BugInvestigation があればその Id を使い、無ければ作る（DeveloperName は重複できない）
# フローが通った要素・決定の結果・代入した値まで見るとき（フローは動くのに期待した分岐・値にならない症状・仮説を確かめるとき）だけ、
# DeveloperName・MasterLabel を BugInvestigationFlow、Workflow を FINER にして同じ手順で使う
# （Workflow=INFO で出るのは、動いたフローと失敗した要素まで。FINER はレコード1件ごとに行が増えるので、大量件数の処理・計測には使わない）
sf data query --use-tooling-api --query "SELECT Id FROM DebugLevel WHERE DeveloperName = 'BugInvestigation'" \
  --target-org <sandbox-alias> --json
sf data create record --use-tooling-api --sobject DebugLevel \
  --values "DeveloperName=BugInvestigation MasterLabel=BugInvestigation ApexCode=FINEST ApexProfiling=INFO Callout=INFO Database=FINEST System=DEBUG Validation=INFO Visualforce=INFO Workflow=INFO" \
  --target-org <sandbox-alias> --json

# 有効な TraceFlag があれば作らずにそれを使う（期間の重なるものは作れない。期間は StartDate から24時間まで）。DebugLevelId を BugInvestigation に付け替え（元の DebugLevelId は Step 5 で戻す）、StartDate を今にする
sf data query --use-tooling-api --query "SELECT Id, ExpirationDate, DebugLevelId FROM TraceFlag WHERE TracedEntityId = '<UserId>' AND LogType = 'USER_DEBUG' AND ExpirationDate > $(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --target-org <sandbox-alias> --json
# ExpirationDate が30分後以降なら ExpirationDate はそのまま
sf data update record --use-tooling-api --sobject TraceFlag --record-id <既存の TraceFlagId> \
  --values "DebugLevelId=<DebugLevelId> StartDate=$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --target-org <sandbox-alias> --json
# ExpirationDate が30分後より前なら ExpirationDate も30分後に
sf data update record --use-tooling-api --sobject TraceFlag --record-id <既存の TraceFlagId> \
  --values "DebugLevelId=<DebugLevelId> StartDate=$(date -u +%Y-%m-%dT%H:%M:%SZ) ExpirationDate=$(date -u -d '+30 minutes' +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -v+30M +%Y-%m-%dT%H:%M:%SZ)" \
  --target-org <sandbox-alias> --json

# 無ければ TraceFlag を作る（30分）
sf data create record --use-tooling-api --sobject TraceFlag \
  --values "LogType=USER_DEBUG TracedEntityId=<UserId> DebugLevelId=<DebugLevelId> StartDate=$(date -u +%Y-%m-%dT%H:%M:%SZ) ExpirationDate=$(date -u -d '+30 minutes' +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u -v+30M +%Y-%m-%dT%H:%M:%SZ)" \
  --target-org <sandbox-alias> --json
```

> `date` コマンドは OS によって異なる（Mac/Linux 共用の場合は代替手順を検討）。

### Step 3: 症状を再現する

課題の操作（investigation.md の「再現条件」）がサーバー側で呼ぶ処理（同じ DML・同じ Apex メソッド）を、Sandbox で匿名 Apex から実行する（実行前の確認と rollback は [backlog-investigator.md](../../../agents/backlog-investigator.md)「調査原則」の「Sandbox のデータは変えずに確かめる」のとおり）。匿名 Apex は接続ユーザーで動き、処理を rollback するため、画面側の処理や操作ユーザーの権限で決まる症状と、レコードトリガーフローの非同期パス・スケジュール済みパス、時間ベースワークフロー・プロセスビルダーのスケジュール済みアクション・エスカレーションルールのアクションで起きる症状は再現できない:
```bash
sf api request rest --target-org <sandbox-alias> \
  "/services/data/v62.0/tooling/executeAnonymous/?anonymousBody=$(python -c "import sys, urllib.parse; print(urllib.parse.quote(open(sys.argv[1], encoding='utf-8-sig').read(), safe=''))" {tmp_dir}/reproduce_bug.apex)"
```

Tooling API の executeAnonymous で実行する（`sf apex run` はログのレベルを `APEX_CODE,DEBUG;APEX_PROFILING,INFO` に固定して送るため Step 2 の DebugLevel が効かず、`SOQL_EXECUTE_BEGIN`・`DML_BEGIN`・`VALIDATION_FAIL` とフローのイベント（`FLOW_` で始まるもの）がログに出ない）。応答の `compiled`・`compileProblem` でコンパイルエラー（`Unexpected token '<EOF>'` なら本文が空＝ファイルの読み込みの失敗）、`success`・`exceptionMessage` で未処理の例外を見る。`sf api request rest`（sf CLI では beta）が使えない（コマンドが無い・本文が長すぎて失敗する等）ときは `sf apex run --file {tmp_dir}/reproduce_bug.apex --target-org <sandbox-alias> --json` で実行し、Step 4 ではこれらのイベントが出ないものとして読む（出ていないことを「実行されなかった」「0件」と読まない）。

再現後、すぐに Step 4 へ進む（TraceFlag の有効期限内に取得）。

### Step 4: ログ取得・解析

```bash
# ログ一覧を確認（Step 3 の実行時刻以降で Operation が `/services/data/v62.0/tooling/executeAnonymous/`〔sf apex run なら `Api`〕のもの）
sf apex log list --target-org <sandbox-alias> --json

# ログを取得（最新のログIDを指定）
sf apex log get --log-id <logId> --target-org <sandbox-alias> > {tmp_dir}/apex_debug.log

# 重要箇所を抽出（時系列。各イベントの1行目だけ）
grep -E "^[^|]*[|](FATAL_ERROR|EXCEPTION_THROWN|SOQL_EXECUTE_BEGIN|SOQL_EXECUTE_END|CODE_UNIT_STARTED|USER_DEBUG|DML_BEGIN|VALIDATION_FAIL|VF_PAGE_MESSAGE|FLOW_CREATE_INTERVIEW_BEGIN|FLOW_START_INTERVIEW_BEGIN|FLOW_ELEMENT_BEGIN|FLOW_RULE_DETAIL|FLOW_ASSIGNMENT_DETAIL|FLOW_ELEMENT_FAULT|FLOW_[A-Z_]*ERROR)" {tmp_dir}/apex_debug.log | head -100
# 例外・失敗・画面に返した文言の行は、上が100行で切れても全部出す（文言が複数行にまたがるものは続きの行まで。入力規則は止めた規則の VALIDATION_RULE の行も）
awk '/^[0-9]+:[0-9]+:[0-9.]+ [(][0-9]+[)][|]/ { p = /^[^|]*[|](FATAL_ERROR|EXCEPTION_THROWN|VALIDATION_FAIL|VF_PAGE_MESSAGE|FLOW_ELEMENT_FAULT|FLOW_[A-Z_]*ERROR)/; if (/^[^|]*[|]VALIDATION_RULE[|]/) r = $0; if (/^[^|]*[|]VALIDATION_FAIL/) print r } p' {tmp_dir}/apex_debug.log
```

解析の着眼点:
| ログイベント | 着眼点 |
|---|---|
| `EXCEPTION_THROWN` | 例外クラス・メッセージ・行番号（`[N]`。どのクラスの行かとスタックトレースはこの行に無い）→ 発生箇所の特定 |
| `FATAL_ERROR` | ガバナ制限超過・未ハンドル例外（スタックトレースは続きの行。2つ目のコマンドが出す）→ 根本原因 |
| `CODE_UNIT_STARTED` | Trigger/Flow/Apex の実行開始 → 呼び出し順序の確認（レコードトリガーフローは `Flow:` の後にオブジェクトが出るだけで、フローの名前は出ない。標準オブジェクトは `Flow:Product2` のような API 名、カスタムオブジェクトは `01I` で始まる Id で、ログを取った組織の Tooling API の `SELECT DeveloperName FROM CustomObject WHERE Id = '{Id}'` で `__c` を除いた名前を引く） |
| `SOQL_EXECUTE_BEGIN`・`SOQL_EXECUTE_END` | 実行された SOQL（BEGIN）と返った件数（直後の END の `Rows:`）→ 0件返却・ガバナ消費の確認 |
| `USER_DEBUG` | 開発者が仕込んだデバッグ出力 → 変数値・条件分岐の状態 |
| `VALIDATION_FAIL` | 入力規則で保存が止まった（規則の名前はこの行に無く、2つ目のコマンドがこの行の前に出す `VALIDATION_RULE` の行の最後にある）→ UI エラーの発生源 |
| `DML_BEGIN` | INSERT/UPDATE 件数 → DML が実行されたか |
| `FLOW_CREATE_INTERVIEW_BEGIN`・`FLOW_START_INTERVIEW_BEGIN` | 動いたフロー → どのフローが走ったか。START の行の名前はフローの表示ラベル（API 名ではなく、同じラベルのフローもある。レコード1件につき1行）。API 名は、直前の CREATE の行の `300` で始まる Id を、ログを取った組織の Tooling API の `SELECT DeveloperName FROM FlowDefinition WHERE Id = '{Id}'` で引く。フローの中の検索・更新は `SOQL_EXECUTE_BEGIN`・`DML_BEGIN` に出ない（出ていないことを「実行されなかった」と読まない） |
| `FLOW_ELEMENT_FAULT`・`FLOW_ELEMENT_ERROR` | 失敗した要素（行の最後の2つ＝種別と API 名。ERROR の文言が複数行なら続きの行の最後）。FAULT は障害パスに進んだ（文言は常に `Fault path taken.` で理由は出ない）、ERROR は障害パスが無く失敗した → フローのどの要素で失敗したか |
| `VF_PAGE_MESSAGE` | 画面に返した文言（フローのカスタムエラー・Apex の addError・必須項目の未入力で保存を止めたもののほか、VF のコントローラの ApexPages.addMessage でも出る。どこから出たかはこの行に無い）→ エラーメッセージの発生源 |
| `FLOW_ELEMENT_BEGIN`・`FLOW_RULE_DETAIL`・`FLOW_ASSIGNMENT_DETAIL` | 通った要素の種別と名前・決定の結果ごとの成立（結果名の次の true/false）・代入した値（要素・結果の名前は API 名。Workflow が FINER のログにだけ出る〔FLOW_ELEMENT_BEGIN は FINE から〕。Step 2 では BugInvestigationFlow）→ フローがどの分岐に進み、何を入れたか |

フローの要素の行（`FLOW_ELEMENT_BEGIN`・`FLOW_RULE_DETAIL`・`FLOW_ASSIGNMENT_DETAIL`・`FLOW_ELEMENT_FAULT`・`FLOW_ELEMENT_ERROR`）にはフローの名前が無く、直前の START のフローとは限らない（そのログの中で始まっていないフローの行も出る）。どのフローかは、イベント名の次の欄のインタビューの Id が同じ START の行で決める。Id の無い FAULT・ERROR は、行頭の時刻（括弧の前の文字列。`15:01:11.2` と `15:01:11.218` は別の時刻）がそのまま同じ START の行で決める。どちらもフローが1つに決まらなければフロー不明と書く。

### Step 5: TraceFlag の後片付け

Step 2 で作った TraceFlag を削除する（期限が切れても組織に残る）。Step 2 で既存の TraceFlag を使った場合は削除せず、DebugLevelId を元に戻す:

```bash
sf data delete record --use-tooling-api --sobject TraceFlag --record-id <作成した TraceFlagId> --target-org <sandbox-alias> --json
# 既存の TraceFlag を使った場合
sf data update record --use-tooling-api --sobject TraceFlag --record-id <既存の TraceFlagId> --values "DebugLevelId=<元の DebugLevelId>" --target-org <sandbox-alias> --json
```

## 出力

investigation.md「## 根本原因 / 要件の本質」の末尾（次の「## 」見出しの前）に追記（尤度・根拠を変えた仮説は「### 原因仮説（多角分析）」の表のその行も直す）:

```markdown
### Apex デバッグログ解析結果

- ログ取得日時: {YYYY-MM-DD HH:MM}
- 再現操作: {何を行ったか}
- 対象ユーザー: {Username / Profile}（匿名 Apex で再現した場合は接続ユーザー）
- 実行方法: {executeAnonymous（Tooling API）／sf apex run（SOQL_EXECUTE_BEGIN・DML_BEGIN・VALIDATION_FAIL・フローのイベントは記録されない）}

#### 重要ログ抜粋

```
{Step 4 の2つ目のコマンドの出力と、関係する CODE_UNIT_STARTED・FLOW_START_INTERVIEW_BEGIN の行・仮説の根拠にした行}
```

#### 発見事項

| 項目 | 内容 |
|---|---|
| 例外発生箇所 | {クラス名:行番号（クラスが決まらなければ行番号だけ）} |
| 例外メッセージ | {メッセージ} |
| 実行されなかった処理 | {CODE_UNIT が現れなかった箇所} |
| 動いたフロー・失敗した要素 | {フローの API 名（決まらなければフロー不明） / 失敗した要素の種別・名前} |
| SOQL で 0 件返却 | {クエリ内容 + 0件の理由仮説} |

#### 仮説への影響

- H{N}（{仮説名}）: {ログが支持する / 反証する} → 尤度を {高/中/低} に更新
```

## 禁止事項

- **本番組織での TraceFlag 設定は禁止**（TraceFlag・DebugLevel のレコードの作成・更新・削除＝本番への書き込みのため）。本番に既に存在するデバッグログの一覧・内容の読み取り（`sf apex log list` / `sf apex log get`）は読み取りのため許可不要で行ってよい
- 本番に対する INSERT / UPDATE / DELETE / UPSERT / DML 実行は絶対禁止
- context 肥大を防ぐため、ログ全文を investigation.md に貼り付けない。抽出した重要行のみを記録する

## context 肥大への対処

ログが大きい（数千行超）場合は Agent ツールで使い捨て subagent に委譲してサマリーのみ持ち帰る:

```
Agent:
ログファイル {tmp_dir}/apex_debug.log を読み、以下の情報を抽出して返してください:
1. EXCEPTION_THROWN / FATAL_ERROR / VALIDATION_FAIL（直前の VALIDATION_RULE の行も）/ VF_PAGE_MESSAGE / FLOW_ELEMENT_FAULT / FLOW_ELEMENT_ERROR の行（前後3行。文言が複数行にまたがるものは続きの行まで）
2. CODE_UNIT_STARTED の一覧（クラス名のみ）
3. 0 行返却のクエリ（SOQL_EXECUTE_BEGIN の直後の SOQL_EXECUTE_END が Rows:0 のもの）
4. USER_DEBUG の全出力
5. 動いたフローの一覧（FLOW_START_INTERVIEW_BEGIN の行頭の時刻〔括弧の前の文字列のまま〕・インタビューの Id・表示ラベルと、直前の FLOW_CREATE_INTERVIEW_BEGIN の 300 で始まる Id）
6. FLOW_ELEMENT_BEGIN・FLOW_RULE_DETAIL・FLOW_ASSIGNMENT_DETAIL の行（あれば、絞らずに行のまま）
```
