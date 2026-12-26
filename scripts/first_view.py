#!/usr/bin/env python3
"""テーマページとトップの「最初の1画面」（問い→結論の図→SNSの割合→投票→両側の理由→次に読む）を作る。

各テーマの新デザイン生成器（scripts/build_*_redesign*.py の build）が、書き出す直前に apply() を呼ぶ。
手書きの文言は configs/first-view.json。件数と割合は公開JSON、理由の件数は組み上がったページの読書面
（立場の内訳が無い皇室典範と辺野古は data/*_reread-stances.json）から数える。
理由の一番多い区分が設定と違う、合計が合わない、のいずれかで生成が止まる。図の根拠にした設定が変わったときは、
図と状況の行を外して生成し、tests/test_first_view.py が落ちて知らせる。

旧冒頭（切り替え表示・編集部名と更新日・出典リンク）と h1 はそのまま下に残す。
データ更新を伴わない単独の掛け直し: python3 scripts/first_view.py [--check]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/first-view.json")
ASSETS = Path("scripts/first_view_assets")
START, END = "<!-- FIRST_VIEW_START -->", "<!-- FIRST_VIEW_END -->"
HEAD_START, HEAD_END = "<!-- FIRST_VIEW_HEAD_START -->", "<!-- FIRST_VIEW_HEAD_END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.S)
HEAD_RE = re.compile(re.escape(HEAD_START) + r".*?" + re.escape(HEAD_END) + r"\n?", re.S)
CRUMB_RE = re.compile(r'<nav\b[^>]*class="theme-breadcrumb"[^>]*>.*?</nav>\n?', re.S)
COLORS = {"yes": "var(--fv-yes)", "cond": "var(--fv-yes2)", "no": "var(--fv-no)", "mid": "var(--fv-mid)",
          "other": "var(--fv-other)", "unclear": "var(--fv-unclear)"}


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def load(root: Path) -> dict:
    return json.loads((Path(root) / CONFIG).read_text(encoding="utf-8"))


def page_path(theme: str) -> str:
    return f"{theme}-reaction-map.html"


def jp(iso: str) -> str:
    _, month, day = iso.split("-")
    return f"{int(month)}月{int(day)}日"


def md(iso: str) -> str:
    _, month, day = iso.split("-")
    return f"{int(month)}/{int(day)}"


def _lookup(node, dotted: str):
    for key in dotted.split("."):
        node = node[int(key)] if isinstance(node, list) else node[key]
    return node


def fact_mismatches(root: Path, entry: dict) -> list[str]:
    """図と状況の文の根拠にした設定が、確かめた時点の値から変わっていないか。"""
    found = []
    for path, dotted, expected in entry.get("require", []):
        actual = _lookup(json.loads((Path(root) / path).read_text(encoding="utf-8")), dotted)
        if actual != expected:
            found.append(f"{path} の {dotted} が {expected!r} から {actual!r} に変わりました")
    return found


def public_data(root: Path, theme: str) -> dict:
    return json.loads((root / "docs" / "data" / "themes" / f"{theme}.json").read_text(encoding="utf-8"))


def stance_totals(theme: str, entry: dict, public: dict) -> list[dict]:
    totals: Counter = Counter()
    for issue in public["issues"]:
        for s in issue["stances"]:
            totals[s["label"]] += int(s["count"])
    wanted = [s["label_in_data"] for s in entry["stances"]]
    if set(totals) - set(wanted):
        raise SystemExit(f"最初の1画面（{theme}）: 公開データに設定の無い立場があります: {set(totals) - set(wanted)}")
    n = int(public["opinion_count"])
    if sum(totals.values()) != n:
        raise SystemExit(f"最初の1画面（{theme}）: 立場の合計 {sum(totals.values())} が意見数 {n} と違います")
    return [{**s, "count": totals[s["label_in_data"]], "share": totals[s["label_in_data"]] * 100 / n}
            for s in entry["stances"]]


# ---- 理由の件数 ---------------------------------------------------------------

def reason_rows(root: Path, theme: str, page: str) -> list[dict]:
    """(論点ID, 理由の見出し, 立場の表示名 → 件数)。"""
    table_path = root / "data" / f"{theme}_reread-stances.json"
    soup = BeautifulSoup(page, "html.parser")
    rows = []
    for section in soup.select(f'[id^="issue-{theme}-"]'):
        issue = section["id"][len(f"issue-{theme}-"):]
        for article in section.select("article.fr-reason-detail, article.kr-reason-detail"):
            bar = article.select_one(".fr-reason-stance span[aria-label], .kr-reason-stance span[aria-label]")
            counts = {}
            if bar:
                counts = {name: int(n.replace(",", "")) for name, n in
                          re.findall(r"([^、]+?) ([\d,]+)件", bar["aria-label"])}
            rows.append({"issue": issue, "code": article["data-reason"], "name": article.h5.get_text(strip=True),
                         "stances": counts})
        # 型（site-type.css）の並びに組み直したページ：理由の行は details.rs、立場の内訳は「立場の内訳：減税推進533・反対・慎重9…」の文
        for row in section.select("details.rs[data-reason]"):
            note = row.select_one("p.note")
            text = note.get_text(strip=True).replace("立場の内訳：", "", 1) if note else ""
            counts = {name: int(n.replace(",", "")) for name, n in re.findall(r"(\D+?)([\d,]+)(?:・|$)", text)}
            rows.append({"issue": issue, "code": row["data-reason"], "name": row.select_one("summary span").get_text(strip=True),
                         "stances": counts})
    if not rows:
        raise SystemExit(f"最初の1画面（{theme}）: 読書面の理由区分が見つかりません")
    if any(r["stances"] for r in rows) or not table_path.exists():
        return rows
    return _rows_with_table(root, theme, rows, table_path)


def _rows_with_table(root: Path, theme: str, rows: list[dict], table_path: Path) -> list[dict]:
    """読書面に立場の内訳が無いテーマ。再読明細（理由区分）と立場の対応表を突き合わせて数える。"""
    table = json.loads(table_path.read_text(encoding="utf-8"))["stances"]
    reread = json.loads((root / "data" / f"{theme}_issues-reread.json").read_text(encoding="utf-8"))
    public = public_data(root, theme)
    labels = {i["id"][len(theme) + 1:]: i["label"] for i in public["issues"]}
    counter: dict = {}
    for item in reread["items"]:
        if item["post_key"] not in table:
            raise SystemExit(f"最初の1画面（{theme}）: 立場の対応表が古いです。"
                             f"scripts/{theme.split('-')[0]}_reread_stances.py を実行し直してください")
        counter.setdefault((item["main_issue"], item["bucket"]), Counter())[table[item["post_key"]]] += 1
    for row in rows:
        row["stances"] = dict(counter.get((labels[row["issue"]], row["code"]), {}))
    return rows


def pick_reason(theme: str, rows: list[dict], reasons: dict, side: dict) -> int:
    totals: Counter = Counter()
    for row in rows:
        if reasons["issue"] and row["issue"] != reasons["issue"]:
            continue
        if row["name"] in reasons["exclude"] or row["name"].startswith("その他"):
            continue
        totals[row["name"]] += row["stances"].get(side["stance"], 0)
    if not totals:
        raise SystemExit(f"最初の1画面（{theme}）: 論点 {reasons['issue']} に理由区分がありません")
    top = max(totals.values())
    if top <= 0 or totals[side["expect_reason"]] != top:
        found = totals.most_common(3)
        raise SystemExit(f"最初の1画面（{theme}・{side['tag']}）: 一番多い理由が設定の「{side['expect_reason']}」と"
                         f"違います（いまの上位: {found}）。本文を確かめて configs/first-view.json を直してください。")
    return top


# ---- 組み立て -----------------------------------------------------------------

def render_figure(figure: dict) -> str:
    note = f'<p class="fv-note">{esc(figure["note"])}</p>'
    if figure["type"] == "sentence":
        return f'<p class="fv-fact">{esc(figure["text"])}</p>{note}'
    steps = figure["steps"]
    cls = "fv-steps" if figure["type"] == "steps" else "fv-steps fv-flow"
    bars = "".join('<div class="fv-step{}"><b>{}</b></div>'.format(
        (" fv-dashed" if s.get("dashed") else "") + (" fv-hl" if s.get("highlight") else ""), esc(s["big"]))
        for s in steps)
    whens = "".join(f"<span>{esc(s['label'])}</span>" for s in steps)
    return (f'<div role="img" aria-label="{esc(figure["aria"])}" style="--fv-n:{len(steps)}">'
            f'<div class="{cls}">{bars}</div><div class="fv-when">{whens}</div></div>{note}')


def render(root: Path, theme: str, page: str, top: bool = False) -> str:
    """最初の1画面の HTML。top=True はトップページ用（疑問の切り替えと、テーマへの導線）。"""
    root = Path(root)
    cfg = load(root)
    entry = cfg["themes"][theme]
    stale = fact_mismatches(root, entry)
    if stale:
        # 段階が進んだのに前の図と状況を出さない。ページの生成は続け、図だけ外す（検査 test_first_view が知らせる）
        entry = {**entry, "status": None, "figure": {
            "type": "sentence", "text": "制度の状況が変わりました。いまの内容は、下の説明と出典で確かめてください。", "note": ""}}
    public = public_data(root, theme)
    stances = stance_totals(theme, entry, public)
    reasons = entry["reasons"]
    rows = reason_rows(root, theme, page)
    cards = []
    for side in reasons["sides"]:
        n = pick_reason(theme, rows, reasons, side)
        cards.append(f'<article class="fv-reason" data-fv-side="{side["key"]}" style="--c:{COLORS[side["key"]]}">'
                     f'<small>{esc(side["tag"])}の{n:,}件</small><strong>{esc(side["head"])}</strong>'
                     f'<p>{esc(side["text"])}</p><span class="fv-opp">あなたと反対側</span></article>')
    issue_total = ""
    if reasons["issue"]:
        issue_total = next(f'{int(i["count"]):,}' for i in public["issues"]
                           if i["id"] == f"{theme}-{reasons['issue']}")
    status = entry["status"]
    status_html = ""
    if status:
        badge_cls = ' class="fv-dashed"' if status.get("dashed") else ""
        source = status.get("source")
        link = (f' <a href="{esc(source["url"])}" target="_blank" rel="noopener noreferrer">{esc(source["label"])}</a>'
                if source else "")
        status_html = (f'<p class="fv-status"><b{badge_cls}>{esc(status["badge"])}</b>{esc(status["text"])}'
                       f'（{jp(status["checked_on"])}確認）{link}</p>')
    period = public["collection_period"]
    # 収集が1日だけのテーマ（投稿日を記録していない新テーマ）は「12/12〜12/12」と書かず、集めた日だけを書く
    span = (f"{md(period['start'])}に収集" if period["end"] in (None, period["start"])
            else f"{md(period['start'])}〜{md(period['end'])}")
    note = entry.get("ratio_note")
    ratio_note = (note["text"] if note and (period["end"] or period["start"]) < note["collected_before"] else "")
    bar = "".join(f'<i style="width:{s["share"]:.1f}%;background:{COLORS[s["color"]]}"></i>' for s in stances)
    legend = "".join(f'<span style="--c:{COLORS[s["color"]]}">{esc(s["label"])}<b>{s["share"]:.1f}%</b></span>'
                     for s in stances)
    buttons = "".join(
        f'<button type="button" data-fv-choice="{i}" data-fv-against="{" ".join(v["against"])}" aria-pressed="false">'
        + "<br/>".join(esc(x) for x in v["label"]) + "</button>"
        for i, v in enumerate(entry["vote"]))
    vote_topic = f"{theme}-stance-v1"
    if top:
        chips = "".join(
            '<a href="{}"{}>{}</a>'.format(page_path(t), ' aria-current="true"' if t == theme else "",
                                         esc(cfg["themes"][t]["chip"]))
            for t in cfg["chips"])
        chips = f'<nav class="fv-chips" aria-label="疑問を選ぶ">{chips}</nav>'
        more = f'<a class="fv-more" href="{page_path(theme)}">{esc(entry["short"])}の理由をもっと読む →</a>'
    else:
        chips = ""
        more = '<a class="fv-more" href="#fv-related">次の疑問へ進む ↓</a>'
    return f"""<section class="fv{' fv-top' if top else ''}" id="first-view" aria-labelledby="fv-question" data-fv-theme="{theme}">
{chips}<div class="fv-first"><div>
<p class="fv-q" id="fv-question" role="heading" aria-level="2">{entry["question"]}</p>
{status_html}
{render_figure(entry["figure"])}
<div class="fv-ratio"><h2>SNSの声は、どう分かれた？</h2>
<div class="fv-bar" aria-hidden="true">{bar}</div>
<div class="fv-legend">{legend}</div>
<p class="fv-note">公開投稿の意見{int(public["opinion_count"]):,}件（{span}）。世論調査ではありません。{esc(ratio_note)}</p></div>
</div><div>
<div class="fv-vote" data-fv-topic="{vote_topic}"><h2 id="fv-vote-title">あなたの考えに近いのは？</h2>
<div class="fv-choices" role="group" aria-labelledby="fv-vote-title" style="--fv-n:{len(entry["vote"])}">{buttons}</div>
<p class="fv-msg" aria-live="polite">押すと回答を送信します（重複防止のため接続元情報を変換して保存）。</p></div>
<div class="fv-reasons"><h2>{esc(reasons["title"])}</h2>
<div class="fv-pair">{"".join(cards)}</div>
<p class="fv-note">{esc(reasons["note"].format(issue_total=issue_total))}</p></div>
{more}
</div></div>
</section>"""


def render_around(root: Path, theme: str, recent: list[dict] | None = None) -> str:
    """関連テーマ・疑問から探す・最近の動き。recent を渡すとその一覧を直接書き、無ければ画面側が読み込む。"""
    root = Path(root)
    cfg = load(root)
    top = json.loads((root / "configs" / "top-page.json").read_text(encoding="utf-8"))
    related = "".join(f'<li><a href="{page_path(t)}">{esc(cfg["themes"][t]["short"])}</a></li>'
                      for t in cfg["themes"][theme]["related"])
    picks = [e for e in top["entries"] if e["theme_id"] != theme][:3]
    questions = "".join(f'<li><a href="{page_path(e["theme_id"])}">{esc(e["question"])}</a></li>' for e in picks)
    if recent is None:
        items = '<li><a href="index.html#topics">テーマ一覧と更新日を見る</a></li>'
        attr = ' data-fv-recent'
    else:
        items = "".join(f'<li><a href="{r["href"]}">{esc(r["title"])}<small>{esc(r["note"])}</small></a></li>'
                        for r in recent)
        attr = ""
    return f"""<div class="fv-around">
<section id="fv-related"><h2>関連テーマ</h2><ul>{related}</ul></section>
<section id="fv-questions"><h2>疑問から探す</h2><ul>{questions}</ul></section>
<section id="fv-recent"><h2>最近動きのあったテーマ</h2><ul{attr}>{items}</ul></section>
</div>
<nav class="fv-tabs" aria-label="次に読む"><a href="#fv-related">関連テーマ</a><a href="#fv-questions">疑問から探す</a><a href="#fv-recent">最近の動き</a></nav>"""


def recent_items(root: Path, themes: dict, limit: int = 3) -> list[dict]:
    """直近にデータを足したテーマ。THEMES.yaml の updated_at と collect_delta。"""
    cfg = load(root)
    rows = [(str(v["updated_at"]), t, v) for t, v in themes.items()
            if t in cfg["themes"] and v.get("updated_at") and v.get("collect_delta")]
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [{"href": page_path(t), "title": cfg["themes"][t]["short"],
             "note": f"{md(day)}に{int(v['collect_delta']):,}件追加"} for day, t, v in rows[:limit]]


def verified_selectors(source: str, root: Path, theme: str) -> dict[str, str]:
    """verify_number_provenance 用。最初の1画面が公開データからの作り直しと一致したときだけ確認済みにする。"""
    match = BLOCK_RE.search(source)
    if not match or theme not in load(root)["themes"]:
        return {}
    if apply(source, theme, Path(root)) != source:
        raise ValueError(f"{theme}: 最初の1画面が、公開データから作り直した結果と一致しません")
    return {"#first-view": "公開データから最初の1画面を作り直して一致を確認した件数"}


def head_block(page: str) -> str:
    """CSS と JS。投票の部品が元のページに無ければ足す。"""
    tags = ['<link rel="stylesheet" href="first-view.css?v=1">']
    for name in ("vote-config.js", "vote-store.js"):
        if f'src="{name}' not in HEAD_RE.sub("", page):
            tags.append(f'<script defer src="{name}"></script>')
    tags.append('<script defer src="first-view.js?v=1"></script>')
    return HEAD_START + "\n" + "\n".join(tags) + "\n" + HEAD_END + "\n"


# 型（docs/site-type.css）に組み直したページの印。<meta name="◯◯-type" content="type-v1"> は、組み直す部品（scripts/*_type_page.py）が付ける
TYPE_MARKERS = ('content="type-v1"',)


def apply(page: str, theme: str, root: Path = ROOT) -> str:
    """テーマページの本文の先頭に最初の1画面を入れる。何度掛けても同じ結果。"""
    if any(m in page for m in TYPE_MARKERS):  # 型（site-type.css）の並びに組み直したページは、型の側が最初の1画面を持つ
        return page
    page = HEAD_RE.sub("", BLOCK_RE.sub("", page))
    crumb = CRUMB_RE.search(page)
    if crumb:
        page = page[:crumb.start()] + page[crumb.end():]
    block = START + "\n" + render(Path(root), theme, page) + "\n" + render_around(Path(root), theme) + "\n" + END + "\n"
    if crumb:
        block += crumb[0] if crumb[0].endswith("\n") else crumb[0] + "\n"
    main = re.search(r"<main\b[^>]*>\n?", page)
    if not main or "</head>" not in page:
        raise SystemExit(f"最初の1画面（{theme}）: <main> か </head> がありません")
    page = page[:main.end()] + block + page[main.end():]
    return page.replace("</head>", head_block(page) + "</head>", 1)


def sync_assets(root: Path = ROOT) -> None:
    for name in ("first-view.css", "first-view.js"):
        shutil.copyfile(Path(root) / ASSETS / name, Path(root) / "docs" / name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = []
    for theme in load(ROOT)["themes"]:
        path = ROOT / "docs" / page_path(theme)
        old = path.read_text(encoding="utf-8")
        new = apply(old, theme, ROOT)
        if new != old:
            stale.append(path.name)
            if not args.check:
                path.write_text(new, encoding="utf-8")
    if not args.check:
        sync_assets(ROOT)
    print(("古い: " if args.check else "書き直し: ") + (", ".join(stale) or "なし"))
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
