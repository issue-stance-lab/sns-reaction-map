#!/usr/bin/env python3
"""高齢者免許返納ページを「型」（docs/site-type.css）の並びに組み直す。

build_elderly_redesign.py が作った新デザインのページ（冒頭・山なみ・6論点の読書面・背景・潮目・投票・作り方）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 制度の説明 → 論点ごとの理由 → 資料との照合 → 推移 →
調査方法 → 次の疑問。同じ内容は1回だけ出す。外したもの・まとめたものは
`調査/2026-12-17_免許返納の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

型のCSS（docs/site-type.css）は、このページだけが読む。他のテーマ・トップ・記事は読まない。
"""
from __future__ import annotations

import copy
import html
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup, Comment

TOPIC = "elderly-license-revocation"
PAGE_NAME = "elderly-license-revocation-reaction-map.html"
OPENING = "configs/elderly-license-revocation-opening.json"
CSS_VERSION = "1"
ST = ["義務化賛成", "条件付き賛成", "義務化反対", "中立・情報"]
SHORT = ["賛成", "条件付き", "反対", "中立・情報"]
CLS = ["c-yes", "c-yes2", "c-no", "c-mid"]
ROWNAME = {"safety": "事故防止", "mobility-rights": "地方の足", "assessment": "適性検査",
           "alternative-transport": "代替交通", "voluntary-return": "返納支援", "other": "その他"}
IMG = {"safety": "gizuka-v2", "mobility-rights": "chiho-v2", "assessment": "tekisei-v2",
       "alternative-transport": "infra-v2", "voluntary-return": "jishu-v2", "other": "sonota-v2"}
# 次の疑問に出す関連テーマ（実在する公開ページだけ。noindex・移転ページは作成時に止める）。記事は入力のページの「記事で詳しく読む」から読む
RELATED = ["bike-blue-ticket-reaction-map.html", "bukatsu-chiiki-reaction-map.html",
           "constitutional-amendment-reaction-map.html"]
# 旧アンカーの行き先のうち、型の並びで置き場所が変わったもの
ALIAS_REMAP = {"elderly-open": "first-view", "elo-count": "split"}
ALIAS_ADD = {"bg-faq": "elo-faq", "findings": "check", "theme-articles": "next", "detail-data": "method",
             "elderly-license-revocation-background": "system", "elderly-license-revocation-tide-widget": "trend"}


def E(x) -> str:
    return html.escape(str(x), quote=True)


def T(e) -> str:
    if e is None:
        return ""
    return re.sub(r"(?<=[^\x00-\x7f]) (?=[^\x00-\x7f])", "", re.sub(r"\s+", " ", e.get_text(" ", strip=True)))


def one(root, selector: str):
    e = root.select_one(selector)
    if e is None:
        raise ValueError(f"型のページ: 入力に {selector} が見つかりません")
    return e


def fix(el, keep_buttons: bool = False):
    """入力の部品を複製し、動く部分・内部の目印・飾りの指定だけを外す。文・リンクは変えない。"""
    el = copy.copy(el)
    for x in el.select("script,style" if keep_buttons else "script,style,button"):
        x.decompose()
    for x in el.find_all(string=lambda t: isinstance(t, Comment)):
        x.extract()
    for x in el.select("[style]"):
        del x["style"]
    return el


def inner(el) -> str:
    return "".join(str(c) for c in fix(el).children)


def fold(ident: str, title: str, sub: str, body: str, cls: str = "", attrs: str = "") -> str:
    i = f' id="{ident}"' if ident else ""
    return (f'<details class="fold {cls}"{i}{attrs}><summary><span>{title}' + (f"<small>{sub}</small>" if sub else "")
            + f'</span></summary><div class="body">{body}</div></details>')


# ---------------- 山なみ用のCSS（旧ページの production.css から、山なみの部分だけを取り出す） ----------------
def _top_level_blocks(css: str):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    depth, start, out = 0, 0, []
    for i, ch in enumerate(css):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append(css[start:i + 1].strip())
                start = i + 1
    return out


def _is_planet_selector(sel: str) -> bool:
    return any(k in sel for k in ("#planet-block", ".cap-planet", ".cap-research"))


def planet_css(root: Path) -> str:
    base = Path(root) / "scripts" / "elderly_redesign"
    production = (base / "production.css").read_text(encoding="utf-8")
    opening = (base / "opening.css").read_text(encoding="utf-8")
    kept = []
    for block in _top_level_blocks(production):
        head, _, body = block.partition("{")
        if head.strip().startswith("@media"):
            inner_rules = [r for r in _top_level_blocks(body.rsplit("}", 1)[0]) if _is_planet_selector(r.partition("{")[0])]
            if inner_rules:
                kept.append(head.strip() + "{" + "".join(inner_rules) + "}")
        elif _is_planet_selector(head):
            kept.append(block)
    css = "".join(kept)
    names = sorted(set(re.findall(r"var\((--[\w-]+)", css)))
    defs = {}
    for source in (opening, production):
        for block in _top_level_blocks(source):
            head, _, body = block.partition("{")
            if head.strip() in (":root", "body.elderly-layout"):
                for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", body):
                    defs[k] = v.strip()
    need, todo = [], list(names)
    while todo:  # 変数が別の変数を指しているときは、その先も持ってくる
        n = todo.pop(0)
        if n in defs and n not in need:
            need.append(n)
            todo += re.findall(r"var\((--[\w-]+)", defs[n])
    local = "".join(f"{n}:{defs[n]};" for n in sorted(need))
    return f".legacy-planet{{{local}}}" + css


# ---------------- 本体 ----------------
def render(page: str, root: Path, mode: str = "release") -> str:
    root = Path(root)
    try:
        from .first_view import fact_mismatches
    except ImportError:
        from first_view import fact_mismatches  # type: ignore[no-redef]
    fv_cfg = json.loads((root / "configs" / "first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
    stale = fact_mismatches(root, fv_cfg)  # 結論の根拠（70歳・75歳の節目）が変わっていたら、古い結論を出さずに止める
    if stale:
        raise ValueError("型のページ: 結論の根拠にした設定が変わりました。冒頭の結論を確かめ直してください: " + " / ".join(stale))
    checked_on = json.loads((root / OPENING).read_text(encoding="utf-8"))["checked_on"]  # 制度を一次資料で確かめた日（設定の1か所）
    jchecked = "{}年{}月{}日".format(*[int(x) for x in checked_on.split("-")])
    work = BeautifulSoup(page, "html.parser")  # 数字と文を読むためのコピー（山なみは別に元のまま持つ）
    for x in work(["script", "style", "svg"]):
        x.decompose()

    public = json.loads((root / "docs" / "data" / "themes" / f"{TOPIC}.json").read_text(encoding="utf-8"))
    planet_m = re.search(r"window\.PLANET_DATA=(\{.*?\});?</script>", page, re.S)
    if not planet_m:
        raise ValueError("型のページ: PLANET_DATA が見つかりません")
    planet = json.loads(planet_m.group(1).rstrip(";"))
    opinions = planet["totals"]["opinions"]
    collected = planet["totals"]["collected"]
    if opinions != int(public["opinion_count"]) or collected != int(public["collected_count"]):
        raise ValueError("型のページ: 件数が公開データと一致しません")
    total = [next(x["count"] for x in planet["stances"] if x["key"] == k) for k in ST]
    issues = planet["issues"]
    if sum(total) != opinions or sum(i["count"] for i in issues) != opinions:
        raise ValueError("型のページ: 立場・論点の件数の合計が意見数と合いません")
    for k, key in enumerate(ST):
        if sum(i["stances"][key] for i in issues) != total[k]:
            raise ValueError(f"型のページ: 論点別の「{key}」の合計が合いません")

    def slug(i):
        return i["id"][len(TOPIC) + 1:]

    fv = one(work, "#first-view")
    upd = planet["updated_at"]
    jdate = "{}年{}月{}日".format(*[int(x) for x in upd.split("-")])
    start, end = planet["sample_period"].split("〜")
    jstart = "{}年{}月{}日".format(*[int(x) for x in start.split("-")])
    jend_md = "{}月{}日".format(*[int(x) for x in end.split("-")[1:]])

    # --- 分かれ方
    def split_row(label, n, counts, href=None, total_row=False):
        top = max(range(4), key=lambda k: counts[k])
        segs = "".join(
            f'<i class="{CLS[k]}{" win" if k == top else ""}" style="flex:{counts[k]} 1 0">'
            + (f"<em>{SHORT[k]} {counts[k] * 100 / n:.1f}%</em>" if k == top else "") + "</i>"
            for k in range(4) if counts[k])
        name = f'<a href="{href}">{E(label)}</a>' if href else E(label)
        aria = f"{label} {n}件。" + "、".join(f"{ST[k]}{counts[k]}件" for k in range(4))
        return (f'<li class="{"all" if total_row else ""}"><span class="nm">{name}<small>{n:,}件</small></span>'
                f'<span class="sbar" role="img" aria-label="{E(aria)}">{segs}</span></li>')

    split_rows = split_row("全体", opinions, total, total_row=True) + "".join(
        split_row(ROWNAME[slug(i)], i["count"], [i["stances"][k] for k in ST], href=f'#issue-{i["id"]}') for i in issues)
    split_table = "".join(
        f'<tr><th scope="row">{E(n)}</th>' + "".join(f'<td class="r">{c}<small>{c * 100 / m:.1f}%</small></td>' for c in cs)
        + f'<td class="r">{m}</td></tr>'
        for n, m, cs in [(i["key"], i["count"], [i["stances"][k] for k in ST]) for i in issues] + [("全体", opinions, total)])
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{ST[k]}<b>{total[k]}</b>件</li>' for k in range(4))

    # --- 投票
    vote = one(fv, ".fv-vote")
    topic1 = vote["data-fv-topic"]
    choices = [(b["data-fv-choice"], b["data-fv-against"], "<br/>".join(E(x) for x in b.stripped_strings))
               for b in vote.select("button")]
    vote2 = one(work, "#vote-section")
    topic2 = vote2["data-vote-topic"]
    step1 = str(one(vote2, "#vote-step1"))
    step2 = str(one(vote2, "#vote-step2"))
    storage = str(one(vote2, ".vote-storage-note"))
    result = str(one(vote2, "#vote-result"))

    # --- 両側の理由
    pair = ""
    for a in fv.select("article.fv-reason"):
        side = a["data-fv-side"]
        target = "safety" if side == "yes" else "mobility-rights"
        pair += (f'<article class="reason fv-reason {"c-yes" if side == "yes" else "c-no"}" data-fv-side="{side}">'
                 f'<span class="fv-opp">あなたと反対側</span><small>{E(T(a.select_one("small")))}</small>'
                 f'<strong>{E(T(a.select_one("strong")))}</strong><p>{E(T(a.select_one("p")))}</p>'
                 f'<p class="more"><a href="#issue-{TOPIC}-{target}">この理由が多い論点を読む →</a></p></article>')
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # --- 制度
    elo = one(work, "#elderly-open")
    flow = one(fv, '[role=img][aria-label^="自主返納"]')
    flow_html = ('<div class="flow" role="img" aria-label="%s">' % E(flow["aria-label"])
                 + "".join(f"<div><b>{E(T(b))}</b><span>{E(T(w))}</span></div>"
                           for b, w in zip(flow.select(".fv-step b"), flow.select(".fv-when span"))) + "</div>")
    flow_note = T(fv.select_one(".fv-note"))

    def card_of(title):
        e = elo.find(lambda t: t.name in ("h2", "h3", "h4", "p") and t.get_text("", strip=True).replace(" ", "") == title)
        if e is None:
            raise ValueError("型のページ: 見出しがありません " + title)
        box = e.parent
        while box.name not in ("article", "div", "section", "li") or len(T(box)) < len(T(e)) + 20:
            box = box.parent
        b = fix(box)
        for a in b.select('a[href^="#"]'):
            (a.find_parent("p") or a).decompose()
        for h in b.select("h2"):
            h.name = "h3"
        return b

    family = card_of("家族はどう切り出す？")
    after = card_of("返納したらどうなる？")
    dup = family.find(string=lambda x: "年齢より先に、返納後の足を一緒に決めます" in x)
    if dup is None:
        raise ValueError("型のページ: 家族カードの文が変わりました")
    dup.replace_with(dup.replace("年齢より先に、返納後の足を一緒に決めます。", ""))
    for e_ in family.find_all(["p", "strong"]):
        if not e_.get_text(strip=True):
            e_.decompose()
    st_box = fix(one(elo, "#elo-steps"))
    for x in st_box.select(".elo-stat, h2, .elo-step__num"):
        x.decompose()

    bg = one(work, "#elderly-license-revocation-background")

    def bg_fold(rid):
        r = one(bg, "#" + rid)
        h = "".join(str(c) for c in fix(one(r, ".fb-body"), keep_buttons=(rid == "bg-classroom")).children)
        for a, b in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv")]:
            h = h.replace(f'class="{a}"', f'class="{b}"')
        return fold(rid, E(T(r.select_one(".fb-title"))), E(T(r.select_one(".fb-sum"))), h)

    faq_body = fix(one(elo, "#elo-faq"))
    for h2 in faq_body.select("h2"):
        h2.name = "h3"
    for d in faq_body.select("details"):
        d["class"] = ["qa1"]
    extra = fix(one(bg, "#bg-faq .fb-body"))

    system = ('<section class="sec" id="system"><h2><small>制度の詳しい説明</small>年齢で何が変わる？返納するとどうなる？</h2>'
              f'<p class="note">制度の内容は{jchecked}に確認しました。</p><div id="elo-ages">{flow_html}<p class="note">{E(flow_note)}</p></div>'
              f'<div class="cards c2"><div class="card">{inner(family)}</div><div class="card">{inner(after)}</div></div>')
    system += fold("elo-steps", "返納したあとの流れ", "申請、運転経歴証明書、支援の確認", "".join(str(c) for c in st_box.children))
    system += "".join(bg_fold(r) for r in ["bg-renewal", "bg-options", "bg-family", "bg-why", "bg-stats", "bg-timeline"])
    faq_html = "".join(str(c) for c in faq_body.children) + "".join(str(c) for c in extra.children).replace('class="fb-faq"', 'class="kv"')
    system += fold("elo-faq", "よくある質問", "何歳から、親が拒むとき、原付だけ残す、など", faq_html)
    # 授業・ディベート用の節と、記事の信頼の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
    system += "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom") + "<!-- CLASSROOM_END -->" + "</section>\n"

    # --- 論点ごと
    panels = ""
    for i in issues:
        p = one(work, f'#issue-{i["id"]}')
        title = T(p.select_one("h3"))
        fn = f"{TOPIC}-infographic-wide-{IMG[slug(i)]}.webp"
        if not (Path(root) / "docs" / "images" / "topics" / TOPIC / fn).exists():
            raise ValueError("型のページ: 論点の図解がありません " + fn)
        path = f"images/topics/{TOPIC}/{fn}"
        body = (f'<a href="{path}" target="_blank" rel="noopener"><img class="info" src="{path}" alt="{E(i["key"])}の図解（AI生成）" '
                f'loading="lazy" width="1902" height="827"/></a><p class="note">図を押すと大きく開きます。</p>')
        body += f'<p>{E(T(p.select_one(".fr-desc")))}</p>'
        more = p.select_one(".fr-desc-more p")
        if more:
            body += f'<p class="note">{E(T(more))}</p>'
        rows = []
        for li in p.select(".fr-reasons li.fr-reason"):
            code = li["data-reason"]
            det = one(p, f'article.fr-reason-detail[data-reason="{code}"]')
            txt = T(det)
            m = re.search(r"どんな声か(.*?)立場の内訳：(.*?)(?=次の理由へ|$)", txt)
            if not m:
                raise ValueError("型のページ: 理由の説明が読めません " + code)
            voice, bd = m.group(1).strip(), m.group(2).strip()
            nb = [re.search(re.escape(k) + r"\s*([\d,]+)", bd) for k in ST]
            want = int(T(li.select_one(".fr-reason-n b")).replace(",", ""))
            if not all(nb) or sum(int(x[1].replace(",", "")) for x in nb) != want:
                raise ValueError(f"型のページ: 立場の内訳の合計が理由の件数と違います {i['id']} {code}")
            rows.append(f'<details class="rs" data-reason="{E(code)}"><summary><span>{E(T(li.select_one(".fr-reason-name")))}</span>'
                        f'<b>{E(T(li.select_one(".fr-reason-n b")))}件</b></summary><p>{E(voice)}</p>'
                        f'<p class="note">立場の内訳：{E(bd)}</p></details>')
        if rows:
            body += "<h4>投稿が挙げている理由</h4>" + "".join(rows[:4])
            if rows[4:]:
                body += f'<details class="rest"><summary>ほかの理由を開く（残り{len(rows) - 4}つ）</summary>' + "".join(rows[4:]) + "</details>"
            fine = p.select_one(".fr-reasons .fr-fine")
            if fine:
                body += f'<p class="note">{E(T(fine))}</p>'
        else:
            body += '<p class="note"><b>理由は未公開です。</b>投稿を読み直して理由を分ける作業がまだのため、件数だけを示しています。</p>'
        posts = p.select(".fr-posts li.fr-post")
        if posts:
            links = [a["href"] for a in p.select('.fr-posts a[href*="x.com/"], .fr-posts a[href*="twitter.com/"]')]
            if len(links) < len(posts):
                raise ValueError("型のページ: 元投稿のリンクが足りません " + i["id"])
            ph = ('<p class="note">下の投稿は、実際のX投稿を編集部が要約したものです（原文ではありません）。'
                  '組み合わせは立場の割合を表しません。</p>')
            for li in posts:
                ps = li.select("p")
                ph += (f'<article class="post"><p><b>{E(T(li.select_one(".fr-post-label")))}</b></p><p>{E(T(ps[1]))}</p>'
                       f'<p class="note">{E(T(li.select_one(".fr-fine")))}</p></article>')
            ph += (f'<details class="original-posts"><summary>X（旧Twitter）で元の投稿を開く（{len(posts)}件）</summary><p>'
                   + "　".join(f'<a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(u)}</a>' for u in links[:len(posts)]) + "</p></details>")
            body += f'<details class="rest"><summary>投稿の例（編集部の要約{len(posts)}件）</summary>{ph}</details>'
        panels += fold(f'issue-{i["id"]}', E(title), f'分類名「{E(i["key"])}」　{i["count"]:,}件', body, "issue-panel", f' data-issue-panel="{i["id"]}"')

    planet_box = one(BeautifulSoup(page, "html.parser"), ".fr-map")
    planet_html = str(planet_box)
    reading = (f'<section class="sec" id="elderly-license-revocation-reading"><h2><small>論点ごとの理由</small>論点ごとに、何を理由にしている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>'
               + fold("planet-fold", "議論の山なみ（動く図）", "論点を山の高さで比べ、押すと下の論点に移ります",
                      f'<!-- PLANET_SECTION_START --><div class="legacy-planet">{planet_html}</div><!-- PLANET_SECTION_END -->')
               + panels + "</section>\n")

    # --- 資料との照合
    def collect(sel):
        seen, out = set(), []
        for d in work.select(sel):
            key = d.get("data-claim") or T(d.find("summary"))
            if key not in seen:
                seen.add(key)
                out.append(d)
        return out

    claims = collect(".fr-evidence details.fr-claim")
    checks = collect("details.fr-check")
    sunk = collect("details.fr-sunk-item")
    if len(claims) != len(planet["claims"]):
        raise ValueError(f"型のページ: 主張の数が合いません {len(claims)} / {len(planet['claims'])}")
    # 元のページでは、判定の印は summary の中の .fr-verdict にある。fix() の前に取り出す
    def evid_with_badge(d):
        badge = T(d.select_one("summary .fr-verdict"))
        text = T(d.select_one("summary .fr-sum-text")) or T(d.find("summary"))
        dd = fix(d)
        summ = dd.find("summary").extract()
        for x in dd.select("details"):
            x["class"] = ["src-d"]
        for u in dd.select("ul"):
            u["class"] = ["plainlist"]
        b = f'<span class="badge">{E(badge)}</span> ' if badge else ""
        marks = "".join(f' {k}="{E(d[k])}"' for k in ("data-claim", "data-sunk", "data-check", "data-vein") if d.get(k))
        return fold("", b + E(text), "", "".join(str(c) for c in dd.children), "", marks)

    about = fix(one(work, "details.fr-evidence-about"))
    about.find("summary").extract()
    srcs, seen = [], set()
    for a in elo.select("a[href^=http]"):
        if a["href"] not in seen:
            seen.add(a["href"])
            srcs.append((T(a), a["href"]))
    confirm_p = elo.find(lambda t: t.name == "p" and "条文と警察庁の案内で確かめました" in t.get_text())
    if confirm_p is None:
        raise ValueError("型のページ: 「条文と警察庁の案内で確かめました」の注記が見つかりません（冒頭の文が変わりました）")
    confirm = T(confirm_p)
    unver = fix(one(bg, "#bg-unverified .fb-body"))
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>'
             + "".join(evid_with_badge(d) for d in claims)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(evid_with_badge(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(evid_with_badge(d) for d in sunk)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children))
             + f'<p class="note">{E(confirm)}</p><ul class="srcs">'
             + "".join(f'<li><a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(t)}</a></li>' for t, u in srcs)
             + "</ul></section>\n")

    # --- 推移（前回と今回の2回分。入力の潮目のカードの数字から）
    tide_m = re.search(r"const datasets = (\{.*?\});\n", page)
    if not tide_m:
        raise ValueError("型のページ: 潮目のカードの数字が見つかりません")
    tide = json.loads(tide_m.group(1))
    ns = re.search(r"前回(\d+)件、今回(\d+)件", T(one(work, '[data-tide-sample="stance"]')))
    ni = re.search(r"前回(\d+)件、今回(\d+)件", T(one(work, '[data-tide-sample="issue"]')))
    sp, sc, ip, ic = int(ns[1]), int(ns[2]), int(ni[1]), int(ni[2])

    def tnum(mode, n_prev, n_cur):
        res = []
        for r in tide[mode]["rows"]:
            res.append((r["label"], r["previous"], round(r["previous"] * n_prev / 100), r["current"], round(r["current"] * n_cur / 100)))
        if sum(x[2] for x in res) != n_prev or sum(x[4] for x in res) != n_cur:
            raise ValueError("型のページ: 潮目の割合から件数を戻せません")
        return res

    period = T(one(work, ".tide-widget-period"))
    d_prev, d_cur = [x.strip() for x in period.split("→")]
    st_rows, is_rows = tnum("stance", sp, sc), tnum("issue", ip, ic)

    def tbar(date, n, idx):
        segs = "".join(f'<i class="{CLS[k]}" style="flex:{r[idx + 1]} 1 0"></i>' for k, r in enumerate(st_rows) if r[idx + 1])
        return f'<li><span class="nm">{date}<small>{n}件</small></span><span class="sbar" aria-hidden="true">{segs}</span></li>'

    def tbl(rows):
        return "".join(f'<tr><th scope="row">{E(l)}</th><td class="r">{p:.1f}%<small>{a}件</small></td>'
                       f'<td class="r">{c:.1f}%<small>{b}件</small></td></tr>' for l, p, a, c, b in rows)

    tide_note = T(one(work, ".tide-widget-note"))
    if d_prev + "と" not in tide_note:
        raise ValueError("型のページ: 潮目の注記の書き方が変わりました（前回の日付で始まる文が見つかりません）")
    tide_note = tide_note[tide_note.index(d_prev + "と"):]
    trend = (f'<section class="sec tide-card" id="trend"><h2><small>推移</small>前の収集の回から、どう動いた？</h2>'
             f'<p class="qline">{E(T(one(work, "[data-tide-headline]")))}</p>'
             f'<ul class="stack two">{tbar(d_prev, sp, 1)}{tbar(d_cur, sc, 3)}</ul>'
             f'<div class="tablewrap"><table><caption>中立・情報を除いた意見の立場（前回{sp}件、今回{sc}件）</caption>'
             f'<thead><tr><th>立場</th><th class="r">{d_prev}</th><th class="r">{d_cur}</th></tr></thead><tbody>{tbl(st_rows)}</tbody></table></div>'
             '<p class="note"><b>1回分の件数が少ないので、数件の違いでも割合は大きく動きます。</b>比べているのは直近の2回だけです。</p>'
             + fold("", "論点の変化も見る", f"前回{ip}件、今回{ic}件",
                    f'<div class="tablewrap"><table><thead><tr><th>論点</th><th class="r">{d_prev}</th><th class="r">{d_cur}</th></tr></thead>'
                    f'<tbody>{tbl(is_rows)}</tbody></table></div><p class="note">{E(tide_note)}</p>') + "</section>\n")

    # --- 調査方法
    trust = fix(one(work, "#cap-method aside.article-trust"))
    for li in trust.select(".article-trust-observations li"):
        if li.get_text().strip().startswith("「地方の足・移動権」を論点とする"):
            li.decompose()
    kd = fix(one(work, "#detail-data").select("details")[-1])
    kd_sum = kd.find("summary").extract()
    next_p = elo.find(lambda t: t.name == "p" and "次回の収集予定" in t.get_text())
    if next_p is None:
        raise ValueError("型のページ: 「次回の収集予定」の文が見つかりません（冒頭の文が変わりました）")
    next_note = T(next_p)
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">Yahoo!リアルタイム検索で集めたXの公開投稿{collected:,}件をAIで分類し、意見と判定した{opinions:,}件を数えています。</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("", E(T(kd_sum)), "", "".join(str(c) for c in kd.children)) + f'<p class="note">{E(next_note)}</p></section>\n')

    # --- 次の疑問
    idx = BeautifulSoup((Path(root) / "docs" / "index.html").read_text(encoding="utf-8"), "html.parser")

    def indexable(page_rel):
        path = Path(root) / "docs" / page_rel
        if not path.exists():
            raise ValueError(f"型のページ: リンク先がありません {page_rel}")
        d = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        r = d.select_one("meta[name=robots]")
        if (r and "noindex" in (r.get("content") or "")) or d.select_one('meta[http-equiv="refresh"]'):
            raise ValueError(f"型のページ: リンク先が noindex か移転ページです {page_rel}")
        return d

    nexts = ""
    for page_rel in RELATED:
        indexable(page_rel)
        entry = idx.select_one(f'#entries a[href="{page_rel}"]')
        if entry is None:
            raise ValueError(f"型のページ: トップの疑問一覧に無いテーマです {page_rel}")
        nexts += (f'<a class="card related-card" href="{page_rel}"><span class="kicker">{E(T(entry.select_one(".category")))}</span>'
                  f'<h3>{E(T(entry.select_one("h3")))}</h3></a>')
    arts = ""
    article_shown = 0
    article_links = [a["href"] for a in work.select("#theme-articles a[data-article-entry]") if a["href"] != "articles/index.html"]
    if not article_links:
        raise ValueError("型のページ: 入力のページに記事への入口（#theme-articles）がありません")
    for page_rel in article_links:
        try:
            d = indexable(page_rel)
        except ValueError:
            continue  # 検索に載せない記事（noindex）や移転ページは、入口に出さない
        article_shown += 1
        arts += f'<a class="card" data-article-entry="theme" href="{page_rel}"><span class="kicker">このテーマの記事</span><h3>{E(T(d.select_one("h1")))}</h3></a>'
    if not article_shown:
        raise ValueError("型のページ: 検索に載る記事への入口が1つもありません")
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           f'<div class="cards c2">{arts}</div><p class="note"><a href="articles/index.html" data-article-entry="theme">記事の一覧へ →</a></p>'
           f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url=https://sns-reaction-map.jp/{PAGE_NAME}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')

    # --- 先頭〜投票
    first = (
        '<p class="crumb"><a href="./">トップ</a> › <a href="./#topics">交通・福祉</a> › 高齢者の運転免許返納</p>\n'
        '<section class="q" id="first-view"><h1>免許返納は<em>何歳から</em>、どう切り出すか<small>年齢の節目と返納後の手続き、SNSで分かれる意見</small></h1>'
        f'<p class="answer" id="elo-answer">{E(fv_cfg["status"]["text"])}。切り出すときは、返納後の足を先に一緒に決めます。</p></section>\n'
        '<div class="fold1">\n'
        f'<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>論点を変えると、多い立場が入れ替わる</h2>'
        f'<p class="note">当サイトが集めたXの投稿のうち意見{opinions:,}件（{jstart}〜{jend_md}）。帯の文字は行で最多の立場。</p>'
        f'<ul class="legend4">{legend}</ul><ul class="stack">{split_rows}</ul>'
        f'<p class="note src-line">収集{collected:,}件・更新{jdate}　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>'
        f'<div class="fv-vote" data-fv-topic="{E(topic1)}"><div class="choices" role="group" aria-label="あなたの考えに近いのは？">'
        + "".join(f'<button type="button" data-fv-choice="{c}" data-fv-against="{a}" aria-pressed="false">{l}</button>' for c, a, l in choices)
        + '</div><p class="msg fv-msg" aria-live="polite">押すと回答を送信します（重複防止のため接続元情報を変換して保存）。</p></div>'
        f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と賛否の2段階（任意）</small></span></summary><div class="body">{step1}{step2}{storage}{result}</div></details>'
        '</section>\n</div>\n')
    rail_items = [("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "制度"),
                  ("elderly-license-revocation-reading", "論点ごとの理由"), ("check", "資料と照合"), ("trend", "推移"),
                  ("method", "調査方法"), ("next", "次の疑問")]
    rail = ('<nav class="rail" aria-label="このページを読む順"><ol>'
            + "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in rail_items) + "</ol></nav>\n")
    counts_fold = fold("", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数と割合",
                       '<div class="tablewrap"><table class="counts"><thead><tr><th>論点（分類名）</th>'
                       + "".join(f'<th class="r">{SHORT[k]}</th>' for k in range(4)) + f'<th class="r">計</th></tr></thead><tbody>{split_table}</tbody></table></div>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>年齢で義務にすべき？</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + trend + method + nxt + "</div>\n"

    return _assemble(page, main_inner, root)


def _close_void_tags(head: str) -> str:
    """head の <link ...> と <meta ...> を <link .../> の形にそろえる（script・style の中は触らない）。

    閉じ方が無いと、bs4 の版（4.14 と 4.15）で後ろの内容を <link> の子として読むか読まないかが変わり、同じ入力から違うHTMLができる。
    """
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>)", head, flags=re.S)
    return "".join(p if p.startswith(("<script", "<style")) else re.sub(r"<(link|meta)\b([^>]*?)(?<!/)>", r"<\1\2/>", p) for p in parts)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    head_m = re.search(r"<head>(.*?)</head>", page, re.S)
    if not head_m:
        raise ValueError("型のページ: head がありません")
    head = head_m.group(1)
    # 型のページが読まない旧CSS・旧スタイル（49KBの埋め込み）を外す。X埋め込みの小さな style は残す
    head = re.sub(r'<link rel="stylesheet" href="topic-modern\.css[^"]*">\s*', "", head)
    head = re.sub(r'<link rel="stylesheet" href="first-view\.css[^"]*">\s*', "", head)
    head = re.sub(r"<style>(?:(?!</style>).){1000,}</style>\s*", "", head, flags=re.S)
    head = re.sub(r'<link rel="stylesheet" href="site-header-footer\.css">',
                  f'<link rel="stylesheet" href="site-header-footer.css">\n<link rel="stylesheet" href="site-type.css?v={CSS_VERSION}">\n'
                  f'<link rel="stylesheet" href="elderly-type.css?v={CSS_VERSION}">\n<style id="legacy-planet-css">{planet_css(root)}</style>', head, count=1)
    if "site-type.css" not in head:
        raise ValueError("型のページ: site-header-footer.css の読み込みが見つかりません")
    head = _close_void_tags(head)
    head = head.replace('<meta name="elderly-layout" content="redesign-v1"/>',
                        '<meta name="elderly-layout" content="redesign-v1"/>\n<meta name="elderly-type" content="type-v1"/>')
    header = str(one(src, "body > header"))
    footer = str(one(src, "body > footer"))

    # 本文のあとの部品：関連テーマの計測・旧アンカーの読み替え・山なみの橋渡し・投票の2問目
    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    tracking = next((t for k, t in scripts if k == "related-theme-tracking"), None)
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((x.string for x in src.find_all("script") if x.string and "var TOPIC='elderly-license-revocation-issue-stance-v1'" in x.string), None)
    entry_js = next((t for k, t in scripts if k == "article-entry-tracking"), "")
    if not (tracking and alias and bridge and vote_js):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    m = re.search(r"const aliases=(\{.*?\}),prefixes=", alias)
    mapping = {k: ALIAS_REMAP.get(v, v) for k, v in json.loads(m.group(1)).items()}
    for old_id, new_id in ALIAS_ADD.items():  # 型の並びで無くなった旧ページのアンカーの行き先
        mapping.setdefault(old_id, new_id)
    alias = alias.replace(m.group(1), json.dumps(mapping, ensure_ascii=False))
    reading_shim = (
        "window.ElderlyReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return;"
        "for(var d=t.closest('details');d;d=d.parentElement&&d.parentElement.closest('details'))d.open=true;}};")
    glue = (
        "(function(){var fold=document.getElementById('planet-fold');var started=false;"
        "function start(){if(started)return;started=true;" + bridge + "\n}"
        "if(fold){fold.addEventListener('toggle',function(){if(fold.open)start();});if(fold.open)start();}"
        "window.addEventListener('beforeprint',function(){var c=document.getElementById('bg-classroom');if(c)c.open=true;});"
        "var v2=document.getElementById('vote-section'),r=document.getElementById('vote-result');"
        "if(v2&&r&&getComputedStyle(r).display!=='none')v2.open=true;"
        "function openHash(){var h=decodeURIComponent(location.hash.slice(1));var el=h&&document.getElementById(h);if(!el)return;"
        "for(var p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}}"
        "window.addEventListener('hashchange',openHash);openHash();})();")

    body = (f'<body class="elderly-type">\n{header}\n<div class="st st-page">\n<main class="wrap wide" id="top">\n{main_inner}</main>\n</div>\n{footer}\n'
            f'<script id="related-theme-tracking">{tracking}</script>\n<script>{reading_shim}</script>\n'
            f"<script>{vote_js}</script>\n<script id=\"article-entry-tracking\">{entry_js}</script>\n<script>{glue}</script>\n"
            f"<script>{alias}</script>\n<script src=\"share-x-btn.js\"></script>\n")
    out = f'<!doctype html>\n<html lang="ja" class="st-root">\n<head>{head}</head>\n{body}</body>\n</html>\n'
    # X投稿は開いたときに読み込む（他テーマと同じ部品）
    from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415

    try:
        from . import minority_card_lib as MC  # noqa: PLC0415
    except ImportError:
        import minority_card_lib as MC  # type: ignore[no-redef]  # noqa: PLC0415

    # 投票後のカード「投稿で語られた割合」（読むだけ。scripts/minority_card_lib.py）
    return MC.wire_page(add_x_embeds(out), TOPIC)
