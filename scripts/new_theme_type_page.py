#!/usr/bin/env python3
"""新3テーマ（原子力潜水艦・衆院比例定数削減・防衛費の財源）のページを、既存テーマの「型」（docs/site-type.css）の並びに組み直す。

入力は、各テーマの生成器が作る公開用のページ（SEO・授業用の節まで入ったもの）。出力は、同じ数字・同じ文・同じ投票を、型の順に並べ直したページ。
並び: パンくず → 問い＋短い結論（状態の札・出典・確認日）→ 論点ごとの分かれ方 → 投票 → いま分かっていること → 論点（件数と立場の内訳）→ 調査方法 → 授業用 → 次に読む。

守るもの（変えない）: 数字・分類・論点名・投票ID（data-fv-topic）と選択肢・投票スクリプト・本文の事実・SEOのタイトルと説明・H1の文字・
GA/AdSenseのタグ・授業用の節・「その他」の扱い。2026-12-30 新設。設定は configs/new-theme-type.json。
手でHTMLを書き換えない。生成器（build_*_page.py / refresh_adapters/additional.py）の最後で to_type_page() を呼ぶ。
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

try:
    from . import type_page_lib as L
except ImportError:  # scripts/ を import 経路に入れて直接動かすとき
    import type_page_lib as L  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parents[1]
E, T = L.E, L.T
MARK = '<meta name="new-theme-type" content="type-v1"/>'
CSS_NAME = "new-theme-type.css"
CLS = ["c-yes", "c-no", "c-yes2", "c-mid"]


def _config(root: Path) -> dict:
    return json.loads((Path(root) / "configs/new-theme-type.json").read_text(encoding="utf-8"))


def stance_issue_counts(root: Path, theme: str, rows: list | None = None) -> tuple[list[dict], list[dict]]:
    """(立場の一覧, 論点の一覧)。rows があれば分類済みの行から、無ければ公開データ（docs/data/themes）から読む。
    論点: {id,label,kind,counts:[立場ごと],count}。立場: {id,label}。"""
    root = Path(root)
    if rows is None:
        pub = json.loads((root / "docs/data/themes" / f"{theme}.json").read_text(encoding="utf-8"))
        stances = [{"id": x["id"], "label": x["label"]} for x in pub["issues"][0]["stances"]]
        issues = [{"id": i["id"], "label": i["label"], "kind": i["kind"], "counts": [s["count"] for s in i["stances"]], "count": i["count"]}
                  for i in pub["issues"]]
        return stances, issues
    tax = json.loads((root / "configs/public-data-taxonomy.json").read_text(encoding="utf-8"))["themes"][theme]
    stances = [{"id": v["id"], "label": k} for k, v in tax["stances"].items()]
    pair = collections.Counter((r["classification"]["issue"], r["classification"]["stance"]) for r in rows
                               if r["classification"].get("relevant") and r["classification"].get("opinion"))
    issues = []
    for label, v in tax["issues"].items():
        counts = [pair[(label, s["label"])] for s in stances]
        issues.append({"id": v["id"], "label": label, "kind": v["kind"], "counts": counts, "count": sum(counts)})
    return stances, issues


def _between(page: str, start: str, end: str) -> str:
    a, b = page.find(start), page.find(end)
    if a < 0 or b < a:
        raise ValueError(f"型のページ: {start} の区間が見つかりません")
    return page[a:b + len(end)]


def _section(s, heading_part: str):
    for sec in s.select("section"):
        h = sec.select_one("h2")
        if h is not None and heading_part in T(h):
            return sec
    raise ValueError(f"型のページ: 見出し「{heading_part}」の節がありません")


def to_type_page(page: str, theme: str, root: Path = ROOT, rows: list | None = None) -> str:
    root = Path(root)
    if MARK in page:
        return page
    cfg_all = _config(root)
    cfg = cfg_all["themes"][theme]
    few = cfg_all["few"]
    s = BeautifulSoup(page, "html.parser")
    L.init(page, root, theme)

    # ---------------- 数字（行と公開データから。ページの数字と合うことを確かめる） ----------------
    stances, issues = stance_issue_counts(root, theme, rows)
    n_st = len(stances)
    if n_st != 4 or len(cfg["stance_short"]) != n_st:
        raise ValueError("型のページ: 立場の数が4ではありません")
    legend = s.select(".legend > div")
    if len(legend) != n_st:
        raise ValueError("型のページ: 冒頭の凡例の数が合いません")
    cls = [d["class"][0] for d in legend]
    total = [sum(i["counts"][k] for i in issues) for k in range(n_st)]
    opinions = sum(total)
    for k, d in enumerate(legend):
        if int(re.search(r"(\d+)件", T(d.select_one("small")))[1]) != total[k]:
            raise ValueError(f"型のページ: 凡例の件数が公開データと違います {stances[k]['label']}")
    if sum(i["count"] for i in issues) != opinions:
        raise ValueError("型のページ: 論点の合計が意見数と合いません")
    ic = {a["id"]: a for a in s.select("ul.issues article.ic")}
    if set(ic) != {f"issue-{i['id']}" for i in issues}:
        raise ValueError("型のページ: 論点の一覧が公開データと違います")
    for i in issues:
        n = int(re.search(r"(\d+)件", T(ic[f"issue-{i['id']}"].select_one(".explainer-count")))[1])
        if n != i["count"]:
            raise ValueError(f"型のページ: 論点の件数が公開データと違います {i['id']}")

    cond = _between(page, "<!-- RESEARCH_CONDITIONS_START -->", "<!-- RESEARCH_CONDITIONS_END -->")
    m = re.search(r"公開投稿(\d+)件。取得期間: (\d{4}-\d{2}-\d{2})", cond)
    if not m:
        raise ValueError("型のページ: 調査条件から収集件数・日付を読めません")
    collected, jstart = int(m[1]), L.jmd(m[2])

    # ---------------- 結論 ----------------
    q = s.select_one("section.q")
    h1 = q.select_one("h1")
    h1_html = "".join(str(c) for c in h1.contents).replace("<br/>", "").replace("<br>", "")
    fact, note = T(q.select_one("p.answer")), T(q.select_one("p.note"))
    ctx = _section(s, "いま分かっていること")
    card0 = ctx.select_one(".card")
    a0 = card0.select_one(".note a")
    checked = re.search(r"確認日 (\d{4})年(\d+)月(\d+)日", T(card0.select_one(".note")))
    if a0 is None or checked is None:
        raise ValueError("型のページ: 一次資料の出典・確認日を読めません")
    who = f'出典：<a href="{E(a0["href"])}">{E(T(a0))}</a>（{int(checked[2])}月{int(checked[3])}日確認）'
    desc = s.select_one('meta[name="description"]')["content"]
    chip_cls = "enacted pending" if cfg["chip_pending"] else "enacted"
    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="./#topics">{E(cfg["category"])}</a> › {E(cfg["short"])}</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}</h1><p class="lead" id="lead">{E(desc)}</p>'
        f'<p class="answer" id="answer"><b class="{chip_cls}">{E(cfg["chip"])}</b>{E(fact)}<span class="who">{who}</span></p>'
        f'<p class="note">{E(note)}</p></section>\n')

    # ---------------- 分かれ方 ----------------
    def order(i):  # 件数の多い順、「その他」は最後
        return (i["kind"] == "other", -i["count"])

    short = cfg["stance_short"]
    names = [x["label"] for x in stances]

    def row(i):
        r = L.split_row(i["label"], i["count"], i["counts"], names, short, cls, href=f'#issue-{i["id"]}', minpct=40)
        if i["count"] < few:
            r = re.sub(r"<em>.*?</em>", "", r)
            r = r.replace(f'{i["count"]:,}件</small>', f'{i["count"]:,}件・割合なし</small>', 1)
        return r

    rows_html = L.split_row("全体", opinions, total, names, short, cls, total_row=True, minpct=40) + "".join(row(i) for i in sorted(issues, key=order))
    legend_html = "".join(f'<li><i class="{cls[k]}"></i>{E(names[k])}</li>' for k in range(n_st))
    stats_note = T(s.select_one("section.stats p.note"))
    few_names = [i["label"] for i in sorted(issues, key=order) if i["count"] < few]
    split = (f'<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>論点ごとに、割れ方が違う</h2>'
             f'<p class="note">{E(stats_note)}</p><ul class="legend4">{legend_html}</ul><ul class="stack">{rows_html}</ul>'
             f'<p class="note src-line">意見{opinions}件・収集{collected}件・{jstart}に収集　<a href="#method">調査方法 ›</a></p></section>\n')

    # ---------------- 投票（送信内容・投票ID・選択肢は入力のまま） ----------------
    vote_el = s.select_one(".fv-vote")
    share = s.select_one("a#share-x")
    redo = next((sc.string for sc in s.select("script") if sc.string and "vote-redo-btn" in sc.string), None)
    if vote_el is None or share is None or redo is None or s.select_one("#vote-redo-btn") is None:
        raise ValueError("型のページ: 投票の部品が見つかりません")
    vote = ('<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + str(vote_el)
            + f'<p class="after" id="vote-section"><a class="btn" id="share-x" rel="noopener" target="_blank" href="{E(share["href"])}">𝕏 でシェア</a>'
            '<button class="btn" type="button" id="vote-redo-btn">投票をやり直す</button></p></section>\n')

    # ---------------- 論点（件数・立場の内訳。ids と class は件数の同期・授業用リンクが探す） ----------------
    def issue_li(i):
        a = ic[f"issue-{i['id']}"]
        label = T(a.select_one(".explainer-card-title").find(string=True, recursive=False) or a.select_one(".explainer-card-title"))
        cnt = a.select_one(".explainer-count")
        parts = "・".join(f"{names[k]}{i['counts'][k]}件" for k in range(n_st) if i["counts"][k])
        return (f'<li><article class="ic" id="{E(a["id"])}"><p class="explainer-card-title">{E(label)}'
                f'<span class="explainer-count" id="{E(cnt["id"])}">{i["count"]}件</span></p>'
                f'<p class="note">{E(parts) if parts else "立場の内訳なし"}</p></article></li>')

    issues_note = next((T(p) for p in s.select("#figure > p.note")), "")
    few_names = [i["label"] for i in sorted(issues, key=order) if i["count"] < few]
    inner = (f'<ul class="issues">{"".join(issue_li(i) for i in sorted(issues, key=order))}</ul>'
             + (f'<p class="note">{E(issues_note)}</p>' if issues_note else "")
             + (f'<p class="note">{"・".join(E(n) for n in few_names)}は、分類した投稿が{few}件に満たないので、割合を出していません。</p>' if few_names else ""))
    issues_sec = ('<section class="sec" id="issues"><h2><small>SNSで話されたこと</small>どんな論点がある？</h2>'
                  + L.fold("issues-list", "論点ごとの件数と立場の内訳を見る", f"{len(issues)}の論点（件数の多い順、「その他」は最後）", inner) + "</section>\n")
    counts_fold = ""

    # ---------------- いま分かっていること・調査方法 ----------------
    context = ('<section class="sec" id="context"><h2><small>制度と調査</small>いま分かっていること</h2>'
               + str(ctx.select_one(".cards")) + "</section>\n")
    method_sec = _section(s, "数字を見るときの注意")
    paras = "".join(f"<p>{''.join(str(c) for c in p.contents)}</p>" for p in method_sec.select("p"))
    trust = _between(page, "<!-- ARTICLE_TRUST_START -->", "<!-- ARTICLE_TRUST_END -->")
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>数字を見るときの注意</h2>' + cond.replace('<p class="research-conditions note">', '<p class="note">')
              + f'<section class="stats" id="caution" aria-label="この数え方で言えること">{paras}</section>' + trust + "</section>\n")
    classroom = _between(page, "<!-- CLASSROOM_START -->", "<!-- CLASSROOM_END -->") + "\n"
    from scripts.new_theme_claims import render as render_claims
    claims = render_claims(root, theme)
    reading_cfg = json.loads((root / "configs/new-theme-reading.json").read_text(encoding="utf-8"))[theme]
    reading = '<section class="sec" id="reading"><h2><small>読み方</small>論点と数字をどう見る？</h2>' + "".join('<article class="card"><h3>' + E(h) + '</h3>' + "".join("<p>" + E(p) + "</p>" for p in paragraphs) + "</article>" for h, *paragraphs in reading_cfg) + "</section>\n"

    # ---------------- 次に読む ----------------
    idx = L.index_soup()
    nexts = ""
    for page_rel in cfg["related"]:
        L.check_indexable(page_rel)
        entry = idx.select_one(f'#entries a[href="{page_rel}"]')
        if entry is None:
            raise ValueError(f"型のページ: トップの疑問一覧に無いテーマです {page_rel}")
        nexts += f'<a class="card related-card" data-related-theme href="{page_rel}"><h3>{E(T(entry.select_one("h3")))}</h3></a>'
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    nxt = ('<section class="sec" id="next"><h2><small>次に読む</small>' + E(cfg["next_heading"]) + '</h2>'
           f'<div id="related-topics"><h3 class="sub-h">ほかのテーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p></section>\n')

    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("context", "分かっていること"), ("issues", "論点"), ("method", "調査方法"), ("next", "次に読む")])
    main_inner = (first + '<div class="fold1">\n' + split + vote + "</div>\n" + rail + '<div class="col">\n'
                  + context + issues_sec + counts_fold + reading + claims + classroom + method + nxt + "</div>\n")

    # ---------------- head・ヘッダー・フッター ----------------
    head = re.search(r"<head>(.*?)</head>", page, re.S)[1]
    for name in ("topic-modern.css", "site-type.css", "site-tokens.css", "site-header-footer.css"):
        head = re.sub(r'<link\b[^>]*href="' + re.escape(name) + r'[^"]*"[^>]*>\s*', "", head)
    head = re.sub(r"<style>(?:(?!</style>).)*</style>\s*", lambda m: m.group(0) if "issue-count" in m.group(0) else "", head, flags=re.S)
    head = head.replace("</head>", "")
    head += ('<link rel="stylesheet" href="site-tokens.css?v=3"><link rel="stylesheet" href="site-header-footer.css">'
             '<link rel="stylesheet" href="site-type.css?v=1">' f'<link rel="stylesheet" href="{CSS_NAME}?v=1">')
    head = L.close_void_tags(MARK + "\n" + head)
    donor = BeautifulSoup((root / "docs/rental-restoration-reaction-map.html").read_text(encoding="utf-8"), "html.parser")
    header, footer = str(donor.select_one("body > header")), str(donor.select_one("body > footer"))
    body = (f'<body class="new-theme-type">\n{header}\n<div class="st st-page">\n<main class="wrap wide" id="top">\n{main_inner}</main>\n</div>\n{footer}\n'
            f"<script>{redo}</script>\n<script>document.addEventListener('click',function(e){{var a=e.target.closest('a[data-related-theme]');if(a&&typeof window.gtag==='function')window.gtag('event','related_theme_click',{{link_url:a.href}});}});</script>\n<script src=\"share-x-btn.js\"></script>\n")
    return f'<!doctype html>\n<html lang="ja" class="st-root">\n<head>{head}</head>\n{body}</body>\n</html>\n'


def main() -> int:
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--theme", required=True)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    out = to_type_page(a.input.read_text(encoding="utf-8"), a.theme)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(out, encoding="utf-8")
    print("生成:", a.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
