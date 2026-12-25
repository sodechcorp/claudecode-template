# Sandbox alias 検証共通手順

Sandbox に接続していることを確認してから操作する。本番組織への誤操作を防ぐための必須チェック。

## エイリアス取得

```bash
SF_ALIAS=$(sf config get target-org --json | python -c "import sys,json; print(json.load(sys.stdin)['result'][0]['value'])" 2>/dev/null || echo "")
if [ -z "$SF_ALIAS" ]; then
  echo "WARN: target-org が設定されていません。sf config set target-org <alias> で設定してください。"
fi
```

**`SF_ALIAS` はプレースホルダ**: 上記コマンドで一度取得した値を、Claude が `{tmp_dir}` / `{issueID}` と同様に保持し、以降のコード例（本ファイル内の別ブロック、および `option-org-drift-check.md`・`backlog-releaser.md` 等の参照先）を実行する際にその都度リテラル値へ置き換える。Bash ツールは呼び出しごとに独立したシェルを起動し環境変数を永続化しないため、上記ブロックでの代入は後続の別 Bash 呼び出しには引き継がれない。値を再確認したい場合のみ上記コマンドを再実行する。

## Sandbox 判定

組織から直接読む（`sf org display --json` は CLI のバージョンにより `isSandbox` を返さず、`sf org list --json` の `isSandbox` は今の組織と食い違うことがある）。

```bash
IS_SANDBOX=$(sf data query --query "SELECT IsSandbox FROM Organization" --target-org "$SF_ALIAS" --json 2>/dev/null | python -c "import sys,json; print(json.load(sys.stdin)['result']['records'][0]['IsSandbox'])" 2>/dev/null || echo "unknown")
if [ "$IS_SANDBOX" != "True" ]; then
  echo "FATAL: 接続先が Sandbox と確認できません ($SF_ALIAS, IsSandbox=$IS_SANDBOX). 本番への操作は禁止されています。"
  exit 1
fi
echo "OK: Sandbox 接続確認済み ($SF_ALIAS)"

# instanceUrl（accessToken を含まない組織ベースURL）も取得しておく。
# 目視確認ハンドオフ（レコードURL組み立て）に使う。詳細: visual-confirmation-handoff.md
INSTANCE_URL=$(sf org display --target-org "$SF_ALIAS" --json 2>/dev/null | python -c "import sys,json; print(json.load(sys.stdin)['result'].get('instanceUrl',''))" 2>/dev/null || echo "")
echo "INSTANCE_URL=$INSTANCE_URL"
```

## メール到達安全確認（お客様に届く可能性があるときだけ対処・自動回避を優先）

**実績インシデント（2026-08-03）**: Sandbox 検証中に承認プロセスのメールアラートが実際の顧客メールアドレスへ送信された（Sandbox ユーザーの Email から `.invalid` が外れていた）。

**原則**: 毎回人に確認しない。①そもそもメールを送る処理を動かすか、②送信先がお客様か、を機械的に判定し、③お客様に届く場合は**テストの質を落とさずに自動で回避する**。人に確認するのは、回避するとテストの前提が変わってしまう（または回避しようがない）場合だけ。

**実施タイミング**: 実データへの DML・匿名Apex 実行・UI 上での登録/更新/削除/承認操作の直前。SOQL の SELECT・dry-run デプロイ等、レコードを変更しない操作では不要。

### Step 1: メール送信処理の有無

今回実行する操作が起動する処理（test-spec の実行アクション、`investigation.md`「## スコープ」に挙がった処理＝実行経路・保存時に連動するトリガー/フロー、変更対象ファイル）について、以下を `force-app/` から Grep する（大文字小文字を区別しない）。「## スコープ」は時期で中身が違う: Phase 3 より前（Phase 1.6 の再現確認等）は「方針決定前に読んだ処理」と、名前・起動条件だけ挙げた「方針決定後に全量読むもの」の**両方**が対象（後者は名前で force-app のファイルを特定して中身を Grep する）。Phase 3 より後は「### スコープ内の全量読込（Phase 3）」も対象。どの時期でも、今回の操作で保存するオブジェクトのトリガー・レコードトリガーフロー・ワークフロー・承認プロセス・下の表のルール（自動レスポンス・割り当て・エスカレーション）が「## スコープ」に無ければ、force-app から Grep で洗い出して対象に加える（安全側）:

| 種類 | 検出パターン |
|---|---|
| Apex | `Messaging.sendEmail` / `Messaging.SingleEmailMessage` / `Messaging.MassEmailMessage` |
| フロー | `*.flow-meta.xml` の `<actionType>emailSimple</actionType>` / `<actionType>emailAlert</actionType>` |
| ワークフロー・メールアラート | `*.workflow-meta.xml` の `<alerts>`（起動条件が今回の操作に該当するもの） |
| 承認プロセス | `*.approvalProcess-meta.xml`（申請・承認・却下で通知が飛ぶ） |
| 自動レスポンス | `*.autoResponseRules-meta.xml`（ケース・リードの作成時） |
| 割り当てルール | `*.assignmentRules-meta.xml` の `<template>`（割り当て先への通知。割り当てルールを使う保存のとき） |
| エスカレーションルール | `*.escalationRules-meta.xml` の `<notifyCaseOwner>true</notifyCaseOwner>` / `<notifyTo>` / `<notifyEmail>` / `<assignedToTemplate>`（ケースの保存から規定の時間の後に送られる。保存を確定する操作では対象） |

組織の地図があれば、Grep の前に `python scripts/python/sf-lineage/lineage.py save <操作で保存するオブジェクト>` を引く。保存で動く処理（そこから呼ぶクラス・フローの分も3段まで）と、書き込み・積み上げ集計で波及した先のオブジェクトの保存で動く処理のうち、メールを送るものに ✉ が付く（親への積み上げの先のワークフローが送るメールなど、Grep で見落としやすい連鎖も出る）。✉ の付いた処理は「該当あり」の候補にして Step 2 に進む。承認プロセス・自動レスポンス・割り当てルール・エスカレーションルールの通知は `save` には出ないので、上の表の Grep で確かめる。地図に ✉ が無くても Grep は省かない（地図は候補。[option-lineage-map.md](../backlog/options/option-lineage-map.md)）

- **該当なし** → 「メール送信処理なし」と記録し、確認なしで進む
- 保存時に連動するフロー・承認プロセス・上の表のルールが force-app に取得されていない可能性がある場合（`investigation.md`「## スコープ」で組織側に存在を確認済みのものが force-app に無い等）は、「該当あり」として Step 2 に進む（安全側）

### Step 2: 送信先の判定

送信処理がある場合、今回のテストで送信先になりうるアドレスを洗い出す:

- テストで使うレコードのメール項目（取引先責任者・リード・Email 型のカスタム項目）
- 通知先ユーザー（承認者・レコード所有者・キュー／公開グループのメンバー・メールアラートの受信者設定・割り当て先・エスカレーションの通知先）。アドレスは推し量らず Sandbox から読む: ユーザーは `SELECT Id, Email FROM User WHERE Id IN (...)`、ルールの `<assignedTo>`（`<assignedToType>` が User のもの）・`<notifyTo>` に書かれた名前はユーザー名（Sandbox では末尾に Sandbox 名が付くので、force-app の名前の末尾に別の Sandbox 名が付いていれば外して `Username LIKE '{名前}%'`）、キュー（`<assignedToType>` が Queue）は DeveloperName で引き（`SELECT Id, Email, DoesSendEmailToMembers FROM Group WHERE Type = 'Queue' AND DeveloperName = '{名前}'`）、キュー・公開グループのメンバーは `SELECT UserOrGroupId FROM GroupMember WHERE GroupId = '{Id}'` でたどる。LIKE で複数のユーザーが引けたときは全員を照合し（1人でも許可ドメイン外なら外）、引けない通知先は許可ドメイン外として扱う
- メールアラート・Apex・エスカレーションの `<notifyEmail>` に直接書かれたアドレス
- 操作するユーザー（登録・更新・削除・承認・送信など、データを変える操作〔変えるか判断できない操作を含む〕を行うユーザー。接続ユーザーと、Login As で行う TC・仮説はその相手）。実行ユーザー宛の送信（Apex の `UserInfo.getUserEmail()`・フローの `$User.Email` 等）と、そのユーザーが所有者・作成者・申請者になるレコードの通知が届く。Login As の相手はここで決め（`playwright-sf-screen-ops.md`「実ユーザ名の解決」）、同じ指定の TC・仮説はデータを変えないものもそのユーザーで行う。アドレスは `SELECT Email, Contact.Email FROM User WHERE Id = '{Id}'`（コミュニティユーザーは取引先責任者のアドレスにも届く）、接続ユーザーは `WHERE Username = '{接続ユーザー名}'`（`sf org display --target-org "$SF_ALIAS" --json` の `result.username`）

各アドレスを **許可ドメイン** と照合する:
- 既定: `sodech.com`、および末尾が `.invalid`（Sandbox 作成時に付与される無効化サフィックス）
- 追加: プロジェクトの `CLAUDE.md` に「テスト用許可メールドメイン: xxx.co.jp」の形で書かれたドメイン

**全て許可ドメイン** → 「送信先は全て許可ドメイン」と記録し、確認なしで進む。

### Step 3: 自動回避（許可ドメイン外の送信先がある場合）

テストの条件を変えずに、次の順で回避する。回避した内容は `{log_dir}/.email-safety.json` と test-report に記録する（`.email-safety.json` は、あれば Step 4 の `decisions` を消さずに残して足す）:

1. **テストデータのメール項目をテスト用アドレスにする**: テストで作るレコードは最初から `test+{issueID}@sodech.com` 等の許可ドメインのアドレスで作る。既存レコードを使う TC は、同じ条件のテスト用レコードを作ってそちらを使う
2. **通知先ユーザー・Login As の相手をテスト用ユーザーにする**: 承認者・所有者・Login As の相手に、同じプロファイル・権限セットで、許可ドメインのメールを持つユーザーを指定する（テストの条件＝権限・分岐は変えない）
   - プロファイル・権限セットだけで指定された Login As の相手は、「実ユーザ名の解決」の選び方を、許可ドメインのメールを持つユーザーに限って当てる。コミュニティユーザーは、ユーザーと取引先責任者のアドレスが両方とも許可ドメインのものに限る
   - Login As の相手を差し替えたら、元の相手を所有者・承認者・申請者に指定する前提データもそのユーザーにそろえる
   - 差し替えたユーザーから決まる送信先（承認プロセスが上司の項目で決める承認者、フロー・Apex が `$User`・`UserInfo` からたどる相手）は、Step 2 と同じく照合し直す（許可ドメイン外なら、そのユーザーには差し替えず次の候補を当たる）
3. **既存ユーザーの Email は書き換えない**（メールアドレス変更の確認メールが送信されるため）

回避できたら、確認なしで進む。

### Step 4: 回避できない場合のみ確認する

次のいずれかに当たる場合だけ、操作を止めて担当者に確認する:
- 送信先が処理に直接書かれていて、テストデータ・ユーザーの差し替えで変えられない
- 特定の実在ユーザー・実在レコードでないと再現できない（差し替えるとテストの前提が変わる）
- 差し替える先が無い（接続ユーザー。Step 3 の 2. の条件に合うユーザーがいない通知先・Login As の相手）

確認では「どの処理が・どのアドレスに・なぜ回避できないか」と、その送信が起きる TC・仮説の全部と推奨（例: その TC だけ送信処理の手前までで確認する／配信性（Email Deliverability）を「システムメールのみ」に変更する〔組織設定の変更は Claude が行わず担当者が実施〕）を示し、「手前まで」「行わない」にした TC・仮説は自動では何も行わず要手動・検証不可になることを添える。担当者の判断は TC・仮説ごとに「続行」「手前まで」「行わない」のどれかで受け、`{log_dir}/.email-safety.json` の `decisions` に1件ずつ記録する（`{"target": "TC-003", "check": "メール", "process": "{処理}", "to": "{アドレス}", "decision": "続行", "stop_before": "{手前までのとき、行わない操作}"}`。1つの TC・仮説で処理・送信先が複数あれば、その組ごとに1件書く。`stop_before` には括弧と `|` を使わない〔要るときは〔〕〕。1つの TC・仮説の判断が分かれたら（メール到達安全確認と外部システム呼び出しの確認をまたいでも）、1件でも「行わない」があれば「行わない」、それ以外で「手前まで」があれば「手前まで」とし、その `stop_before` を全部「、」で並べる。サブエージェントは確認内容と「判断をこの形で `{log_dir}/.email-safety.json` の `decisions` に書いてから再実行する」ことを返して止まり、呼び出し元が書く）。同じ課題で送信処理・送信先が変わらない再実行では再確認しない（下の照合で判断が見つかるもの）。

**判断ごとの実行側の扱い**（外部システム呼び出しの確認も同じ）:
- **続行**: そのまま行う（Login As の相手なら、その相手での操作を認めたものとして扱う）
- **手前まで・行わない**: その TC・仮説は自動では行わない（送信・呼び出しを起こす操作だけでなく、その TC・仮説の操作と前提の匿名 Apex も行わない。前提のデータの作成〔/test の前提の匿名 Apex、/backlog の 5-1〕も行わない。/test はそれに前提・データ準備で依る TC も同じく行わない〔前提のデータが無いまま別のレコードで動くと、送信先の判定が当たらないため〕。「手前まで」は担当者が手動で確かめる範囲）。`/test`（auto-evidence-runner Step 1.5）は test-spec.md のその TC の `自動化可否` を、「手前まで」は `要手動（{メール到達安全確認／外部システム呼び出しの確認。両方なら「・」で並べる}で担当者が「{stop_before} の手前まで。その操作は手動でもしない」とした）`、「行わない」は `対象外（{メール到達安全確認／外部システム呼び出しの確認}で担当者が行わないとした。手動でも行わない）` に Edit して Step 3・4 の対象から外す。`/backlog` Phase 1.6（backlog-repro-runner Step 4.5）は、その仮説を Step 5 で検証せず ⚠️ 検証不可にする
- 回避できない送信・呼び出しごとに、`target`・`check`・`process`・`to` がすべて一致する判断が `decisions` に無いもの（前の回の記録が TC・仮説ごとでない・TC・仮説が増えた・TC の番号が変わった・同じ TC・仮説で処理・送信先が増えた・変わった）と、判断が3つのどれでもないもの・「手前まで」で `stop_before` が空のもの → 判断を得ていないものとして、その TC・仮説を操作せずにもう一度確認する
- 判断を変えるとき（配信性を変えた後に自動で行う等）は、`decisions` のその TC・仮説の件を全部書き換えるか消してから再実行する（/test は test-spec.md のその TC と、それに依って要手動・対象外にした TC〔auto-evidence-runner Step 1.5 が書き換えた、括弧の中に「{TC-xxx} かその前提の TC は」がある TC。依る TC に依る TC も、同じ形の文をたどって〕の `自動化可否` も `自動` に戻す〔元が別の理由の要手動で末尾に「。前提の {TC-xxx} かその前提の TC は…」を足したものは、足した文〔「。手動でも行わない」があればそこまで〕だけを外す〕。消したものは上の照合でもう一度確認になる）

> このチェックを実施するエージェント: `auto-evidence-runner.md`（Step 1.5）/ `backlog-repro-runner.md`（Step 4.5・Step 5 の Sandbox 検証直前）/ `backlog-investigator.md`（調査原則「Sandbox のデータは変えずに確かめる」）

## 外部システム呼び出しの確認（本番と同じ接続先へ送るときだけ止める）

Sandbox の接続先（URL・認証情報）は本番からコピーされたまま残っていることがあり（コードに書かれた URL・認証情報は Sandbox でも本番と同じ先へ送る）、送ったデータは rollback でも取り消せない。

**実施タイミング**: 実データへの DML・匿名Apex 実行・UI 上での登録/更新/削除/承認・ボタン操作の直前。メール到達安全確認と続けて行う。SOQL の SELECT・dry-run デプロイ等では不要。

### Step 1: 呼び出しの有無

メール到達安全確認の Step 1 と同じ処理について、以下を `force-app/` から Grep する（大文字小文字を区別しない）:

| 種類 | 検出パターン |
|---|---|
| Apex | `HttpRequest` / `WebServiceCallout` / `ExternalService.`（非同期処理の中も含む） |
| フロー | `*.flow-meta.xml` の `<actionType>externalService</actionType>`（HTTP コールアウト・外部サービス）/ `<actionType>slack` で始まるもの（`slackPostMessage` 等の Slack アクション）/ `<actionType>sendNotification</actionType>`（Slack への通知） |
| Slack に届くカスタム通知 | フローの `<actionType>customNotificationAction</actionType>`・Apex の `Messaging.CustomNotification` のうち、通知種別が Slack に届くもの（Sandbox の `SELECT DeveloperName FROM CustomNotificationType WHERE IsSlack = true`。使う種別を特定できれば `DeveloperName` で絞る。0件なら該当なし、問い合わせが失敗したら該当） |

組織の地図があれば、メール到達安全確認の Step 1 で引いた `save` の出力の ⇄（外部呼び出し・プラットフォームイベントの発行。Apex の HttpRequest・WebServiceCallout・callout=true・ExternalService・EventBus.publish、フローの外部サービス・送信メッセージ・Slack のアクション・Slack への通知、ワークフローのルールの送信メッセージを、呼ぶクラス・フローの分も含めて拾う）を候補に足す。管理パッケージの送信メッセージは地図に出ないので、下の Sandbox への問い合わせで確かめる。地図に ⇄ が無くても上の表の Grep は省かない（[option-lineage-map.md](../backlog/options/option-lineage-map.md)）

送信メッセージ（ワークフロー・フローから送るもの。管理パッケージのものを含む）は force-app ではなく Sandbox に問い合わせる: Tooling API の `SELECT Id, Name, EntityDefinitionId FROM WorkflowOutboundMessage` のうち、今回の操作で作成・更新されるオブジェクトのもの（EntityDefinitionId が Id なら `SELECT QualifiedApiName FROM EntityDefinition WHERE DurableId = '{Id}'` で名前にする）を該当とする。起動条件（その送信メッセージを使うワークフロールールとフロー）が今回の操作に該当しないと force-app で確かめられたものは除く。

- **該当なし** → 「外部システム呼び出しなし」と記録し、確認なしで進む
- force-app に取得されていない処理の扱いはメール到達安全確認の Step 1 と同じ（該当ありとして Step 2 に進む）

### Step 2: 接続先が本番と同じか

呼び出しごとに接続先を特定し、Sandbox と本番の接続先のホストを比べる（本番はプロジェクトの `CLAUDE.md` にある本番エイリアス〔[prod-readonly-check.md](prod-readonly-check.md)「本番エイリアスの特定」〕で読むだけ。記載が無い・読めない・本番に同じ名前の設定やレコードが無ければ「特定できない」）:

| 接続先の決まり方 | 比べる値 |
|---|---|
| 指定ログイン情報（`callout:{名前}`） | `SELECT DeveloperName, Endpoint FROM NamedCredential WHERE DeveloperName = '{名前}'` |
| フローの外部サービス | Tooling API の `SELECT DeveloperName, NamedCredential FROM ExternalServiceRegistration` で指定ログイン情報を引き、上と同じ |
| フローの Slack アクション・Slack への通知・Slack に届くカスタム通知 | 本番とは比べず「特定できない」とする（Slack のワークスペースは本番の別のフローの送り先と共有されていることがあり、違うと確かめきれない）。許可と照らすのは Slack アクションの入力の `slackWorkspaceIdForToken`（Slack のワークスペース ID）の Sandbox の値: Tooling API の `SELECT Id FROM Flow WHERE Definition.DeveloperName = '{フロー名}' AND Definition.NamespacePrefix = null AND Status = 'Active'` の Id で `SELECT Metadata FROM Flow WHERE Id = '{Id}'`、値が `$Label.{名前}` なら Tooling API の `SELECT Value FROM ExternalString WHERE Name = '{名前}' AND NamespacePrefix = null`（どちらも Sandbox で）。1つのフローに複数あれば全部の値が許可に書かれているときだけ進む。有効なバージョンが無い・値が固定値でも `$Label` でもない・ExternalString が引けない・ワークスペース ID の入力が無い（Slack への通知・カスタム通知。許可に書いても進まない）ものは、許可に書かれていないときと同じく止める |
| コードに書かれた URL | 本番と同じとする（環境で切り替えるコードは、それぞれの環境で選ばれる URL） |
| カスタム設定・カスタムメタデータから読む URL | その値を SOQL で |
| 送信メッセージ | Sandbox は Step 1 の Id、本番は同じオブジェクト・同じ Name のものの Id で、Tooling API の `SELECT Metadata FROM WorkflowOutboundMessage WHERE Id = '{Id}'`（1件ずつ）の `endpointUrl` |
| 応答で返る URL（リダイレクト先等） | その応答を返した呼び出しと同じ扱い |

- **本番と違う** → 「Sandbox 用の接続先」と記録し、確認なしで進む
- **本番と同じ・特定できない** → 接続先のホスト（Slack はワークスペース ID）がプロジェクトの `CLAUDE.md` に「Sandbox から呼んでよい接続先: xxx.com」の形で書かれていれば、その旨を記録し、確認なしで進む。書かれていなければ、その操作を止めて担当者に確認する

確認では「どの処理が・どの接続先へ・何を送るか」と推奨（例: その TC だけ呼び出しの手前までで確認する／Sandbox の接続先を試験用に付け替える〔組織設定の変更は Claude が行わず担当者が実施〕／いつも呼んでよい接続先ならプロジェクトの `CLAUDE.md` に書く）を示す。担当者の判断はメール到達安全確認の Step 4 と同じく TC・仮説ごとに受けて `{log_dir}/.email-safety.json` の `decisions` に記録し（`check` は「外部呼び出し」、`to` は接続先のホスト、「手前まで」は呼び出しの手前まで。書く主体・判断ごとの実行側の扱いも同じ）、同じ課題で呼び出し・接続先が変わらない再実行では再確認しない。

> このチェックを実施するエージェント: メール到達安全確認の一覧と同じ。ただし `backlog-investigator.md` は Step 1 だけ行う（該当したものの扱いは同ファイルの調査原則「Sandbox のデータは変えずに確かめる」）

---

## 認証状態の確認（frontdoor 認証の前提）

Playwright の frontdoor 認証（`sf org open --url-only`）は対象エイリアスが sf CLI に**有効な状態で**認証済みであることが前提。実行前に確認する:

```bash
sf org list --json
```

`result.nonScratchOrgs` / `result.scratchOrgs` から対象エイリアス・ユーザー名のエントリを探し `connectedStatus` を確認する:
- `"Connected"` → CLI の認証は有効。frontdoor 認証に進んでよい（パスワードの期限切れ等で画面にログインできないことはここでは分からない。`playwright-sf-screen-ops.md`「frontdoor 認証」の着地の確認で見る）
- 一覧に存在しない / `connectedStatus` が `"Connected"` 以外（`"RefreshTokenAuthError"` など）→ **未認証または認証切れ**。下記「未認証時の対処」に従う（frontdoor 取得を試みても失敗するため、ここで止める）

## 未認証時の対処（必須: ユーザー判断・ユーザー実行）

```bash
sf org login web --alias <alias> --instance-url https://<instance>.salesforce.com
```

**Claude はこのコマンドを無断で代行しない**。ブラウザでの認証操作が発生するため、実行と認証完了は必ずユーザー本人に委ねる:

1. 上記コマンドの実行をユーザーに依頼する（Bash で実行するとブラウザが開くので、その場でユーザーがログインを完了する）
2. 認証完了後、`sf org list --json` で対象エイリアスの `connectedStatus` が `"Connected"` になったことを再確認してから frontdoor 認証に進む

**禁止事項（例外なし・"ログインできませんでした"の再発防止）**:
- ユーザーにパスワードをチャットへ貼らせて Playwright のログインフォームへ直接入力させる方式は使わない。パスワード期限切れ・MFA で失敗しやすく、パスワードが会話ログに残る
- 対象ユーザーが sf CLI 未認証・管理者の Login As も使えない場合でも、パスワードを聞き出して代替しない。必ず `sf org login web`（ユーザー実施）→ frontdoor の順で解決する
- 認証済みエイリアスが「別ユーザー」の場合（例: 必要なのは A さんだが認証済みなのは B さん）は、まず playwright-sf-screen-ops.md の「Login As」（パスワード不要）が使えないか検討する。Login As 不可の場合のみ本人の `sf org login web` に進む

## 参照元エージェントでの使い方

Sandbox 操作（sf apex run test / sf project deploy / SOQL 等）の直前に本テンプレートを参照してチェックを実施する。チェックが失敗した場合は操作を中断してユーザーに確認を取る。

> 実データへの DML・匿名Apex 実行・UI 上での書き込み操作を行うエージェントは、当該操作の直前に「メール到達安全確認」「外部システム呼び出しの確認」も実施する（実施するエージェントは各セクション末尾の一覧）。
>
> **例外（インライン複製）**: `test.md` の Phase A は「エイリアス取得」「Sandbox 判定」のロジックを Read 参照ではなく意図的にインライン複製している（Phase A 全体が単一 bash フェンスのハーネス直接実行で、後続ステップと `SF_ALIAS` 等の変数を共有する構成のため）。本テンプレートを改修する際は `test.md` 側との整合を確認すること。

**`INSTANCE_URL` の再利用**: ユーザーへの目視確認ハンドオフ（レコードURL・画面URLの提示）が必要なエージェントは、ここで取得済みの `INSTANCE_URL` をそのまま使う（再取得しない）。組み立て方・出力フォーマットは [visual-confirmation-handoff.md](visual-confirmation-handoff.md) を参照。
