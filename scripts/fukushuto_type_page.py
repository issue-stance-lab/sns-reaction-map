#!/usr/bin/env python3
"""副首都ページを「型」（docs/site-type.css）の並びに組み直す。

build_fukushuto_redesign.build() が作った新デザインのページ（冒頭・山なみ・7論点の読書面・背景・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
皇室典範（scripts/koshitsu_type_page.py）・自転車の青切符（scripts/bike_type_page.py）と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 制度と各地の動き → 論点ごとの理由（山なみ）→ 資料との照合 →
調査方法 → 次の疑問。同じ内容は1回だけ出す。このテーマには収集の回ごとの推移（潮目）が無いので、推移の節は無い。
外したもの・まとめたものは `調査/2026-12-26_副首都の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、議論の山なみ（開くと動く）、
X投稿の埋め込み、古いリンク（旧アンカー）の読み替え。
型のCSS（docs/site-type.css）と docs/fukushuto-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

try:
    from . import type_page_lib as L
except ImportError:  # scripts/ を import 経路に入れて直接動かすとき
    import type_page_lib as L  # type: ignore[no-redef]

E, T, one, fold, fix = L.E, L.T, L.one, L.fold, L.fix
TOPIC = "fukushuto"
PAGE_NAME = "fukushuto-reaction-map.html"
CSS_VERSION = "2"  # fukushuto-type.css の版（変えたら上げる）。共有の site-type.css の版は変えない
MINORITY_CARD_VERSION = "1"  # fukushuto-minority-card.js の版
KEYS = ["法案賛成・推進", "法案反対", "中立・情報"]  # 山なみのデータでの立場の名前（内訳の文の中の名前でもある）
SHORT = ["賛成・推進", "反対", "中立・情報"]  # 冒頭の凡例と同じ
CLS = ["c-yes", "c-no", "c-mid"]
UNPUBLISHED = ["都構想・維新", "定義・中身"]  # 理由の内訳が未公開の論点（現行と同じ扱い）。増減したら止める
# 型の並びで置き場所が変わった、旧ページのアンカーの行き先
ALIAS_REMAP = {"fukushuto-opening": "first-view", "fuk-op-count": "split", "fuk-op-route": "fuk-op-route", "fuk-op-map": "fuk-op-map",
               "fukushuto-background": "system", "fukushuto-faq": "bg-faq", "fuk-faq-title": "bg-faq", "classroom-title": "bg-classroom",
               "fukushuto-tide-widget": "fukushuto-reading"}
PLANET_SELECTORS = ("#planet-block", ".fu-planet", ".fu-research")


def _old_id_targets(old_ids, new_ids) -> dict:
    """旧ページにあって型のページに無いアンカーの行き先。論点の見出し・理由の行・冒頭の部品は、近い場所へ。"""
    out = {}
    issue_ids = sorted((x for x in new_ids if x.startswith("issue-")), key=len, reverse=True)
    for i in sorted(old_ids):  # 並びを固定する（set の順は実行ごとに変わり、同じ入力から違うHTMLができる）
        if i in new_ids:
            continue
        m = re.fullmatch(r"fr-h-(.+)", i) or re.fullmatch(r"fr-r-(.+)-[A-Za-z0-9-]+", i)
        if m:
            tail = m.group(1)
            for iid in issue_ids:
                if tail == iid[len("issue-"):] or tail.startswith(iid[len("issue-"):] + "-"):
                    out[i] = iid
                    break
            continue
        if i in ("fv-vote-title", "fv-recent"):
            out[i] = "vote"
        elif i == "fv-related":
            out[i] = "next"
        elif i in ("fv-questions", "fv-question", "opening-analysis-title"):
            out[i] = "first-view"
        elif i.startswith("fop-count"):
            out[i] = "split"
        elif i.startswith(("fop-", "fb-", "bg-", "article-trust")):
            out[i] = "system" if not i.startswith("article-trust") else "method"
    return out


# ---------------- 本体 ----------------
def render(page: str, root: Path, mode: str = "release", as_of: str | None = None) -> str:
    root = Path(root)
    page = L.close_void_tags_everywhere(page)  # 空要素の書き方を先にそろえ、bs4 の版で読み方が変わらないようにする
    C = L.init(page, root, TOPIC)
    s, planet, public = C.s, C.planet, C.public
    if planet is None or public is None:
        raise ValueError("型のページ: PLANET_DATA か公開データがありません")

    # ---------------- 数字 ----------------
    opinions, collected = planet["totals"]["opinions"], planet["totals"]["collected"]
    if opinions != int(public["opinion_count"]) or collected != int(public["collected_count"]):
        raise ValueError("型のページ: 件数が公開データと一致しません")
    if sorted(x["key"] for x in planet["stances"]) != sorted(KEYS):
        raise ValueError("型のページ: 立場の名前が変わりました。冒頭の凡例を確かめ直してください")
    total = [next(x["count"] for x in planet["stances"] if x["key"] == k) for k in KEYS]
    if sum(total) != opinions:
        raise ValueError("型のページ: 立場の合計が意見数と合いません")
    opening = one("#fukushuto-opening")
    cnt = one("#fuk-op-count")
    tag_of = lambda li: T(li.select_one(".fop-tag")) if li.select_one(".fop-tag") else ""  # noqa: E731
    order_names = [T(li.select_one(".fop-issue__name")).replace(tag_of(li), "").strip() for li in cnt.select("li.fop-issue")]
    by_key = {i["key"]: i for i in planet["issues"]}
    if sorted(order_names) != sorted(by_key):
        raise ValueError(f"型のページ: 冒頭の論点の一覧が山なみのデータと違います {order_names}")
    issues = [by_key[n] for n in order_names]
    if sum(i["count"] for i in issues) != opinions:
        raise ValueError("型のページ: 論点の件数の合計が意見数と合いません")
    for k, key in enumerate(KEYS):
        if sum(i["stances"][key] for i in issues) != total[k]:
            raise ValueError(f"型のページ: 論点別の「{key}」の合計が合いません")
    for i in issues:
        if sum(i["stances"][k] for k in KEYS) != i["count"]:
            raise ValueError(f"型のページ: {i['id']} の立場の合計が論点の件数と合いません")
    for li, i in zip(cnt.select("li.fop-issue"), issues):
        if int(T(li.select_one("b")).replace("件", "").replace(",", "")) != i["count"]:
            raise ValueError(f"型のページ: 冒頭の論点の件数が山なみのデータと違います {i['id']}")
    unpub_names = [T(li.select_one(".fop-issue__name")).replace(tag_of(li), "").strip() for li in cnt.select("li.fop-issue") if li.select_one(".fop-tag")]
    if unpub_names != UNPUBLISHED:
        raise ValueError(f"型のページ: 理由が未公開の論点が変わりました {unpub_names}。型のページの文を確かめ直してください")

    fv = one("#first-view")
    start, end = planet["sample_period"].split("〜")
    jstart, jend = L.jmd(start), L.jmd(end)
    jd = L.jdate(planet["updated_at"])
    legend_names = [re.sub(r"[\d.%]+$", "", T(x)).strip() for x in fv.select(".fv-legend span")]
    fv_pct = [float(re.search(r"([\d.]+)%", T(x))[1]) for x in fv.select(".fv-legend span")]
    if legend_names != SHORT or [round(c * 100 / opinions, 1) for c in total] != fv_pct:
        raise ValueError("型のページ: 冒頭の凡例・割合が公開データと合いません")

    # ---------------- 分かれ方 ----------------
    split_rows = L.split_row("全体", opinions, total, SHORT, SHORT, CLS, total_row=True, minpct=40) + "".join(
        L.split_row(i["key"], i["count"], [i["stances"][k] for k in KEYS], SHORT, SHORT, CLS, href=f'#issue-{i["id"]}', minpct=40) for i in issues)
    split_table = L.split_table([(i["key"], i["count"], [i["stances"][k] for k in KEYS]) for i in issues] + [("全体", opinions, total)], SHORT)
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(SHORT[k])}</li>' for k in range(3))
    analysis_h = T(one(".opening-summary__analysis h2", opening))
    analysis_p = T(one(".opening-summary__analysis p", opening))
    analysis_note = T(one(".opening-summary__note", opening))
    other_count = T(cnt.select_one(".fop-count__note"))
    count_caption = T(cnt.select_one(".fop-count__caption"))

    # ---------------- 投票 ----------------
    topic1, choices = L.read_vote(fv)
    if len(choices) != 3:
        raise ValueError("型のページ: 最初の投票の選択肢が3つではありません")
    vote2 = one("#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(":scope > p", vote2))
    step1, step2, result = str(one("#vote-step1", vote2)), str(one("#vote-step2", vote2)), str(one("#vote-result", vote2))
    storage = '<p class="vote-storage-note note">' + E(T(one("p.vote-storage-note", vote2))) + "</p>"

    # ---------------- 両側の理由 ----------------
    pair_h = T(fv.select_one(".fv-reasons h2")).replace("両側の一番多い理由", "").strip()
    side_target = f"issue-{TOPIC}-disaster-preparedness"  # 両側の最初の1画面の理由は、どちらも「防災・災害」の論点の理由
    if side_target not in {"issue-" + i["id"] for i in issues}:
        raise ValueError("型のページ: 両側の理由の論点が見つかりません")
    pair = L.pair_html(fv, lambda side: ("#" + side_target, "この理由が多い論点を読む →"))
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # ---------------- 結論・制度 ----------------
    status_b = T(fv.select_one(".fv-status b"))
    status_text = T(fv.select_one(".fv-status")).replace(status_b, "", 1).strip()
    where = one("article[data-answer=where]", opening)
    when = one("article[data-answer=when]", opening)
    merit = one("article[data-answer=merit]", opening)
    route = one("#fuk-op-route", opening)
    route_text = T(route.select_one(".fop-route__text"))
    where_short = T(where.select_one(".fop-answer__short"))
    answer = where_short + status_text + "。"
    enforce = re.search(r"法律は[0-9]+年[0-9]+月[0-9]+日に施行されました（[^）]+）。", T(when))
    if not enforce:
        raise ValueError("型のページ: 施行の文が読めません")
    who = enforce[0].rstrip("。")

    steps = []
    for li in route.select("li.fop-stop"):
        sm = li.select_one("small")
        sr = sm.select_one(".fop-sr")
        state = T(sr).strip("（）")
        date = T(sm).replace(T(sr), "").strip()
        body = "".join(str(c) for c in fix(li.find("p")).children)
        steps.append((date, state, T(li.select_one("strong")), body, "fop-stop--current" in li["class"]))
    if len(steps) < 3:
        raise ValueError("型のページ: 決まるまでの手順が読めません")
    steps_html = '<ol class="steps4">' + "".join(
        f'<li{" class=now" if now else ""}><b class="n">{n}</b><div><p class="lb">{E(lb)}'
        + ('<span class="here">いまここ</span>' if now else "") + f'</p><p class="note">{E(date)}{"（" + E(state) + "）" if state == "済み" else ""}</p><p>{body}</p></div></li>'
        for n, (date, state, lb, body, now) in enumerate(steps, 1)) + "</ol>"
    route_checked = T(route.select_one(".fop-route__checked"))

    fmap = one("#fuk-op-map", opening)
    seal_n, seal_u = T(fmap.select_one(".fop-seal strong")), T(fmap.select_one(".fop-seal small"))
    regions = []
    for li in fmap.select("li.fop-region"):
        a = li.select_one("a")
        cls = next(c for c in li["class"] if c.startswith("fop-region--")).replace("fop-region--", "")
        regions.append((T(li.select_one("strong")), cls, T(li.select_one(".fop-region__label")), a["href"], T(a)))
    stage = {"aiming": "指定を目指す・意思表明", "considering": "検討・要件待ち", "not_preparing": "単独申出の準備なし"}
    if not regions or any(r[1] not in stage for r in regions):
        raise ValueError("型のページ: 各地の動きの段階が変わりました。型のページの表を確かめ直してください")
    region_tbl = ('<div class="tablewrap"><table class="counts"><thead><tr><th>地域</th><th>段階</th><th>資料の内容</th><th>日付・資料</th></tr></thead><tbody>'
                  + "".join(f'<tr><th scope="row">{E(n)}</th><td>{E(stage[c])}</td><td>{E(lab)}</td><td><a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(t)}</a></td></tr>'
                            for n, c, lab, u, t in regions) + "</tbody></table></div>")
    map_note = T(fmap.select_one(".fop-map__note"))

    def short(art):
        return T(art.select_one(".fop-answer__short"))

    def rest(art):
        return [T(p) for p in art.find_all("p", recursive=False) if "fop-answer__short" not in p.get("class", [])]

    when_short, merit_short = short(when), short(merit)
    where_rest, merit_rest = rest(where), rest(merit)
    if len(where_rest) != 1 or len(merit_rest) != 1:
        raise ValueError("型のページ: 冒頭の答えの文の構成が変わりました")
    route_first = route_text.split("。")[0] + "。"
    merit_text = [T(p) for p in one(".opening-summary__answer", opening).find_all("p")]
    src_links = fix(one(".opening-summary__sources", opening))
    src_time = T(src_links.find("time"))
    src_links.find("time").extract()
    src_line = "".join(f"<li>{str(a)}</li>" for a in src_links.find_all("a")) + f"<li>{E(src_time)}</li>"
    fop_sources = "".join(f"<li>{str(a)}</li>" for a in fix(one("p.fop-sources", opening)).find_all("a"))

    bg = one("#fukushuto-background")

    def bg_fold(rid, keep_buttons=False):
        r = one("#" + rid, bg)
        h = "".join(str(c) for c in fix(one(".fb-body", r), keep_buttons=keep_buttons).children)
        for a_, b_ in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv"), ("fb-editorial", "kv")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        return fold(rid, E(T(r.select_one(".fb-title"))), E(T(r.select_one(".fb-sum"))), h)

    # ---------------- 論点ごと ----------------
    panels, unpub = L.panel_html(issues, KEYS)
    if sorted(unpub) != sorted(by_key[n]["id"] for n in UNPUBLISHED):
        raise ValueError(f"型のページ: 理由が未公開の論点が変わりました {unpub}")
    planet_node = one("section.fu-planet", one("#fukushuto-reading .fr-map"))
    prog = one("div.fu-planet-progress", one("#fukushuto-reading .fr-map"))
    planet_scripts = "".join(str(x) for x in one("#fukushuto-reading .fr-map").find_all("script", recursive=False))
    if "window.PLANET_DATA=" not in planet_scripts:
        raise ValueError("型のページ: 山なみのデータが見つかりません")
    planet_html = f'<div class="legacy-planet">{planet_node}{prog}{planet_scripts}</div>'

    # ---------------- 照合 ----------------
    claims, checks, sunk = L.collect(".fr-evidence details.fr-claim"), L.collect("details.fr-check"), L.collect("details.fr-sunk-item")
    if len(claims) != len(planet["claims"]) or len(claims) != len(public["claim_verification"]["claims"]):
        raise ValueError(f"型のページ: 主張の数が合いません {len(claims)} / {len(planet['claims'])}")
    if len(sunk) != len(public["ocean_layer"]["sunk_continents"]):
        raise ValueError(f"型のページ: 資料にしかない話の数が合いません {len(sunk)}")
    about = fix(one("details.fr-evidence-about"))
    about.find("summary").extract()
    unver = fix(one("#bg-unverified .fb-body", bg))

    # ---------------- 調査方法 ----------------
    trust = fix(one("#fu-method aside.article-trust"))
    detail = fix(one("#detail-data"))
    detail_h = detail.find("h2").extract()
    for x in detail.select(".panel-title"):
        x.decompose()
    trend_fine = T(s.select_one(".fr-trend .fr-fine"))
    next_note = T(cnt.select_one(".fop-count__updated")).split("・次回の更新予定")[0]  # 過ぎると古くなる予定は、型のページに載せない

    # ---------------- 次の疑問 ----------------
    idx = L.index_soup()
    nexts = L.next_cards(idx, L.related_pages())
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crosslinks = " ".join(T(p) for p in s.select("aside.theme-crosslinks p"))
    crumb = s.select("nav.theme-breadcrumb a")
    crumb_cat, crumb_href = (T(crumb[1]), crumb[1]["href"]) if len(crumb) > 1 else (T(one(".fop-crumb")).split("／")[0].strip(), "./#topics")

    # H1 は本番の題名（configs/theme-seo.json の display_headline）と文字まで同じにする。入力のページの h1 と文字が合うことを確かめる
    h1_text = T(one("h1", opening)).replace(" ", "")
    if h1_text != "副首都はどこに、いつ決まる？候補地とメリット・デメリット、SNSで意見が分かれる理由":
        raise ValueError("型のページ: 見出し（H1）が変わりました。題名と合わせ直してください")
    h1_html = "副首都は<em>どこに、</em>いつ決まる？"
    h1_sub = "候補地とメリット・デメリット、SNSで意見が分かれる理由"
    pending = " pending" if status_b == "指定先は未定" else ""

    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_href)}">{E(crumb_cat)}</a> › 副首都</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}<small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="fuk-answer"><b class="enacted{pending}">{E(status_b)}</b>{E(answer)}<span class="who">{E(who)}</span></p></section>\n'
        '<div class="fold1">\n'
        '<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>論点を変えると、反対の多さが変わる</h2>'
        f'<p class="note">Xの公開投稿のうち意見{opinions:,}件（{jstart}〜{jend}）。</p><ul class="legend4">{legend}</ul><ul class="stack">{split_rows}</ul>'
        f'<p class="note src-line">収集{collected:,}件・更新{jd}　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + L.vote_q1(topic1, choices)
        + f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と賛否の2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{step1}{step2}{storage}{result}</div></details>'
        "</section>\n</div>\n")
    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "制度と各地の動き"), ("fukushuto-reading", "論点ごとの理由"),
                   ("check", "資料と照合"), ("method", "調査方法"), ("next", "次の疑問")])
    counts_fold = fold("split-counts", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数と割合",
                       f'<p class="note">帯に文字が入っている立場は、その論点で最も多い立場です。全体での立場別の件数は、表の最後の行に並べています。</p>{split_table}'
                       f'<p class="note"><b>{E(analysis_h)}</b>{E(analysis_p)}{E(analysis_note)}</p>'
                       f'<p class="note">{E(other_count)}</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    system = ('<section class="sec" id="system"><h2><small>制度と各地の動き</small>どこに、いつ決まる？</h2>'
              f'<h3 class="sub-h" id="fuk-op-route">いつ決まる？</h3><p><b>{E(when_short)}</b>{E(route_first)}</p>{steps_html}<p class="note">{E(route_checked)}</p>'
              f'<h3 class="sub-h">どこになる？</h3><p><b>{E(where_short)}</b>{E(where_rest[0])}</p><p>国の指定（確認できた数）：<b>{E(seal_n)}{E(seal_u)}</b></p>'
              + fold("fuk-op-map", "8地域の資料と日付", "自治体が公表した動き", region_tbl + f'<p class="note">{E(map_note)}</p>')
              + f'<div class="card"><p class="kicker">制度の目的とSNSの意見</p><h3>メリット・デメリットは？</h3><p><b>{E(merit_short)}</b></p><p>{E(merit_rest[0])}</p>'
              + "".join(f"<p>{E(t)}</p>" for t in merit_text)
              + f'<p class="note">一次資料：</p><ul class="plainlist">{src_line}{fop_sources}</ul></div>'
              + "".join(bg_fold(r) for r in ["bg-definition", "bg-why", "bg-selection", "bg-timeline", "bg-faq"])
              # 授業・ディベート用の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
              + "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n")
    reading = ('<section class="sec" id="fukushuto-reading"><h2><small>論点ごとの理由</small>どの論点で、何が語られている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>'
               + fold("planet-fold", "議論の山なみ（動く図）", "山の幅は意見の件数、高さは強い言い方を含む投稿の割合。押すと下の論点に移ります",
                      f"<!-- PLANET_SECTION_START -->{planet_html}<!-- PLANET_SECTION_END -->")
               + panels + "</section>\n")
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>' + "".join(L.evid(d) for d in claims)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(L.evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(L.evid(d) for d in sunk)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children)) + "</section>\n")
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">{E(count_caption)}。{opinions:,}件を論点と立場で数えています。</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("", E(T(detail_h)), "", "".join(str(c) for c in detail.children)) + f'<p class="note">{E(trend_fine)}</p><p class="note">{E(next_note)}</p></section>\n')
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           + (f'<p class="note">{E(crosslinks)}</p>' if crosslinks else "")
           + f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url={C.PAGE}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + method + nxt + "</div>\n"
    return _assemble(page, main_inner, root)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    out = L.assemble(page, main_inner, css_name="fukushuto-type.css", meta_name="fukushuto-type", body_class="fukushuto-type",
                     layout_meta='<meta name="fukushuto-layout" content="redesign-v1"/>', scripts="")
    planet_style = f'\n<style id="legacy-planet-css">{L.planet_css(root, "scripts/fukushuto_redesign", PLANET_SELECTORS, (":root", "body.fukushuto-layout"))}</style>'
    for tag in ('<link rel="stylesheet" href="fukushuto-type.css?v=1"/>', '<link rel="stylesheet" href="fukushuto-type.css?v=1">'):
        if tag in out:
            out = out.replace(tag, tag.replace("?v=1", f"?v={CSS_VERSION}") + planet_style, 1)
            break
    if "legacy-planet-css" not in out:
        raise ValueError("型のページ: 型のCSSの読み込みが見つかりません")
    out = re.sub(r"<style>\.x-embed\{.*?</style>\s*", "", out, flags=re.S)  # X埋め込みの style は add_x_embeds が足し直す（二重にしない）

    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='fukushuto-issue-stance-v1'" in t), None)
    if not (alias and bridge and vote_js):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    m = re.search(r"const aliases=(\{.*?\})(?:,prefixes=|;?function resolve)", alias, re.S)
    if not m:
        raise ValueError("型のページ: 旧アンカーの読み替え表が読めません")
    mapping = {k: ALIAS_REMAP.get(v, v) for k, v in json.loads(m.group(1)).items()}
    new_ids = {x["id"] for x in BeautifulSoup(main_inner, "html.parser").select("[id]")}
    new_ids |= {x["id"] for x in BeautifulSoup(str(src.select_one("body > header")) + str(src.select_one("body > footer")), "html.parser").select("[id]")}
    for old_id, new_id in ALIAS_REMAP.items():
        if old_id not in new_ids:
            mapping.setdefault(old_id, new_id)
    old_ids = {x["id"] for x in src.select("[id]")}
    for old_id, new_id in _old_id_targets(old_ids, new_ids).items():
        mapping.setdefault(old_id, new_id)
    for k in [k for k in mapping if k in new_ids]:  # 型のページに同じ id がある旧アンカーは、そのまま開く
        del mapping[k]
    # 注意：「素の論点ID」を読み替え表に入れない（山なみが読み込み時に自分で着地して、アドレスをその形に書き換えるため）。
    # 旧ページで共有された素のIDのアドレスは、下の legacy_hash（山なみより前に #issue-… へ書き換える）が受ける
    mapping = dict(sorted(mapping.items()))
    for target in set(mapping.values()):
        if target not in new_ids:
            raise ValueError(f"型のページ: 読み替えの行き先が無い id です {target}")
    alias = alias.replace(m.group(1), json.dumps(mapping, ensure_ascii=False))
    reading_shim = (
        "window.FukushutoReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return false;"
        "for(var d=t.closest('details');d;d=d.parentElement&&d.parentElement.closest('details'))d.open=true;return true;}};")
    glue = (
        "(function(){var fold=document.getElementById('planet-fold');var started=false;"
        "function start(){if(started)return;started=true;" + bridge + "\n}"
        "if(fold){fold.addEventListener('toggle',function(){if(fold.open)start();});if(fold.open)start();}"
        "window.addEventListener('beforeprint',function(){var c=document.getElementById('bg-classroom');if(c)c.open=true;});"
        "var v2=document.getElementById('vote-section'),r=document.getElementById('vote-result');"
        "if(v2&&r&&r.style.display==='block')v2.open=true;"
        # 旧ページの「論点ボタン」を、プログラムが押す動き（ev.isTrusted が偽）だけ止める。人の操作は止めない
        "document.addEventListener('click',function(ev){if(ev.isTrusted)return;var b=ev.target.closest&&ev.target.closest('#list button');"
        "if(!b)return;ev.stopPropagation();ev.preventDefault();},true);"
        "function openHash(){var h=decodeURIComponent(location.hash.slice(1));var el=h&&document.getElementById(h);if(!el)return;"
        "for(var p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}"
        "requestAnimationFrame(function(){el.scrollIntoView({block:'start',behavior:'instant'});});}"
        "window.addEventListener('hashchange',openHash);openHash();})();")
    restore = (
        "(function(){var first=location.hash;function restore(){var id=decodeURIComponent(first.slice(1));"
        "if(/^#issue-/.test(first)&&location.hash!==first&&document.getElementById(id)){history.replaceState(null,'',first);"
        "window.dispatchEvent(new HashChangeEvent('hashchange'));}}"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',restore);else restore();})();")
    issue_ids = json.dumps([i[len("issue-"):] for i in sorted(new_ids) if i.startswith("issue-")], ensure_ascii=False)
    legacy_hash = (f"(function(){{var ids={issue_ids},h=decodeURIComponent(location.hash.slice(1));"
                   "if(ids.indexOf(h)>=0)history.replaceState(null,'','#issue-'+h);})();")
    out = out.replace('<body class="fukushuto-type">\n', f'<body class="fukushuto-type">\n<script>{legacy_hash}</script>\n', 1)
    # 投票後のカード用に、結果を出した直後に合図を1つ出す（送信・保存・件数には触れない。カードは公開JSONを読むだけ）
    signal = "selIssue=issueIdx;\n    step1.style.display='none';"
    if vote_js.count(signal) != 1:
        raise ValueError("型のページ: 投票の結果表示の位置が見つかりません")
    vote_js = vote_js.replace(signal, "selIssue=issueIdx;\n    document.dispatchEvent(new CustomEvent('fukushuto-vote:result',{detail:{issueIdx:issueIdx}}));\n    step1.style.display='none';", 1)
    tail = (f'<script>{reading_shim}</script>\n<script src="fukushuto-minority-card.js?v={MINORITY_CARD_VERSION}"></script>\n<script>{vote_js}</script>\n'
            f'<script>{glue}</script>\n<script>{alias}</script>\n<script>{restore}</script>\n')
    out = out.replace('<script src="share-x-btn.js"></script>', tail + '<script src="share-x-btn.js"></script>', 1)
    try:
        from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415
    except ImportError:
        from .bukatsu_redesign.x_embeds import add_x_embeds  # type: ignore[no-redef]  # noqa: PLC0415

    return L.close_void_tags_everywhere(add_x_embeds(out))
