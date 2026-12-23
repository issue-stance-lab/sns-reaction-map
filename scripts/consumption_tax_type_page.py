#!/usr/bin/env python3
"""消費税減税ページを「型」（docs/site-type.css）の並びに組み直す。

build_consumption_tax_redesign.py が作った新デザインのページ（冒頭・山なみ・7論点の読書面・背景・推移・投票・作り方）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
免許返納（scripts/elderly_type_page.py）と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 制度の説明 → 論点ごとの理由 → 資料との照合 → 推移 →
調査方法 → 次の疑問。同じ内容は1回だけ出す。外したもの・まとめたものは
`調査/2026-12-21_消費税の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

型のCSS（docs/site-type.css）と docs/consumption-tax-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
"""
from __future__ import annotations

import copy
import html
import json
import re
from datetime import date, timedelta
from pathlib import Path

from bs4 import BeautifulSoup, Comment

try:
    from .elderly_type_page import _close_void_tags, _is_planet_selector, _top_level_blocks
except ImportError:
    from elderly_type_page import _close_void_tags, _is_planet_selector, _top_level_blocks  # type: ignore[no-redef]

TOPIC = "consumption-tax-cut"
PAGE_NAME = "consumption-tax-cut-reaction-map.html"
CSS_VERSION = "2"  # consumption-tax-type.css の版（変えたら上げる）
SITE_TYPE_VERSION = "1"  # 共有の site-type.css の版（免許返納と同じ。このページの都合で上げない）
MINORITY_CARD_VERSION = "1"  # consumption-tax-minority-card.js の版
MARKER = 'name="consumption-tax-type"'
ST = ["減税推進", "条件付き賛成・政府案に不満", "減税反対・慎重", "中立・情報"]
SHORT = ["推進", "条件付き", "反対・慎重", "中立・情報"]
CLS = ["c-yes", "c-yes2", "c-no", "c-mid"]
ROWNAME = {"political-trust": "政治不信", "scope": "対象範囲", "effect": "効果", "finance-welfare": "財源・社保",
           "alternatives": "給付と比較", "business-burden": "事業者負担", "other": "その他"}
# 両側の理由カードから行く論点（どちらも「減税の効果」）
REASON_TARGET = "effect"
# 旧アンカーの行き先のうち、型の並びで置き場所が変わったもの（旧ページ→新ページの読み替え表の「行き先」側）
ALIAS_REMAP = {"tax-open": "first-view", "cto-steps": "bg-timeline", "cto-count": "split", "consumption-tax-cut-trend": "trend"}
# 型の並びで無くなった、現行ページのアンカーの行き先
ALIAS_ADD = {"cto-answer": "first-view", "cto-q1": "first-view", "fv-question": "first-view", "fv-questions": "first-view",
             "cto-q2": "system", "cto-q3": "system", "cto-flow": "system", "consumption-tax-cut-background": "system",
             "cto-receipt": "cto-calc", "cto-calc-data": "cto-calc", "cto-calc-title": "cto-calc",
             "cto-tab-food": "cto-calc", "cto-tab-takeout": "cto-calc", "cto-tab-eatin": "cto-calc", "cto-tab-alcohol": "cto-calc",
             "cto-count-title": "split", "cto-steps-title": "bg-timeline", "fb-title": "system", "fr-title": "consumption-tax-cut-reading",
             "fr-live": "consumption-tax-cut-reading", "cto-sources": "check", "findings": "check",
             "cap-trend": "trend", "cap-trend-title": "trend", "cap-trend-more": "trend", "cap-vote": "vote-section",
             "detail-data": "method", "related-topics": "next", "theme-articles": "next"}


def _old_id_targets(old_ids, new_ids) -> dict:
    """旧ページにあって型のページに無いアンカーの行き先。論点の見出し・理由の行は論点の欄、推移の行・見出しは推移の表の欄へ。"""
    out = {}
    for i in sorted(old_ids):  # 並びを固定する（set の順は実行ごとに変わり、同じ入力から違うHTMLができる）
        if i in new_ids:
            continue
        m = re.fullmatch(r"fr-h-(.+)", i) or re.fullmatch(r"fr-r-(.+)-[A-Z]", i)
        if m and "issue-" + m.group(1) in new_ids:
            out[i] = "issue-" + m.group(1)
            continue
        m = re.fullmatch(rf"({TOPIC}-trend-panel-(?:stance|issue|reason))-.+", i)
        if m and m.group(1) in new_ids:
            out[i] = m.group(1)
    return out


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


def fold(ident: str, title: str, sub: str, body: str, cls: str = "", attrs: str = "") -> str:
    i = f' id="{ident}"' if ident else ""
    return (f'<details class="fold {cls}"{i}{attrs}><summary><span>{title}' + (f"<small>{sub}</small>" if sub else "")
            + f'</span></summary><div class="body">{body}</div></details>')


def _stale_schedule(text: str, as_of: str) -> bool:
    """「次の収集は○月○日」の日付が、このページの基準日（公開データの更新日・制度の確認日）以前なら、もう過ぎた予定。
    年は書かれていないので、基準日に一番近い年（前年・同年・翌年）で読む。"""
    m = re.search(r"(\d+)月(\d+)日", text)
    if not m:
        return False
    base = date.fromisoformat(as_of)
    cands = []
    for year in (base.year - 1, base.year, base.year + 1):
        try:
            cands.append(date(year, int(m[1]), int(m[2])))
        except ValueError:
            continue
    if not cands:
        return False
    return min(cands, key=lambda d: abs((d - base).days)) <= base


SCHEDULE_SENTENCE = re.compile(r"。(?:次の(?:更新|収集|集計)[^。]*?\d+月\d+日[^。]*?)。")


def drop_stale_schedule(text: str, as_of: str) -> str:
    """過ぎた収集予定の文だけを外す（日付の入った約束を、過ぎたあとも載せ続けない）。予定が先の日付なら、そのまま残す。
    「次の収集は…の予定です」は、集めていない事実が残るよう「（まだ集めていません）」に置き換える。"""
    def replace(m):
        if not _stale_schedule(m.group(0), as_of):
            return m.group(0)
        return "（まだ集めていません）。" if "収集" in m.group(0) else "。"

    return SCHEDULE_SENTENCE.sub(replace, text)


# ---------------- 山なみ用のCSS（旧ページの production.css から、山なみの部分だけを取り出す） ----------------
def planet_css(root: Path) -> str:
    base = Path(root) / "scripts" / "consumption_tax_redesign"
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
            if head.strip() in (":root", "body.consumption-tax-layout"):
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
def render(page: str, root: Path, mode: str = "release", as_of: str | None = None) -> str:
    root = Path(root)
    try:
        from .first_view import fact_mismatches
    except ImportError:
        from first_view import fact_mismatches  # type: ignore[no-redef]
    fv_cfg = json.loads((root / "configs" / "first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
    stale = fact_mismatches(root, fv_cfg)  # 結論の根拠（成立の日付・投票の結果）が変わっていたら、古い結論を出さずに止める
    if stale:
        raise ValueError("型のページ: 結論の根拠にした設定が変わりました。冒頭の結論を確かめ直してください: " + " / ".join(stale))
    if as_of is None:
        as_of = json.loads((root / "docs" / "data" / "themes" / f"{TOPIC}.json").read_text(encoding="utf-8"))["updated_on"]
    page = _close_void_tags_everywhere(page)  # 空要素の書き方を先にそろえ、bs4 の版で読み方が変わらないようにする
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
    for i in issues:
        if sum(i["stances"][k] for k in ST) != i["count"]:
            raise ValueError(f"型のページ: {i['id']} の立場の合計が論点の件数と合いません")

    def slug(i):
        return i["id"][len(TOPIC) + 1:]

    def rowname(i):
        return ROWNAME.get(slug(i), i["key"])

    fv = one(work, "#first-view")
    upd = planet["updated_at"]
    jdate = "{}年{}月{}日".format(*[int(x) for x in upd.split("-")])
    start, end = planet["sample_period"].split("〜")
    jstart = "{}月{}日".format(*[int(x) for x in start.split("-")[1:]])
    jend_md = "{}月{}日".format(*[int(x) for x in end.split("-")[1:]])

    # --- 分かれ方
    def split_row(label, n, counts, href=None, total_row=False):
        top = max(range(4), key=lambda k: counts[k])
        pct = [c * 100 / n for c in counts]
        segs = "".join(
            f'<i class="{CLS[k]}{" win" if k == top else ""}" style="flex:{counts[k]} 1 0">'
            + ((f"<em>{SHORT[k]} {pct[k]:.1f}%</em>" if pct[k] >= 40 else f"<em>{pct[k]:.1f}%</em>") if k == top else "") + "</i>"
            for k in range(4) if counts[k])
        name = f'<a href="{href}">{E(label)}</a>' if href else E(label)
        aria = f"{label} {n}件。" + "、".join(f"{ST[k]}{counts[k]}件" for k in range(4))
        return (f'<li class="{"all" if total_row else ""}"><span class="nm">{name}<small>{n:,}件</small></span>'
                f'<span class="sbar" role="img" aria-label="{E(aria)}">{segs}</span></li>')

    split_rows = split_row("全体", opinions, total, total_row=True) + "".join(
        split_row(rowname(i), i["count"], [i["stances"][k] for k in ST], href=f'#issue-{i["id"]}') for i in issues)
    split_table = "".join(
        f'<tr><th scope="row">{E(n)}</th>' + "".join(f'<td class="r">{c:,}<small>{c * 100 / m:.1f}%</small></td>' for c in cs)
        + f'<td class="r">{m:,}</td></tr>'
        for n, m, cs in [(i["key"], i["count"], [i["stances"][k] for k in ST]) for i in issues] + [("全体", opinions, total)])
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{SHORT[k]}</li>' for k in range(4))

    # --- 投票（本物のまま。送信先・投票ID・選択肢は入力のページから読む）
    vote = one(fv, ".fv-vote")
    topic1 = vote["data-fv-topic"]
    choices = [(b["data-fv-choice"], b["data-fv-against"], "<br/>".join(E(x) for x in b.stripped_strings))
               for b in vote.select("button")]
    vote_msg = T(one(vote, ".fv-msg"))
    vote2 = one(work, "#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(vote2, ":scope > p"))
    step1 = str(one(vote2, "#vote-step1"))
    step2 = str(one(vote2, "#vote-step2"))
    storage = str(one(vote2, ".vote-storage-note"))
    result = str(one(vote2, "#vote-result"))

    # --- 両側の理由
    pair = ""
    for a in fv.select("article.fv-reason"):
        side = a["data-fv-side"]
        pair += (f'<article class="reason fv-reason {"c-yes" if side == "yes" else "c-no"}" data-fv-side="{side}">'
                 f'<span class="fv-opp">あなたと反対側</span><small>{E(T(a.select_one("small")))}</small>'
                 f'<strong>{E(T(a.select_one("strong")))}</strong><p>{E(T(a.select_one("p")))}</p>'
                 f'<p class="more"><a href="#issue-{TOPIC}-{REASON_TARGET}">この理由が多い論点「減税の効果」を読む →</a></p></article>')
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # --- 制度
    cto = one(work, ".cto-page")
    steps = [(T(b), T(w)) for b, w in zip(fv.select(".fv-step b"), fv.select(".fv-when span"))]
    if [x[0] for x in steps] != ["8%", "1%", "8%"]:
        raise ValueError(f"型のページ: 税率の段階が変わりました {steps}")
    flow_aria = one(fv, '[role=img][aria-label^="今は8%"]')["aria-label"]
    flow_html = ('<div class="flow" role="img" aria-label="%s">' % E(flow_aria)
                 + "".join(f"<div><b>{E(b)}</b><span>{E(w).replace('〜', '<br>〜')}</span></div>" for b, w in steps) + "</div>")
    flow_note = T(one(fv, ".fv-note"))
    status = one(cto, ".cto-status--enacted")
    if "12月14日" not in T(status) or "賛成126・反対117" not in T(status):
        raise ValueError("型のページ: 成立の表記（12月14日・賛成126・反対117）が見つかりません")
    summary_ps = [T(p) for p in cto.select(".opening-summary__answer p")]
    if len(summary_ps) != 4 or not summary_ps[0].startswith("法律が12月14日に成立し") or "外食と酒類は10%" not in summary_ps[2]:
        raise ValueError("型のページ: 冒頭の要約の文が変わりました")
    vote_result_link = next(a["href"] for a in fv.select(".fv-status a"))
    fv_status_b = T(one(fv, ".fv-status b"))
    fv_status_text = T(one(fv, ".fv-status")).replace(T(one(fv, ".fv-status a")), "").replace(fv_status_b, "", 1).strip()

    answers = {}
    for a in cto.select("article.cto-answer"):
        k = T(a.select_one(".cto-answer__kind span"))
        answers[k] = (T(a.select_one(".cto-answer__kind")).replace(k, "", 1).strip(), T(a.select_one("h2")),
                      T(a.select_one(".cto-answer__short")), T(a.select_one(".cto-answer__body")))
    if set(answers) != {"Q1", "Q2", "Q3"}:
        raise ValueError("型のページ: 冒頭のQ1〜Q3が見つかりません")
    cards_q = ""
    for k in ("Q2", "Q3"):
        kind, h, short, body = answers[k]
        cards_q += f'<div class="card"><p class="kicker">{E(kind)}</p><h3>{E(h)}</h3><p><b>{E(short)}</b></p><p>{E(body)}</p></div>'

    # 買い物の税率（動く計算機は外し、静的な表だけを置く）
    calc = one(cto, ".cto-calc")
    tbl = fix(one(calc, "table.cto-calc__table"))
    for td in tbl.select(".cto-down"):
        td["class"] = ["down"]
    calc_intro = re.sub(r"買い方を選ぶと、(.*?)が切り替わります。", r"買い方ごとの\1を、下の表に並べています。", T(one(calc, ".cto-calc__intro")))
    calc_html = (f'<p class="note">{E(calc_intro)}</p>'
                 f'<div class="tablewrap">{tbl}</div>'
                 f'<p class="note">{E(T(one(calc, ".cto-calc__rate")))}{E(T(one(calc, ".cto-calc__caution")))}</p>')

    bg = one(work, "#consumption-tax-cut-background")

    def bg_fold(rid):
        r = one(bg, "#" + rid)
        h = "".join(str(c) for c in fix(one(r, ".fb-body"), keep_buttons=(rid == "bg-classroom")).children)
        for a, b in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv")]:
            h = h.replace(f'class="{a}"', f'class="{b}"')
        return fold(rid, E(T(r.select_one(".fb-title"))), E(T(r.select_one(".fb-sum"))), h)

    system = ('<section class="sec" id="system"><h2><small>制度の詳しい説明</small>何が、いつ、何%になる？</h2>'
              f'<div id="cto-flow"><h3 class="sub-h">{E(answers["Q1"][1])}</h3>{flow_html}<p class="note">{E(flow_note)}</p><p>{E(summary_ps[1])}</p><p>{E(summary_ps[3])}</p></div>'
              f'<div class="cards c2">{cards_q}</div>')
    system += fold("cto-calc", "自分の買い物は、何%になる？", "買い方ごとの税率と、税抜1,000円の税込額", calc_html)
    system += "".join(bg_fold(r) for r in ["bg-rate", "bg-benefit", "bg-status", "bg-timeline", "bg-parties", "tax-faq"])
    # 授業・ディベート用の節と、記事の信頼の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
    system += "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom") + "<!-- CLASSROOM_END -->" + "</section>\n"

    # --- 論点ごと
    panels = ""
    for i in issues:
        p = one(work, f'#issue-{i["id"]}')
        title = T(p.select_one("h3"))
        body = f'<p>{E(T(p.select_one(".fr-desc")))}</p>'
        more = p.select_one(".fr-desc-more .fr-desc")
        if more:
            body += f'<p class="note">{E(T(more))}</p>'
        lis = p.select(".fr-reasons li.fr-reason")
        rows = []
        for li in lis:
            code = li["data-reason"]
            det = one(p, f'article.fr-reason-detail[data-reason="{code}"]')
            m = re.search(r"どんな声か(.*?)立場の内訳：(.*?)(?=この論点の別の理由|次の理由へ|$)", T(det))
            if not m:
                raise ValueError(f"型のページ: 理由の説明が読めません {i['id']} {code}")
            voice, bd = m.group(1).strip(), m.group(2).strip()
            nb = [re.search(re.escape(k) + r"\s*([\d,]+)", bd) for k in ST]
            want = int(T(li.select_one(".fr-reason-n b")).replace(",", ""))
            if not all(nb) or sum(int(x[1].replace(",", "")) for x in nb) != want:
                raise ValueError(f"型のページ: 立場の内訳の合計が理由の件数と違います {i['id']} {code}: {bd} / {want}")
            rows.append(f'<details class="rs" data-reason="{E(code)}"><summary><span>{E(T(li.select_one(".fr-reason-name")))}</span>'
                        f'<b>{E(T(li.select_one(".fr-reason-n b")))}件</b></summary><p>{E(voice)}</p>'
                        f'<p class="note">立場の内訳：{E(bd)}</p></details>')
        if rows:
            body += "<h4>投稿が挙げている理由</h4>" + "".join(rows[:4])
            if rows[4:]:
                body += f'<details class="rest"><summary>ほかの理由を開く（残り{len(rows) - 4}つ）</summary>' + "".join(rows[4:]) + "</details>"
            for fine in p.select(".fr-reasons .fr-fine"):
                if T(fine):
                    excluded = f' data-excluded="{E(fine["data-excluded"])}"' if fine.get("data-excluded") else ""  # 理由に入れなかった件数（検査が読む）
                    body += f'<p class="note"{excluded}>{E(T(fine))}</p>'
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

    planet_html = str(one(BeautifulSoup(page, "html.parser"), ".fr-map"))
    reading = (f'<section class="sec" id="consumption-tax-cut-reading"><h2><small>論点ごとの理由</small>論点ごとに、何を理由にしている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>'
               + fold("planet-fold", "議論の山なみ（動く図）", "論点を山の高さで比べ、押すと下の論点に移ります",
                      f'<!-- PLANET_SECTION_START --><div class="legacy-planet">{planet_html}</div><!-- PLANET_SECTION_END -->')
               + panels + "</section>\n")

    # --- 資料との照合
    def collect(sel):
        seen, out = set(), []
        for d in work.select(sel):
            key = d.get("data-claim") or d.get("data-check") or d.get("data-sunk") or d.get("data-vein") or T(d.find("summary"))
            if key in seen:
                continue
            seen.add(key)
            out.append(d)
        return out

    def evid(d):
        dd = fix(d)
        summ = dd.find("summary").extract()
        for x in dd.select("details"):
            x["class"] = ["src-d"]
        for u in dd.select("ul"):
            u["class"] = ["plainlist"]
        badge_el = summ.select_one(".fr-verdict")
        badge = T(badge_el) if badge_el else ""
        st_ = summ.select_one(".fr-sum-text")
        if st_:
            for bb in st_.select("b"):
                bb.string = bb.get_text() + "："
        head = T(st_) if st_ else T(summ)
        b = f'<span class="badge">{E(badge)}</span> ' if badge else ""
        marks = "".join(f' {k}="{E(d[k])}"' for k in ("data-claim", "data-sunk", "data-check", "data-vein") if d.get(k))
        return fold("", b + E(head), "", "".join(str(c) for c in dd.children), "", marks)

    claims = collect("details.fr-claim")
    checks = collect("details.fr-check")
    sunk = collect("details.fr-sunk-item")
    veins = collect("details.fr-vein")
    if len(claims) != len(planet["claims"]):
        raise ValueError(f"型のページ: 主張の数が合いません {len(claims)} / {len(planet['claims'])}")
    about = fix(one(work, "details.fr-evidence-about"))
    about.find("summary").extract()
    # 一次資料の一覧：冒頭の出典と「確かめた一次資料」を、URLの重複なしで1つに
    srcs, seen = [], set()
    for a in list(cto.select(".cto-sources a[href^=http]")) + list(cto.select(".opening-summary__sources a[href^=http]")):
        if a["href"] not in seen:
            seen.add(a["href"])
            srcs.append((T(a), a["href"]))
    confirm = T(one(cto, ".cto-steps__checked"))
    unver = fix(one(bg, "#bg-unverified .fb-body"))
    unver_html = drop_stale_schedule("".join(str(c) for c in unver.children), as_of)
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>'
             + "".join(evid(d) for d in claims)
             + '<h3 class="sub-h">立場が違っても重なる心配</h3>' + "".join(evid(d) for d in veins)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(evid(d) for d in sunk)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", unver_html)
             + f'<p class="note">{E(confirm)}</p><h3 class="sub-h">確かめた一次資料</h3><ul class="srcs">'
             + "".join(f'<li><a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(t)}</a></li>' for t, u in srcs)
             + "</ul></section>\n")

    # --- 推移（前の収集の回と今回の2回分を帯で。15回分の表は折りたたみ）
    tp = one(work, "#consumption-tax-cut-trend-panel-stance")
    rows_t = []
    for tr in tp.select("table.trend-table tbody tr"):
        th = T(tr.find("th"))
        row_id = tr.get("id", "")
        tds = tr.find_all("td")
        n = int(re.search(r"([\d,]+)", T(tds[0])).group(1).replace(",", ""))
        cs = []
        for td in tds[1:5]:
            m = re.search(r"([\d.]+)%\s*[（(]([\d,]+)件", T(td))
            cs.append((float(m.group(1)), int(m.group(2).replace(",", ""))))
        if sum(c for _, c in cs) != n:
            raise ValueError(f"型のページ: 推移の表の件数が合いません {th}")
        rows_t.append((th, n, cs, row_id))
    if len(rows_t) < 2:
        raise ValueError("型のページ: 推移の表が2回分ありません")
    prev, cur = rows_t[-2], rows_t[-1]

    def tbar(r):
        segs = "".join(f'<i class="{CLS[k]}" style="flex:{r[2][k][1]} 1 0"></i>' for k in range(4) if r[2][k][1])
        return f'<li><span class="nm">{E(r[0])}<small>{r[1]}件</small></span><span class="sbar" aria-hidden="true">{segs}</span></li>'

    trend_lead = [T(x) for x in one(work, ".cap-trend-glance").select("p.cap-trend-lead")]
    if not trend_lead:
        raise ValueError("型のページ: 推移の要約の文が見つかりません")
    trend_note = T(one(work, ".cap-trend-glance p.cap-trend-note"))
    trend_tbl = "".join(f'<tr id="{E(rid)}"><th scope="row">{E(d)}</th><td class="r">{n}</td>'
                        + "".join(f'<td class="r">{p:.1f}%<small>{c}件</small></td>' for p, c in cs) + "</tr>" for d, n, cs, rid in rows_t)

    def trend_extra(panel_id):
        pn = one(work, "#" + panel_id)
        t = fix(one(pn, "table"))
        for x in t.select(".trend-short"):
            x.decompose()
        for x in t.select("[class]"):
            if "trend-full" in x.get("class", []):
                del x["class"]
        lead = "".join(str(fix(x)) for x in pn.select("p.trend-lead, p.trend-prev"))  # 元の要素のまま（前回との比較の1行の id を検査が読む）
        notes = "".join(str(fix(x)) for x in pn.select("ul.trend-note"))
        return lead, f'<div class="tablewrap">{t}</div>', notes

    events = one(tp, ".trend-events")
    ev_html = (f'<h4>{E(T(events.select_one("h3")))}</h4><p class="note">{E(T(events.select_one(".trend-events-note")))}</p>'
               + str(fix(events.select_one("ol"))))
    issue_lead, issue_tbl, issue_notes = trend_extra("consumption-tax-cut-trend-panel-issue")
    reason_lead, reason_tbl, reason_notes = trend_extra("consumption-tax-cut-trend-panel-reason")
    stance_notes = "".join(str(fix(x)) for x in tp.select("ul.trend-note"))
    stance_lead = "".join(str(fix(x)) for x in tp.select("p.trend-lead, p.trend-prev"))
    d_first, d_last = rows_t[0][0], rows_t[-1][0]
    trend = ('<section class="sec" id="trend"><h2><small>推移</small>前の収集の回から、どう動いた？</h2>'
             f'<p class="lead">{E(trend_lead[-1] if len(trend_lead) == 1 else trend_lead[0])}</p>'
             f'<ul class="stack two">{tbar(prev)}{tbar(cur)}</ul>'
             f'<p class="note"><b>1回分の件数が少ないので、数件の違いでも割合は大きく動きます。</b>{E(trend_note)}</p>'
             + fold("consumption-tax-cut-trend-panel-stance", f"{len(rows_t)}回分の表と、同じ期間にあった出来事", f"{E(d_first)}〜{E(d_last)}",
                    stance_lead + ev_html
                    + '<div class="tablewrap"><table class="counts"><caption>収集回ごとの立場別の割合（意見の投稿に占める割合）</caption><thead><tr><th>収集日</th><th class="r">意見数</th>'
                    + "".join(f'<th class="r">{SHORT[k]}</th>' for k in range(4)) + f"</tr></thead><tbody>{trend_tbl}</tbody></table></div>{stance_notes}")
             + fold("consumption-tax-cut-trend-panel-issue", "論点の変化も見る", "", issue_lead + issue_tbl + issue_notes)
             + fold("consumption-tax-cut-trend-panel-reason", "反対・慎重の理由の変化も見る", "", reason_lead + reason_tbl + reason_notes)
             + "</section>\n")

    # --- 調査方法
    trust = fix(one(work, "#cap-method aside.article-trust"))
    detail = {x.find("summary").get_text(strip=True): x for x in one(work, "#detail-data").find_all("details", recursive=False)}
    drop = [k for k in detail if k.startswith("論点別件数") or k.startswith("立場別件数")]  # 上の「分かれ方」の表と同じ数
    kd_html = ""
    for k, x in detail.items():
        if k in drop:
            continue
        x = fix(x)
        sm = x.find("summary").extract()
        kd_html += f"<h4>{E(T(sm))}</h4>" + "".join(str(c) for c in x.children)
    next_note = drop_stale_schedule(T(one(cto, ".cto-count__updated")), as_of)
    if jdate not in next_note:
        raise ValueError("型のページ: 集計の更新日の文が変わりました")
    cto_caption = T(one(cto, ".cto-count__caption"))
    cto_count_note = T(one(cto, ".cto-count__note"))
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">Yahoo!リアルタイム検索で集めたXの公開投稿{collected:,}件をAIで分類し、意見と判定した{opinions:,}件を数えています。</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("", "詳しい収集データ", "収集クエリ、感情の強さ、投票の位置、注意", kd_html) + f'<p class="note">{E(next_note)}</p></section>\n')

    # --- 次の疑問
    idx = BeautifulSoup((root / "docs" / "index.html").read_text(encoding="utf-8"), "html.parser")

    def indexable(page_rel):
        path = root / "docs" / page_rel
        if not path.exists():
            raise ValueError(f"型のページ: リンク先がありません {page_rel}")
        d = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        r = d.select_one("meta[name=robots]")
        if (r and "noindex" in (r.get("content") or "")) or d.select_one('meta[http-equiv="refresh"]'):
            raise ValueError(f"型のページ: リンク先が noindex か移転ページです {page_rel}")
        return d

    rel_pages = [a["href"] for a in work.select("#related-topics a.related-card")]
    if not rel_pages:
        raise ValueError("型のページ: 入力のページに関連テーマ（#related-topics）がありません")
    nexts = ""
    for page_rel in rel_pages:
        indexable(page_rel)
        entry = idx.select_one(f'#entries a[href="{page_rel}"]')
        if entry is None:
            raise ValueError(f"型のページ: トップの疑問一覧に無いテーマです {page_rel}")
        nexts += (f'<a class="card related-card" href="{page_rel}"><span class="kicker">{E(T(entry.select_one(".category")))}</span>'
                  f'<h3>{E(T(entry.select_one("h3")))}</h3></a>')
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crumb = one(work, "nav.theme-breadcrumb")
    crumb_a = crumb.select("a")
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url=https://sns-reaction-map.jp/{PAGE_NAME}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')

    # --- 先頭〜投票
    cto_title = one(cto, "h1.cto-title")
    h1_main = T(one(cto_title, ".cto-phrase:not(.cto-accent)"))
    h1_acc = "".join(T(x) for x in cto_title.select(":scope > .cto-accent"))
    h1_sub = one(cto_title, ".cto-sub").get_text("", strip=True)  # 検索の題名（H1）と同じ文字列にする（句の間に空白を入れない）
    if h1_main != "消費税減税は" or h1_acc != "いつから、何%？":
        raise ValueError(f"型のページ: 見出しの文が変わりました {h1_main} / {h1_acc}")
    answer = answers["Q1"][2] + "外食と酒は10%のまま。"
    if "外食と酒は10%のまま。" not in T(fv.select_one(".fv-note")) or "1%になります" not in answer:
        raise ValueError("型のページ: 結論の文が変わりました")
    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_a[1]["href"])}">{E(T(crumb_a[1]))}</a> › 消費税減税</p>\n'
        f'<section class="q" id="first-view"><h1>{E(h1_main)}<em>{E(h1_acc)}</em><small class="sub">{E(h1_sub)}</small></h1>'
        f'<p class="answer" id="cto-answer"><b class="enacted">{E(fv_status_b)}</b>{E(answer)}<span class="who">{E(fv_status_text)}'
        f'<a href="{E(vote_result_link)}" target="_blank" rel="noopener noreferrer">参議院の投票結果</a></span></p></section>\n'
        '<div class="fold1">\n'
        f'<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>論点を変えると、多い立場が入れ替わる</h2>'
        f'<p class="note">Xの公開投稿のうち意見{opinions:,}件（{jstart}〜{jend_md}）。<b>法律の成立（12月14日）より前に集めた投稿です。</b></p>'
        f'<ul class="legend4">{legend}</ul><ul class="stack">{split_rows}</ul>'
        f'<p class="note src-line">収集{collected:,}件・更新{jdate}　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>'
        f'<div class="fv-vote" data-fv-topic="{E(topic1)}"><div class="choices" role="group" aria-label="あなたの考えに近いのは？">'
        + "".join(f'<button type="button" data-fv-choice="{c}" data-fv-against="{a}" aria-pressed="false">{l}</button>' for c, a, l in choices)
        + f'</div><p class="msg fv-msg" aria-live="polite">{E(vote_msg)}</p></div>'
        f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と賛否の2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{step1}{step2}{storage}{result}</div></details>'
        '</section>\n</div>\n')
    rail_items = [("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "制度"),
                  ("consumption-tax-cut-reading", "論点ごとの理由"), ("check", "資料と照合"), ("trend", "推移"),
                  ("method", "調査方法"), ("next", "次の疑問")]
    rail = ('<nav class="rail" aria-label="このページを読む順"><ol>'
            + "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in rail_items) + "</ol></nav>\n")
    # 立場の判定のしかた（現行ページに7回出ていた同じ文）を、1か所だけ残す
    stance_defs = list(dict.fromkeys(T(e) for e in work.select(".fr-stance .fr-fine") if T(e).startswith("立場の判定は")))
    if len(stance_defs) != 1:
        raise ValueError("型のページ: 立場の判定のしかたの説明が1種類に定まりません")
    stance_def = stance_defs[0]
    counts_fold = fold("", "分かれ方の件数を表で見る", "7つの論点と全体の、立場ごとの件数と割合",
                       f'<p class="note">{E(cto_caption)}帯の文字は、その行で一番多い立場を指します。立場ごとの件数は、全体の行にあります。</p>'
                       '<div class="tablewrap"><table class="counts"><thead><tr><th>論点（分類名）</th>'
                       + "".join(f'<th class="r">{SHORT[k]}</th>' for k in range(4)) + f'<th class="r">計</th></tr></thead><tbody>{split_table}</tbody></table></div>'
                       f'<p class="note">{E(cto_count_note)}</p><p class="note">{E(stance_def)}</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>下げて暮らしは楽になる？</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + trend + method + nxt + "</div>\n"

    return _assemble(page, main_inner, root)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    head_m = re.search(r"<head>(.*?)</head>", page, re.S)
    if not head_m:
        raise ValueError("型のページ: head がありません")
    head = head_m.group(1)
    # 型のページが読まない旧CSS・旧スタイル（63KBの埋め込み）を外す。X埋め込みの小さな style は残す
    head = re.sub(r'<link\b[^>]*href="topic-modern\.css[^"]*"[^>]*>\s*', "", head)
    head = re.sub(r'<link\b[^>]*href="first-view\.css[^"]*"[^>]*>\s*', "", head)
    head = re.sub(r"<style>(?:(?!</style>).){1000,}</style>\s*", "", head, flags=re.S)
    head = re.sub(r'<link rel="stylesheet" href="site-header-footer\.css"\s*/?>',
                  f'<link rel="stylesheet" href="site-header-footer.css">\n<link rel="stylesheet" href="site-type.css?v={SITE_TYPE_VERSION}">\n'
                  f'<link rel="stylesheet" href="consumption-tax-type.css?v={CSS_VERSION}">\n<style id="legacy-planet-css">{planet_css(root)}</style>', head, count=1)
    if "site-type.css" not in head:
        raise ValueError("型のページ: site-header-footer.css の読み込みが見つかりません")
    head = _close_void_tags(head)
    layout_meta = '<meta name="consumption-tax-layout" content="redesign-v1"/>'
    if layout_meta not in head:
        raise ValueError("型のページ: consumption-tax-layout の目印が見つかりません")
    head = head.replace(layout_meta, layout_meta + '\n<meta name="consumption-tax-type" content="type-v1"/>')
    header = str(one(src, "body > header"))
    footer = str(one(src, "body > footer"))

    # 本文のあとの部品：関連テーマの計測・旧アンカーの読み替え・山なみの橋渡し・投票の2問目と同じ論点の比べ表
    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    tracking = next((t for k, t in scripts if k == "related-theme-tracking"), None)
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='consumption-tax-cut-issue-stance-v1'" in t), None)
    compare_js = next((t for k, t in scripts if "getElementById('tax-vote-comparison')" in t), None)
    if not (tracking and alias and bridge and vote_js and compare_js):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    m = re.search(r"const aliases=(\{.*?\}),prefixes=", alias)
    mapping = {k: ALIAS_REMAP.get(v, v) for k, v in json.loads(m.group(1)).items()}
    new_ids = {x["id"] for x in BeautifulSoup(f"{header}{main_inner}{footer}", "html.parser").select("[id]")}
    for old_id, new_id in ALIAS_REMAP.items():  # 現行ページの id のうち、型の並びで行き先が変わったもの
        if old_id not in new_ids:
            mapping.setdefault(old_id, new_id)
    for old_id, new_id in {**_old_id_targets({x["id"] for x in src.select("[id]")}, new_ids), **ALIAS_ADD}.items():
        mapping.setdefault(old_id, new_id)  # 型の並びで無くなった旧ページのアンカーの行き先
    alias = alias.replace(m.group(1), json.dumps(mapping, ensure_ascii=False))
    reading_shim = (
        "window.ConsumptionTaxReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return;"
        "for(var d=t.closest('details');d;d=d.parentElement&&d.parentElement.closest('details'))d.open=true;}};")
    glue = (
        "(function(){var fold=document.getElementById('planet-fold');var started=false;"
        "function start(){if(started)return;started=true;" + bridge + "\n}"
        "if(fold){fold.addEventListener('toggle',function(){if(fold.open)start();});if(fold.open)start();}"
        "window.addEventListener('beforeprint',function(){var c=document.getElementById('bg-classroom');if(c)c.open=true;});"
        "var v2=document.getElementById('vote-section'),r=document.getElementById('vote-result');"
        "if(v2&&r&&getComputedStyle(r).display!=='none')v2.open=true;"
        # 旧ページの「論点ボタン」を、プログラムが押す動き（ev.isTrusted が偽）だけ止める。人の操作は止めない
        "document.addEventListener('click',function(ev){if(ev.isTrusted)return;var b=ev.target.closest&&ev.target.closest('#list button');"
        "if(!b)return;ev.stopPropagation();ev.preventDefault();},true);"
        "function openHash(){var h=decodeURIComponent(location.hash.slice(1));var el=h&&document.getElementById(h);if(!el)return;"
        "for(var p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}"
        "requestAnimationFrame(function(){el.scrollIntoView();});}"
        "window.addEventListener('hashchange',openHash);openHash();})();")

    body = (f'<body class="consumption-tax-type">\n{header}\n<div class="st st-page">\n<main class="wrap wide" id="top">\n{main_inner}</main>\n</div>\n{footer}\n'
            f'<script id="related-theme-tracking">{tracking}</script>\n<script>{reading_shim}</script>\n'
            f"<script>{compare_js}</script>\n<script src=\"consumption-tax-minority-card.js?v={MINORITY_CARD_VERSION}\"></script>\n<script>{vote_js}</script>\n<script>{glue}</script>\n"
            f"<script>{alias}</script>\n<script src=\"share-x-btn.js\"></script>\n")
    out = f'<!doctype html>\n<html lang="ja" class="st-root">\n<head>{head}</head>\n{body}</body>\n</html>\n'
    # X投稿は開いたときに読み込む（他テーマと同じ部品）
    from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415

    return _close_void_tags_everywhere(add_x_embeds(out))


VOID_TAGS = "area|base|br|col|embed|hr|img|input|link|meta|param|source|track|wbr"


def _close_void_tags_everywhere(page: str) -> str:
    """本文を含めて、空要素を <br/> の形にそろえる（script・style の中は触らない）。

    X埋め込みの組み込み（add_x_embeds）は bs4 で全体を出し直す。bs4 の版（4.14 と 4.15）で空要素の出し方が違い、
    そのままだと手元で作った公開ページとCIで作った結果が食い違う（免許返納では head だけ直したが、こちらは本文の <br> もある）。
    """
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>)", page, flags=re.S)
    return "".join(p if p.startswith(("<script", "<style")) else
                   re.sub(rf"<({VOID_TAGS})\b([^>]*?)(?<!/)>", r"<\1\2/>", re.sub(rf"</(?:{VOID_TAGS})>", "", p)) for p in parts)
