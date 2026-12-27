#!/usr/bin/env python3
"""部活動の地域移行のページを「型」（docs/site-type.css）の並びに組み直す。

build_bukatsu_redesign_v2.build() が作った新デザインのページ（冒頭・山なみ・7論点の読書面・背景・推移・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
皇室典範・自転車の青切符・副首都・学校のあだ名禁止・辺野古と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 制度と費用（いつから・費用・問題点・日程・背景）→ 論点ごとの理由（山なみ）→
資料との照合 → 推移（19回分の動くグラフは折りたたみの中に残す）→ 調査方法 → 次の疑問。同じ内容は1回だけ出す。
外したもの・まとめたものは `調査/2026-12-26_部活動の地域移行の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、議論の山なみ（開くと動く）、推移の動くグラフ、自治体の絞り込み、
X投稿の埋め込み、古いリンク（旧アンカー）の読み替え、次に読むテーマ・記事のクリック計測。
型のCSS（docs/site-type.css）と docs/bukatsu-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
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
TOPIC = "bukatsu-chiiki"
PAGE_NAME = "bukatsu-chiiki-reaction-map.html"
KEYS = ["移行支持", "条件付き・改善要求", "慎重・反対", "中立・情報"]  # 山なみのデータでの立場の名前（内訳の文・読み上げの中の名前）
SHORT = ["移行支持", "条件付き", "慎重・反対", "中立・情報"]  # 冒頭の凡例と同じ（帯の中・表の見出し）
CLS = ["c-yes", "c-yes2", "c-no", "c-mid"]
SIDE_ISSUE = "kyoiku"  # 両側の最初の1画面の理由が多い論点（教育的意義・機会）
UNPUBLISHED = ("地域格差", "その他")  # 理由の内訳が未公開の論点（現行と同じ扱い）
# 型の並びで置き場所が変わった、旧ページのアンカーの行き先
ALIAS_REMAP = {"bukatsu-open": "first-view", "bko-count": "split", "bukatsu-chiiki-background": "system", "cap-trend": "trend",
               "cap-method": "method", "detail-data": "method", "article-trust-title": "method", "cap-trend-title": "trend"}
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
        if i in ("fv-vote-title", "fv-recent"):
            out[i] = "vote"
        elif i == "fv-related":
            out[i] = "next"
        elif i in ("fv-questions", "fv-question"):
            out[i] = "first-view"
        elif i.startswith("bko-count"):
            out[i] = "split"
        elif i.startswith(("cap-trend", "tide-", "trend-")):
            out[i] = "trend"
        elif i.startswith(("bko-", "fb-", "bg-")):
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
    total = [next(x["count"] for x in planet["stances"] if x["key"] == k) for k in KEYS]
    if sum(total) != opinions:
        raise ValueError("型のページ: 立場の合計が意見数と合いません")
    cnt = one("#bko-count")

    def issue_name(li):
        flag = li.select_one(".bko-flag")
        return T(li.select_one(".bko-issue__name")).replace(T(flag) if flag else "", "").strip()

    order_names = [issue_name(li) for li in cnt.select("li.bko-issue")]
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
    for li, i in zip(cnt.select("li.bko-issue"), issues):
        if int(T(li.select_one("b")).replace("件", "").replace(",", "")) != i["count"]:
            raise ValueError(f"型のページ: 冒頭の論点の件数が山なみのデータと違います {i['id']}")
    unpub_names = [issue_name(li) for li in cnt.select("li.bko-issue") if li.select_one(".bko-flag")]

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
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(SHORT[k])}</li>' for k in range(4))

    # ---------------- 投票 ----------------
    topic1, choices = L.read_vote(fv)
    if len(choices) != 4:
        raise ValueError("型のページ: 最初の投票の選択肢が4つではありません")
    vote2 = one("#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(":scope > p", vote2))
    vote_msg = str(one("#vote-msg", vote2))  # 送信に失敗したときの表示欄（alert の代わり）
    step1, step2, result = str(one("#vote-step1", vote2)), str(one("#vote-step2", vote2)), str(one("#vote-result", vote2))
    note = vote2.select_one("p.vote-storage-note")
    storage = '<p class="vote-storage-note note">' + E(T(note) if note else "※ サイト参加者の集計であり、世論調査ではありません。回答と、24時間の重複防止用に一方向変換した接続元情報をサーバーに保存します。") + "</p>"

    # ---------------- 両側の理由 ----------------
    pair_h = T(fv.select_one(".fv-reasons h2")).replace("両側の一番多い理由", "").strip()
    side_id = f"{TOPIC}-{SIDE_ISSUE}"
    if side_id not in {i["id"] for i in issues}:
        raise ValueError(f"型のページ: 両側の理由の論点が見つかりません {side_id}")
    pair = L.pair_html(fv, lambda side: (f"#issue-{side_id}", "この理由が多い論点を読む →"))
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # ---------------- 制度（冒頭の答え） ----------------
    opening = one("#bukatsu-open")
    status_b = T(fv.select_one(".fv-status b"))  # 最初の1画面の印（configs/first-view.json）。検査が同じ設定から作り直して照合する
    status_span = T(opening.select_one(".bko-status span"))
    fv_status_text = T(fv.select_one(".fv-status")).replace(T(fv.select_one(".fv-status b")), "", 1).strip()
    ans = {k: one(f"article.bko-answer--{k}", opening) for k in ("when", "cost", "issues")}

    def a_short(a):
        return T(a.select_one(".bko-answer__short"))

    def a_body(a):
        return T(a.select_one(".bko-answer__body"))

    answer = a_short(ans["when"]) + fv_status_text + "。"
    who = status_span.split("。")[0] + "。"
    name_note = T(opening.select_one(".bko-name-note"))

    steps_sec = one("#bko-steps", opening)
    policy = [(T(r.select_one("dt")), T(r.select_one("dd"))) for r in steps_sec.select(".bko-policy__row")]
    policy_html = "".join(f"<p><b>{E(a)}：</b>{E(b)}</p>" for a, b in policy)
    target_note = T(steps_sec.select_one(".bko-steps__target"))
    steps = [(T(li.select_one("time")), T(li.select_one(".bko-step__state")), T(li.select_one("strong")), T(li.select_one("p")), "bko-step--current" in li["class"])
             for li in steps_sec.select("li.bko-step")]
    if not steps or sum(1 for x in steps if x[4]) != 1:
        raise ValueError("型のページ: 日程の「いまここ」が1つではありません")
    steps_html = '<ol class="steps4">' + "".join(
        f'<li{" class=now" if now else ""}><b class="n">{n}</b><div><p class="lb">{E(lb)}</p><p class="note">{E(date)}（{E(state)}）'
        + ('<span class="here">いまここ</span>' if now else "") + f"</p><p>{E(body)}</p></div></li>"
        for n, (date, state, lb, body, now) in enumerate(steps, 1)) + "</ol>"
    steps_checked = T(steps_sec.select_one(".bko-steps__checked"))
    steps_src = "".join(f"<li>{str(a)}</li>" for a in fix(steps_sec.select_one(".bko-steps__sources")).find_all("a"))
    aside_src = "".join(f"<li>{str(a)}</li>" for a in fix(one("aside.bko-sources", opening)).find_all("a"))
    count_caption = T(cnt.select_one(".bko-count__caption"))
    count_poll = T(cnt.select_one(".bko-count__poll"))
    count_note = T(cnt.select_one(".bko-count__note"))
    next_note = T(cnt.select_one(".bko-count__updated")).split("次の更新予定")[0].strip()  # 過ぎると古くなる予定は、型のページに載せない

    def issue_link_list(a, only_issue=False):
        links = a.select("a.bko-issue-link" if only_issue else "a.bko-issue-link, a.bko-answer__link")
        return "".join(
            f'<li><a href="{E(x["href"])}"' + (f' data-opening-issue="{E(x["data-opening-issue"])}"' if x.get("data-opening-issue") else "")
            + f">{E(T(x).rstrip(' →'))} →</a></li>" for x in links)

    def answer_block(h, a):
        return f'<h3 class="sub-h">{E(h)}</h3><p><b>{E(a_short(a))}</b>{E(a_body(a))}</p><ul class="plainlist">{issue_link_list(a)}</ul>'

    bg = one("#bukatsu-chiiki-background")

    def bg_fold(rid, keep_buttons=False):
        r = one("#" + rid, bg)
        body = one(".fb-body", r)
        h = "".join(str(c) for c in fix(body, keep_buttons=keep_buttons).children)
        for a_, b_ in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv"), ("fb-editorial", "kv"), ("fb-muni", "counts"), ("fb-unverified", "plainlist")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        h = re.sub(r'<div class="fb-muni-wrap">(.*?)</div>', r'<div class="tablewrap">\1</div>', h, flags=re.S)
        return fold(rid, E(T(r.select_one(".fb-title"))), E(T(r.select_one(".fb-sum"))), h)

    # ---------------- 論点ごと ----------------
    panels, unpub = L.panel_html(issues, KEYS)
    if sorted(unpub) != sorted(by_key[n]["id"] for n in unpub_names):
        raise ValueError(f"型のページ: 理由が未公開の論点が冒頭の印と合いません {unpub}")

    def text_fold(sec_id):
        sec = one("#" + sec_id)
        d = fix(sec)
        for x in d.select(".panel-title"):
            x.decompose()
        for x in d.select("h3"):
            x.name = "h4"
        return fold(sec_id, E(T(sec.select_one("h2"))), "", "".join(str(c) for c in d.children))

    findings_fold = text_fold("findings")
    opinions_fold = text_fold("opinions")
    fr_map = one("#bukatsu-chiiki-reading .fr-map")
    planet_node = one("section.cap-planet", fr_map)
    prog = one("div.cap-planet-progress", fr_map)
    planet_scripts = "".join(str(x) for x in fr_map.find_all("script", recursive=False))
    if "window.PLANET_DATA=" not in planet_scripts:
        raise ValueError("型のページ: 山なみのデータが見つかりません")
    planet_html = f'<div class="legacy-planet">{planet_node}{prog}{planet_scripts}</div>'

    # ---------------- 照合 ----------------
    claims, checks, sunk, veins = L.collect("details.fr-claim"), L.collect("details.fr-check"), L.collect("details.fr-sunk-item"), L.collect("details.fr-vein")
    if len(claims) != len(planet["claims"]) or len(claims) != len(public["claim_verification"]["claims"]):
        raise ValueError(f"型のページ: 主張の数が合いません {len(claims)} / {len(planet['claims'])}")
    if len(sunk) != len(public["ocean_layer"]["sunk_continents"]) or len(veins) != len(public["ocean_layer"].get("veins", [])):
        raise ValueError(f"型のページ: 資料にしかない話・重なる心配の数が合いません {len(sunk)} / {len(veins)}")
    about = fix(one("details.fr-evidence-about"))
    about.find("summary").extract()
    unver = fix(one("#bg-unverified .fb-body", bg))
    fr_footer = T(one("#bukatsu-chiiki-reading > p.fr-footer"))

    # ---------------- 推移 ----------------
    tp = one("#bukatsu-chiiki-trend-panel-stance")
    th_names = [T(x.select_one(".trend-full")) for x in tp.select("table.trend-table thead th")[2:]]
    if sorted(th_names) != sorted(KEYS):
        raise ValueError(f"型のページ: 推移の表の立場の名前が変わりました {th_names}")
    col = [th_names.index(k) for k in KEYS]  # 表の列 → 冒頭の並び
    rows_t = []
    for tr in tp.select("table.trend-table tbody tr"):
        th = T(tr.find("th"))
        tds = tr.find_all("td")
        n = int(re.search(r"([\d,]+)", T(tds[0])).group(1).replace(",", ""))
        cs = []
        for td in [tds[1 + c] for c in col]:
            m = re.search(r"([\d.]+)%\s*[（(]([\d,]+)件", T(td))
            cs.append((float(m.group(1)), int(m.group(2).replace(",", ""))))
        if sum(c for _, c in cs) != n:
            raise ValueError(f"型のページ: 推移の表の件数の合計が意見数と合いません {th}")
        rows_t.append((th, n, cs))
    if len(rows_t) < 2:
        raise ValueError("型のページ: 推移の表が2回分に足りません")
    prev, cur = rows_t[-2], rows_t[-1]

    def tbar(r):
        segs = "".join(f'<i class="{CLS[k]}" style="flex:{r[2][k][1]} 1 0"></i>' for k in range(4) if r[2][k][1])
        return f'<li><span class="nm">{E(r[0])}<small>{r[1]}件</small></span><span class="sbar" aria-hidden="true">{segs}</span></li>'

    trend_lead = T(tp.select("p.trend-lead")[0])
    trend_prev = T(one("p.trend-prev", tp))
    trend_notes = [T(x) for x in tp.select("ul.trend-note li")]
    switch_note = next((x for x in trend_notes if "分類に使うAIを切り替えました" in x), "")
    sample_note = next((x for x in trend_notes if x.startswith("Xの投稿サンプルの構成比")), "")
    cap_trend_note = T(one(".cap-trend-note"))
    trend_widget = one("#bukatsu-chiiki-trend")  # 19回分の動くグラフ（元のまま。外部の埋め込みが指すタブの id も中にある）
    css_m = re.search(r"/\* TREND_CARD_START \*/.*?/\* TREND_CARD_END \*/", page, re.S)
    if not css_m:
        raise ValueError("型のページ: 推移のカードの見た目（TREND_CARD の CSS）がありません")
    trend_css = f'<style id="legacy-trend-css">{css_m.group(0)}</style>'
    trend_fold = fold("bukatsu-chiiki-trend-more", f"{len(rows_t)}回分の動くグラフと表", f"{rows_t[0][0]}〜{cur[0]}。立場・論点の切り替え、変化の再生",
                      f'<div class="update-dashboard"><!-- TREND_CARD_START -->{str(trend_widget)}<!-- TREND_CARD_END --></div>', "trend-wrap")

    # ---------------- 調査方法 ----------------
    trust = fix(one("#cap-method aside.article-trust"))
    cap_full = one("p.cap-full")
    cap_full_a = fix(cap_full.select_one("a"))
    cap_full_note = T(cap_full.select_one("span"))
    detail = fix(one("#detail-data"))
    detail_h = detail.find("h2").extract()
    for x in detail.select(".panel-title"):
        x.decompose()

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
    crumb_cat, crumb_href = (T(crumb[1]), crumb[1]["href"]) if len(crumb) > 1 else (T(one(".bko-crumb span")).split("／")[0].strip(), "./#topics")

    # H1 は本番の題名（configs/theme-seo.json の display_headline）と文字まで同じにする。入力のページの h1 と文字が合うことを確かめる
    h1_sub = "費用・問題点と、意見が分かれる理由"
    if T(one("h1", opening)).replace(" ", "") != "部活動の地域移行はいつから？" + h1_sub:
        raise ValueError("型のページ: 見出し（H1）が変わりました。題名と合わせ直してください")
    h1_html = "部活動の地域移行は<em>いつから</em>？"

    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_href)}">{E(crumb_cat)}</a> › 部活動の地域移行</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}<small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="bko-answer"><b class="enacted">{E(status_b)}</b>{E(answer)}<span class="who">{E(who)}</span></p></section>\n'
        '<div class="fold1">\n'
        '<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>論点を変えると、多い立場が変わる</h2>'
        f'<p class="note">Xの公開投稿のうち意見{opinions:,}件（{jstart}〜{jend}）。</p><ul class="legend4">{legend}</ul><ul class="stack">{split_rows}</ul>'
        f'<p class="note src-line">収集{collected:,}件・更新{jd}　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + L.vote_q1(topic1, choices)
        + f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と立場の2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{vote_msg}{step1}{step2}{storage}{result}</div></details>'
        "</section>\n</div>\n")
    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "制度と費用"), ("bukatsu-chiiki-reading", "論点ごとの理由"),
                   ("check", "資料と照合"), ("trend", "推移"), ("method", "調査方法"), ("next", "次の疑問")])
    counts_fold = fold("split-counts", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数と割合",
                       f'<p class="note">帯の中の文字は、各行で件数が最も多い立場の名前と割合です。立場ごとの件数は、表の最後の「全体」の行にあります。</p>{split_table}'
                       f'<p class="note">{E(count_poll)}{E(count_caption)}</p><p class="note">{E(count_note)}</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    system = ('<section class="sec" id="system"><h2><small>制度と費用</small>いつから？費用は？何が問題？</h2>'
              f'<p class="note">{E(name_note)}</p>'
              f'<h3 class="sub-h" id="bko-steps">いつから？</h3><p><b>{E(a_short(ans["when"]))}</b>{E(a_body(ans["when"]))}</p>'
              f'{policy_html}<p class="note">{E(target_note)}</p>{steps_html}<p class="note">{E(steps_checked)}</p><ul class="plainlist">{steps_src}</ul>'
              f'<ul class="plainlist">{issue_link_list(ans["when"], True)}</ul>'
              + answer_block("費用はいくら？", ans["cost"]) + answer_block("何が問題？", ans["issues"])
              + f'<p class="note">確かめた一次資料：</p><ul class="plainlist">{aside_src}</ul>'
              + "".join(bg_fold(r) for r in ["bg-system", "bg-status", "bg-timeline", "bg-municipal", "bg-faq"])
              # 授業・ディベート用の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
              + "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n")
    reading = ('<section class="sec" id="bukatsu-chiiki-reading"><h2><small>論点ごとの理由</small>どの論点で、何が語られている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>' + findings_fold + opinions_fold
               + fold("planet-fold", "議論の山なみ（動く図）", "山の幅は意見の件数、高さは強い言い方を含む投稿の割合。押すと下の論点に移ります",
                      f"<!-- PLANET_SECTION_START -->{planet_html}<!-- PLANET_SECTION_END -->")
               + panels + "</section>\n")
    check = ('<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>' + "".join(L.evid(d) for d in claims)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(L.evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(L.evid(d) for d in sunk)
             + '<h3 class="sub-h">立場が違っても重なる心配</h3>' + "".join(L.evid(d) for d in veins)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children))
             + f'<p class="note">{E(fr_footer)}</p></section>\n')
    trend = ('<section class="sec" id="trend"><h2><small>推移</small>前の収集の回から、どう動いた？</h2>'
             f'<p class="lead">{E(trend_lead)}</p><ul class="legend4">{legend}</ul><ul class="stack two">{tbar(prev)}{tbar(cur)}</ul>'
             f'<p class="note">{E(trend_prev)}</p><p class="note">{E(cap_trend_note)}</p>'
             + (f'<p class="note"><b>{E(switch_note)}</b>{E(sample_note)}</p>' if switch_note or sample_note else "")
             + trend_css + trend_fold + "</section>\n")
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">{E(count_caption)}</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("detail-data", E(T(detail_h)), "", "".join(str(c) for c in detail.children))
              + f'<p class="note">{str(cap_full_a)}　{E(cap_full_note)}</p><p class="note">{E(next_note)}</p></section>\n')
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
    out = L.assemble(page, main_inner, css_name="bukatsu-type.css", meta_name="bukatsu-type", body_class="bukatsu-type",
                     layout_meta='<meta name="bukatsu-layout" content="redesign-v2"/>', scripts="")
    planet_style = f'\n<style id="legacy-planet-css">{L.planet_css(root, "scripts/bukatsu_redesign", PLANET_SELECTORS, (":root", "body.bukatsu-layout"))}</style>'
    for tag in ('<link rel="stylesheet" href="bukatsu-type.css?v=1"/>', '<link rel="stylesheet" href="bukatsu-type.css?v=1">'):
        if tag in out:
            out = out.replace(tag, tag + planet_style, 1)
            break
    if "legacy-planet-css" not in out:
        raise ValueError("型のページ: 型のCSSの読み込みが見つかりません")
    out = re.sub(r"<style>\.x-embed\{.*?</style>\s*", "", out, flags=re.S)  # X埋め込みの style は add_x_embeds が足し直す（二重にしない）

    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザイン（最新の型" in t and "前の対話式の山なみ" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='bukatsu-chiiki-issue-stance-v1'" in t), None)
    vote_msg_js = next((t for k, t in scripts if "window.voteMsg = function" in t), None)
    tracking = next((t for k, t in scripts if k == "related-theme-tracking"), None)
    entry_js = next((t for k, t in scripts if k == "article-entry-tracking"), "")
    reading_js = next((t for k, t in scripts if "[data-muni-filter]" in t and "opening_issue_click" in t), None)
    if not (alias and bridge and vote_js and vote_msg_js and tracking and reading_js):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    # 読書面のスクリプトのうち、型のページでも動かす2つだけを引き継ぐ: 自治体の絞り込みと、冒頭の論点リンクの計測
    muni_start = reading_js.index("document.querySelectorAll('[data-muni-filter]')")
    muni_end = reading_js.index("// 山なみ（手順7で元HTMLから写す対話式の図")
    muni_js = "(function(){" + reading_js[muni_start:muni_end] + "})();"
    gtag_js = reading_js[reading_js.index("document.addEventListener('click', function(event) {\n  var link = event.target.closest && event.target.closest('a[data-opening-issue]')"):]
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
        "window.BukatsuReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return false;"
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
    out = out.replace('<body class="bukatsu-type">\n', f'<body class="bukatsu-type">\n<script>{legacy_hash}</script>\n', 1)
    tail = (f'<script id="related-theme-tracking">{tracking}</script>\n<script>{reading_shim}</script>\n<script>{vote_msg_js}</script>\n<script>{vote_js}</script>\n'
            f'<script id="article-entry-tracking">{entry_js}</script>\n<script>{muni_js}</script>\n<script>{gtag_js}</script>\n'
            f'<script>{glue}</script>\n<script>{alias}</script>\n<script>{restore}</script>\n')
    out = out.replace('<script src="share-x-btn.js"></script>', tail + '<script src="share-x-btn.js"></script>', 1)
    try:
        from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415
    except ImportError:
        from .bukatsu_redesign.x_embeds import add_x_embeds  # type: ignore[no-redef]  # noqa: PLC0415

    out = L.close_void_tags_everywhere(add_x_embeds(out))
    out = MC.wire_page(out, TOPIC)  # 投票後のカード「投稿で語られた割合」（読むだけ。scripts/minority_card_lib.py）
    # add_x_embeds が属性を並べ替える。部活動の最新の型の印は、他の検査・生成器が「name の次に content」の形で探すので、その形に戻す
    return out.replace('<meta content="redesign-v2" name="bukatsu-layout"/>', '<meta name="bukatsu-layout" content="redesign-v2"/>')
