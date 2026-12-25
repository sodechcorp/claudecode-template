# 知見還流 追記フォーマット定義

> このファイルは知見還流（`docs/decisions.md`・`docs/knowledge/` への追記）のフォーマットの単一ソースです（課題ごとの記録 `docs/knowledge/cases/{課題キー}.md` の形は [cases-format.md](./cases-format.md)）。
> フォーマット変更は必ずこのファイルに対して行い、使う側（`knowledge-reflux-formats` で Grep する）に即反映させてください。

---

## decisions.md エントリ

`docs/decisions.md` には**課題に紐づかない判断だけ**を書く（案件全体の決めごと・課題番号の無い会話や調査で決めたこと）。**課題の判断・経緯・リリースの記録は `docs/knowledge/cases/{課題キー}.md` に書き、decisions.md に課題のエントリを作らない**（[cases-format.md](./cases-format.md)。1課題1ファイル）。以前の課題のエントリは `scripts/python/docs-sync/migrate_records.py`（/upgrade のあとに1回）が cases に移す。

**最上部に先頭挿入**するエントリのフォーマット（降順管理・最新が先頭）:

```markdown
## {件名}（{YYYY-MM-DD}）

判断: （何を決めたか。誰が決めたか: 担当者・お客様・ClaudeCode の判断）
理由: （なぜそうしたか。排除した案があれば理由も）
注意点: （次に同じ所を触る人への注意。なければ省略）
```

- 見出しに課題キーを入れない（課題に紐づく判断は cases へ）。見出し行は書いたあとに変えない（自動の同期〔`docs_sync.py`〕は行を残すマージ〔union〕なので、両方が同じ見出しを書き換えると旧版と新版の両方が残る）。状況の変化は本文に追記する

---

## pitfalls.md 追記フォーマット

`docs/knowledge/pitfalls.md` への追記行（最新行を先頭挿入）:

```
| {YYYY-MM-DD} | {issueID} | {カテゴリ（例: LWC×Apex / 数式項目）} | {何をするとどうなるか（全角60字以内）} | {対処・回避策（全角40字以内）} | {検出方法} |
```

> 検出方法列: 行を書いた経路の印を1つ書く。backlog-releaser Step 3.6 の手順（backlog.md §中断時の知見還流・phase2-inquiry-mode.md で本体が同じ手順を行うときも）で discussion-log.md から抽出したものは `[discussion-log]`、discussion-log.md が無いときのフォールバック（approach-plan.md / test-report.md の Grep）で抽出したものは `[fallback]`、sf-analyst-cat6・cat6-global は `[keyword]` / `[llm]`、それ以外で手で書く行（CLAUDE.md「コード変更なしの知見」など。global-pitfalls.md に手で足す行も）は `[manual]`。見つけ方・確かめ方の文はこの列に書かない（要るなら対処・回避策の欄に）。

> ファイルが無ければ、[file-templates.md](../sf-analyst-cat1/file-templates.md) §docs/knowledge/pitfalls.md の「ファイル形式」の見出しと表の見出し行・区切り行（6列）で作ってから追記する。既にある表の見出し行が5列（検出方法の列が無い旧雛形）なら、追記の前に見出し行と区切り行だけを同じ6列の2行に置き換える（区切り行が見出し行より上にあるときは、元の区切り行を消し、見出し行の位置に6列の見出し行と区切り行を続けて置く。データ行は変えない。5列の見出しのままだと6セル目が表示で捨てられる）。アーカイブ先（`pitfalls-archive.md`）へ行を移すときも、移し先の見出しが5列なら同じく直す。

**verify-*.md / answer-scope-spec.md 追加ルール記入欄への追記フォーマット**:

```
- [{YYYY-MM-DD}] {ルール内容}（由来: {issueID}）
```

---

## case-index.md（索引。cases から自動で作る）

`docs/knowledge/case-index.md` は `docs/knowledge/cases/{課題キー}.md` の見出し部分（[cases-format.md](./cases-format.md) §ヘッダ行（見出し部分））から `python scripts/python/effort/cases_index.py build` が作る。**人もエージェントも直接書かない**（Edit・Write しない。直すのは cases の見出し部分）。`docs_sync.py` が送る前と取り込んだあとに作り直すほか、cases を書いたエージェントが続けて索引を読むときは自分で `build` を流す。

列（12列）: `| 日付 | 課題ID | 種別 | 症状/要件（60字） | 根本原因（60字） | 採用方針（40字） | 教訓（40字） | 対象コンポーネント | 関連用語 | 工数(h) | 詳細 | 作業の型 |`（見出し部分の `種別`・`症状`・`根本原因`・`採用方針`・`教訓`・`対象`・`用語`・`実績工数`・`作業の型` から。日付は最初に載った日〔変えない〕、詳細は cases へのリンク）。

- cases の無い古い行（cases ができる前に手で書いた行）は、そのまま残る。その行の作業の型だけを書くときは `python scripts/python/effort/case_index_types.py`（行の最後のセルだけを書く）。cases のある課題の値は cases の見出し部分に書く（`cases_index.py set`）。cases から作った行（「詳細」のリンクに題 `"cases から自動で作った行"` が付く）に書いても、次に作り直すと消える
- cases のある課題でも、cases から作った行でない行（移す前の索引の行・古い版のメンバーが直接足した行）は、値がすべて cases の見出し部分に入っていなければ（同じ値・cases の値の一部・用語や対象の語の組が cases の語に含まれる・工数の数が同じ、のどれでもない項目が1つでもあれば）、そのまま残る（消さない・cases の行に混ぜない）。多くは同じ課題の別の回（再対応・見込みの行）の記録なので、残しておいてよい。外すために、別の回の値や見込みを cases の見出し部分（今の回の値。実績工数は実績）に書かない
- 移す前の形の索引（先頭の「cases から作る」の印が無いもの）は、`build` が変えない（`index: not_converted`）。形を変えるのは記録の形の移行（`migrate_records.py`。控えを取り、差分を確かめてから送る）だけ
- **作業の型**: [sf-effort-estimator.md](../../agents/sf-effort-estimator.md) Step 2 の「作業の型」の表の10個のどれか1つ（名前は表のとおりに書く。正本はそちら）。見積担当（sf-effort-estimator）が、この列で同じ型の過去の課題を集める
- 読む側（`scripts/python/effort/similar_cases.py`・`build_cmp_case_index.py`・grep で探すエージェント）は今の列のまま読める

---

## test-prerequisites.md 追記フォーマット

`docs/knowledge/test-prerequisites.md` への追記ルール。このファイルは **`/upgrade`（docs-scaffold）が初回配布**する（既存は上書きしない）。`ui-evidence-runner`（§1）・`auto-evidence-runner`（§2/§4）・`backlog-repro-runner`（§1/§4 のみ。詳細は下記）が実測値を **Edit で差分追記**する。**Write による全文上書きは禁止**。

### ファイル不在時の create-if-absent（runner フォールバック）

追記しようとしたとき `docs/knowledge/test-prerequisites.md` が存在しない場合:

1. `.claude/templates/docs-scaffold/knowledge/test-prerequisites.md` を Read する（skeleton の唯一の正本）
2. `docs/knowledge/` ディレクトリが無ければ作成する
3. Read した内容を `docs/knowledge/test-prerequisites.md` として Write する
4. 作成後、通常の3分岐追記フローに進む

### 重複判定 — 3分岐ルール（Read→Grep→Edit）

追記は必ず **Read→Grep→Edit** の順で行う（Write による全文上書き禁止）。キー列で既存行を検索し、以下の3分岐を適用する:

| 判定 | 条件 | 操作 |
|---|---|---|
| 新規追記 | キー列に一致する行なし | 表ヘッダー直後に先頭挿入（Edit） |
| 無記載（スキップ） | キー列一致 + **非キー列が既存行に完全に含まれる** | **何もしない**（確認日も更新しない） |
| マージ更新 | キー列一致 + **追加情報または差分あり** | 既存行を Edit で置換・新情報マージ・確認日更新 |

| セクション | 重複キー（第1列） |
|---|---|
| § 1. ログイン・画面アクセス手順 | 「対象画面」列の値（完全一致） |
| § 2. テストデータ作成レシピ | 「オブジェクト」列のAPI名（完全一致） |
| § 4. テストで繰り返し踏む前提的落とし穴 | 落とし穴の1文（先頭50字の類似判定。類似なら回避策・確認日のみ更新） |

### § 1. ログイン・画面アクセス手順 追記行

```
| {対象画面} | {コミュニティURL or 組織URL（例: /s/hogehoge/）} | {アクセス方法（例: Login As・直接ログイン）} | {Login As 対象プロファイル名 or ContactId 取得 SOQL} | {YYYY-MM-DD} | {issueID} |
```

> **機密保護ルール**: frontdoor URL・accessToken・実 ContactId・パスワードは**絶対に書かない**。Login As 対象は「プロファイル名」か「ContactId を取得する SOQL のみ」を記載。URL のドメイン部分はマスク禁止（org-profile.md に既出の公開情報のため）。

### § 2. テストデータ作成レシピ 追記行

```
| {オブジェクトAPI名} | {必須項目の概要（例: Name, Status__c='未申請', 参照先Id）} | {AnonApex スニペット要点（例: insert new BusinessTraveler__c(...)）} | AUTOTEST_{issueID}_{TC_No}_ | {YYYY-MM-DD} | {issueID} |
```

既存の表に「クリーンアップ SOQL」列が残っている場合は、その列に `-` を書いて表の列数に合わせる（テストデータは削除しないため書かない）。

### § 4. 前提的落とし穴 追記行

```
| {落とし穴の1文（全角60字以内）} | {回避策（全角40字以内）} | {YYYY-MM-DD} | {issueID} |
```

### 追記上限・安全弁

- **1回の /test で最大5行**（§1/§2/§4 合算）。超過した場合は優先度の高いもの（§1 > §2 > §4）を選んで残りは次回以降。
- **1回の /backlog Phase 1.6（backlog-repro-runner）で最大2行**（§1/§4 合算。§2 は対象外 — §2 の追記フォーマットは `AUTOTEST_{issueID}_{TC_No}_` という /test 側の命名規則が前提で、Phase 1.6 は `REPRO_{issueID}_H{仮説番号}_` 命名・H 番号管理のため § 2 とはキー体系が合わない）。**/test の 5 行クォータとは独立**（Phase 1.6 と /test は同一課題内でも別タイミングで実行されるため合算しない）。
- 追記は `## {セクション見出し}` の直後・表ヘッダーの直後に先頭挿入（最新が先頭）。
- Edit 直前に機密チェック（frontdoor URL・accessToken・パスワードが含まれていないことを確認）。
- ファイルが不在の場合は上記 create-if-absent 手順でファイルを生成してから追記する。

---

## decisions.md / pitfalls.md / case-index.md のサイズ上限・アーカイブ運用

> いずれも最新が先頭で、案件対応が積み重なると肥大化する。以下の閾値・通知ルールは pitfalls.md の追記（担当者の確認後に /backlog の本体〔backlog.md〕が `backlog-releaser.md` §3.6 の 4. で行う）の**直後**、`cases_index.py build`（case-index.md。超えたら `notice:` の1行を出す）、decisions.md に追記した直後に適用する。

**閾値**（超過時の挙動は自動アーカイブではなく**ユーザーへの一行通知**に留める。閾値付近の判定誤りや大量差分の誤操作リスクが実利より大きいため）:

| ファイル | 閾値 | 根拠 |
|---|---|---|
| `docs/decisions.md` | 50 エントリ（`## ` 単位） | 課題に紐づかない判断だけなので増えにくい。sf-context-loader.md 等が先頭 200 行に限定して読む |
| `docs/knowledge/pitfalls.md` | 100 行 | sf-org-analyst.md は行数制限なしで全文 Read するため、肥大化がそのままコンテキスト消費増に直結する |
| `docs/knowledge/case-index.md` | 200 行 | pattern-curator.md / regression-guard.md / sf-effort-estimator.md / sf-org-analyst.md が行数制限なしで全文 Grep/Read するため、肥大化が全消費者のコストに波及する |

**通知タイミング**: 追記（case-index.md は作り直し）の直後に件数を数え、閾値に達している場合のみ以下の一行を、追記した側の報告に付ける（case-index.md は `build` を流した側。pitfalls.md は /backlog の本体が追記の結果に添える。閾値未満なら何もしない・通知不要）:

```
⚠ {ファイル名} が {現在件数}{件|行} に達しました（閾値 {閾値}）。docs/knowledge/archive/ 配下への手動アーカイブを検討してください。
```

**手動アーカイブ時の格納先**（実施は人間判断・本ルールは通知のみで自動実行しない）:
- `docs/decisions.md` → `docs/knowledge/archive/decisions-archive.md`
- `docs/knowledge/pitfalls.md` → `docs/knowledge/archive/pitfalls-archive.md`
- `docs/knowledge/case-index.md` → `docs/knowledge/archive/case-index-archive.md`

`decisions.md`・`pitfalls.md` は、閾値を超えた古い（＝ファイル末尾側の）エントリ・行を、書き換えずに上記アーカイブ先の**先頭**に移し、元ファイルからは削除する（先頭挿入運用と対称に、アーカイブ側も最新超過分が先頭に来る。自動の同期〔`docs_sync.py`〕の3者マージで、他の担当者の元ファイルからも消える）。`case-index.md` は索引を直接書き換えない: 古い行を書き換えずに `case-index-archive.md` の表のいちばん上（表の見出しと区切りの行のすぐ下。無ければ索引と同じ見出しの表を作る）に写すだけにし、`python scripts/python/effort/cases_index.py build` を流す（archive にある課題は索引に載せないので、次の作り直しで索引から外れる。`docs_sync.py` が送る前にも流す）。`cases/{issueKey}.md` 本体は削除しない。
