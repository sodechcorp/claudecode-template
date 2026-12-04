# Phase 2: 種別が「問い合わせ」の場合 詳細手順（回答ドラフト・planner Phase Q）

> `backlog.md` Phase 2 から `{issue_type}` = `問い合わせ` の場合のみ Read される。`backlog-planner` 起動パラメータ・回答提示手順・完了報告文言を含む。

`backlog-planner` エージェントを以下のパラメータで起動する:

```
モード: 回答ドラフト（Phase Q）
issueID: {issueID}
project_dir: {プロジェクトルートパス}
調査レポート: docs/logs/{issueID}/investigation.md
出力先: docs/logs/{issueID}/answer-draft.md
種別: 問い合わせ
```

エージェントが `answer-draft.md` を保存したら、**`docs/logs/{issueID}/answer-draft.md` を Read で読み込み**、**「### 回答本文（Backlog 投稿用ドラフト）」セクションのみを全文そのままチャットに提示**する（`backlog-planner` は Q-4 でこの提示を行わずコマンド本体に保存完了のみ報告する設計のため、コマンド本体がエージェントの完了報告テキストに頼らず自らファイルを読み込む必要がある。Backlog へ実際に投稿する対象はこの部分のみのため）。提示の冒頭に必ず次を明記する:

> ※これはドラフトです。内容を確認のうえ、Backlog への投稿は人間が手動で行ってください（自動投稿はしません。`pre-operation.js` が Backlog 投稿をハードブロックしています）。

回答本文の提示直後に「質問の要約・回答（結論）・根拠・[要確認]事項・補足は社内レビュー用として `answer-draft.md` に保存済みです（判断根拠を確認したい場合はファイルを参照）」と一言添える（内部レビュー用セクションはチャットに再掲しない）。

ユーザの確認・修正依頼を受け付ける（自由テキスト）。修正依頼があれば `backlog-planner` を以下のパラメータで再起動しドラフトを更新する（`issueID`・`project_dir`・`調査レポート`・`出力先`・`種別` は初回と同じ値を引き継ぐ）:

```
モード: 回答ドラフト（Phase Q）
issueID: {issueID}
project_dir: {プロジェクトルートパス}
調査レポート: docs/logs/{issueID}/investigation.md
出力先: docs/logs/{issueID}/answer-draft.md
種別: 問い合わせ
既存ドラフト: docs/logs/{issueID}/answer-draft.md
修正指示: {ユーザの修正依頼テキストをそのまま転記}
```

**Phase 3 以降には進まない。この課題は Phase 2 で完了とする**（実装を伴わないため）。ユーザの確認が済んだら以下で完了報告する:

> 回答ドラフトを生成しました。内容をご確認のうえ、Backlog への投稿は手動でお願いします。

**作業単位の記録**: ユーザの確認が済み、下の 1. で cases を作った（または書き直した）あと、作業単位「問い合わせの回答」（原因の特定に調査が要った挙動の問い合わせは「原因の調査」。Phase 2 の提示の前に記録済みなら足さない）を記録する（[issue-source.md](../common/issue-source.md) §5: 調べた時間も含めて1行で控え → `portal` なら対応の案 → cases の「## 対応履歴」に足して Git に送る）。

**保守ポータルの課題**（`{issue_source}` = `portal`）: 上の「Backlog への投稿は人間が手動で」の代わりに、ユーザの確認が済んだ回答本文（「### 回答本文（Backlog 投稿用ドラフト）」）を返信の下書きとして渡す（`mcp__support_desk__save_reply_draft`・`status` = `WAITING_CUSTOMER`。[issue-source.md](../common/issue-source.md) §4）。完了報告は次の文にする:

> 回答の下書きを保守ポータルに渡しました。課題の画面の「下書きを使う」で確かめて送ってください。

完了時は `## §中断時の知見還流（部分還流）` は適用しない（Phase 6 到達前の中断ではなく、問い合わせ種別の正規完了経路のため）。代わりに以下の知見還流を実行する（Sandboxデプロイ・お客様確認サイン等 Phase 6 固有の手順は対象外。各 Step の詳細手順は `backlog-releaser.md` の対応節を参照して実行する）:

1. **cases/{issueKey}.md**: `backlog-releaser.md` §3.8 の手順で実行する。問い合わせ種別の場合、approach-plan.md / implementation-plan.md / test-report.md は存在しないため、代わりに `answer-draft.md` の「### 回答本文（Backlog 投稿用ドラフト）」を `## 採用方針` 相当として使用する（詳細は §3.8 の「種別が『問い合わせ』の場合」参照）。
2. **索引（case-index.md）**: `backlog-releaser.md` §4.5 の手順で作り直す（索引に直接書かない。1. の cases の見出し部分から作る。問い合わせ種別の見出し部分の値の決め方は §3.8 の「種別が『問い合わせ』の場合」参照）。
3. **pitfalls.md**: `discussion-log.md` が存在する場合のみ `backlog-releaser.md` §3.6 の手順で実行する（既存のスキップ判定に従う。問い合わせで discussion-log.md が無ければ自然にスキップされる）。

課題の判断・回答の記録は 1. の cases だけに書く（`docs/decisions.md` には書かない）。
