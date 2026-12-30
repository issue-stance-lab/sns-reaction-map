#!/usr/bin/env python3
"""憲法改正論議ページを「型」（docs/site-type.css）の並びに組み直す。

build_constitutional_redesign.py が作った新デザインのページ（冒頭・図解ガイド・山なみ・6論点の読書面・背景・推移・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
免許返納（scripts/elderly_type_page.py）・消費税減税（scripts/consumption_tax_type_page.py）と同じ作りで、
次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 制度の説明 → 論点ごとの理由 → 資料との照合 → 推移 →
調査方法 → 次の疑問。同じ内容は1回だけ出す。外したもの・まとめたものは
`調査/2026-12-22_憲法改正の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり。

動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、票数を入れて承認の条件を確かめる計算、
議論の山なみ（開くと動く）、X投稿の埋め込み、古いリンク（旧アンカー）の読み替え。
型のCSS（docs/site-type.css）と docs/constitutional-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
"""
from __future__ import annotations

import copy
import html
import json
import re
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup, Comment

try:
    from .elderly_type_page import _close_void_tags, _is_planet_selector, _top_level_blocks
except ImportError:
    from elderly_type_page import _close_void_tags, _is_planet_selector, _top_level_blocks  # type: ignore[no-redef]
try:
    from . import minority_card_lib as MC
except ImportError:
    import minority_card_lib as MC  # type: ignore[no-redef]

TOPIC = "constitutional-amendment"
PAGE_NAME = "constitutional-amendment-reaction-map.html"
CSS_VERSION = "1"
MARKER = 'name="constitutional-type"'
ST = ["改正推進", "手続き重視", "慎重・反対", "中立"]
SHORT = ["推進", "手続き", "慎重・反対", "中立"]
CLS = ["c-yes", "c-yes2", "c-no", "c-mid"]
ROWNAME = {"general": "改憲全般", "article9": "9条", "emergency": "緊急事態", "referendum": "国民投票",
           "procedure": "発議手続き", "deliberation": "議論の質", "other": "その他"}
# 両側の理由カードから行く論点
REASON_TARGET = "article9"
# 旧アンカーの行き先のうち、型の並びで置き場所が変わったもの（旧ページの読み替え表の「行き先」側）
ALIAS_REMAP = {"ca-open": "first-view", "ca-faq-title": "ca-faq", "constitutional-amendment-background": "system",
               "cap-trend": "trend", "constitutional-tide-widget": "trend"}
# 型の並びで無くなった、現行ページのアンカーの行き先
ALIAS_ADD = {"bg-faq": "ca-faq", "ca-count-title": "split", "ca-op-count": "split", "ca-open-analysis-title": "first-view",
             "ca-open-issues-title": "ca-open-issues", "ca-open-procedure-title": "ca-open-procedure", "ca-open-title": "first-view",
             "cap-trend-more": "trend", "cap-trend-title": "trend", "cav-title": "system", "constitutional-tide-widget-slope-desc": "trend",
             "constitutional-tide-widget-slope-title": "trend", "constitutional-visual-guide": "system", "detail-data": "method",
             "fb-title": "system", "fr-live": "constitutional-amendment-reading", "fr-title": "constitutional-amendment-reading",
             "fv-question": "first-view", "fv-questions": "first-view", "fv-recent": "vote", "fv-related": "next", "fv-vote-title": "vote",
             "process": "ca-open-procedure", "question-directory": "system", "reading-layers": "system", "sample-flow": "method"}


def _old_id_targets(old_ids, new_ids) -> dict:
    """旧ページにあって型のページに無いアンカーの行き先。論点の見出し・理由の行は論点の欄へ。"""
    out = {}
    for i in sorted(old_ids):  # 並びを固定する（set の順は実行ごとに変わり、同じ入力から違うHTMLができる）
        if i in new_ids:
            continue
        m = re.fullmatch(r"fr-h-(.+)", i) or re.fullmatch(r"fr-r-(.+)-[A-Za-z0-9-]+", i)
        if m:
            tail = m.group(1)
            for iid in sorted((x for x in new_ids if x.startswith("issue-")), key=len, reverse=True):
                if tail == iid[len("issue-"):] or tail.startswith(iid[len("issue-"):] + "-"):
                    out[i] = iid
                    break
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


def fix(el, keep_buttons: bool = False, photos: bool = False, keep_inputs: bool = False):
    """入力の部品を複製し、動く部分・内部の目印・飾りの指定だけを外す。文・リンクは変えない。
    photos=False のときは画像を外す（写真は「写真・資料と出典」の1か所だけに置く）。"""
    el = copy.copy(el)
    drop = "script,style,svg,template" + ("" if keep_buttons else ",button") + ("" if keep_inputs else ",input")
    for x in el.select(drop):
        x.decompose()
    for x in el.find_all(string=lambda t: isinstance(t, Comment)):
        x.extract()
    if not keep_inputs:
        for x in el.select("[style]"):
            del x["style"]
    if not photos:
        for x in el.select("img,picture"):
            x.decompose()
        for a in el.select("a"):
            if not a.get_text(strip=True) and not a.find(True):
                a.decompose()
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
    base = Path(root) / "scripts" / "constitutional_redesign"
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
            if head.strip() in (":root", "body.constitutional-layout"):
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
    stale = fact_mismatches(root, fv_cfg)  # 結論の根拠（まだ発議前）が変わっていたら、古い結論を出さずに止める
    if stale:
        raise ValueError("型のページ: 結論の根拠にした設定が変わりました。冒頭の結論を確かめ直してください: " + " / ".join(stale))
    if as_of is None:
        as_of = json.loads((root / "docs" / "data" / "themes" / f"{TOPIC}.json").read_text(encoding="utf-8"))["updated_on"]
    page = _close_void_tags_everywhere(page)  # 空要素の書き方を先にそろえ、bs4 の版で読み方が変わらないようにする
    full = BeautifulSoup(page, "html.parser")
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

    if [slug(i) for i in issues] != list(ROWNAME):
        raise ValueError(f"型のページ: 論点の並びが変わりました {[slug(i) for i in issues]}")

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
        split_row(ROWNAME[slug(i)], i["count"], [i["stances"][k] for k in ST], href=f'#issue-{i["id"]}') for i in issues)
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
    if len(choices) != 4:
        raise ValueError("型のページ: 最初の投票の選択肢が4つではありません")
    vote_msg = T(one(vote, ".fv-msg"))
    vote2 = one(work, "#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(vote2, ":scope > p"))
    step1 = str(one(vote2, "#vote-step1"))
    step2 = str(one(vote2, "#vote-step2"))
    result = str(one(vote2, "#vote-result"))
    # 保存の注記は vote-store.js が文を入れる。入れ物（.vote-storage-note）が #vote-section の直下に無いと、同じ場所に作ろうとして失敗するので、空で置いておく
    storage = '<p class="vote-storage-note note"></p>'

    # --- 両側の理由
    reason_label = T(one(work, f'#issue-{TOPIC}-{REASON_TARGET} h3'))
    pair_title = T(one(fv, ".fv-reasons h2"))
    if not pair_title.endswith("両側の一番多い理由"):
        raise ValueError(f"型のページ: 両側の理由の見出しが変わりました {pair_title}")
    pair_h = pair_title[:-len("両側の一番多い理由")].strip()
    pair = ""
    for a in fv.select("article.fv-reason"):
        side = a["data-fv-side"]
        pair += (f'<article class="reason fv-reason {"c-yes" if side == "yes" else "c-no"}" data-fv-side="{side}">'
                 f'<span class="fv-opp">あなたと反対側</span><small>{E(T(a.select_one("small")))}</small>'
                 f'<strong>{E(T(a.select_one("strong")))}</strong><p>{E(T(a.select_one("p")))}</p>'
                 f'<p class="more"><a href="#issue-{TOPIC}-{REASON_TARGET}">この理由が多い論点「{E(reason_label)}」を読む →</a></p></article>')
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # --- 制度
    ca = one(work, "#ca-open")
    cav = one(work, "#constitutional-visual-guide")
    status_b = T(one(fv, ".fv-status b"))
    status_text = T(one(fv, ".fv-status")).replace(status_b, "", 1).strip()
    if "発議していません" not in status_text:
        raise ValueError("型のページ: 発議の状況の文が変わりました")
    schedule = next((x + "。" for x in T(one(ca, ".ca-open__status span")).split("。") if "日程" in x), "")
    if not schedule:
        raise ValueError("型のページ: 国民投票の日程の文が見つかりません")
    head, sep, tail = status_text.partition("（")
    status_text = head.rstrip("。") + "。" + schedule + sep + tail
    answer = T(one(ca, ".ca-open__answer > p"))
    if not answer.startswith("憲法改正は、国会が衆参それぞれ総議員の3分の2以上"):
        raise ValueError("型のページ: 結論の文（説明文の1文目）が変わりました")

    flow = one(ca, "figure.ca-flow")
    steps = []
    for li in flow.select("li.ca-step"):
        steps.append((T(li.select_one(".ca-step__n")), T(li.select_one(".ca-step__label").find(string=True)),
                      bool(li.select_one(".ca-step__now")), T(li.select_one(".ca-step__now")),
                      T(li.select_one(".ca-step__rule")), T(li.select_one(".ca-step__note"))))
    if len(steps) != 4:
        raise ValueError("型のページ: 決まり方の段階が4つではありません")
    # 「制度を知る」の4段階にだけ書かれている文（母数・投票権・公布）を、同じ段階に足す
    proc = one(cav, "#process .process-steps").select("li")
    if len(proc) != 4:
        raise ValueError("型のページ: 制度を知るの段階が4つではありません")
    extra = []
    for li in proc:
        sents = [x + "。" for x in T(li.select_one("p")).split("。") if x]
        extra.append("".join(x for x in sents if any(k in x for k in ("母数", "投票権", "公布"))))
    if [bool(x) for x in extra] != [False, True, True, True]:
        raise ValueError(f"型のページ: 制度を知るの段階の文が変わりました {extra}")
    proc_src = fix(one(cav, "#process p.source-line"))
    steps_html = '<ol class="steps4">' + "".join(
        f'<li{" class=now" if now else ""}><b class="n">{E(n)}</b><div><p class="lb">{E(lb)}' + (f'<span class="here">{E(nt)}</span>' if now else "")
        + f'</p><p>{E(rule)}</p><p class="note">{E(note)}</p>' + (f'<p class="note">{E(ex)}</p>' if ex else "") + "</div></li>"
        for (n, lb, now, nt, rule, note), ex in zip(steps, extra)) + "</ol>"
    flow_foot = T(one(flow, ".ca-flow__foot"))
    flow_src = fix(one(flow, "p.ca-src:last-of-type"))
    flow_title = T(one(flow, "figcaption b"))

    issue_cards = ""
    for art in ca.select("article.ca-issue"):
        a = fix(art)
        for x in a.select(".ca-issue__count"):
            x.decompose()  # 件数は「分かれ方」にある
        dl = "".join(f'<p><b>{E(T(d.select_one("dt")))}</b>　{E(T(d.select_one("dd")))}</p>' for d in a.select("dl > div"))
        src = a.select_one("p.ca-src")
        issue_cards += (f'<div class="card"><p class="kicker">{E(T(a.select_one(".ca-issue__code")))}</p><h3>{E(T(a.select_one("h3")))}</h3>{dl}'
                        + (f'<p class="note">{"".join(str(c) for c in src.children)}</p>' if src else "") + "</div>")
    issues_title = T(one(ca, "#ca-open-issues-title"))

    faq_items = "".join(f'<details class="qa1"><summary>{E(T(d.find("summary")))}</summary><p>{E(T(d.find("p")))}</p></details>'
                        for d in ca.select(".ca-faq details"))
    bgfaq = fix(one(work, "#bg-faq .fb-body"))
    bgfaq_h = "".join(str(c) for c in bgfaq.children).replace('class="fb-faq"', 'class="kv"')
    sources_fold = fix(one(ca, "details.ca-sources"))
    sources_fold.find("summary").extract()

    def cav_html(ids):
        out = ""
        for i in ids:
            e = fix(one(cav, "#" + i))
            e.attrs.pop("class", None)
            out += str(e)
        return out

    # 票数を入れて承認の条件を確かめる計算（本番のまま動く。入力欄・図・結果の id は変えない）
    vote_lab = fix(one(cav, "#referendum-calculation"), keep_inputs=True)
    vote_lab.attrs.pop("class", None)
    vote_lab["class"] = ["calc"]
    for t in vote_lab.select("[data-format],[data-format-title],[data-readpoint],[data-topic-owner]"):
        for k in ("data-format", "data-format-title", "data-readpoint", "data-topic-owner"):
            t.attrs.pop(k, None)
    vote_lab_html = str(vote_lab)
    comp = fix(one(cav, "#comparison"))
    comp.attrs.pop("class", None)
    for x in comp.select(".comparison-tools"):
        x.decompose()
    for t in comp.select("table"):
        t["class"] = ["compare"]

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
            rows.append(f'<details class="rs" id="fr-r-{E(i["id"])}-{E(code)}" data-reason="{E(code)}"><summary><span>{E(T(li.select_one(".fr-reason-name")))}</span>'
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
            lead = p.select_one(".fr-posts > .fr-lead")
            if lead and "方針" in T(lead):  # 2件に満たない論点は、1件にした理由を元の文のまま残す
                ph += f'<p class="note">{E(T(lead))}</p>'
                for fine in p.select(".fr-posts > p.fr-fine"):
                    ph += f'<p class="note">{E(T(fine))}</p>'
            for li in posts:
                ps = li.select("p")
                ph += (f'<article class="post"><p><b>{E(T(li.select_one(".fr-post-label")))}</b></p><p>{E(T(ps[1]))}</p>'
                       f'<p class="note">{E(T(li.select_one(".fr-fine")))}</p></article>')
            # 元のX投稿は、開いたときに埋め込みを読み込む（add_x_embeds が、この枠のリンクから最大2件の埋め込みに置き換える）
            ph += (f'<details class="original-posts"><summary>X（旧Twitter）で元の投稿を開く（{len(posts)}件）</summary><p>'
                   + "　".join(f'<a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(u)}</a>' for u in links[:len(posts)]) + "</p></details>")
            body += f'<details class="rest"><summary>投稿の例（編集部の要約{len(posts)}件）</summary>{ph}</details>'
        panels += fold(f'issue-{i["id"]}', E(title), f'分類名「{E(i["key"])}」　{i["count"]:,}件', body, "issue-panel", f' data-issue-panel="{i["id"]}"')

    planet_html = str(one(full, ".fr-map"))
    reading = (f'<section class="sec" id="constitutional-amendment-reading"><h2><small>論点ごとの理由</small>論点ごとに、何を理由にしている？</h2>'
               '<p class="lead">見出しを押すと開きます。立場ごとの件数は、上の「分かれ方」にあります。</p>'
               + fold("planet-fold", "議論の山なみ（動く図）", "論点を山の高さで比べ、押すと下の論点に移ります",
                      f'<!-- PLANET_SECTION_START --><div class="legacy-planet">{planet_html}</div><!-- PLANET_SECTION_END -->')
               + panels + "</section>\n")

    # --- 背景（制度の説明に置く行）
    bgroot = one(work, "#constitutional-amendment-background")

    def bg_fold(rid, keep_buttons=False):
        row = one(bgroot, "#" + rid)
        h = "".join(str(c) for c in fix(one(row, ".fb-body"), keep_buttons=keep_buttons).children)
        for a_, b_ in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        return fold(rid, E(T(row.select_one(".fb-title"))), E(T(row.select_one(".fb-sum"))), h)

    system = ('<section class="sec" id="system"><h2><small>制度の詳しい説明</small>どう決まり、何が争点？</h2>'
              f'<h3 class="sub-h" id="ca-open-procedure">{E(flow_title)}</h3>{steps_html}'
              f'<p class="note">{E(flow_foot)}</p><p class="note">{"".join(str(c) for c in flow_src.children)}</p>'
              f'<p class="note">{"".join(str(c) for c in proc_src.children)}</p>'
              f'<h3 class="sub-h" id="ca-open-issues">{E(issues_title)}</h3><div class="cards c2">{issue_cards}</div>'
              + fold("", "3つの論点を、主張の理由と確かめる点で比べる", "9条・緊急事態条項・国民投票・広告の比較表", str(comp)))
    system += fold("article9-block", "9条・自衛隊：現行の条文と、2018年の提案", "条文の位置関係、主張の詳説、原典",
                   cav_html(["article9-documents", "article9-structure", "article9-dossier-defense", "article9-dossier-war", "article9-sources"]))
    system += fold("emergency-block", "緊急事態条項：国会を続ける話と、内閣の臨時権限の話", "機能の違い、文書の比較、確かめる条件、主張の詳説、原典",
                   cav_html(["emergency-functions", "emergency-comparison", "emergency-conditions", "emergency-dossier-necessity",
                             "emergency-dossier-control", "emergency-sources"]))
    system += fold("referendum-block", "国民投票・広告：過半数の数え方と、判断材料", "票数を入れて確かめる計算、例、情報の種類、主張の詳説、原典",
                   vote_lab_html + cav_html(["referendum-examples", "referendum-information", "referendum-photo-story",
                                             "referendum-dossier-participation", "referendum-dossier-advertising", "referendum-sources"]))
    gal = fix(one(cav, "#gallery"), photos=True)
    for im in gal.select("img"):
        im["width"] = "320"
        im["loading"] = "lazy"
    gal.find("h3").extract()
    system += fold("gallery", "写真・資料と出典", "写真の撮影者・ライセンス・加工の記録", "".join(str(c) for c in gal.children))
    system += fold("ca-faq", "よくある質問（8問）", "決まったのか、最低投票率、9条・緊急事態条項、不服の申立てなど", faq_items + bgfaq_h)
    for rid in ["bg-article96", "bg-referendum-law", "bg-issues-map", "bg-why", "bg-timeline"]:
        system += bg_fold(rid)
    # 授業・ディベート用の節と、記事の信頼の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
    system += "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n"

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
    if (len(claims), len(checks), len(sunk), len(veins)) != (6, 7, 4, 1):
        raise ValueError(f"型のページ: 照合の欄の数が変わりました {(len(claims), len(checks), len(sunk), len(veins))}")
    about = fix(one(work, "details.fr-evidence-about"))
    about.find("summary").extract()
    unver = fix(one(bgroot, "#bg-unverified .fb-body"))
    unver_html = drop_stale_schedule("".join(str(c) for c in unver.children), as_of)
    fr_footer = T(one(work, "p.fr-footer"))
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>'
             + "".join(evid(d) for d in claims)
             + '<h3 class="sub-h">立場が違っても重なる心配</h3>' + "".join(evid(d) for d in veins)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(evid(d) for d in sunk)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", unver_html)
             + fold("ca-sources", "制度の出典と確認日", "9つの資料と、それぞれの確認日", "".join(str(c) for c in sources_fold.children))
             + f'<p class="note">{E(fr_footer)}</p></section>\n')

    # --- 推移（前の収集の回と今回の2回分を帯で。論点の変化は折りたたみ）
    tide_m = re.search(r"const datasets = (\{.*?\});\n", page)
    if not tide_m:
        raise ValueError("型のページ: 推移の数字（datasets）が見つかりません")
    tide = json.loads(tide_m.group(1))

    def tnum(mode, n_prev, n_cur):
        res = []
        for r in tide[mode]["rows"]:
            res.append((r["label"], r["previous"], round(r["previous"] * n_prev / 100), r["current"], round(r["current"] * n_cur / 100)))
        if abs(sum(x[2] for x in res) - n_prev) > 1 or abs(sum(x[4] for x in res) - n_cur) > 1:
            raise ValueError(f"型のページ: 推移の件数が合いません {mode}")
        return res

    ns = re.search(r"前回(\d+)件、今回(\d+)件", T(one(work, '[data-tide-sample="stance"]')))
    ni = re.search(r"前回(\d+)件、今回(\d+)件", T(one(work, '[data-tide-sample="issue"]')))
    if not (ns and ni):
        raise ValueError("型のページ: 推移の件数の文が読めません")
    sp, sc, ip, ic = int(ns[1]), int(ns[2]), int(ni[1]), int(ni[2])
    period = T(one(work, ".tide-widget-period"))
    d_prev, d_cur = [x.strip() for x in period.split("→")]
    st_rows = tnum("stance", sp, sc)
    is_rows = tnum("issue", ip, ic)
    order = {l: k for k, l in enumerate(ST)}
    if set(order) != {r[0] for r in st_rows}:
        raise ValueError("型のページ: 推移の立場の名前が違います")
    st_rows.sort(key=lambda r: order[r[0]])  # 立場の並びを上の帯と同じ順にそろえる

    def tbar(date_, n, idx):
        segs = "".join(f'<i class="{CLS[k]}" style="flex:{r[idx + 1]} 1 0"></i>' for k, r in enumerate(st_rows) if r[idx + 1] > 0)
        return f'<li><span class="nm">{E(date_)}<small>{n}件</small></span><span class="sbar" aria-hidden="true">{segs}</span></li>'

    trend_tbl = "".join(f'<tr><th scope="row">{E(l)}</th><td class="r">{p:.1f}%<small>{a}件</small></td><td class="r">{c:.1f}%<small>{b}件</small></td></tr>'
                        for l, p, a, c, b in st_rows)
    issue_tbl = "".join(f'<tr><th scope="row">{E(l)}</th><td class="r">{p:.1f}%<small>{a}件</small></td><td class="r">{c:.1f}%<small>{b}件</small></td></tr>'
                        for l, p, a, c, b in is_rows)
    tide_note = T(one(work, ".tide-widget-note"))
    if "比較対象" not in tide_note:
        raise ValueError("型のページ: 推移の注記の文が変わりました")
    tide_note = tide_note[tide_note.index("比較対象"):]
    trend_lead = T(one(work, ".cap-trend-lead"))
    issue_head = tide["issue"]["headline"]
    trend = ('<section class="sec" id="trend"><h2><small>推移</small>前の収集の回から、どう動いた？</h2>'
             f'<p class="lead">{E(trend_lead)}</p>'
             f'<ul class="stack two">{tbar(d_prev, sp, 1)}{tbar(d_cur, sc, 3)}</ul>'
             f'<div class="tablewrap"><table class="counts" id="constitutional-amendment-trend-stance"><caption>意見の立場（前回{sp}件、今回{sc}件）</caption>'
             f'<thead><tr><th>立場</th><th class="r">{E(d_prev)}</th><th class="r">{E(d_cur)}</th></tr></thead><tbody>{trend_tbl}</tbody></table></div>'
             '<p class="note"><b>1回分の件数が少ないので、数件の違いでも割合は大きく動きます。</b>比べているのは直近の2回だけです。</p>'
             + fold("constitutional-amendment-trend-issue", "論点の変化も見る", f"前回{ip}件、今回{ic}件",
                    f'<p class="lead">{E(issue_head)}</p><div class="tablewrap"><table class="counts"><thead><tr><th>論点</th>'
                    f'<th class="r">{E(d_prev)}</th><th class="r">{E(d_cur)}</th></tr></thead><tbody>{issue_tbl}</tbody></table></div>'
                    f'<p class="note">{E(tide_note)}</p>')
             + "</section>\n")

    # --- 調査方法
    trust = fix(one(work, "#cap-method aside.article-trust"))
    detail = {x.find("summary").get_text(strip=True): x for x in one(work, "#detail-data").find_all("details", recursive=False)}
    drop = [k for k in detail if k.startswith("論点別件数") or k.startswith("改正への態度")]  # 上の「分かれ方」の表と同じ数
    kd_html = ""
    for k, x in detail.items():
        if k in drop:
            continue
        x = fix(x)
        sm = x.find("summary").extract()
        kd_html += f"<h4>{E(T(sm))}</h4>" + "".join(str(c) for c in x.children)
    kd_html = drop_stale_schedule(kd_html, as_of)
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">Yahoo!リアルタイム検索で集めたXの公開投稿{collected:,}件をAIで分類し、意見と判定した{opinions:,}件を数えています。</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("cap-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("", "詳しい収集データ", "感情の強さ、件数の出所", kd_html) + "</section>\n")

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

    rel_pages: list[str] = []
    for a in list(work.select("#fv-related a")) + list(work.select("#related-topics a.related-card")):
        if a["href"] not in rel_pages:
            rel_pages.append(a["href"])
    if not rel_pages:
        raise ValueError("型のページ: 入力のページに関連テーマがありません")
    for topic in ("nuclear-submarine", "proportional-seat-reduction", "defense-funding"):
        page_rel = topic + "-reaction-map.html"
        if page_rel not in rel_pages:
            rel_pages.append(page_rel)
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
    crosslinks = " ".join(T(p) for p in work.select("aside.theme-crosslinks p"))
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           + (f'<p class="note">{E(crosslinks)}</p>' if crosslinks else "")
           + f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url=https://sns-reaction-map.jp/{PAGE_NAME}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')

    # --- 先頭〜投票
    h1_text = T(one(ca, "h1"))
    if h1_text != "憲法改正はどう決まり、何が争点か":
        raise ValueError(f"型のページ: 見出しの文が変わりました {h1_text}")
    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_a[1]["href"])}">{E(T(crumb_a[1]))}</a> › 憲法改正論議</p>\n'
        '<section class="q" id="first-view"><h1>憲法改正は<em>どう決まり</em>、何が争点か</h1>'
        f'<p class="answer" id="ca-answer"><b class="enacted pending">{E(status_b)}</b>{E(answer)}<span class="who">{E(status_text)}</span></p></section>\n'
        '<div class="fold1">\n'
        '<section class="sec split" id="split" aria-labelledby="h-split"><h2 id="h-split"><small>SNSの分かれ方（世論調査ではありません）</small>論点を変えると、多い立場が入れ替わる</h2>'
        f'<p class="note">Xの公開投稿のうち意見{opinions:,}件（{jstart}〜{jend_md}）。</p>'
        f'<ul class="legend4">{legend}</ul><ul class="stack">{split_rows}</ul>'
        f'<p class="note src-line">収集{collected:,}件・更新{jdate}　<a href="#method">調査方法 ›</a></p></section>\n'
        '<section class="sec vote" id="vote"><h2><small>投票</small>あなたの考えに近いのは？</h2>'
        f'<div class="fv-vote" data-fv-topic="{E(topic1)}"><div class="choices" role="group" aria-label="あなたの考えに近いのは？">'
        + "".join(f'<button type="button" data-fv-choice="{c}" data-fv-against="{a}" aria-pressed="false">{l}</button>' for c, a, l in choices)
        + f'</div><p class="msg fv-msg" aria-live="polite">{E(vote_msg)}</p></div>'
        f'<details class="fold vote2" id="vote-section" data-vote-topic="{E(topic2)}"><summary><span>もう1問：一番気になる論点は？'
        f'<small>論点と考えの2段階（任意）</small></span></summary><div class="body"><p class="note">{E(vote2_lead)}</p>{step1}{step2}{storage}{result}</div></details>'
        '</section>\n</div>\n')
    rail_items = [("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "制度"),
                  ("constitutional-amendment-reading", "論点ごとの理由"), ("check", "資料と照合"), ("trend", "推移"),
                  ("method", "調査方法"), ("next", "次の疑問")]
    rail = ('<nav class="rail" aria-label="このページを読む順"><ol>'
            + "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in rail_items) + "</ol></nav>\n")
    count_sub = T(one(ca, ".ca-count__sub"))
    count_cav = T(one(ca, ".ca-count__caveat"))
    count_extra = T(one(ca, ".ca-count__extra"))
    stance_defs = {T(f) for f in work.select("details.fr-stance p.fr-fine")}
    if len(stance_defs) != 1 or "手続き重視は" not in next(iter(stance_defs)):
        raise ValueError("型のページ: 立場の説明の文が論点ごとに違う、または変わりました")
    stance_def = next(iter(stance_defs))
    counts_fold = fold("", "分かれ方の件数を表で見る", "論点ごとと全体の、立場ごとの件数と割合",
                       f'<p class="note">{E(count_sub)}。{E(count_cav)}{E(count_extra)}帯の文字は、その行で一番多い立場です。{E(stance_def)}</p>'
                       '<div class="tablewrap"><table class="counts"><thead><tr><th>論点（分類名）</th>'
                       + "".join(f'<th class="r">{SHORT[k]}</th>' for k in range(4)) + f'<th class="r">計</th></tr></thead><tbody>{split_table}</tbody></table></div>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + trend + method + nxt + "</div>\n"

    return _assemble(page, main_inner, root)


def _calc_script(vote_guide_js: str) -> str:
    """図解ガイドの scripts（visual-guide.js）のうち、票数の計算の部分だけを取り出して使う（計算の式は元のまま）。
    ナビ・検索・絞り込みの部分は、型のページに無い部品を触るので持ってこない。"""
    start = vote_guide_js.find('const fields = ["yes", "no", "invalid"]')
    end = vote_guide_js.rfind("})();")
    if start < 0 or end < start:
        raise ValueError("型のページ: 図解ガイドの票数の計算が見つかりません")
    body = vote_guide_js[start:end]
    return ("(function(){const guide=document.getElementById('referendum-calculation');if(!guide)return;"
            + body + "\n"
            # 図解の中のリンクの押された数（旧ページの計測と同じ名前）
            "document.addEventListener('click',function(ev){var a=ev.target.closest&&ev.target.closest("
            "'#article9-block a,#emergency-block a,#referendum-block a,#comparison a,#gallery a');"
            "if(!a||typeof window.gtag!=='function')return;var h=(a.hash||'').slice(1);"
            "window.gtag('event','constitutional_guide_click',{section_id:h||(a.closest('[id]')&&a.closest('[id]').id)||'photo',entry:'body'});});})();")


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    head_m = re.search(r"<head>(.*?)</head>", page, re.S)
    if not head_m:
        raise ValueError("型のページ: head がありません")
    head = head_m.group(1)
    # 型のページが読まない旧CSS・旧スタイル（53KBの埋め込み）を外す。X埋め込みの小さな style は残す
    head = re.sub(r'<link\b[^>]*href="topic-modern\.css[^"]*"[^>]*>\s*', "", head)
    head = re.sub(r'<link\b[^>]*href="first-view\.css[^"]*"[^>]*>\s*', "", head)
    head = re.sub(r"<style>(?:(?!</style>).){1000,}</style>\s*", "", head, flags=re.S)
    head = re.sub(r'<link rel="stylesheet" href="site-header-footer\.css"\s*/?>',
                  f'<link rel="stylesheet" href="site-header-footer.css">\n<link rel="stylesheet" href="site-type.css?v={CSS_VERSION}">\n'
                  f'<link rel="stylesheet" href="constitutional-type.css?v={CSS_VERSION}">\n<style id="legacy-planet-css">{planet_css(root)}</style>', head, count=1)
    if "site-type.css" not in head:
        raise ValueError("型のページ: site-header-footer.css の読み込みが見つかりません")
    head = _close_void_tags(head)
    layout_meta = '<meta name="constitutional-layout" content="redesign-v1"/>'
    if layout_meta not in head:
        raise ValueError("型のページ: constitutional-layout の目印が見つかりません")
    head = head.replace(layout_meta, layout_meta + '\n<meta name="constitutional-type" content="type-v1"/>')
    header = str(one(src, "body > header"))
    footer = str(one(src, "body > footer"))

    # 本文のあとの部品：関連テーマの計測・旧アンカーの読み替え・山なみの橋渡し・投票の2問目・票数の計算
    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    tracking = next((t for k, t in scripts if k == "related-theme-tracking"), None)
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "const TOPIC='constitutional-amendment-issue-stance-v1'" in t), None)
    guide_js = next((t for k, t in scripts if "constitutional_guide_click" in t), None)
    if not (tracking and alias and bridge and vote_js and guide_js):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    m = re.search(r"const aliases=(\{.*?\}),prefixes=", alias)
    mapping = {k: ALIAS_REMAP.get(v, v) for k, v in json.loads(m.group(1)).items()}
    new_ids = {x["id"] for x in BeautifulSoup(f"{header}{main_inner}{footer}", "html.parser").select("[id]")}
    for old_id, new_id in ALIAS_REMAP.items():  # 現行ページの id のうち、型の並びで行き先が変わったもの
        if old_id not in new_ids:
            mapping.setdefault(old_id, new_id)
    for old_id, new_id in {**_old_id_targets({x["id"] for x in src.select("[id]")}, new_ids), **ALIAS_ADD}.items():
        mapping.setdefault(old_id, new_id)  # 型の並びで無くなった旧ページのアンカーの行き先
    # 注意：「素の論点ID」（#constitutional-amendment-article9）を読み替え表に入れない。山なみは読み込み時に自分で着地して
    # アドレスをその形に書き換える（何も指定していない通常の表示でも）。読み替え表に入れると、誰が開いても論点の欄まで画面が動いてしまう。
    # 旧ページで共有された素のIDのアドレスは、下の legacy_hash（山なみより前に #issue-… へ書き換える）が受ける
    mapping = dict(sorted(mapping.items()))
    alias = alias.replace(m.group(1), json.dumps(mapping, ensure_ascii=False))
    reading_shim = (
        "window.ConstitutionalReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return;"
        "for(var d=t.closest('details');d;d=d.parentElement&&d.parentElement.closest('details'))d.open=true;}};")
    glue = (
        "(function(){var fold=document.getElementById('planet-fold');var started=false;"
        "function start(){if(started)return;started=true;" + bridge + "\n}"
        "if(fold){fold.addEventListener('toggle',function(){if(fold.open)start();});if(fold.open)start();}"
        "window.addEventListener('beforeprint',function(){var c=document.getElementById('bg-classroom');if(c)c.open=true;});"
        "var v2=document.getElementById('vote-section'),r=document.getElementById('vote-result');"
        "if(v2&&r&&!r.hidden)v2.open=true;"
        # 旧ページの「論点ボタン」を、プログラムが押す動き（ev.isTrusted が偽）だけ止める。人の操作は止めない
        "document.addEventListener('click',function(ev){if(ev.isTrusted)return;var b=ev.target.closest&&ev.target.closest('#list button');"
        "if(!b)return;ev.stopPropagation();ev.preventDefault();},true);"
        "function openHash(){var h=decodeURIComponent(location.hash.slice(1));var el=h&&document.getElementById(h);if(!el)return;"
        "for(var p=el;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true;}"
        "requestAnimationFrame(function(){el.scrollIntoView({block:'start',behavior:'instant'});});}"
        "window.addEventListener('hashchange',openHash);openHash();})();")
    # 山なみは読み込み時に自分で着地して、アドレスを素の論点IDに書き換える。#issue-… で開かれたとき（旧アドレスの読み替え後も含む）は、
    # その書き換えを元に戻して欄を開く。読み替えの script より後ろに置く（読み替え後のアドレスを控えるため）
    restore = (
        "(function(){var first=location.hash;function restore(){var id=decodeURIComponent(first.slice(1));"
        "if(/^#issue-/.test(first)&&location.hash!==first&&document.getElementById(id)){history.replaceState(null,'',first);"
        "window.dispatchEvent(new HashChangeEvent('hashchange'));}}"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',restore);else restore();})();")

    # 旧ページで共有された「素の論点ID」のアドレス（#constitutional-amendment-article9）は、山なみが読み込み時に自分で着地して
    # 画面を動かしてしまう。山なみより前に、読書面の場所のアドレス（#issue-…）へ書き換えておく（書き換えるだけで、移動はしない）
    issue_ids = json.dumps([i[len("issue-"):] for i in sorted(new_ids) if i.startswith("issue-")], ensure_ascii=False)
    legacy_hash = (f"(function(){{var ids={issue_ids},h=decodeURIComponent(location.hash.slice(1));"
                   "if(ids.indexOf(h)>=0)history.replaceState(null,'','#issue-'+h);})();")
    body = (f'<body class="constitutional-type">\n<script>{legacy_hash}</script>\n{header}\n<div class="st st-page">\n<main class="wrap wide" id="top">\n{main_inner}</main>\n</div>\n{footer}\n'
            f'<script id="related-theme-tracking">{tracking}</script>\n<script>{reading_shim}</script>\n'
            f"<script>{vote_js}</script>\n<script>{_calc_script(guide_js)}</script>\n<script>{glue}</script>\n"
            f"<script>{alias}</script>\n<script>{restore}</script>\n<script src=\"share-x-btn.js\"></script>\n")
    out = f'<!doctype html>\n<html lang="ja" class="st-root">\n<head>{head}</head>\n{body}</body>\n</html>\n'
    # X投稿は開いたときに読み込む（他テーマと同じ部品）
    from bukatsu_redesign.x_embeds import add_x_embeds  # noqa: PLC0415

    # 投票後のカード「投稿で語られた割合」（読むだけ。scripts/minority_card_lib.py）
    return MC.wire_page(_close_void_tags_everywhere(add_x_embeds(out)), TOPIC)


VOID_TAGS = "area|base|br|col|embed|hr|img|input|link|meta|param|source|track|wbr"


def _close_void_tags_everywhere(page: str) -> str:
    """本文を含めて、空要素を <br/> の形にそろえる（script・style の中は触らない）。

    X埋め込みの組み込み（add_x_embeds）は bs4 で全体を出し直す。bs4 の版（4.14 と 4.15）で空要素の出し方が違い、
    そのままだと手元で作った公開ページとCIで作った結果が食い違う。
    """
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>)", page, flags=re.S)
    return "".join(p if p.startswith(("<script", "<style")) else
                   re.sub(rf"<({VOID_TAGS})\b([^>]*?)(?<!/)>", r"<\1\2/>", re.sub(rf"</(?:{VOID_TAGS})>", "", p)) for p in parts)
