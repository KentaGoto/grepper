# grepper

静的ページをまとめて取得し、キーワードで横断検索するための小さなCLIツール。

取得は [Firecrawl Local](https://github.com/firecrawl/firecrawl)（ローカル実行のスクレイパー）、
検索は ripgrep を使い、ヒットした行だけを出典URL付きで返します。
ページ全体を読み込まずに済むので、AIエージェントの調査作業でトークンを節約できます。

## 使い方

```bash
# サイト内のURL一覧を先に取る
python3 grepper.py map --name my-research https://example.com

# URLを指定して取得（Markdownで保存され、出典URLの対応表 manifest.json が付く）
python3 grepper.py fetch --name my-research https://example.com https://example.com/news

# 蓄積したページを検索（ヒット行のみ、出典URL付き）
python3 grepper.py search --name my-research "キーワード" -C 2

# コーパス一覧
python3 grepper.py list
```

コーパスは `~/workspace/research-corpus/<name>/` に保存されます
（環境変数 `GREPPER_HOME` で変更可能）。

## 前提

- Python 3.12（標準ライブラリのみ）
- ripgrep（`rg`）
- firecrawl-local（`FIRECRAWL_CLOUD=off` で完全ローカル動作）

現在の実装は、作成者の環境（Muse のVM）に合わせた設定になっています
（実行ユーザーやバイナリのパスは `grepper.py` 冒頭の定数を参照）。
他の環境で使う場合は、そこを自分の環境に合わせて書き換えてください。

## ライセンス

MIT
