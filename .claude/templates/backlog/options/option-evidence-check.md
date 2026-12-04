# option-evidence-check

## 何をするか

実装前 Before エビデンス（画面キャプチャ・データ状態）を**自動採取**する。**ユーザーへの手動取得依頼は行わない**。自動採取が物理的に不可能な場合は理由を事実として記録する（Phase 4 進行のブロッカーにしない）。

## 実行手順

### 0. Sandbox alias 解決（A/B/C 共通の前提）

`sandbox-alias-check.md` の手順で Sandbox alias を解決する。Sandbox 未接続・alias 不明の場合も `{alias}` 未解決のまま Step A 以降の判定は続ける（UI 影響判定・データ採取要否判定は Sandbox 接続を前提としないため）。Sandbox 操作が実際に必要になった時点（B の撮影・C の SOQL）でのみ、それぞれ「自動採取不可（Sandbox 未接続）」として記録する。ユーザーへの手動取得依頼はしない。

### A. UI 影響判定

implementation-plan.md の「変更対象ファイル」と実装方針を確認し、UI 影響の有無を判定する:

- **UI 影響あり**: 変更対象に LWC `.html`/`.js`、Aura `.cmp`、VF `.page` が含まれる、または実装方針に「画面・ラベル・文言・表示・UI」の語が含まれる
- **UI 影響なし（SOQL/Apex/Flow/設定のみ）**: Before スクリーンショットは「該当なし（非UI変更）」として記録し、Step C へスキップ
- 組織の地図があれば、項目・Apex・フローの変更でも `python scripts/python/sf-lineage/lineage.py who <変更した項目・部品…>` の「画面・帳票」区分（その項目・部品を出すレイアウト・Lightning ページ・LWC・画面フロー）を見る。画面に出る値・表示が変わるなら **UI 影響あり** とし、そこに出た画面を撮る画面の候補にする（[option-lineage-map.md](option-lineage-map.md)）

### B. Before スクリーンショット自動採取（UI 影響ありの場合のみ）

`{alias}` が未解決の場合: 「自動採取不可（Sandbox 未接続）」として記録し Step C へ。alias が解決済みの場合は以下を実施する:

1. implementation-plan.md / investigation.md から変更対象 UI 画面名と遷移ヒントを抽出し、`{target_screens}` リストを組み立てる。**画面が URL 直指定で到達可能な場合は nav_hint を相対パス形式で記述する**（`ui-evidence-runner` の frontdoor 認証時に `--path` 最適化が働き、1件目の遷移が短縮される。`playwright-sf-screen-ops.md`「frontdoor 認証」参照）:
   ```
   - name: <画面名（スペース・記号は除去し _ 区切り）>
     nav_hint: <画面への遷移方法。URL 直指定で到達可能なら相対パスを優先（例: 「/lightning/r/Account/001.../view」）、クリック操作でしか到達できない場合はクリック手順（例: 「コミュニティホーム → プリチェック をクリック」）>
     target_label: <変更対象の表示文言（省略可。指定時は赤枠ハイライト）>
   ```
   `docs/logs/{issueID}/` に `implementation-start.md` か `.sandbox-deployed`（Phase 6 のデプロイの記録）があれば（force-app にこの課題の変更が入った後。Sandbox にもデプロイ済みでありうる）、before が既にある画面（`{evidence_dir}/before/{issueID}_*_before.*` を Glob。名前の表記が違っても同じ画面なら同じとみなす。迷えば .txt を Read して確かめる）はリストから外して既存を使い、「取得済み（{path}・前回採取）」と記録する（実装前の画面はデプロイ後には撮り直せず、`/test` の前後比較はこれを実装前の正本として使う）。リストが空になったら 2.・3. は行わない。

2. `ui-evidence-runner` を `mode: before-capture` で `Agent` 委譲し、現状画面を自動撮影する:
   ```
   mode: before-capture
   issueID: {issueID}
   project_dir: {project_dir}
   alias: {alias}
   evidence_dir: {evidence_dir}
   target_screens: {target_screens リスト}
   ```

3. `ui-evidence-runner` の返却（OK 件数・スキップ件数・証跡ファイルパス）を受け取る。
   - 全スキップ（OK 0 件）の場合: 「自動採取不可（{返却の備考の理由}）」として記録する。ユーザー依頼はしない。

### C. Before データ値・ログ採取

implementation-plan.md の「対象オブジェクト・SOQL」を確認し、変更前データ状態の確認が必要な場合は SOQL / CLI で取得する:

- 必要あり（データ件数・フィールド値の変化を確認する方針）: `{alias}` が未解決の場合は「自動採取不可（Sandbox 未接続）」として記録する。解決済みの場合は `sf data query --query "SELECT ..." --target-org {alias}` で取得し結果を `{evidence_dir}/before/{issueID}_data_before.txt` に保存（B の 1. と同じく、implementation-start.md か .sandbox-deployed があり既にこのファイルがあれば取り直さず「取得済み（{path}・前回採取）」とする）
- 不要（文言変更・UI 表示のみ・データ変化なし）: 「不要」として記録

## 出力

validation-report.md の Step 5 セクションに記録:

```markdown
## Step 5: Before エビデンス自動採取状況

- Before スクリーンショット（自動採取）: 取得済み（{path}） / 該当なし（非UI変更） / 自動採取不可（{理由}）
- Before データ値・ログ（SOQL/CLI）: 取得済み（{path}） / 不要 / 自動採取不可（{理由}）
```
