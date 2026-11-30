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

Tooling API の executeAnonymous で実行する（`sf apex run` はログのレベルを `APEX_CODE,DEBUG;APEX_PROFILING,INFO` に固定して送るため Step 2 の DebugLevel が効かず、`SOQL_EXECUTE_BEGIN`・`DML_BEGIN`・`VALIDATION_FAIL` がログに出ない）。応答の `compiled`・`compileProblem` でコンパイルエラー（`Unexpected token '<EOF>'` なら本文が空＝ファイルの読み込みの失敗）、`success`・`exceptionMessage` で未処理の例外を見る。`sf api request rest`（sf CLI では beta）が使えない（コマンドが無い・本文が長すぎて失敗する等）ときは `sf apex run --file {tmp_dir}/reproduce_bug.apex --target-org <sandbox-alias> --json` で実行し、Step 4 ではこの3つのイベントが出ないものとして読む（出ていないことを「実行されなかった」「0件」と読まない）。

再現後、すぐに Step 4 へ進む（TraceFlag の有効期限内に取得）。

### Step 4: ログ取得・解析

```bash
# ログ一覧を確認（Step 3 の実行時刻以降で Operation が `/services/data/v62.0/tooling/executeAnonymous/`〔sf apex run なら `Api`〕のもの）
sf apex log list --target-org <sandbox-alias> --json

# ログを取得（最新のログIDを指定）
sf apex log get --log-id <logId> --target-org <sandbox-alias> > {tmp_dir}/apex_debug.log

# 重要箇所を抽出
grep -E "(FATAL_ERROR|EXCEPTION_THROWN|SOQL_EXECUTE_BEGIN|CODE_UNIT_STARTED|USER_DEBUG|DML_BEGIN|VALIDATION_FAIL)" {tmp_dir}/apex_debug.log | head -100
```

解析の着眼点:
| ログイベント | 着眼点 |
|---|---|
| `EXCEPTION_THROWN` | 例外クラス・メッセージ・スタックトレース → 発生箇所の特定 |
| `FATAL_ERROR` | ガバナ制限超過・未ハンドル例外 → 根本原因 |
| `CODE_UNIT_STARTED` | Trigger/Flow/Apex の実行開始 → 呼び出し順序の確認 |
| `SOQL_EXECUTE_BEGIN` | 実行された SOQL・件数 → 0件返却・ガバナ消費の確認 |
| `USER_DEBUG` | 開発者が仕込んだデバッグ出力 → 変数値・条件分岐の状態 |
| `VALIDATION_FAIL` | Validation Rule 名 → UI エラーの発生源 |
| `DML_BEGIN` | INSERT/UPDATE 件数 → DML が実行されたか |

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
- 実行方法: {executeAnonymous（Tooling API）／sf apex run（SOQL_EXECUTE_BEGIN・DML_BEGIN・VALIDATION_FAIL は記録されない）}

#### 重要ログ抜粋

```
{EXCEPTION_THROWN / FATAL_ERROR / CODE_UNIT_STARTED の該当行}
```

#### 発見事項

| 項目 | 内容 |
|---|---|
| 例外発生箇所 | {クラス名:行番号} |
| 例外メッセージ | {メッセージ} |
| 実行されなかった処理 | {CODE_UNIT が現れなかった箇所} |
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
1. EXCEPTION_THROWN / FATAL_ERROR の行（前後3行含む）
2. CODE_UNIT_STARTED の一覧（クラス名のみ）
3. SOQL_EXECUTE_BEGIN で 0 行返却のクエリ
4. USER_DEBUG の全出力
```
