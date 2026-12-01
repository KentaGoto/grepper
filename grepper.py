#!/usr/bin/env python3
"""grepper: bulk-fetch static pages with firecrawl-local, then search the
local corpus with ripgrep and get back only the hits, labelled by source URL.

Corpora live in ~/workspace/research-corpus/<name>/ as Markdown files plus a
manifest.json mapping each file to its source URL.

Usage:
  grepper.py fetch  --name JOB URL [URL ...]
  grepper.py map    --name JOB URL          (list a site's URLs into urls.txt)
  grepper.py search --name JOB PATTERN [-C N] [--max-per-file N] [--regex]
  grepper.py list
"""
# 標準ライブラリだけで組み立てる（追加インストール不要にするため）
import argparse   # コマンドライン引数の解釈
import json       # manifest や ripgrep の JSON 出力の読み書き
import os         # 環境変数
import re         # URL からファイル名を作る時の置換など
import subprocess # 外部コマンド（firecrawl-local / ripgrep）の実行
import sys        # 終了コード
from datetime import datetime, timezone  # 取得日時の記録
from pathlib import Path                 # パス操作

# コーパスの置き場所。環境変数 GREPPER_HOME で差し替え可能
CORPUS_ROOT = Path(os.environ.get("GREPPER_HOME", Path.home() / "workspace" / "research-corpus"))

# firecrawl-local の呼び出し方。
# ・root では Chrome が起動しないため、専用ユーザー fcrawl で実行する
# ・FIRECRAWL_CLOUD=off で完全ローカル動作（外部に内容を送らない）
FIRECRAWL = ["/usr/bin/sudo", "-u", "fcrawl", "env", "HOME=/home/fcrawl",
             "FIRECRAWL_CLOUD=off", "/usr/local/bin/firecrawl-local"]


def corpus_dir(name):
    """調査名からコーパスのディレクトリを返す"""
    return CORPUS_ROOT / name


def load_manifest(name):
    """manifest.json（ファイル名と出典URLの対応表）を読む。無ければ空リスト"""
    f = corpus_dir(name) / "manifest.json"
    if f.exists():
        return json.loads(f.read_text())
    return []


def save_manifest(name, entries):
    """manifest.json を書く（ディレクトリが無ければ作る）"""
    corpus_dir(name).mkdir(parents=True, exist_ok=True)
    (corpus_dir(name) / "manifest.json").write_text(
        json.dumps(entries, ensure_ascii=False, indent=1))


def slugify(url, idx):
    """URL から安全なファイル名を作る。例: 003-example-com-news.md
    連番を付けることで、取得順がそのままファイル順になる"""
    path = re.sub(r"^https?://", "", url)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", path).strip("-")[:48] or "page"
    return f"{idx:03d}-{slug}.md"


def run_firecrawl(args, timeout=120):
    """firecrawl-local を実行し、結果（標準出力・終了コード）を返す"""
    return subprocess.run(FIRECRAWL + args, capture_output=True, text=True,
                          timeout=timeout)


def cmd_fetch(args):
    """fetch: URL を取得して Markdown で保存し、manifest に登録する"""
    corpus_dir(args.name).mkdir(parents=True, exist_ok=True)
    entries = load_manifest(args.name)
    seen = {e["url"] for e in entries}  # 取得済みURLの集合（重複取得を避ける）
    for url in args.urls:
        if url in seen:
            print(f"skip (already fetched): {url}")
            continue
        try:
            r = run_firecrawl(["scrape", url, "--markdown"], timeout=90)
        except subprocess.TimeoutExpired:
            print(f"FAILED (timeout): {url}")
            continue
        text = r.stdout or ""
        # 失敗判定: 終了コード異常、または中身が短すぎる（JS必須ページの空壳など）
        if r.returncode != 0 or len(text.strip()) < 40:
            print(f"FAILED (rc={r.returncode}, {len(text)} chars): {url}")
            if r.stderr.strip():
                print("  " + r.stderr.strip().splitlines()[0][:160])
            continue
        fname = slugify(url, len(entries) + 1)
        (corpus_dir(args.name) / fname).write_text(text)
        entries.append({"file": fname, "url": url,
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                        "chars": len(text)})
        save_manifest(args.name, entries)
        print(f"ok ({len(text)} chars): {url} -> {fname}")
    print(f"corpus '{args.name}': {len(entries)} pages")


def cmd_map(args):
    """map: サイト内のURL一覧を urls.txt に保存する（fetch の前段）"""
    r = run_firecrawl(["map", args.url], timeout=180)
    if r.returncode != 0:
        print("map failed:", (r.stderr or r.stdout)[:300])
        return 1
    urls = []
    try:
        # 通常は JSON で返る。links の形はバージョンで揺れるので両対応
        data = json.loads(r.stdout)
        links = data.get("links") or data.get("data", {}).get("links") or []
        for item in links:
            urls.append(item if isinstance(item, str) else item.get("url", ""))
    except json.JSONDecodeError:
        # JSON でなければ、正規表現で URL らしい文字列を拾う（保険）
        urls = re.findall(r"https?://[^\s\"']+", r.stdout)
    urls = [u for u in urls if u]
    corpus_dir(args.name).mkdir(parents=True, exist_ok=True)
    (corpus_dir(args.name) / "urls.txt").write_text("\n".join(urls) + "\n")
    print(f"{len(urls)} URLs -> {corpus_dir(args.name) / 'urls.txt'}")
    return 0


def cmd_search(args):
    """search: コーパスを ripgrep で検索し、ヒット行だけを出典URL付きで返す。
    ページ全部を読まずに済ませるのが、この道具の主目的"""
    entries = load_manifest(args.name)
    if not entries:
        print(f"corpus '{args.name}' is empty or missing")
        return 1
    url_of = {e["file"]: e["url"] for e in entries}  # ファイル名 → 出典URL
    # ripgrep を JSON 出力モードで呼ぶ（結果のパースを確実にするため）
    rg = ["rg", "--json", "--no-heading", "-C", str(args.context),
          "--max-count", str(args.max_per_file)]
    if not args.regex:
        rg.append("--fixed-strings")  # 既定は正規表現ではなく文字列として検索
    if args.ignore_case:
        rg.append("-i")
    rg += [args.pattern, str(corpus_dir(args.name))]
    r = subprocess.run(rg, capture_output=True, text=True)
    hits, total_lines = {}, 0
    for line in r.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") not in ("match", "context"):
            continue
        d = ev["data"]
        fname = Path(d["path"]["text"]).name
        if fname == "manifest.json":
            continue  # 対応表自体は検索対象から外す
        text = d["lines"]["text"].rstrip("\n")
        marker = ":" if ev["type"] == "match" else "-"  # ヒット行は ':'、文脈行は '-'
        hits.setdefault(fname, []).append(f"  L{d['line_number']}{marker} {text}")
    if not hits:
        print("no hits")
        return 1
    # ファイル（=ページ）ごとに出典URLを見出しにして表示する
    for fname in sorted(hits):
        print(f"== {url_of.get(fname, fname)}")
        for line in hits[fname]:
            if total_lines >= args.max_lines:
                # 出力が長くなりすぎたら打ち切る（トークン節約のため）
                print(f"... output capped at {args.max_lines} lines")
                return 0
            print(line)
            total_lines += 1
    return 0


def cmd_list(args):
    """list: 蓄積したコーパスの一覧（ページ数と総文字数）"""
    if not CORPUS_ROOT.exists():
        print("no corpora yet")
        return 0
    for d in sorted(CORPUS_ROOT.iterdir()):
        if d.is_dir():
            entries = load_manifest(d.name)
            chars = sum(e.get("chars", 0) for e in entries)
            print(f"{d.name}: {len(entries)} pages, {chars} chars")
    return 0


def main():
    """引数定義とサブコマンドの振り分け"""
    p = argparse.ArgumentParser(prog="grepper", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="fetch URLs into a corpus")
    f.add_argument("--name", required=True)
    f.add_argument("urls", nargs="+")
    f.set_defaults(fn=cmd_fetch)

    m = sub.add_parser("map", help="list a site's URLs into urls.txt")
    m.add_argument("--name", required=True)
    m.add_argument("url")
    m.set_defaults(fn=cmd_map)

    s = sub.add_parser("search", help="search a corpus, hits labelled by URL")
    s.add_argument("--name", required=True)
    s.add_argument("pattern")
    s.add_argument("-C", "--context", type=int, default=0)
    s.add_argument("--max-per-file", type=int, default=10)
    s.add_argument("--max-lines", type=int, default=200)
    s.add_argument("--regex", action="store_true")
    s.add_argument("-i", "--ignore-case", action="store_true")
    s.set_defaults(fn=cmd_search)

    li = sub.add_parser("list", help="list corpora")
    li.set_defaults(fn=cmd_list)

    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
