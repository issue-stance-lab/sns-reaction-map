#!/usr/bin/env python3
"""自転車の青切符ページを「型」（docs/site-type.css）の並びに組み直す。

build_bike_redesign.build() が作った新デザインのページ（冒頭・山なみ・6論点の読書面・背景・潮目・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
皇室典範（scripts/koshitsu_type_page.py）・生成AIと著作権と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 制度の説明 → 論点ごとの理由（山なみ）→ 資料との照合 →
推移 → 調査方法 → 次の疑問。同じ内容は1回だけ出す。
外したもの・まとめたものは `調査/2026-12-26_自転車の青切符の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、議論の山なみ（開くと動く）、
X投稿の埋め込み、古いリンク（旧アンカー）の読み替え、次に読むテーマ・記事のクリック計測。
型のCSS（docs/site-type.css）と docs/bike-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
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
try:
    from . import minority_card_lib as MC
except ImportError:
    import minority_card_lib as MC  # type: ignore[no-redef]

E, T, one, fold, fix = L.E, L.T, L.one, L.fold, L.fix
TOPIC = "bike-blue-ticket"
PAGE_NAME = "bike-blue-ticket-reaction-map.html"
KEYS = ["enforcement_support", "infrastructure_first", "neutral"]  # 山なみのデータでの立場の名前
SHORT = ["賛成", "反対", "どちらでもない"]  # 冒頭の凡例と同じ
CLS = ["c-yes", "c-no", "c-mid"]
ROWNAME = {"enforcement-support": "取締り強化", "infrastructure-first": "インフラ", "rule-ambiguity": "ルール曖昧",
           "license-requirement": "免許制", "road-safety": "車道の不安", "other": "その他"}
# 型の並びで置き場所が変わった、旧ページのアンカーの行き先
ALIAS_REMAP = {"bike-open": "first-view", "bike-blue-ticket-reading": "bike-blue-ticket-reading", "bike-blue-ticket-background": "system",
               "bop-count": "split", "bop-age": "system", "bop-fines": "system", "bop-warning": "system", "bop-after": "system",
               "cap-trend": "trend", "bike-blue-ticket-tide-widget": "trend", "cap-method": "method", "theme-articles": "next"}
PLANET_SELECTORS = ("#planet-block", ".cap-planet", ".cap-research")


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
        if i.startswith("bop-"):
            out[i] = "system"
        elif i.startswith("cap-trend") or i.startswith("bike-blue-ticket-tide") or i.startswith("tide-"):
            out[i] = "trend"
        elif i.startswith("fb-") or i.startswith("bg-"):
            out[i] = "system"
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
    ST = [next(x["label"] for x in planet["stances"] if x["key"] == k) for k in KEYS]  # 内訳の文の中の名前
    total = [next(x["count"] for x in planet["stances"] if x["key"] == k) for k in KEYS]
    if sum(total) != opinions:
        raise ValueError("型のページ: 立場の合計が意見数と合いません")
    bop = one("#bop-count")
    order_names = [T(x.select_one(".bop-issue__name")).replace("5つの論点のどれにも入らないもの", "").strip() for x in bop.select("li.bop-issue")]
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
    for li, i in zip(bop.select("li.bop-issue"), issues):
        if int(T(li.select_one("b")).replace("件", "").replace(",", "")) != i["count"]:
            raise ValueError(f"型のページ: 冒頭の論点の件数が山なみのデータと違います {i['id']}")
    slug = L.slug
    missing = [slug(i) for i in issues if slug(i) not in ROWNAME]
    if missing:
        raise ValueError(f"型のページ: 論点の短い名前がありません {missing}。ROWNAME に足してください")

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
        L.split_row(ROWNAME[slug(i)], i["count"], [i["stances"][k] for k in KEYS], SHORT, SHORT, CLS, href=f'#issue-{i["id"]}', minpct=40) for i in issues)
    split_table = L.split_table([(i["key"], i["count"], [i["stances"][k] for k in KEYS]) for i in issues] + [("全体", opinions, total)], SHORT)
    split_table = split_table.replace('<div class="tablewrap">', '<div class="tablewrap bp-sns">', 1)
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(SHORT[k])}</li>' for k in range(3))

    # ---------------- 投票 ----------------
    topic1, choices = L.read_vote(fv)
    if len(choices) != 4:
        raise ValueError("型のページ: 最初の投票の選択肢が4つではありません")
    vote2 = one("#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(":scope > p", vote2))
    step1, step2, result = str(one("#vote-step1", vote2)), str(one("#vote-step2", vote2)), str(one("#vote-result", vote2))
    storage = '<p class="vote-storage-note note">' + E(T(one("p.vote-storage-note", vote2))) + "</p>"

    # ---------------- 両側の理由 ----------------
    pair_h = T(fv.select_one(".fv-reasons h2")).replace("両側の一番多い理由", "").strip()
    side_issue = {"yes": "enforcement-support", "no": "other"}  # 反対側の一番多い理由（制度そのものに反対）は「その他」の論点で最も多い区分
    for v in side_issue.values():
        if f"issue-{TOPIC}-{v}" not in {"issue-" + i["id"] for i in issues}:
            raise ValueError(f"型のページ: 両側の理由の論点が見つかりません {v}")
    pair = L.pair_html(fv, lambda side: (f"#issue-{TOPIC}-{side_issue[side]}", "この理由が多い論点を読む →"))
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # ---------------- 結論・制度 ----------------
    status_b = T(fv.select_one(".fv-status b"))
    status_text = T(fv.select_one(".fv-status")).replace(status_b, "", 1).strip()
    age_short = T(one("#bop-age .bop-answer__short"))
    age_hint = T(one("#bop-age .bop-hint"))
    fines_short = T(one("#bop-fines .bop-answer__short"))
    warn_short = T(one("#bop-warning .bop-answer__short"))
    if not fines_short.startswith("主な例で"):
        raise ValueError("型のページ: 反則金の答えの書き方が変わりました")
    answer = f'{age_short}反則金は{fines_short.rstrip("。")[:-2] if fines_short.endswith("です。") else fines_short.rstrip("。")}です。{warn_short}'
    answer = answer.replace("主な例で、", "主な例で")
    flow_aria = one("[role=img][aria-label^='主な反則金']", fv)["aria-label"]
    fines_big = [T(b) for b in fv.select(".fv-step b")]
    fines_what = [T(x) for x in fv.select(".fv-when span")]
    if not fines_big or len(fines_big) != len(fines_what):
        raise ValueError("型のページ: 反則金の3つの数字が読めません")
    flow_html = ('<div class="flow" role="img" aria-label="%s">' % E(flow_aria)
                 + "".join(f"<div><b>{E(b)}</b><span>{E(w)}</span></div>" for b, w in zip(fines_big, fines_what)) + "</div>")
    flow_note = T(fv.select_one(".fv-note"))

    age_rows = "".join(f'<li><b>{E(b["data-title"])}</b><br/><span class="note">{E(b["data-body"])}</span></li>' for b in s.select("#bop-age [data-bop-age]"))
    age_src = fix(one("#bop-age .bop-sources"))
    age_card = (f'<div class="card"><p class="kicker">対象年齢</p><h3>何歳から？</h3><p><b>{E(age_short)}</b></p><p>{E(age_hint)}</p>'
                f'<ul class="plainlist">{age_rows}</ul><p class="note">{"".join(str(c) for c in age_src.children)}</p></div>')
    fines = []
    for li in s.select("#bop-fines-list li.bop-fine"):
        a = li.select_one("a.bop-fine__src")
        fines.append((T(li.select_one(".bop-fine__name")), T(li.select_one(".bop-fine__amount")), T(a), a["href"]))
    if not fines:
        raise ValueError("型のページ: 反則金の一覧が読めません")
    fines_tbl = ('<div class="tablewrap"><table class="counts"><thead><tr><th>違反</th><th class="r">反則金</th><th>出典</th></tr></thead><tbody>'
                 + "".join(f'<tr><th scope="row">{E(n)}</th><td class="r">{E(a)}</td><td><a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(t)}</a></td></tr>'
                           for n, a, t, u in fines) + "</tbody></table></div><p class=\"note\">主な例で、全部ではありません。</p>")
    steps = ""
    for li in s.select("#bop-after li.bop-step"):
        a = li.select_one("a")
        steps += (f'<li><b>{E(T(li.select_one("strong")))}</b><br/>{E(T(li.select_one("p")))} '
                  f'<a href="{E(a["href"])}" target="_blank" rel="noopener noreferrer">{E(T(a))}</a></li>')
    if not steps:
        raise ValueError("型のページ: 切られた後の手順が読めません")
    after_short = T(one("#bop-after .bop-answer__short"))
    lic = one("#bop-after .bop-license")
    lic_a = lic.select_one("a")
    lic_text = T(lic).replace(T(lic_a), "").strip()
    after_card = (f'<div class="card"><p class="kicker">切られた後</p><h3>切られたら、どうする？</h3><p><b>{E(after_short)}</b></p><ol class="plainlist">{steps}</ol>'
                  f'<p class="note">{E(lic_text)} <a href="{E(lic_a["href"])}" target="_blank" rel="noopener noreferrer">{E(T(lic_a))}</a></p></div>')
    w = one("#bop-warning")
    warn_ps = [T(p) for p in w.find_all("p", recursive=False) if "bop-answer__short" not in p.get("class", []) and "bop-sources" not in p.get("class", [])]
    warn_links = "".join(f'<li><a href="{E(a["href"])}" target="_blank" rel="noopener noreferrer">{E(T(a))}</a></li>' for a in w.select("p.bop-sources a"))
    cap_t = one(".bop-cells", w)["aria-label"]
    warn_card = (f'<div class="card"><p class="kicker">運用の実際</p><h3>違反したら、必ず切られる？</h3><p><b>{E(warn_short)}</b></p>'
                 + f"<p>{E(warn_ps[0])}</p><p><b>{E(cap_t)}</b></p>" + "".join(f"<p>{E(t)}</p>" for t in warn_ps[1:])
                 + f'<ul class="plainlist">{warn_links}</ul></div>')
    faq_items = ""
    for d in s.select("#bop-faq details.bop-faq__item"):
        body = fix(d)
        sm = body.find("summary").extract()
        faq_items += f'<details class="qa1" id="{d["id"]}"><summary>{E(T(sm))}</summary>{"".join(str(c) for c in body.children)}</details>'
    if not faq_items:
        raise ValueError("型のページ: 冒頭の短答が読めません")
    src_fold = fix(one("footer.bop-foot details.theme-list-fold"))
    src_lead = T(one("footer.bop-foot > p"))
    src_sum = src_fold.find("summary").extract()

    bg = one("#bike-blue-ticket-background")

    def bg_fold(rid, keep_buttons=False):
        r = one("#" + rid, bg)
        h = "".join(str(c) for c in fix(one(".fb-body", r), keep_buttons=keep_buttons).children)
        for a_, b_ in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv"), ("fb-editorial", "kv")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        return fold(rid, E(T(r.select_one(".fb-title"))), E(T(r.select_one(".fb-sum"))), h)

    # ---------------- 論点ごと ----------------
    panels, unpub = L.panel_html(issues, ST)
    if unpub:
        raise ValueError(f"型のページ: 理由が未公開の論点があります {unpub}。型のページの文を確かめ直してください")
    findings = one("#findings")
    fd = fix(findings)
    findings_fold = fold("findings", E(T(findings.select_one("h2"))), "", "".join(str(c) for c in fd.children if "panel-title" not in (getattr(c, "get", lambda *_: None)("class") or [])))
    planet_node = one("div.cap-planet, section.cap-planet", one("#bike-blue-ticket-reading .fr-map"))
    prog = one("div.cap-planet-progress", one("#bike-blue-ticket-reading .fr-map"))
    planet_scripts = "".join(str(x) for x in one("#bike-blue-ticket-reading .fr-map").find_all("script", recursive=False))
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

    # ---------------- 推移（前の収集の回と今回の2回分） ----------------
    td = L.tide_data()
    tr = L.tide_html(td, ["c-yes", "c-no"], stance_label="賛成と反対の割合")
    tide_headline = T(one("[data-tide-headline]"))
    tide_samples = [T(x) for x in s.select("[data-tide-sample]")]
    if len(tide_samples) < 2:
        raise ValueError("型のページ: 推移の注記が読めません")

    # ---------------- 調査方法 ----------------
    trust = fix(one("#cap-method aside.article-trust"))
    detail = fix(one("#detail-data details"))
    detail_sum = detail.find("summary").extract()
    next_note = T(bop.select_one(".bop-count__updated")).split("・次回の収集予定")[0]  # 過ぎると古くなる予定は、型のページに載せない
    other_lead = T(bop.select_one(".bop-other__lead"))
    other_items = [(T(li).replace(T(li.select_one("b")), "").strip(), T(li.select_one("b"))) for li in bop.select(".bop-other li")]

    # ---------------- 次の疑問 ----------------
    idx = L.index_soup()
    nexts = L.next_cards(idx, L.related_pages())
    art_pages = []
    for a in s.select('#theme-articles a[href^="articles/"]'):
        if a["href"] != "articles/index.html" and a["href"] not in art_pages:
            art_pages.append(a["href"])
    arts = L.article_cards(art_pages)
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crosslinks = " ".join(T(p) for p in s.select("aside.theme-crosslinks p"))
    crumb = s.select("nav.theme-breadcrumb a")
    crumb_cat, crumb_href = (T(crumb[1]), crumb[1]["href"]) if len(crumb) > 1 else ("暮らし・交通", "./#topics")

    # H1 は本番の題名（configs/theme-seo.json の display_headline）と文字まで同じにする。入力のページの h1 と文字が合うことを確かめる
    h1_text = T(one("h1")).replace(" ", "")
    if h1_text != "自転車の青切符、何歳から・いくら？切られた後の払い方と、SNSで意見が分かれる理由":
        raise ValueError("型のページ: 見出し（H1）が変わりました。題名と合わせ直してください")
    h1_html = "自転車の青切符、<em>何歳から</em>・いくら？"
    h1_sub = "切られた後の払い方と、SNSで意見が分かれる理由"
    pending = "" if status_b == "実施中" else " pending"

    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_href)}">{E(crumb_cat)}</a> › 自転車の青切符</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}<small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="bop-answer"><b class="enacted{pending}">{E(status_b)}</b>{E(answer)}<span class="who">{E(status_text)}</span></p></section>\n'
        '<div class="fold1">\n'
        '<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>論点を変えると、多い立場が入れ替わる</h2>'
        f'<p class="note">Xの公開投稿のうち意見{opinions:,}件（{jstart}〜{jend}）。</p><ul class="legend4">{legend}</ul><ul class="stack bp-sns">{split_rows}</ul>'
        f'<p class="note src-line">収集{collected:,}件・更新{jd}　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + L.vote_q1(topic1, choices)
        + f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と賛否の2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{step1}{step2}{storage}{result}</div></details>'
        "</section>\n</div>\n")
    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "制度"), ("bike-blue-ticket-reading", "論点ごとの理由"),
                   ("check", "資料と照合"), ("trend", "推移"), ("method", "調査方法"), ("next", "次の疑問")])
    counts_fold = fold("split-counts", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数と割合",
                       f'<p class="note">帯に書いた立場は、その行でいちばん多い立場です。立場ごとの件数は、表の最後の「全体」の行で見られます。</p>{split_table}'
                       f'<p class="note">{E(T(bop.select_one(".bop-count__caption")))}。{E(T(bop.select_one(".bop-count__poll")))}</p>'
                       f'<p class="note"><b>{E(other_lead)}</b>「その他」の中身（理由の区分）：' + "、".join(f"{E(a)}{E(b)}" for a, b in other_items) + "。</p>")
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    system = ('<section class="sec" id="system"><h2><small>制度の詳しい説明</small>何歳から？いくら？切られたらどうなる？</h2>'
              f'{flow_html}<p class="note">{E(flow_note)}</p><div class="cards c2">{age_card}{after_card}</div><div class="cards c2">{warn_card}</div>'
              + fold("bop-fines-list", E(T(one("#bop-fines-list summary"))), "", fines_tbl) + fold("bop-faq", "歩道・手信号・支払いの短答", f"{faq_items.count('<details')}件", faq_items)
              + fold("", E(T(src_sum)), "", f'<p class="note">{E(src_lead)}</p>' + "".join(str(c) for c in src_fold.children))
              + "".join(bg_fold(r) for r in ["bg-system", "bg-why", "bg-timeline", "bg-faq"])
              # 授業・ディベート用の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
              + "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n")
    reading = ('<section class="sec" id="bike-blue-ticket-reading"><h2><small>論点ごとの理由</small>論点ごとに、何を理由にしている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>' + findings_fold
               + fold("planet-fold", "議論の山なみ（動く図）", "山の幅は意見の件数、高さは強い言い方を含む投稿の割合。押すと下の論点に移ります",
                      f"<!-- PLANET_SECTION_START -->{planet_html}<!-- PLANET_SECTION_END -->")
               + panels + "</section>\n")
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>' + "".join(L.evid(d) for d in claims)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(L.evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(L.evid(d) for d in sunk)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children)) + "</section>\n")
    trend = ('<section class="sec" id="trend"><h2><small>推移</small>前の収集の回から、どう動いた？</h2>'
             f'<p class="qline">{E(tide_headline)}</p>{tr["bars"]}{tr["stance_table"]}'
             f'<p class="note"><b>1回分の件数が少ないので、数件の違いでも割合は大きく動きます。</b>比べているのは直近の2回だけです。{E(tide_samples[0])}</p>'
             + tr["issue_fold"].replace("</div></details>", f'<p class="note">{E(tide_samples[1])}</p></div></details>') + "</section>\n")
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">Yahoo!リアルタイム検索で集めたXの公開投稿{collected:,}件をAIで分類し、意見と判定した{opinions:,}件を数えています。</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("", E(T(detail_sum)), "", "".join(str(c) for c in detail.children)) + f'<p class="note">{E(next_note)}</p></section>\n')
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           + (f'<p class="note">{E(crosslinks)}</p>' if crosslinks else "")
           + f'<section id="theme-articles"><h3 class="sub-h">このテーマの記事</h3><div class="cards c2">{arts}</div>'
           '<p class="note"><a data-article-entry="theme" href="articles/index.html">記事の一覧へ →</a></p></section>'
           f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url={C.PAGE}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + trend + method + nxt + "</div>\n"
    return _assemble(page, main_inner, root)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    out = L.assemble(page, main_inner, css_name="bike-type.css", meta_name="bike-type", body_class="bike-type",
                     layout_meta='<meta name="bike-layout" content="redesign-v1"/>', scripts="")
    planet_style = f'\n<style id="legacy-planet-css">{L.planet_css(root, "scripts/bike_redesign", PLANET_SELECTORS, (":root", "body.bike-layout"))}</style>'
    for tag in ('<link rel="stylesheet" href="bike-type.css?v=1"/>', '<link rel="stylesheet" href="bike-type.css?v=1">'):
        if tag in out:
            out = out.replace(tag, tag + planet_style, 1)
            break
    if "legacy-planet-css" not in out:
        raise ValueError("型のページ: 型のCSSの読み込みが見つかりません")
    out = re.sub(r"<style>\.x-embed\{.*?</style>\s*", "", out, flags=re.S)  # X埋め込みの style は add_x_embeds が足し直す（二重にしない）

    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='bike-blue-ticket-issue-stance-v1'" in t), None)
    tracking = next((t for k, t in scripts if k == "related-theme-tracking"), None)
    entry_js = next((t for k, t in scripts if k == "article-entry-tracking"), "")
    if not (alias and bridge and vote_js and tracking):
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
        "window.BikeReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return false;"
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
    out = out.replace('<body class="bike-type">\n', f'<body class="bike-type">\n<script>{legacy_hash}</script>\n', 1)
    tail = (f'<script id="related-theme-tracking">{tracking}</script>\n<script>{reading_shim}</script>\n<script>{vote_js}</script>\n'
            f'<script id="article-entry-tracking">{entry_js}</script>\n<script>{glue}</script>\n<script>{alias}</script>\n<script>{restore}</script>\n')
    out = out.replace('<script src="share-x-btn.js"></script>', tail + '<script src="share-x-btn.js"></script>', 1)
    try:
        from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415
    except ImportError:
        from .bukatsu_redesign.x_embeds import add_x_embeds  # type: ignore[no-redef]  # noqa: PLC0415

    # 投票後のカード「投稿で語られた割合」（読むだけ。scripts/minority_card_lib.py）
    return MC.wire_page(L.close_void_tags_everywhere(add_x_embeds(out)), TOPIC)
