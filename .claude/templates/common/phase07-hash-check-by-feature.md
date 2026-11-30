# Phase 0.7: ハッシュチェック（コンポーネント単位）

> **目的**: 変更のないコンポーネントをスキップして LLM 呼び出しと Excel 生成を節約する。

対象コンポーネント全件に対して以下を実行し、スキップリストを作成する。

> **`feat_id`** は feature_list 各要素の `id` フィールド値（例: `F-001`）。呼び出し元から渡されるパラメータではなく、feature_list を反復するループ内で各要素から取得する変数。

```bash
# 既存 Excel の自動検出（feature_id = feat_id フィールド）
python -c "import pathlib; feat_id = '{feat_id}'; out = pathlib.Path(r'{output_dir}'); print(next((f for sub in out.iterdir() if sub.is_dir() for f in sub.glob(f'【{feat_id}】*.xlsx')), ''))"
```

```bash
# ハッシュチェック（source_file は feature_list の source_file フィールド。Visualforce のページは、<apex:page> の controller / extensions のクラスもスクリプトがハッシュに入れる）
python "{project_dir}/scripts/python/sf-doc-mcp/source_hash_checker.py" \
  --project-dir "{project_dir}" \
  --source-paths "{source_file}" \
  --existing-excel "{detected_excel_or_empty}"
```

| stdout の status | 終了コード | 対応 |
|---|---|---|
| `status:MATCH` | 0 | `{version_increment}` が `minor` ならこのコンポーネントをスキップリストに追加（スケルトン生成フェーズ / Phase 1 / Phase 2 全てスキップ）。`major` なら通常どおり処理し、`hash:XXXX` の値を `{source_hash}` として記録する |
| `status:CHANGED` / `NEW` / `NO_HASH` | 1 | 通常どおり処理する。`hash:XXXX` の値を `{source_hash}` として記録する（`hash:` が空＝ソースのファイルが見つからないときは、完了報告の要確認に `--source-paths` の値を書く） |

全コンポーネントのチェック完了後、スキップしない対象だけを以降の Phase で処理する。
