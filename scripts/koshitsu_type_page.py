#!/usr/bin/env python3
"""皇室典範改正ページを「型」（docs/site-type.css）の並びに組み直す。

build_koshitsu_redesign.build() が作った新デザインのページ（冒頭・山なみ・6論点の読書面・背景・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
生成AIと著作権（scripts/ai_copyright_type_page.py）と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 制度の説明（資料で確かめたこと・背景）→ 論点ごとの理由 →
資料との照合 → 調査方法 → 次の疑問。同じ内容は1回だけ出す。
外したもの・まとめたものは `調査/2026-12-26_皇室典範の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、議論の山なみ（開くと動く）、
X投稿の埋め込み、古いリンク（旧アンカー）の読み替え。
型のCSS（docs/site-type.css）と docs/koshitsu-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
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
TOPIC = "koshitsu-tenpakai"
PAGE_NAME = "koshitsu-tenpakai-reaction-map.html"
KEYS = ["今回案全体を支持", "全体評価は条件付き", "今回案全体に反対", "今回案全体は未表明", "全体評価を読み取れない"]
SHORT = ["全体を支持", "条件付き", "全体に反対", "賛否は書かず", "読み取れず"]  # 冒頭の凡例と同じ
BAND = ["支持", "条件付き", "反対", "書かず", "読み取れず"]  # 帯の中の短い名前
LEG = ["支持", "条件付き", "反対", "賛否は書かず", "読み取れず"]  # 凡例（「全体を」「全体に」は、すぐ上の文に書いてある）
CLS = ["c-yes", "c-yes2", "c-no", "c-mid", "c-na"]
ROWNAME = {"patrilineal-matrilineal": "男系か女系か", "former-royal-adoption": "旧宮家の養子", "legislative-process": "国会の決め方",
           "female-emperor": "女性・女系天皇", "princess-aiko": "愛子さま・皇族", "other": "その他"}
# 型の並びで置き場所が変わった、旧ページのアンカーの行き先
ALIAS_REMAP = {"koshitsu-opening": "first-view", "koshitsu-reading": "koshitsu-reading", "koshitsu-background": "system", "bg-table": "split",
               "bg-method": "method"}
PLANET_SELECTORS = ("#planet-block", ".ko-planet", ".ko-research")


def _old_id_targets(old_ids, new_ids) -> dict:
    """旧ページにあって型のページに無いアンカーの行き先。論点の見出し・理由の行・背景の行は、近い場所へ。"""
    out = {}
    issue_ids = sorted((x for x in new_ids if x.startswith("issue-")), key=len, reverse=True)
    for i in sorted(old_ids):  # 並びを固定する（set の順は実行ごとに変わり、同じ入力から違うHTMLができる）
        if i in new_ids:
            continue
        m = re.fullmatch(r"kr-r-(.+)", i)
        if m and f"fr-r-{m.group(1)}" in new_ids:
            out[i] = f"fr-r-{m.group(1)}"
            continue
        m = re.fullmatch(r"kr-h-(.+)", i) or re.fullmatch(r"kr-r-(.+)-[A-Za-z0-9-]+", i)
        if m:
            tail = m.group(1)
            for iid in issue_ids:
                if tail == iid[len("issue-"):] or tail.startswith(iid[len("issue-"):] + "-"):
                    out[i] = iid
                    break
            continue
        if i.startswith("kr-"):
            out[i] = "koshitsu-reading"
        elif i.startswith("ko-") or i.startswith("kq-") or i in ("fv-question", "fv-vote-title", "fv-related", "fv-questions", "fv-recent"):
            out[i] = {"fv-vote-title": "vote", "fv-related": "next", "fv-questions": "first-view", "fv-recent": "vote"}.get(i, "first-view")
        elif i.startswith("bg-") or i.startswith("kb-"):
            out[i] = "system"
    return out


def _share_fraction(n: int, total: int) -> str:
    """賛否を書いた投稿の割合を、見出し用の短い言い方にする。"""
    r = n / total
    for word, lo, hi in (("4分の1", 0.22, 0.28), ("3分の1", 0.30, 0.36), ("半分", 0.45, 0.55), ("3分の2", 0.62, 0.70), ("4分の3", 0.72, 0.78)):
        if lo <= r < hi:
            return word
    return f"{r * 100:.0f}%"


# ---------------- 本体 ----------------
def render(page: str, root: Path, mode: str = "release", as_of: str | None = None) -> str:
    root = Path(root)
    page = L.close_void_tags_everywhere(page)  # 空要素の書き方を先にそろえ、bs4 の版で読み方が変わらないようにする
    C = L.init(page, root, TOPIC)
    s, planet, public = C.s, C.planet, C.public
    if planet is None or public is None:
        raise ValueError("型のページ: PLANET_DATA か公開データがありません")
    for tag in s.find_all(class_=True):  # kr- の部品を、共通部品が読める fr- の名前でも呼べるようにする（読むだけ）
        tag["class"] = list(tag["class"]) + ["fr-" + c[3:] for c in tag["class"] if c.startswith("kr-")]

    # ---------------- 数字 ----------------
    opinions, collected = planet["totals"]["opinions"], planet["totals"]["collected"]
    if opinions != int(public["opinion_count"]) or collected != int(public["collected_count"]):
        raise ValueError("型のページ: 件数が公開データと一致しません")
    if sorted(x["key"] for x in planet["stances"]) != sorted(KEYS):
        raise ValueError("型のページ: 立場の名前が変わりました。冒頭の凡例を確かめ直してください")
    total = [next(x["count"] for x in planet["stances"] if x["key"] == k) for k in KEYS]
    if sum(total) != opinions:
        raise ValueError("型のページ: 立場の合計が意見数と合いません")
    opening = one("#koshitsu-opening")
    order = [(li.select_one("a")["href"][1:], T(li.select_one(".ko-issue-name")),
              int(T(li.select_one(".ko-issue-n")).replace("件", "").replace(",", ""))) for li in opening.select("li.ko-issue")]
    issues = []
    for iid, nm, n in order:
        i = next((x for x in planet["issues"] if "issue-" + x["id"] == iid), None)
        if i is None or i["count"] != n:
            raise ValueError(f"型のページ: 冒頭の論点の件数が山なみのデータと違います {iid}")
        issues.append(i)
    if len(issues) != len(planet["issues"]) or sum(i["count"] for i in issues) != opinions:
        raise ValueError("型のページ: 論点の件数の合計が意見数と合いません")
    for k, key in enumerate(KEYS):
        if sum(i["stances"][key] for i in issues) != total[k]:
            raise ValueError(f"型のページ: 論点別の「{key}」の合計が合いません")
    for i in issues:
        if sum(i["stances"][k] for k in KEYS) != i["count"]:
            raise ValueError(f"型のページ: {i['id']} の立場の合計が論点の件数と合いません")
    slug = L.slug
    missing = [slug(i) for i in issues if slug(i) not in ROWNAME]
    if missing:
        raise ValueError(f"型のページ: 論点の短い名前がありません {missing}。ROWNAME に足してください")
    FULLNAME = {iid[len("issue-" + TOPIC) + 1:]: nm for iid, nm, n in order}

    fv = one("#first-view")
    start, end = planet["sample_period"].split("〜")
    jstart, jend = L.jmd(start), L.jmd(end)
    jdate = L.jdate(planet["updated_at"])
    legend_names = [re.sub(r"[\d.%]+$", "", T(x)).strip() for x in fv.select(".fv-legend span")]
    fv_pct = [float(re.search(r"([\d.]+)%", T(x))[1]) for x in fv.select(".fv-legend span")]
    if legend_names != SHORT or [round(c * 100 / opinions, 1) for c in total] != fv_pct:
        raise ValueError("型のページ: 冒頭の凡例・割合が公開データと合いません")
    expressed = sum(total[:3])
    fig_b = T(opening.select_one(".ko-stance figcaption b"))
    fig_sp = T(opening.select_one(".ko-stance figcaption span"))
    fig_cap = fig_b + "。"
    unexpr_note = T(opening.select_one(".ko-unexpressed-note"))
    if f"{expressed:,}件" not in fig_cap:
        raise ValueError("型のページ: 「賛否を書いた投稿」の件数が山なみのデータと違います")

    # ---------------- 分かれ方 ----------------
    split_rows = L.split_row("全体", opinions, total, KEYS, BAND, CLS, total_row=True, minpct=40) + "".join(
        L.split_row(ROWNAME[slug(i)], i["count"], [i["stances"][k] for k in KEYS], KEYS, BAND, CLS, href=f'#issue-{i["id"]}', minpct=40) for i in issues)
    split_table = L.split_table([(FULLNAME[slug(i)], i["count"], [i["stances"][k] for k in KEYS]) for i in issues] + [("全体", opinions, total)], SHORT)
    split_table = split_table.replace('<div class="tablewrap">', '<div class="tablewrap ko-sns">', 1)
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(LEG[k])}</li>' for k in range(5))

    # ---------------- 投票 ----------------
    topic1, choices = L.read_vote(fv)
    if len(choices) != 4:
        raise ValueError("型のページ: 最初の投票の選択肢が4つではありません")
    vote2 = one("#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(":scope > p", vote2))
    step1, step2, result = str(one("#vote-step1", vote2)), str(one("#vote-step2", vote2)), str(one("#vote-result", vote2))
    storage = '<p class="vote-storage-note note">' + E(T(one("p.vote-storage-note", vote2))) + "</p>"
    if "VOTE_ISSUES=[" not in C.raw or "var STANCES=[" not in C.raw:
        raise ValueError("型のページ: 2問目の投票のスクリプトが見つかりません")

    # ---------------- 両側の理由 ----------------
    pair_h = T(fv.select_one(".fv-reasons h2")).replace("両側の一番多い理由", "").strip()
    fv_cfg = json.loads((root / "configs" / "first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
    try:
        from .first_view import fact_mismatches
    except ImportError:
        from first_view import fact_mismatches  # type: ignore[no-redef]
    stale = fact_mismatches(root, fv_cfg)  # 結論の根拠が変わっていたら、古い結論を出さずに止める
    if stale:
        raise ValueError("型のページ: 結論の根拠にした設定が変わりました。冒頭の結論を確かめ直してください: " + " / ".join(stale))
    reason_issue = f"issue-{TOPIC}-{fv_cfg['reasons']['issue']}"
    if reason_issue not in {"issue-" + i["id"] for i in issues}:
        raise ValueError(f"型のページ: 両側の理由の論点が見つかりません {reason_issue}")
    pair = L.pair_html(fv, lambda side: (f"#{reason_issue}", "この理由が多い論点を読む →"))
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # ---------------- 結論 ----------------
    status_b = T(fv.select_one(".fv-status b"))
    status_text = T(fv.select_one(".fv-status")).replace(status_b, "", 1).strip()
    aria = one(".fv-first [role=img]", fv)["aria-label"]
    fv_note = T(fv.select_one(".fv-note"))
    answer = aria + "。" + fv_note
    ko_status = T(opening.select_one(".ko-status p"))
    lead = T(opening.select_one(".ko-lead"))

    # ---------------- 制度の節 ----------------
    short_line = T(opening.select_one(".ko-short-line"))
    terms = [(T(li.select_one(".ko-term-name")), T(li.select_one(".ko-term-mean")), T(li.select_one(".ko-term-now")).replace("今回の改正", "", 1).strip())
             for li in opening.select("li.ko-term")]
    if len(terms) != 3:
        raise ValueError("型のページ: ことばの違いが3つではありません")
    terms_html = "".join(f'<li><b>{E(a)}</b>（{E(b)}）<br/><span class="note">今回の改正：{E(c)}</span></li>' for a, b, c in terms)
    short_note = fix(opening.select_one(".ko-short-note"))
    short_note_html = "".join(str(c) for c in short_note.children)
    qs = ""
    for li in opening.select("ol.ko-questions > li"):
        a = fix(li.select_one(".ko-q-foot a"))
        foot = T(li.select_one(".ko-q-foot span"))
        qs += (f'<h3 class="sub-h" id="{li["id"]}">{E(T(li.select_one("h2")))}</h3><p><b>{E(T(li.select_one(".ko-q-answer")))}</b>{E(T(li.select_one(".ko-q-detail")))}</p>'
               f'<p class="note">{E(foot)}　<a href="{a["href"]}">{E(T(a))}</a></p>')
    if qs.count("<h3") != 3:
        raise ValueError("型のページ: 冒頭の3つの問いが変わりました")
    ko_dates = T(opening.select_one(".ko-dates"))
    count_basis = T(opening.select_one(".ko-basis"))

    bg = one("#koshitsu-background")

    def bg_fold(rid, keep_buttons=False):
        r = one("#" + rid, bg)
        body = one(".kb-body", r)
        for x in body.select(".kb-print") if not keep_buttons else []:
            x.decompose()
        for x in body.select(".classroom-print-btn") if not keep_buttons else []:
            x.decompose()
        h = "".join(str(c) for c in fix(body, keep_buttons=keep_buttons).children)
        for a_, b_ in [("kb-facts", "kv"), ("kb-editorial", "kv"), ("kb-faq", "kv"), ("kb-timeline", "timeline"), ("kb-src", "src"),
                       ("kb-unverified", "plainlist"), ("kb-questions", "plainlist")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        return fold(rid, E(T(r.select_one(".kb-title"))), E(T(r.select_one(".kb-sum"))), h)

    # ---------------- 論点ごと ----------------
    def panel(i):
        p = one(f'#issue-{i["id"]}')
        title = T(p.select_one("h3"))
        body = f'<p>{E(T(p.select_one(".kr-desc")))}</p>'
        more = p.select_one(".kr-desc-more .kr-desc")
        if more:
            body += f'<p class="note">{E(T(more))}</p>'
        fig = p.select_one(".kr-figure a")
        if fig:
            fa = fix(fig)
            body += f'<p class="note"><a href="{E(fa["href"])}" target="_blank" rel="noopener noreferrer">{E(T(fa))}</a>　{E(T(p.select_one(".kr-figure span")))}</p>'
        sf = p.select_one("details.kr-stance")
        body += f'<p class="note">{E(T(sf.select_one(".kr-lead")))}{E(T(sf.find("p", class_=False)))}</p>'
        lis = p.select(".kr-reasons li.kr-reason")
        if not lis or p.select_one(".kr-reasons .kr-empty"):
            raise ValueError(f"型のページ: 理由の行がありません {i['id']}")
        rows, tot = [], 0
        for li in lis:
            code = li["data-reason"]
            det = one(f'article.kr-reason-detail[data-reason="{code}"]', p)
            voice = T(det.select_one(".kr-voice")).replace("どんな声か", "", 1).strip()
            if not voice:
                raise ValueError(f"型のページ: 理由の説明が読めません {i['id']} {code}")
            n = int(T(li.select_one(".kr-reason-n b")).replace(",", ""))
            tot += n
            rows.append(f'<details class="rs" id="fr-r-{i["id"]}-{E(code)}" data-reason="{E(code)}"><summary><span>{E(T(li.select_one(".kr-reason-name")))}</span><small class="sh">{E(T(li.select_one(".kr-reason-n small")))}</small>'
                        f'<b>{n:,}件</b></summary><p>{E(voice)}</p></details>')
        if tot > i["count"]:
            raise ValueError(f"型のページ: 理由の件数の合計が論点の件数を超えています {i['id']}")
        body += f"<h4>投稿が挙げている理由（{len(rows)}区分）</h4>" + "".join(rows[:4])
        if rows[4:]:
            body += f'<details class="rest"><summary>ほかの理由を開く（残り{len(rows) - 4}区分）</summary>' + "".join(rows[4:]) + "</details>"
        body += "".join(f'<p class="note">{E(T(m))}</p>' for m in p.select(".kr-reason-method .kr-fine"))
        posts = p.select("li.kr-post")
        links = [a["href"] for a in p.select("a.x-original-link")]
        if posts:
            if len(links) < len(posts):
                raise ValueError(f"型のページ: 元投稿のリンクが足りません {i['id']}")
            ph = f'<p class="note">{E(T(p.select_one(".kr-posts > .kr-lead")))}</p>'
            for li in posts:
                ps = li.select("p")
                ph += f'<article class="post"><p><b>{E(T(ps[0]))}</b></p><p>{E(T(ps[1]))}</p><p class="note">{E(T(ps[2]))}</p></article>'
            # 元のX投稿は、開いたときに埋め込みを読み込む（add_x_embeds が、この枠のリンクから最大2件の埋め込みに置き換える）
            ph += (f'<details class="original-posts"><summary>X（旧Twitter）で元の投稿を開く（{len(posts)}件）</summary><p>'
                   + "　".join(f'<a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(u)}</a>' for u in links[:len(posts)]) + "</p></details>")
            body += f'<details class="rest"><summary>投稿の例（編集部の要約{len(posts)}件）</summary>{ph}</details>'
        return fold(f'issue-{i["id"]}', E(title), f'分類名「{E(i["key"])}」　{i["count"]:,}件', body, "issue-panel", f' data-issue-panel="{i["id"]}"')

    panels = "".join(panel(i) for i in issues)

    # 山なみ（動く図）。山なみ本体・データ・スクリプトは入力のページのまま持ってくる
    planet_node = one("section.ko-planet", one("#koshitsu-reading"))
    prog = one("div.ko-planet-progress", one("#koshitsu-reading"))
    planet_scripts = "".join(str(x) for x in one("#koshitsu-reading .kr-map").find_all("script", recursive=False))
    if "window.PLANET_DATA=" not in planet_scripts:
        raise ValueError("型のページ: 山なみのデータが見つかりません")
    planet_html = f'<div class="legacy-planet">{planet_node}{prog}{planet_scripts}</div>'

    # ---------------- 照合 ----------------
    claims, checks = L.collect("details.kr-claim"), L.collect("details.kr-check")
    sunk, veins = L.collect("details.kr-sunk-item"), L.collect("details.kr-concern")
    if len(claims) != len(planet["claims"]) or len(claims) != len(public["claim_verification"]["claims"]):
        raise ValueError(f"型のページ: 主張の数が合いません {len(claims)} / {len(planet['claims'])}")
    if len(sunk) != len(public["ocean_layer"]["sunk_continents"]) or len(veins) != len(public["ocean_layer"].get("veins", [])):
        raise ValueError(f"型のページ: 資料にしかない話・重なる心配の数が合いません {(len(sunk), len(veins))}")
    about = fix(one("details.kr-evidence-about"))
    about.find("summary").extract()
    unver = fix(one("#bg-unverified .kb-body", bg))
    kr_footer = T(one("p.kr-footer"))

    # ---------------- 調査方法 ----------------
    bm = one("#bg-method", bg)
    for dv in bm.select(".kb-facts > div"):
        if T(dv.select_one("dt")) == "次回の更新予定":  # 日付が過ぎると古くなる予定は、型のページに載せない
            dv.decompose()
    mh = "".join(str(c) for c in fix(one(".kb-body", bm)).children)
    for a_, b_ in [("kb-facts", "kv"), ("kb-editorial", "kv")]:
        mh = mh.replace(f'class="{a_}"', f'class="{b_}"')

    # ---------------- 次の疑問 ----------------
    idx = L.index_soup()
    nexts = L.next_cards(idx, L.related_pages())
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crosslinks = " ".join(T(p) for p in s.select("aside.theme-crosslinks p"))
    crumb = s.select("nav.theme-breadcrumb a")
    crumb_cat, crumb_href = (T(crumb[1]), crumb[1]["href"]) if len(crumb) > 1 else ("政治・皇室", "./#topics")
    # H1 は本番の題名（configs/theme-seo.json の display_headline。apply_theme が入れる）と文字まで同じにする。検索の計測中のため言い方を変えない
    h1_text = T(one("h1", opening)).replace(" ", "")
    if h1_text.replace("\u3000", "") != "皇室典範改正、何が変わる？愛子さまは？何が問題？":
        raise ValueError("型のページ: 見出し（H1）が変わりました。題名と合わせ直してください")
    h1_html = "皇室典範改正、<em>何が変わる</em>？"
    h1_sub = "愛子さまは？\u3000何が問題？"
    pending = "" if status_b == "施行済み" else " pending"

    fr_h = f"賛否を書いた投稿は、{_share_fraction(expressed, opinions)}"
    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_href)}">{E(crumb_cat)}</a> › 皇室典範</p>\n'
        f'<section class="q" id="first-view"><h1>{h1_html}<small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="ko-answer"><b class="enacted{pending}">{E(status_b)}</b>{E(answer)}<span class="who">{E(status_text)}</span></p></section>\n'
        '<div class="fold1">\n'
        f'<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>{E(fr_h)}</h2>'
        f'<p class="note">{E(fig_cap)}{E(unexpr_note)}</p><ul class="legend4">{legend}</ul><ul class="stack ko-sns">{split_rows}</ul>'
        f'<p class="note src-line">意見{opinions:,}件（{jstart}〜{jend}）・収集{collected:,}件・更新{jdate}　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>' + L.vote_q1(topic1, choices)
        + f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と賛否の2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{step1}{step2}{storage}{result}</div></details>'
        "</section>\n</div>\n")
    rail = L.rail([("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "制度"), ("koshitsu-reading", "論点ごとの理由"),
                   ("check", "資料と照合"), ("method", "調査方法"), ("next", "次の疑問")])
    counts_fold = fold("", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数と割合",
                       f'<p class="note">帯の文字は、その行で一番多い区分を指します。区分ごとの件数は、全体の行にあります。</p>{split_table}'
                       f'<p class="note">{E(fig_sp)}</p><p class="note">{E(count_basis)}</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    system = (f'<section class="sec" id="system"><h2><small>制度の詳しい説明</small>何が変わる？愛子さまは？何が問題？</h2>'
              f'<p class="lead">{E(lead)}</p><p class="note">{E(ko_status)}</p>{qs}'
              f'<div class="card"><p class="kicker">まず、ことばの違い</p><p>{E(short_line)}</p><ul class="plainlist">{terms_html}</ul><p class="note">{short_note_html}</p></div>'
              f'<p class="note">{E(ko_dates)}</p>'
              + "".join(bg_fold(r) for r in ["bg-why-now", "bg-three-plans", "bg-family-status", "bg-adoption-rules", "bg-timeline", "bg-faq"])
              # 授業・ディベート用の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
              + "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n")
    reading = ('<section class="sec" id="koshitsu-reading"><h2><small>論点ごとの理由</small>どの論点で、何が語られている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>'
               + fold("planet-fold", "議論の山なみ（動く図）", "山の幅は意見の件数、高さは強い言い方を含む投稿の割合。押すと下の論点に移ります",
                      f"<!-- PLANET_SECTION_START -->{planet_html}<!-- PLANET_SECTION_END -->")
               + panels + "</section>\n")
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、条文や資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>' + "".join(L.evid(d) for d in claims)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(L.evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(L.evid(d) for d in sunk)
             + '<h3 class="sub-h">同じ心配から、違う結論へ</h3>' + "".join(L.evid(d) for d in veins)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children))
             + f'<p class="note">{E(kr_footer)}</p></section>\n')
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">{E(count_basis)}</p>' + fold("bg-method", E(T(one(".kb-title", bm))), E(T(one(".kb-sum", bm))), mh) + "</section>\n")
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           + (f'<p class="note">{E(crosslinks)}</p>' if crosslinks else "")
           + f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url={C.PAGE}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + method + nxt + "</div>\n"
    return _assemble(page, main_inner, root)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    # 型のページが読まない旧CSS・旧スタイルを外し、山なみの規則だけを足す
    out = L.assemble(page, main_inner, css_name="koshitsu-type.css", meta_name="koshitsu-type", body_class="koshitsu-type",
                     layout_meta='<meta name="koshitsu-layout" content="redesign-v1"/>', scripts="")
    out = out.replace('<link rel="stylesheet" href="koshitsu-type.css?v=1"/>', '<link rel="stylesheet" href="koshitsu-type.css?v=1"/>'
                      f'\n<style id="legacy-planet-css">{L.planet_css(root, "scripts/koshitsu_redesign", PLANET_SELECTORS, (":root", "body.koshitsu-layout"))}</style>', 1)
    if "legacy-planet-css" not in out:
        out = out.replace('<link rel="stylesheet" href="koshitsu-type.css?v=1">', '<link rel="stylesheet" href="koshitsu-type.css?v=1">'
                          f'\n<style id="legacy-planet-css">{L.planet_css(root, "scripts/koshitsu_redesign", PLANET_SELECTORS, (":root", "body.koshitsu-layout"))}</style>', 1)
    if "legacy-planet-css" not in out:
        raise ValueError("型のページ: 型のCSSの読み込みが見つかりません")
    # X埋め込みの style は add_x_embeds が足し直すので、入力のページのものは外す（二重にしない）
    out = re.sub(r"<style>\.x-embed\{.*?</style>\s*", "", out, flags=re.S)

    # 本文のあとの部品：旧アンカーの読み替え・山なみの橋渡し・投票の2問目
    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='koshitsu-tenpakai-issue-stance-v2'" in t), None)
    if not (alias and bridge and vote_js):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    m = re.search(r"const aliases=(\{.*?\}),?;?function resolve", alias, re.S)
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
    # 注意：「素の論点ID」（#koshitsu-tenpakai-former-royal-adoption）を読み替え表に入れない。山なみは読み込み時に自分で着地して
    # アドレスをその形に書き換える。読み替え表に入れると、誰が開いても論点の欄まで画面が動いてしまう。
    # 旧ページで共有された素のIDのアドレスは、下の legacy_hash（山なみより前に #issue-… へ書き換える）が受ける
    mapping = dict(sorted(mapping.items()))
    for target in set(mapping.values()):
        if target not in new_ids:
            raise ValueError(f"型のページ: 読み替えの行き先が無い id です {target}")
    alias = alias.replace(m.group(1), json.dumps(mapping, ensure_ascii=False))
    reading_shim = (
        "window.KoshitsuReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return false;"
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
    out = out.replace('<body class="koshitsu-type">\n', f'<body class="koshitsu-type">\n<script>{legacy_hash}</script>\n', 1)
    tail = (f"<script>{reading_shim}</script>\n<script>{vote_js}</script>\n<script>{glue}</script>\n"
            f"<script>{alias}</script>\n<script>{restore}</script>\n")
    out = out.replace('<script src="share-x-btn.js"></script>', tail + '<script src="share-x-btn.js"></script>', 1)
    # X投稿は開いたときに読み込む（他テーマと同じ部品）
    try:
        from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415
    except ImportError:
        from .bukatsu_redesign.x_embeds import add_x_embeds  # type: ignore[no-redef]  # noqa: PLC0415

    # 投票後のカード「投稿で語られた割合」（読むだけ。scripts/minority_card_lib.py）
    return MC.wire_page(L.close_void_tags_everywhere(add_x_embeds(out)), TOPIC)
