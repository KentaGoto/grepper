# grepper

静的ページをまとめて取得し、キーワードで横断検索するための小さなCLIツール。

取得は Firecrawl Local（Rust製のローカルスクレイパー）、検索は ripgrep を使い、
ヒットした行だけを出典URL付きで返します。
ページ全体を読み込まずに済むので、AIエージェントの調査作業でトークンを節約できます。

## 全体の流れ

作業は2段階に分かれています。

```


URLを指定して実行 検索語を指定して実行
│ │
▼ ▼
firecrawl-local がページを取得 ripgrep が保存済みページを検索
│ │
▼ ▼
Markdownで手元に保存 ヒット行だけを出典URL付きで表示
＋ 台帳 manifest.json に記録
```

- fetch は「ページを取り寄せて棚に並べる」作業。1回やればよい。
- search は「棚の本から語句を探す」作業。ネットに出ないので速く、何回でも実行できる。
- 台帳（manifest.json）が「どのファイルが、どのURLから来たか」を覚えているので、
検索結果には出典URLを付けて返せる。

grepper.py 自体は取得も検索も行いません。
Python が指揮と台帳管理を担当し、重い処理は Rust 製の道具2つに任せる構造です。

## 使い方

### 1. サイト内のURLを先に調べる（map）

```bash
python3 grepper.py map --name python-docs https://docs.python.org/3/library/
```

サイト内のURL一覧が `~/workspace/research-corpus/python-docs/urls.txt` に保存されます。
この中から必要なページを選んで、次に fetch します。

### 2. ページを取得する（fetch）

URLは複数まとめて指定できます。

```bash
python3 grepper.py fetch --name python-docs \
https://docs.python.org/3/library/argparse.html \
https://docs.python.org/3/library/subprocess.html \
https://docs.python.org/3/library/pathlib.html \
https://docs.python.org/3/library/json.html
```

実行結果の例：

```
ok (107329 chars): https://docs.python.org/3/library/argparse.html -> 001-docs-python-org-3-library-argparse-html.md
ok (74728 chars): https://docs.python.org/3/library/subprocess.html -> 002-docs-python-org-3-library-subprocess-html.md
ok (81233 chars): https://docs.python.org/3/library/pathlib.html -> 003-docs-python-org-3-library-pathlib-html.md
ok (35377 chars): https://docs.python.org/3/library/json.html -> 004-docs-python-org-3-library-json-html.md
corpus 'python-docs': 4 pages
```

- `--name` が調査（コーパス）の名前になります。同じ名前で fetch を追加実行すると、
ページが同じ棚に足されていきます（取得済みのURLは自動でスキップされます）。
- 調査ごとに `--name` を変えれば、棚を分けて管理できます。

### 3. 蓄積したページを検索する（search）

```bash
python3 grepper.py search --name python-docs "add_subparsers"
```

実行結果の例（4ページ約30万字の中から、ヒット行だけが返ります）：

```
== https://docs.python.org/3/library/argparse.html
L1332: ArgumentParser.add_subparsers([title][, description][, prog]...)
L1354: >>> subparsers = parser.add_subparsers(help='subcommand help')
```

オプションの例：

```bash
# ヒットの前後2行も一緒に表示する
python3 grepper.py search --name python-docs "add_subparsers" -C 2

# 大文字小文字を区別しない
python3 grepper.py search --name python-docs "capture_output" -i

# 正規表現で検索する（既定はただの文字列として検索）
python3 grepper.py search --name python-docs "subprocess\.(run|Popen)" --regex
```

### 4. コーパスの一覧を見る（list）

```bash
python3 grepper.py list
# python-docs: 4 pages, 298667 chars
```

## コーパスの構造

```
~/workspace/research-corpus/
└── python-docs/ ← --name で付けた調査名
├── manifest.json ← 台帳（ファイル名と出典URLの対応表）
├── urls.txt ← map の結果（URL一覧）
├── 001-docs-python-org-3-library-argparse-html.md
├── 002-docs-python-org-3-library-subprocess-html.md
└──...
```

保存先は環境変数 `GREPPER_HOME` で変更できます。

## 前提

- Python 3.12（標準ライブラリのみ）
- ripgrep（`rg`）
- firecrawl-local（`FIRECRAWL_CLOUD=off` で完全ローカル動作）

現在の実装は、作成者の環境（Muse のVM）に合わせた設定になっています
（実行ユーザーやバイナリのパスは `grepper.py` 冒頭の定数を参照）。
他の環境で使う場合は、そこを自分の環境に合わせて書き換えてください。

## ライセンス

MIT
