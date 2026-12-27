#!/usr/bin/env python3
"""辺野古沖の船舶転覆事故のページを「型」（docs/site-type.css）の並びに組み直す。

build_henoko_redesign.build() が作った新デザインのページ（冒頭・山なみ・6論点の読書面・背景・潮目・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
皇室典範（scripts/koshitsu_type_page.py）・自転車の青切符・副首都・学校のあだ名禁止と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 公的機関の公表（事実・年表・調べるとき・授業）→ 論点ごとの理由（山なみ）→
資料との照合 → 推移 → 調査方法 → 次の疑問。同じ内容は1回だけ出す。
外したもの・まとめたものは `調査/2026-12-26_辺野古高校生死亡事故の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

このテーマは「賛否を示さず、別の問題を語る」意見が9割を占めるので、帯ではその立場を縞模様で見分ける（c-na）。
動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、議論の山なみ（開くと動く）、
X投稿の埋め込み、古いリンク（旧アンカー）の読み替え、次に読むテーマのクリック計測。
型のCSS（docs/site-type.css）と docs/henoko-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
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
TOPIC = "henoko-student-accident"
PAGE_NAME = "henoko-student-accident-reaction-map.html"
KEYS = ["文科省判断を支持", "文科省判断に反発", "論点を切り分ける", "中立・情報共有"]  # 山なみのデータでの立場の名前（内訳の文・読み上げの中の名前でもある）
SHORT = ["判断を支持", "判断に反発", "別の問題を語る", "中立・情報"]  # 現行の冒頭の凡例と同じ（表の見出し）
LEG = ["判断を支持", "判断に反発", "別の問題", "中立・情報"]  # 凡例は1行に入る短さにした
BAND = ["支持", "反発", "別の問題", "中立"]  # 帯の中の短い名前
CLS = ["c-yes", "c-no", "c-na", "c-mid"]
NEUTRALITY = "neutrality"  # 両側の最初の1画面の理由が多い論点（政治的中立性）
TIDE_KEYS = (KEYS[0], KEYS[1], KEYS[3])  # 推移の表の立場の並び（前回・今回とも「別の問題」は数件で、論点を切り分ける以外の意見の動きを見る）
# 型の並びで置き場所が変わった、旧ページのアンカーの行き先
ALIAS_REMAP = {"henoko-open": "first-view", "hop-count": "split", "henoko-student-accident-background": "system",
               "cap-trend": "trend", "cap-trend-title": "trend", "cap-method": "method", "article-trust-title": "method",
               "henoko-tide-widget": "trend", "detail-data": "method"}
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
        elif i.startswith(("hop-count", "stance-glance")):
            out[i] = "split"
        elif i.startswith(("cap-trend", "tide-")):
            out[i] = "trend"
        elif i.startswith(("hop-", "fb-", "bg-")):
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
    opening = one("#henoko-open")
    cnt = one("#hop-count")
    hi = cnt.select("li.hop-issue")
    order_names = [T(li.select_one(".hop-issue__head strong")) for li in hi]
    by_key = {i["key"]: i for i in planet["issues"]}
    if sorted(order_names) != sorted(by_key) and sorted(order_names) != sorted(k for k, v in by_key.items() if v["count"] > 0):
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
    for li, i in zip(hi, issues):
        if int(T(li.select_one(".hop-issue__head b")).replace("件", "").replace(",", "")) != i["count"]:
            raise ValueError(f"型のページ: 冒頭の論点の件数が山なみのデータと違います {i['id']}")

    fv = one("#first-view")
    start, end = planet["sample_period"].split("〜")
    jstart, jend = L.jmd(start), L.jmd(end)
    legend_names = [re.sub(r"[\d.%]+$", "", T(x)).strip() for x in fv.select(".fv-legend span")]
    fv_pct = [float(re.search(r"([\d.]+)%", T(x))[1]) for x in fv.select(".fv-legend span")]
    if legend_names != SHORT or [round(c * 100 / opinions, 1) for c in total] != fv_pct:
        raise ValueError("型のページ: 冒頭の凡例・割合が公開データと合いません")

    # ---------------- 分かれ方 ----------------
    split_rows = L.split_row("全体", opinions, total, KEYS, BAND, CLS, total_row=True, minpct=40) + "".join(
        L.split_row(i["key"], i["count"], [i["stances"][k] for k in KEYS], KEYS, BAND, CLS, href=f'#issue-{i["id"]}', minpct=40) for i in issues)

    def trow(n, m, cs):
        cells = "".join(f'<td class="r">{c:,}<small>{c * 100 / m:.1f}%</small></td>' for c in cs)
        return f'<tr><th scope="row">{E(n)}</th>{cells}<td class="r">{m:,}</td></tr>'

    split_table = ('<div class="tablewrap"><table class="counts"><thead><tr><th>論点（分類名）</th>' + "".join(f'<th class="r">{E(x)}</th>' for x in SHORT)
                   + '<th class="r">計</th></tr></thead><tbody>' + "".join(trow(i["key"], i["count"], [i["stances"][k] for k in KEYS]) for i in issues)
                   + trow("全体", opinions, total) + "</tbody></table></div>")
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(LEG[k])}</li>' for k in range(4))
    count_caption = T(cnt.select_one(".hop-count__caption"))
    count_poll = T(cnt.select_one(".hop-count__poll"))
    count_stance = T(cnt.select_one(".hop-count__stance"))
    count_note = T(cnt.select_one(".hop-count__note"))
    stance_def = T(one("#stance-definition"))
    # 「次は12月24日に更新予定」のような、過ぎると古くなる予定は、型のページに載せない（更新日だけ冒頭に出ている）
    top = max(range(4), key=lambda k: total[k])
    decided = total[0] + total[1]
    if total[2] * 2 > opinions:
        split_h = f"賛否を書いた意見は{decided}件、{round(total[2] * 10 / opinions)}割は別の問題"
    else:
        split_h = f"{BAND[top]}が最多。論点で多い立場は変わる"

    # ---------------- 投票 ----------------
    topic1, choices = L.read_vote(fv)
    if len(choices) != 4:
        raise ValueError("型のページ: 最初の投票の選択肢が4つではありません")
    vote2 = one("#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(":scope > p", vote2))
    step1, step2, result = str(one("#vote-step1", vote2)), str(one("#vote-step2", vote2)), str(one("#vote-result", vote2))
    note = vote2.select_one("p.vote-storage-note")
    storage = '<p class="vote-storage-note note">' + E(T(note) if note else "※ サイト参加者の集計であり、世論調査ではありません。回答と、24時間の重複防止用に一方向変換した接続元情報をサーバーに保存します。") + "</p>"

    # ---------------- 両側の理由 ----------------
    pair_h2 = T(fv.select_one(".fv-reasons h2"))
    pair_q = pair_h2.split("両側の一番多い理由")[0].strip()
    neut = next((i for i in issues if i["id"] == f"{TOPIC}-{NEUTRALITY}"), None)
    if neut is None or not pair_q:
        raise ValueError("型のページ: 両側の理由の論点が見つかりません")
    pair = L.pair_html(fv, lambda side: (f"#issue-{neut['id']}", "この理由が多い論点を読む →"))
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])
    if f"{neut['count']}件" not in pair_note:
        raise ValueError("型のページ: 両側の理由の注記の件数が論点の件数と合いません")

    # ---------------- 結論 ----------------
    status_b = T(fv.select_one(".fv-status b"))
    status_text = T(fv.select_one(".fv-status")).replace(status_b, "", 1).strip()
    fact = T(fv.select_one(".fv-fact"))
    fnote = T(fv.select_one(".fv-note"))
    answer = status_text + "。" + fact
    who = fnote

    # ---------------- 公的機関の公表（何があった？／原因は分かった？／何が争点？） ----------------
    ans = opening.select("article.hop-answer")
    if len(ans) != 3:
        raise ValueError("型のページ: 冒頭の3つの答えが読めません")

    def ans_html(a):
        more = a.select_one("a.hop-more")
        return (f'<h3 class="sub-h">{E(T(a.select_one("h2")))}</h3><p><b>{E(T(a.select_one(".hop-answer__short")))}</b></p>'
                f'<p>{E(T(a.select_one(".hop-answer__body")))}</p><p class="note"><a href="{E(more["href"])}">{E(T(more))} →</a></p>')

    facts_html = ans_html(ans[0]) + ans_html(ans[1])
    voice_q = T(ans[2].select_one("h2"))
    voice_short = T(ans[2].select_one(".hop-answer__short"))
    voice_body = T(ans[2].select_one(".hop-answer__body"))
    hop_lead = T(one(".hop-lead", opening))

    def bg_fold(rid, keep_buttons=False):
        r = one("#" + rid)
        h = "".join(str(c) for c in fix(one(".fb-body", r), keep_buttons=keep_buttons).children)
        for a_, b_ in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv"), ("fb-editorial", "kv"), ("fb-unconfirmed", "plainlist"), ("fb-voices", "plainlist")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        return fold(rid, E(T(r.select_one(".fb-title"))), E(T(r.select_one(".fb-sum"))), h)

    # ---------------- 論点ごと ----------------
    panels, unpub = L.panel_html(issues, KEYS)
    if unpub:
        raise ValueError(f"型のページ: 理由が未公開の論点があります {unpub}。型のページの文を確かめ直してください")
    reading_lead = T(one("#henoko-student-accident-reading > p.fr-footer"))
    head_txt = T(one("#henoko-student-accident-reading > header"))
    scope_m = re.search(r"集計の対象は(.+?)で、次の収集は", head_txt)  # 過ぎると古くなる「次の収集は…」は載せず、対象の期間だけ残す
    count_scope = f"集計の対象は{scope_m.group(1)}です。" if scope_m else ""
    fr_map = one("#henoko-student-accident-reading .fr-map")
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
    unver = fix(one("#bg-unverified .fb-body"))

    # ---------------- 推移（前の収集の回と今回の2回分） ----------------
    td = L.tide_data()
    names = [r[0] for r in td["st"]]
    if sorted(names) != sorted(TIDE_KEYS):
        raise ValueError(f"型のページ: 推移の立場の名前が変わりました {names}")
    tr = L.tide_html(td, ["c-yes", "c-no", "c-mid"], stance_label="立場の割合", order=[names.index(n) for n in TIDE_KEYS])
    tide_note_full = T(one(".tide-widget-note"))
    tide_headline = T(one("[data-tide-headline]"))
    trend_title = T(one("#cap-trend-title"))
    trend_fine = T(one(".cap-trend-glance .fr-fine"))
    trend_lead = T(one(".cap-trend-lead"))
    tide_legend = "".join(f'<li><i class="{c}"></i>{E(n)}</li>' for c, n in zip(["c-yes", "c-no", "c-mid"], TIDE_KEYS))

    # ---------------- 調査方法 ----------------
    trust = fix(one("#cap-method aside.article-trust"))
    details = [fix(d) for d in s.select("#detail-data > details")]
    if not details:
        raise ValueError("型のページ: 詳細データがありません")
    detail_html = ""
    for d_ in details:
        sm = d_.find("summary").extract()
        detail_html += fold("", E(T(sm)), "", "".join(str(c) for c in d_.children))

    # ---------------- 次の疑問 ----------------
    idx = L.index_soup()
    nexts = L.next_cards(idx, L.related_pages())
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crosslinks = " ".join(T(p) for p in s.select("aside.theme-crosslinks p"))
    crumb = s.select("nav.theme-breadcrumb a")
    crumb_cat, crumb_href = (T(crumb[1]), crumb[1]["href"]) if len(crumb) > 1 else (T(one(".hop-crumb", opening)).split("／")[0].strip(), "./#topics")

    # H1 は本番の題名（configs/theme-seo.json の display_headline）と文字まで同じにする。入力のページの h1 と文字が合うことを確かめる
    h1_sub = "公表された事実、まだ分からないこと、SNSの意見を分けて整理します"
    if T(one("h1", opening)).replace(" ", "") != "辺野古の転覆事故、何が分かっていて何が争点か" + h1_sub:
        raise ValueError("型のページ: 見出し（H1）が変わりました。題名と合わせ直してください")
    h1_html = "辺野古の転覆事故、<em>何が分かっていて何が争点か</em>"
    pending = " pending" if status_b == "調査中" else ""

    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_href)}">{E(crumb_cat)}</a> › 辺野古の転覆事故</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}<small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="hop-answer"><b class="enacted{pending}">{E(status_b)}</b>{E(answer)}<span class="who">{E(who)}</span></p></section>\n'
        '<div class="fold1">\n'
        f'<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>{E(split_h)}</h2>'
        f'<ul class="legend4">{legend}</ul><ul class="stack">{split_rows}</ul>'
        f'<p class="note src-line">意見{opinions}件（{jstart}〜{jend}）・収集{collected}件　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + L.vote_q1(topic1, choices)
        + f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番重く見る論点は？'
        f'<small>論点と評価の2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{step1}{step2}{storage}{result}</div></details>'
        "</section>\n</div>\n")
    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "公表された事実"),
                   ("henoko-student-accident-reading", "論点ごとの理由"), ("check", "資料と照合"), ("trend", "推移"), ("method", "調査方法"), ("next", "次の疑問")])
    counts_fold = fold("split-counts", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数",
                       f'<p class="note">{E(count_stance)}</p>'
                       f'<p class="note">帯に出る立場名と割合は、行ごとに最も多い立場のものです。凡例の「別の問題」は、表では「別の問題を語る」（分類名は「論点を切り分ける」）です。</p>{split_table}'
                       f'<p class="note">{E(stance_def)}</p><p class="note">{E(count_poll)}</p><p class="note">{E(count_caption)}</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>{E(pair_q)}　両側の一番多い理由</small></h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    system = ('<section class="sec" id="system"><h2><small>公的機関の公表</small>何があって、何がまだ分からない？</h2>'
              f'<p class="lead">{E(hop_lead)}</p>{facts_html}<h3 class="sub-h">公的機関の記録</h3>'
              + bg_fold("bg-timeline") + bg_fold("bg-official") + '<h3 class="sub-h">調べるときに</h3>'
              + "".join(bg_fold(r) for r in ["henoko-faq", "bg-terms", "bg-why"]) + '<h3 class="sub-h">授業と、まだ分からないこと</h3>'
              # 授業・ディベート用の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
              + "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n")
    reading = ('<section class="sec" id="henoko-student-accident-reading"><h2><small>論点ごとの理由</small>同じ事故について、投稿は何を問題にしている？</h2>'
               f'<h3 class="sub-h">{E(voice_q)}</h3><p class="lead" id="hop-voice"><b>{E(voice_short)}</b>{E(voice_body)}</p>'
               f'<p class="note">{E(count_note)}{E(count_scope)}{E(reading_lead)}</p>'
               + fold("planet-fold", "議論の山なみ（動く図）", "山の幅は意見の件数、高さは強い言い方を含む投稿の割合。押すと下の論点に移ります",
                      f"<!-- PLANET_SECTION_START -->{planet_html}<!-- PLANET_SECTION_END -->")
               + panels + "</section>\n")
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>' + "".join(L.evid(d) for d in claims)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(L.evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(L.evid(d) for d in sunk)
             + '<h3 class="sub-h">立場が違っても重なる心配</h3>' + "".join(L.evid(d) for d in veins)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children)) + "</section>\n")
    trend = (f'<section class="sec" id="trend"><h2><small>推移</small>{E(trend_title)}</h2><p class="note">{E(trend_lead)}</p>'
             f'<p class="note"><b>{E(trend_fine)}</b></p><p class="qline">{E(tide_headline)}</p>'
             f'<ul class="legend4">{tide_legend}</ul>{tr["bars"]}{tr["stance_table"]}<p class="note">{E(tide_note_full)}</p>'
             + tr["issue_fold"] + "</section>\n")
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">{E(count_caption)}</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + '<h3 class="sub-h">詳細データ</h3>' + detail_html + "</section>\n")
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           + (f'<p class="note">{E(crosslinks)}</p>' if crosslinks else "")
           + f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url={C.PAGE}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + trend + method + nxt + "</div>\n"
    return _assemble(page, main_inner, root)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    out = L.assemble(page, main_inner, css_name="henoko-type.css", meta_name="henoko-type", body_class="henoko-type",
                     layout_meta='<meta name="henoko-layout" content="redesign-v1"/>', scripts="")
    planet_style = f'\n<style id="legacy-planet-css">{L.planet_css(root, "scripts/henoko_redesign", PLANET_SELECTORS, (":root", "body.henoko-layout"))}</style>'
    for tag in ('<link rel="stylesheet" href="henoko-type.css?v=1"/>', '<link rel="stylesheet" href="henoko-type.css?v=1">'):
        if tag in out:
            out = out.replace(tag, tag + planet_style, 1)
            break
    if "legacy-planet-css" not in out:
        raise ValueError("型のページ: 型のCSSの読み込みが見つかりません")
    out = re.sub(r"<style>\.x-embed\{.*?</style>\s*", "", out, flags=re.S)  # X埋め込みの style は add_x_embeds が足し直す（二重にしない）

    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='henoko-student-accident-issue-stance-v1'" in t), None)
    tracking = next((t for k, t in scripts if k == "related-theme-tracking"), None)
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
        "window.HenokoReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return false;"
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
    out = out.replace('<body class="henoko-type">\n', f'<body class="henoko-type">\n<script>{legacy_hash}</script>\n', 1)
    tail = (f'<script id="related-theme-tracking">{tracking}</script>\n<script>{reading_shim}</script>\n<script>{vote_js}</script>\n'
            f'<script>{glue}</script>\n<script>{alias}</script>\n<script>{restore}</script>\n')
    out = out.replace('<script src="share-x-btn.js"></script>', tail + '<script src="share-x-btn.js"></script>', 1)
    try:
        from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415
    except ImportError:
        from .bukatsu_redesign.x_embeds import add_x_embeds  # type: ignore[no-redef]  # noqa: PLC0415

    # 投票後のカード「投稿で語られた割合」（読むだけ。scripts/minority_card_lib.py）
    return MC.wire_page(L.close_void_tags_everywhere(add_x_embeds(out)), TOPIC)
