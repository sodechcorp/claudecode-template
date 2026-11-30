---
description: "Salesforce組織の認証を行う。org alias 設定・default-org 設定を自動実施。setup.sh でプロジェクト作成後に実行する。"
---

## 事前チェック

**チェック 1**: SF CLI

```bash
sf --version
```

失敗した場合: Salesforce CLI が未インストール。インストール手順を案内して終了。

**チェック 2**: SFDX プロジェクトルート

```bash
test -f sfdx-project.json && echo "OK"
```

失敗した場合: SFDX プロジェクトのルートで実行されていない。「sfdx-project.json があるフォルダで実行してください」と伝えて終了。

## Step 1: 組織種別の選択

AskUserQuestion ツールを使い、以下をクリック選択式で提示する:

- `本番` — login.salesforce.com
- `Sandbox` — test.salesforce.com
- `skip` — 後で設定する

`skip` が選択された場合: 「組織認証をスキップしました。後で /sf-setup を再実行してください」と案内し、Step 2〜4 を実行せずここで終了する。

## Step 2: エイリアス名の入力

`skip` 以外の場合、まずプロジェクトフォルダ名を取得する:

```bash
basename "$(pwd)"  # Git Bash 環境での実行を想定
```

出力値を **`detected_alias`** として控える。`detected_alias` が空の場合はチャットで直接入力してもらう（以下の AskUserQuestion をスキップ）。

AskUserQuestion で確認（明示2択。ランタイムが Other（自由入力）を自動付与）:
- label: `{detected_alias}`、description: "プロジェクトフォルダ名をそのまま使用"
- label: "別名を入力する"、description: "チャットでエイリアス名を入力する"

「別名を入力する」または Other が選ばれた場合はチャットで入力してもらう。確定した値を `alias` として保持する。

**alias 名の予約語チェック（必須）**: 確定した `alias` が厳密に `prod` または `dev` と一致する場合はそのまま使わない。`scripts/setup-sf-project.sh` はこの2語を単体実行時の組織種別ショートカット（予約語）として扱い、第2引数（Sandbox指定）を無視してログインURLを固定するため、Step 1 で選んだ組織種別と接続先が食い違う（`prod`→本番URL固定、`dev`→Sandbox URL固定）。該当する場合はチャットで別名を入力してもらい、`alias` を更新してから Step 3 に進む。

## Step 3: 認証

```bash
bash scripts/setup-sf-project.sh "$alias"            # 本番の場合（login.salesforce.com）
bash scripts/setup-sf-project.sh "$alias" sandbox    # Sandboxの場合（test.salesforce.com）
```

> **Sandbox の `--instance-url` について**: `sandbox` 引数を渡すと `https://test.salesforce.com` が自動で使われる。

スクリプト内でブラウザが開く。ログイン後に自動で認証確認まで完了する。
スクリプトの「メタデータを取得しますか？」には自動的に N が選択されます（/sf-retrieve が後続ステップで担当するため）。

#### Step 3-1: MyDomain・カスタムURL の場合（任意）

MyDomain（`https://xxx.sandbox.my.salesforce.com` など）を使う組織に接続する場合は、上記スクリプト実行後に以下で URL を上書きする:

```bash
sf org login web --alias "$alias" --instance-url <URL>
```

カスタムURL を使わない場合はこのステップをスキップする。

## Step 4: 完了案内

### 4-1: 接続組織の種別を確認

Step 1 で選択した組織種別と実際の認証先が一致しているかを二重チェックする（MyDomain 等で意図と異なる組織に接続している可能性を検知するための安全装置。`sf org display --json` は CLI のバージョンにより `isSandbox` を返さないため、組織から直接読む）:

```bash
sf data query -q "SELECT IsSandbox FROM Organization" --target-org "$alias" --json
```

`result.records[0].IsSandbox` が Step 1 の選択（本番/Sandbox）と矛盾していた場合は、その旨を伝えて AskUserQuestion で「この組織で続ける」「Step 1 からやり直す」を選んでもらう（やり直す場合は、Step 3 で登録した alias と既定の接続先を `sf alias unset "$alias"`・`sf config unset target-org` で外してから Step 1 に戻る。外さないと、保護されていない本番の alias が既定の接続先に残る）。

**本番の alias の保護（必須）**: 本番（`IsSandbox` が false。取れなかったときは Step 1 の選択）で、`alias` が `prod`・`production` を含まない（大文字小文字を問わない）場合は、`.claude/hooks/pre-operation.js` が本番と判定できずデプロイ・データ変更のハードブロックが効かない。プロジェクト直下の `.prod-aliases`（hook が読む本番 alias の一覧。1行1 alias）に追記し、完了案内でその旨を伝える:

```bash
if ! grep -qxF "$alias" .prod-aliases 2>/dev/null; then
  [ -s .prod-aliases ] && [ -n "$(tail -c1 .prod-aliases)" ] && echo >> .prod-aliases
  echo "$alias" >> .prod-aliases
fi
```

> **注意**: 「今どの組織に接続中か」というライブ状態をルート `CLAUDE.md` に固定値で記録しない。接続先はライブ確認（`SELECT IsSandbox FROM Organization`）で判定するため、スナップショットを焼き込むと切り替え後に誤判定を起こす。alias と環境（開発/ステージング/本番）の対応表そのものは `CLAUDE.md` の「Salesforce組織情報」セクションに記入してよい（Step 4-2 の案内対象。`setup.sh` の「Sandbox alias 等を記入する」も同じ表を指す）。

認証確認後、以下をユーザーに提示する:

```
✅ 認証完了
  alias: {alias}
  種別: Sandbox / 本番（Step 4-1 で読んだ IsSandbox で決める）
  default-org に設定済み（/backlog で使用される組織です）
  .prod-aliases に追記済み（本番として保護）  ← 上で追記したときだけ

別の組織も登録したい場合は再度 /sf-setup を実行してください。
default-org を切り替えるには: sf config set target-org <別alias>
```

### 4-2: 次のアクション分岐

`force-app/` 配下にファイルが存在するか確認する:

```bash
find force-app -mindepth 1 -maxdepth 3 -type f 2>/dev/null | head -1
```

**force-app/ にファイルがある場合（メタデータ取得済み）**:

```
次のアクション:
- /setup-mcp  — Backlog・Notion・GitHub 等の外部連携を設定する（連携を使う場合は必須）
- /sf-memory  — 組織情報を収集・記録する（/setup-mcp の後に実行推奨）
```

**force-app/ が空の場合（メタデータ未取得）**:

AskUserQuestion ツールで以下を表示する:

**質問**: 「認証が完了しました。続けてメタデータの取得を行いますか？」

**選択肢**:
- `取得する` — そのまま /sf-retrieve を実行する
- `あとで` — 手順を案内して終了する

`取得する` の場合は Skill ツールを使って /sf-retrieve を実行する。

`あとで` の場合は以下を案内して終了する:

```
初期セットアップの次のステップ:
1. /sf-retrieve  — メタデータを取得する（force-app/ に展開）
2. CLAUDE.md     — プロジェクト固有情報を記入する
3. /setup-mcp    — 外部ツール連携を設定する（Backlog・Notion・GitHub 連携を使う場合は必須）
4. /sf-memory    — 組織情報を収集・記録する（docs/ を生成） ★本番接続中に実施
5. /sf-doc       — 設計書・定義書を生成する

⚠️ 本番接続中（Step 4）は読み取り操作のみです。
   データの変更・デプロイ・force-app への書き込みは行いません。
```
