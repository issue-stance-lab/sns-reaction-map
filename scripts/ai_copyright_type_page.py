#!/usr/bin/env python3
"""生成AIと著作権ページを「型」（docs/site-type.css）の並びに組み直す。

build_ai_copyright_redesign.py が作った新デザインのページ（冒頭・山なみ・7論点の読書面・背景・推移・投票）を入力にして、
同じ公開データ・同じ文を、型の順に並べ直した完成ページを返す。数字・文・出典・投票IDは入力のページから読み取り、手で打たない。
免許返納（scripts/elderly_type_page.py）・消費税減税（scripts/consumption_tax_type_page.py）・憲法改正
（scripts/constitutional_type_page.py）と同じ作りで、次の定期収集でも同じ並びで作り直される。

並び: 問い＋結論1行 → SNSの分かれ方 → 投票 → 両側の一番多い理由 → 資料で確かめたこと → 論点ごとの理由 → 資料との照合 → 推移 →
調査方法 → 次の疑問。同じ内容は1回だけ出す。外したもの・まとめたものは
`調査/2026-12-23_生成AIと著作権の見本/説明.md` の「外した・移した・まとめたもの」の一覧どおり
（「似ている→もとにした→侵害」の図は資料の節へ移し、共有用の推移画像4枚と動く推移グラフは載せない）。

動きは本番のまま残す: 最初の1問と2問目の投票（送信先・投票ID・選択肢）、議論の山なみ（開くと動く）、
X投稿の埋め込み、古いリンク（旧アンカー）の読み替え。
型のCSS（docs/site-type.css）と docs/ai-copyright-type.css は、このページだけが読む。他のテーマ・トップ・記事は読まない。
"""
from __future__ import annotations

import copy
import html
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup, Comment

try:
    from .elderly_type_page import _close_void_tags, _top_level_blocks
except ImportError:
    from elderly_type_page import _close_void_tags, _top_level_blocks  # type: ignore[no-redef]
try:
    from . import minority_card_lib as MC
except ImportError:
    import minority_card_lib as MC  # type: ignore[no-redef]

TOPIC = "ai-copyright"
PAGE_NAME = "ai-copyright-reaction-map.html"
CSS_VERSION = "1"
MARKER = 'name="ai-copyright-type"'
ST = ["推進・活用支持", "規制・制限強化支持", "中立・情報"]
SHORT = ["推進", "規制", "中立"]
CLS = ["c-yes", "c-no", "c-mid"]
# 帯の左の欄に入る短い名前（論点の名前が6文字を超えるため）。件数の表と各論点の見出しには元の分類名がある
ROWNAME = {"learning-data": "学習データ", "user-ethics": "利用者モラル", "legal-framework": "法制度", "creator-rights": "クリエイター",
           "generated-work-rights": "AI生成物", "tech-promotion": "技術競争", "other": "その他"}
# 旧アンカーの行き先のうち、型の並びで置き場所が変わったもの（旧ページの読み替え表の「行き先」側）
ALIAS_REMAP = {"ai-copyright-opening": "first-view", "ai-copyright-reading": "ai-copyright-reading",
               "ai-copyright-background": "system"}
# 型の並びで無くなった、現行ページのアンカーの行き先（実際に無くなった id だけが使われる）
ALIAS_ADD = {
    "acp-method": "method", "acp-trend": "trend", "acp-trend-more": "trend", "acp-trend-title": "trend",
    "aic-count-label": "split", "aic-op-count": "split", "aic-q-allowed": "system", "aic-q-infringement": "system", "aic-title": "first-view",
    "ai-copyright-trend": "trend", "bg-title": "system", "ck-title": "check", "fv-question": "first-view", "fv-related": "next",
    "fv-vote-title": "vote", "fv-recent": "vote", "fv-questions": "first-view", "detail-data": "method", "fb-title": "system", "related-topics": "next", "research-conditions": "method", "vote-step1": "vote", "vote-step2": "vote",
}


def _old_id_targets(old_ids, new_ids) -> dict:
    """旧ページにあって型のページに無いアンカーの行き先。論点の見出し・理由の行・推移の表の行は、近い場所へ。"""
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
        if i.startswith(f"{TOPIC}-trend-panel-stance"):
            out[i] = f"{TOPIC}-trend-panel-stance" if f"{TOPIC}-trend-panel-stance" in new_ids else "trend"
        elif i.startswith(f"{TOPIC}-trend-panel-issue"):
            out[i] = f"{TOPIC}-trend-panel-issue" if f"{TOPIC}-trend-panel-issue" in new_ids else "trend"
        elif i.startswith(f"{TOPIC}-trend"):
            out[i] = "trend"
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


def fix(el, keep_buttons: bool = False, photos: bool = False):
    """入力の部品を複製し、動く部分・内部の目印・飾りの指定だけを外す。文・リンクは変えない。
    photos=False のときは画像を外す。"""
    el = copy.copy(el)
    drop = "script,style,svg,template,input" + ("" if keep_buttons else ",button")
    for x in el.select(drop):
        x.decompose()
    for x in el.find_all(string=lambda t: isinstance(t, Comment)):
        x.extract()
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


# ---------------- 山なみ用のCSS（旧ページの production.css から、山なみの部分だけを取り出す） ----------------
def _is_planet_selector(sel: str) -> bool:
    return any(k in sel for k in ("#planet-block", ".acp-planet", ".acp-research"))


def planet_css(root: Path) -> str:
    base = Path(root) / "scripts" / "ai_copyright_redesign"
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
            if head.strip() in (":root", "body.ai-copyright-layout"):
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
    stale = fact_mismatches(root, fv_cfg)  # 結論の根拠が変わっていたら、古い結論を出さずに止める
    if stale:
        raise ValueError("型のページ: 結論の根拠にした設定が変わりました。冒頭の結論を確かめ直してください: " + " / ".join(stale))
    public = json.loads((root / "docs" / "data" / "themes" / f"{TOPIC}.json").read_text(encoding="utf-8"))
    page = _close_void_tags_everywhere(page)  # 空要素の書き方を先にそろえ、bs4 の版で読み方が変わらないようにする
    full = BeautifulSoup(page, "html.parser")
    work = BeautifulSoup(page, "html.parser")  # 数字と文を読むためのコピー（山なみは別に元のまま持つ）
    for x in work(["script", "style", "svg"]):
        x.decompose()

    planet_m = re.search(r"window\.PLANET_DATA=(\{.*?\});?</script>", page, re.S)
    if not planet_m:
        raise ValueError("型のページ: PLANET_DATA が見つかりません")
    planet = json.loads(planet_m.group(1).rstrip(";"))
    opinions = planet["totals"]["opinions"]
    collected = planet["totals"]["collected"]
    if opinions != int(public["opinion_count"]) or collected != int(public["collected_count"]):
        raise ValueError("型のページ: 件数が公開データと一致しません")
    total = [next(x["count"] for x in planet["stances"] if x["key"] == k) for k in ST]
    by_id = {i["id"]: i for i in planet["issues"]}
    if sum(total) != opinions or sum(i["count"] for i in by_id.values()) != opinions:
        raise ValueError("型のページ: 立場・論点の件数の合計が意見数と合いません")
    for k, key in enumerate(ST):
        if sum(i["stances"][key] for i in by_id.values()) != total[k]:
            raise ValueError(f"型のページ: 論点別の「{key}」の合計が合いません")
    for i in by_id.values():
        if sum(i["stances"][k] for k in ST) != i["count"]:
            raise ValueError(f"型のページ: {i['id']} の立場の合計が論点の件数と合いません")

    def slug(i):
        return i["id"][len(TOPIC) + 1:]

    # 論点の並びは、現行の冒頭の一覧（件数の多い順、その他は最後）と同じ。収集のたびに順が変わっても追従する
    op = one(work, "#ai-copyright-opening")
    rows_op = op.select("li.issue-row")
    names_op = [T(x.select_one(".issue-name")).rstrip("＊") for x in rows_op]
    key_to_issue = {i["key"]: i for i in by_id.values()}
    if sorted(names_op) != sorted(key_to_issue) or len(rows_op) != len(by_id):
        raise ValueError(f"型のページ: 冒頭の論点の一覧が公開データと違います {names_op}")
    issues = [key_to_issue[n] for n in names_op]
    for li, i in zip(rows_op, issues):
        if int(T(li.select_one(".issue-count")).replace("件", "").replace(",", "")) != i["count"]:
            raise ValueError(f"型のページ: 冒頭の論点の件数が公開データと違います {i['id']}")
    rowname = {i["id"]: ROWNAME.get(slug(i), i["key"]) for i in issues}

    fv = one(work, "#first-view")
    upd = planet["updated_at"]
    jdate = "{}年{}月{}日".format(*[int(x) for x in upd.split("-")])
    start, end = planet["sample_period"].split("〜")
    jstart = "{}月{}日".format(*[int(x) for x in start.split("-")[1:]])
    jend_md = "{}月{}日".format(*[int(x) for x in end.split("-")[1:]])
    legend_names = [re.sub(r"[\d.%]+$", "", T(x)).strip() for x in fv.select(".fv-legend span")]
    if len(legend_names) != 3:
        raise ValueError("型のページ: 冒頭の凡例が3つではありません")

    # --- 分かれ方
    def split_row(label, n, counts, href=None, total_row=False):
        top = max(range(3), key=lambda k: counts[k])
        pct = [c * 100 / n for c in counts]
        segs = "".join(
            f'<i class="{CLS[k]}{" win" if k == top else ""}" style="flex:{counts[k]} 1 0">'
            + ((f"<em>{SHORT[k]} {pct[k]:.1f}%</em>" if pct[k] >= 40 else f"<em>{pct[k]:.1f}%</em>") if k == top else "") + "</i>"
            for k in range(3) if counts[k])
        name = f'<a href="{href}">{E(label)}</a>' if href else E(label)
        aria = f"{label} {n}件。" + "、".join(f"{ST[k]}{counts[k]}件" for k in range(3))
        return (f'<li class="{"all" if total_row else ""}"><span class="nm">{name}<small>{n:,}件</small></span>'
                f'<span class="sbar" role="img" aria-label="{E(aria)}">{segs}</span></li>')

    split_rows = split_row("全体", opinions, total, total_row=True) + "".join(
        split_row(rowname[i["id"]], i["count"], [i["stances"][k] for k in ST], href=f'#issue-{i["id"]}') for i in issues)
    split_table = "".join(
        f'<tr><th scope="row">{E(n)}</th>' + "".join(f'<td class="r">{c:,}<small>{c * 100 / m:.1f}%</small></td>' for c in cs)
        + f'<td class="r">{m:,}</td></tr>'
        for n, m, cs in [(i["key"], i["count"], [i["stances"][k] for k in ST]) for i in issues] + [("全体", opinions, total)])
    legend = "".join(f'<li><i class="{CLS[k]}"></i>{E(legend_names[k])}</li>' for k in range(3))
    # 理由を公開していない論点（読書面の「理由ごとに読み分けた結果をまだ載せていません」の印）
    unpub = [i["id"] for i in issues if work.select_one(f'#issue-{i["id"]} .fr-empty[data-unpublished]')]

    # --- 投票（本物のまま。送信先・投票ID・選択肢は入力のページから読む）
    vote = one(fv, ".fv-vote")
    topic1 = vote["data-fv-topic"]
    choices = [(b["data-fv-choice"], b["data-fv-against"], "<br/>".join(E(x) for x in b.stripped_strings)) for b in vote.select("button")]
    if len(choices) != 3:
        raise ValueError("型のページ: 最初の投票の選択肢が3つではありません")
    vote_msg = T(one(vote, ".fv-msg"))
    vote2 = one(work, "#vote-section")
    topic2 = vote2["data-vote-topic"]
    vote2_lead = T(one(vote2, ":scope > p"))
    step1 = str(one(vote2, "#vote-step1"))
    step2 = str(one(vote2, "#vote-step2"))
    result = str(one(vote2, "#vote-result"))
    # 保存の注記は vote-store.js が文を差し替える。入れ物（.vote-storage-note）が #vote-section の中に無いと、結果の前に作ろうとして失敗する
    storage = '<p class="vote-storage-note note">' + E(T(one(vote2, "p.vote-storage-note"))) + "</p>"

    # --- 両側の理由
    reasons_cfg = fv_cfg["reasons"]
    reason_issue_id = f"{TOPIC}-{reasons_cfg['issue']}"
    reason_label = T(one(work, f"#issue-{reason_issue_id} h3"))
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
                 f'<p class="more"><a href="#issue-{reason_issue_id}">この理由が多い論点「{E(reason_label)}」を読む →</a></p></article>')
    if len(fv.select("article.fv-reason")) != 2:
        raise ValueError("型のページ: 両側の理由が2つではありません")
    pair_note = T(fv.select(".fv-reasons .fv-note")[-1])

    # --- 資料で確かめたこと
    status_b = T(one(fv, ".fv-status b"))
    status_text = T(one(fv, ".fv-status")).replace(status_b, "", 1).strip()
    if status_b != "確定判例は未確認":
        raise ValueError("型のページ: 判例の状況の文が変わりました")
    steps = [(T(b), T(w)) for b, w in zip(fv.select(".fv-step b"), fv.select(".fv-when span"))]
    if [x[0] for x in steps] != ["似ている", "もとにした", "侵害"]:
        raise ValueError("型のページ: 「似ている→もとにした→侵害」の図が変わりました")
    flow_aria = one(fv, '[role=img][aria-label^="AI生成物は"]')["aria-label"]
    flow_html = ('<div class="flow" role="img" aria-label="%s">' % E(flow_aria)
                 + "".join(f"<div><b>{E(b)}</b><span>{E(w)}</span></div>" for b, w in steps) + "</div>")
    flow_note = T(one(fv, ".fv-note"))
    if "30条の4" not in flow_note:
        raise ValueError("型のページ: 図の注記が変わりました")
    q1, q2 = one(work, "#aic-q-infringement"), one(work, "#aic-q-allowed")
    answer = T(q1.select_one(".answer-text"))
    if "類似性" not in answer or "依拠性" not in answer:
        raise ValueError("型のページ: 結論の文（類似性・依拠性）が変わりました")
    q1_note = T(q1.select_one(".answer-note"))
    if "確定判例" not in q1_note:
        raise ValueError("型のページ: 判例の注記が変わりました")
    q_sources, seen_u = [], set()
    for a_ in list(q1.select(".answer-sources li")) + list(q2.select(".answer-sources li")):
        u = a_.select_one("a")["href"]
        if u in seen_u:
            continue
        seen_u.add(u)
        q_sources.append((T(a_.select_one("a")), u, T(a_.select_one(".src-meta"))))
    q2_card = (f'<div class="card"><p class="kicker">{E(T(q2.select_one(".answer-kind")))}</p><h3>{E(T(q2.select_one(".answer-q")))}</h3>'
               f'<p><b>{E(T(q2.select_one(".answer-text")))}</b></p><p>{E(T(q2.select_one(".answer-note")))}</p></div>')
    q_src_html = ('<ul class="srcs">' + "".join(
        f'<li><a href="{E(u)}" target="_blank" rel="noopener noreferrer">{E(t)}</a><br/><small>{E(m)}</small></li>' for t, u, m in q_sources) + "</ul>")

    bg = one(work, "#ai-copyright-background")

    def bg_fold(rid, keep_buttons=False):
        row = one(bg, "#" + rid)
        h = "".join(str(c) for c in fix(one(row, ".fb-body"), keep_buttons=keep_buttons).children)
        for a_, b_ in [("fb-terms", "kv"), ("fb-src-list", "src"), ("fb-timeline", "timeline"), ("fb-faq", "kv"), ("fb-editorial", "kv")]:
            h = h.replace(f'class="{a_}"', f'class="{b_}"')
        return fold(rid, E(T(row.select_one(".fb-title"))), E(T(row.select_one(".fb-sum"))), h)

    system = ('<section class="sec" id="system"><h2><small>資料で確かめたこと</small>何が侵害になり、どこまでならOK？</h2>'
              f'<div id="aic-flow"><h3 class="sub-h">{E(T(q1.select_one(".answer-q")))}</h3>{flow_html}<p class="note">{E(q1_note)}</p></div>'
              f'<div class="cards c2">{q2_card}</div><h3 class="sub-h">確かめた一次資料</h3>{q_src_html}')
    for rid in ["bg-article", "bg-kangaekata", "bg-rules", "bg-timeline", "bg-faq"]:
        system += bg_fold(rid)
    # 授業・ディベート用の節の位置は、他のテーマと同じ印で検査される（tests/test_classroom_section.py）
    system += "<!-- CLASSROOM_START -->" + bg_fold("bg-classroom", keep_buttons=True) + "<!-- CLASSROOM_END -->" + "</section>\n"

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
            if i["id"] in unpub:
                raise ValueError(f"型のページ: 理由の行があるのに未公開の印がある論点です {i['id']}")
            body += "<h4>投稿が挙げている理由</h4>" + "".join(rows[:4])
            if rows[4:]:
                body += f'<details class="rest"><summary>ほかの理由を開く（残り{len(rows) - 4}つ）</summary>' + "".join(rows[4:]) + "</details>"
            for fine in p.select(".fr-reasons .fr-fine"):
                if T(fine):
                    excluded = f' data-excluded="{E(fine["data-excluded"])}"' if fine.get("data-excluded") else ""  # 理由に入れなかった件数（検査が読む）
                    body += f'<p class="note"{excluded}>{E(T(fine))}</p>'
        else:
            if i["id"] not in unpub:
                raise ValueError(f"型のページ: 理由の行が無いのに未公開の印がありません {i['id']}")
            body += f'<p class="note"><b>理由は未公開です。</b>{E(T(p.select_one(".fr-empty")))}</p>'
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
    reading = (f'<section class="sec" id="ai-copyright-reading"><h2><small>論点ごとの理由</small>論点ごとに、何を理由にしている？</h2>'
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
    if len(claims) != len(planet["claims"]) or len(claims) != len(public["claim_verification"]["claims"]):
        raise ValueError(f"型のページ: 主張の数が合いません {len(claims)} / {len(planet['claims'])}")
    if len(sunk) != len(public["ocean_layer"]["sunk_continents"]) or len(veins) != len(public["ocean_layer"].get("veins", [])):
        raise ValueError(f"型のページ: 資料にしかない話・重なる心配の数が合いません {(len(sunk), len(veins))}")
    about = fix(one(work, "details.fr-evidence-about"))
    about.find("summary").extract()
    unver = fix(one(bg, "#bg-unverified .fb-body"))
    fr_footer = T(one(work, "p.fr-footer"))
    check = (f'<section class="sec" id="check"><h2><small>資料との照合</small>投稿の主張は、公的な資料と合っている？</h2>'
             f'<p class="lead">主張{len(claims)}件を確かめました。見出しの印が判定です。</p>'
             + "".join(evid(d) for d in claims)
             + '<h3 class="sub-h">立場が違っても重なる心配</h3>' + "".join(evid(d) for d in veins)
             + '<h3 class="sub-h">制度の確認</h3>' + "".join(evid(d) for d in checks)
             + '<h3 class="sub-h">資料にはあるのに、投稿ではほとんど語られない話</h3>' + "".join(evid(d) for d in sunk)
             + fold("", "照らし合わせの方法", "", "".join(str(c) for c in about.children))
             + fold("bg-unverified", "まだ確かめていないこと", "", "".join(str(c) for c in unver.children))
             + f'<p class="note">{E(fr_footer)}</p></section>\n')

    # --- 推移（前の収集の回と今回の2回分を帯で。全回の表と論点の変化は折りたたみ）
    tp = one(work, "#ai-copyright-trend-panel-stance")
    th_names = [T(x.select_one(".trend-full")) for x in tp.select("table.trend-table thead th")[2:]]
    if sorted(th_names) != sorted(ST):
        raise ValueError(f"型のページ: 推移の立場の名前が違います {th_names}")
    col = [th_names.index(k) for k in ST]  # 表の列 → 冒頭の並び（推進・規制・中立）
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
            raise ValueError(f"型のページ: 推移の立場の件数の合計が意見数と合いません {th}")
        rows_t.append((th, n, cs, tr["id"]))
    if len(rows_t) < 2:
        raise ValueError("型のページ: 推移の収集回が2回未満です")
    prev, cur = rows_t[-2], rows_t[-1]

    def tbar(r):
        segs = "".join(f'<i class="{CLS[k]}" style="flex:{r[2][k][1]} 1 0"></i>' for k in range(3) if r[2][k][1])
        return f'<li><span class="nm">{E(r[0])}<small>{r[1]}件</small></span><span class="sbar" aria-hidden="true">{segs}</span></li>'

    trend_lead = T(tp.select("p.trend-lead")[0])
    trend_prev = one(tp, "p.trend-prev")
    prev_id = trend_prev["id"]
    trend_prev_text = T(trend_prev)
    trend_notes_li = tp.select("ul.trend-note li")
    notes_text = [T(x) for x in trend_notes_li]
    latest_md = cur[0]
    switch_note = next((x for x in notes_text if re.match(rf"\d+年{re.escape(latest_md)}の回から、分類に使うAIを切り替えました", x)), None)
    sample_note = next((x for x in notes_text if x.startswith("Xの投稿サンプルの構成比")), None)
    if not sample_note:
        raise ValueError("型のページ: 推移の注記（Xの投稿サンプルの構成比）が見つかりません")
    stance_n_range = one(tp, "#ai-copyright-trend-panel-stance-n-range")
    del stance_n_range  # 存在の確認だけ（注記の中身を、そのまま折りたたみに入れる）
    trend_tbl = "".join(
        f'<tr id="{E(rid)}"><th scope="row">{E(d)}</th><td class="r">{n}</td>'
        + "".join(f'<td class="r">{p:.1f}%<small>{c}件</small></td>' for p, c in cs) + "</tr>" for d, n, cs, rid in rows_t)
    stance_notes = "".join(f"<li>{''.join(str(c) for c in li.children)}</li>" for li in trend_notes_li)

    ip = one(work, "#ai-copyright-trend-panel-issue")
    it = fix(one(ip, "table"))
    for x in it.select(".trend-short"):
        x.decompose()
    for x in it.select("[class]"):
        if "trend-full" in x.get("class", []):
            del x["class"]
    issue_lead = "".join(f"<p>{E(T(x))}</p>" for x in ip.select("p.trend-lead"))
    issue_prev = one(ip, "p.trend-prev")
    issue_notes = "".join(f"<li>{''.join(str(c) for c in li.children)}</li>" for li in ip.select("ul.trend-note li"))
    for tr in it.select("tr"):
        for sp in tr.select("span.trend-c"):
            sp.name = "small"
            sp.attrs = {}
    for old_cap in it.select("caption"):
        old_cap.decompose()
    issue_table = (f'<div class="tablewrap"><table class="counts wide"><caption>{E(T(ip.select_one("caption")))}</caption>'
                   + "".join(str(c) for c in it.children) + "</table></div>")
    trend = ('<section class="sec" id="trend"><h2><small>推移</small>前の収集の回から、どう動いた？</h2>'
             f'<p class="lead">{E(trend_lead)}</p>'
             f'<ul class="stack two">{tbar(prev)}{tbar(cur)}</ul>'
             f'<p class="note" id="{E(prev_id)}">{E(trend_prev_text)}</p>'
             f'<p class="note">' + (f"<b>{E(switch_note)}</b>" if switch_note else "") + f"{E(sample_note)}</p>"
             + fold("ai-copyright-trend-panel-stance", f"{len(rows_t)}回分の表と、集計の注意", f"{rows_t[0][0]}〜{cur[0]}",
                    f'<div class="tablewrap"><table class="counts"><caption>収集回ごとの立場別の割合（意見の投稿に占める割合）</caption><thead><tr><th>収集日</th><th class="r">意見数</th>'
                    + "".join(f'<th class="r">{SHORT[k]}</th>' for k in range(3))
                    + f'</tr></thead><tbody>{trend_tbl}</tbody></table></div><p>{E(T(tp.select("p.trend-lead")[1]))}</p><ul>{stance_notes}</ul>')
             + fold("ai-copyright-trend-panel-issue", "論点の変化も見る", "", issue_lead + f'<p class="note" id="{E(issue_prev["id"])}">{E(T(issue_prev))}</p>'
                    + issue_table + f"<ul>{issue_notes}</ul>")
             + "</section>\n")

    # --- 調査方法
    trust = fix(one(work, "#acp-method aside.article-trust"))
    detail = {x.find("summary").get_text(strip=True): x for x in one(work, "#detail-data").find_all("details", recursive=False)}
    drop = [k for k in detail if k.startswith("分類別件数")]  # 上の「分かれ方」の表と同じ数
    kd_html = ""
    for k, x in detail.items():
        if k in drop:
            continue
        x = fix(x)
        sm = x.find("summary").extract()
        kd_html += f"<h4>{E(T(sm))}</h4>" + "".join(str(c) for c in x.children).replace('class="table-wrap"', 'class="tablewrap"')
    method = ('<section class="sec" id="method"><h2><small>調査方法</small>どう集めて、どう分けた？</h2>'
              f'<p class="lead">Yahoo!リアルタイム検索で集めたXの公開投稿{collected:,}件をAIで分類し、意見と判定した{opinions:,}件を数えています。</p>'
              + "<!-- ARTICLE_TRUST_START -->" + fold("acp-method", "このページの作り方", "収集方法、AIを使った工程、データの読み方", str(trust)) + "<!-- ARTICLE_TRUST_END -->"
              + fold("", "詳しい収集データ", "収集クエリ、立場の集計、注意", kd_html) + "</section>\n")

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
    nexts = ""
    for page_rel in rel_pages:
        indexable(page_rel)
        entry = idx.select_one(f'#entries a[href="{page_rel}"]')
        if entry is None:
            raise ValueError(f"型のページ: トップの疑問一覧に無いテーマです {page_rel}")
        nexts += (f'<a class="card related-card" href="{page_rel}"><span class="kicker">{E(T(entry.select_one(".category")))}</span>'
                  f'<h3>{E(T(entry.select_one("h3")))}</h3></a>')
    n_entries = len(idx.select('#entries a[href$="reaction-map.html"]'))
    crosslinks = " ".join(T(p) for p in work.select("aside.theme-crosslinks p"))
    nxt = ('<section class="sec" id="next"><h2><small>次の疑問</small>次は、何を確かめますか？</h2>'
           + (f'<p class="note">{E(crosslinks)}</p>' if crosslinks else "")
           + f'<div id="related-topics"><h3 class="sub-h">関連テーマ</h3><div class="cards c3">{nexts}</div></div>'
           f'<p class="go"><a class="btn primary" href="./#entries">疑問から探す（全{n_entries}テーマ） →</a></p>'
           f'<p class="note"><a href="https://x.com/intent/tweet?url=https://sns-reaction-map.jp/{PAGE_NAME}" target="_blank" rel="noopener noreferrer">このページをXで共有</a></p></section>\n')

    # --- 先頭〜投票
    h1 = one(op, "h1")
    h1_text = T(h1)
    h1_em = T(h1.select_one("em"))
    if h1_text != "生成AIと著作権、何が侵害になる？" or not h1_em:
        raise ValueError(f"型のページ: 見出しの文が変わりました {h1_text}")
    h1_main = h1_text[:-len(h1_em)]
    crumb = one(work, "nav.theme-breadcrumb")
    crumb_a = crumb.select("a")
    count_basis = T(one(op, ".count-basis"))
    count_period = T(one(op, ".count-period"))
    updated_line = T(one(op, ".aic-updated"))
    first = (
        f'<p class="crumb"><a href="./">トップ</a> › <a href="{E(crumb_a[1]["href"])}">{E(T(crumb_a[1]))}</a> › 生成AIと著作権問題</p>\n'
        f'<section class="q" id="first-view"><h1>{E(h1_main)}<em>{E(h1_em)}</em></h1>'
        f'<p class="answer" id="aic-answer"><b class="enacted pending">{E(status_b)}</b>{E(answer)}<span class="who">{E(status_text)}</span></p></section>\n'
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
    rail_items = [("split", "分かれ方"), ("vote", "投票"), ("top-reasons", "一番多い理由"), ("system", "資料で確認"),
                  ("ai-copyright-reading", "論点ごとの理由"), ("check", "資料と照合"), ("trend", "推移"),
                  ("method", "調査方法"), ("next", "次の疑問")]
    rail = ('<nav class="rail" aria-label="このページを読む順"><ol>'
            + "".join(f'<li><a href="#{i}">{t}</a></li>' for i, t in rail_items) + "</ol></nav>\n")
    unpub_names = "".join(f"「{i['key']}」" for i in issues if i["id"] in unpub)
    unpub_note = f"{unpub_names}は、理由別の内訳をまだ公開していません。" if unpub else ""  # 表に「＊」は付けないので、論点名で示す
    counts_fold = fold("", "分かれ方の件数を表で見る", "7つの論点と全体の、立場ごとの件数と割合",
                       f'<p class="note">{E(updated_line)}帯に書いた立場は、その行で最も多い立場です。立場ごとの件数は、「全体」の行で見られます。</p>'
                       '<div class="tablewrap"><table class="counts"><thead><tr><th>論点（分類名）</th>'
                       + "".join(f'<th class="r">{SHORT[k]}</th>' for k in range(3)) + f'<th class="r">計</th></tr></thead><tbody>{split_table}</tbody></table></div>'
                       f'<p class="note">{E(count_basis)}。{E(count_period)}。{unpub_note}</p>')
    reasons = (f'<section class="sec" id="top-reasons"><h2><small>両側の一番多い理由</small>{E(pair_h)}</h2><div class="pair">{pair}</div>'
               f'<p class="note">{E(pair_note)}</p></section>\n')
    main_inner = first + rail + '<div class="col">\n' + counts_fold + reasons + system + reading + check + trend + method + nxt + "</div>\n"

    return _assemble(page, main_inner, root)


def _assemble(page: str, main_inner: str, root: Path) -> str:
    src = BeautifulSoup(page, "html.parser")
    head_m = re.search(r"<head>(.*?)</head>", page, re.S)
    if not head_m:
        raise ValueError("型のページ: head がありません")
    head = head_m.group(1)
    # 型のページが読まない旧CSS・旧スタイル（51KBの埋め込み）を外す。X埋め込みの小さな style は残す
    head = re.sub(r'<link\b[^>]*href="topic-modern\.css[^"]*"[^>]*>\s*', "", head)
    head = re.sub(r'<link\b[^>]*href="first-view\.css[^"]*"[^>]*>\s*', "", head)
    head = re.sub(r"<style>(?:(?!</style>).){1000,}</style>\s*", "", head, flags=re.S)
    head = re.sub(r'<link rel="stylesheet" href="site-header-footer\.css"\s*/?>',
                  f'<link rel="stylesheet" href="site-header-footer.css">\n<link rel="stylesheet" href="site-type.css?v={CSS_VERSION}">\n'
                  f'<link rel="stylesheet" href="ai-copyright-type.css?v={CSS_VERSION}">\n<style id="legacy-planet-css">{planet_css(root)}</style>', head, count=1)
    if "site-type.css" not in head:
        raise ValueError("型のページ: site-header-footer.css の読み込みが見つかりません")
    head = _close_void_tags(head)
    layout_meta = '<meta name="ai-copyright-layout" content="redesign-v1"/>'
    if layout_meta not in head:
        raise ValueError("型のページ: ai-copyright-layout の目印が見つかりません")
    head = head.replace(layout_meta, layout_meta + '\n<meta name="ai-copyright-type" content="type-v1"/>')
    header = str(one(src, "body > header"))
    footer = str(one(src, "body > footer"))

    # 本文のあとの部品：旧アンカーの読み替え・山なみの橋渡し・投票の2問目
    scripts = [(sc.get("id") or "", sc.string or "") for sc in src.find_all("script") if not sc.get("src")]
    alias = next((t for k, t in scripts if "const aliases=" in t), None)
    bridge = next((t for k, t in scripts if "新デザインに載せた「前の対話式の山なみ」" in t), None)
    vote_js = next((t for k, t in scripts if "var TOPIC='ai-copyright-issue-stance-v1'" in t), None)
    if not (alias and bridge and vote_js):
        raise ValueError("型のページ: 引き継ぐスクリプトが見つかりません")
    m = re.search(r"const aliases=(\{.*?\}),prefixes=", alias)
    mapping = {k: ALIAS_REMAP.get(v, v) for k, v in json.loads(m.group(1)).items()}
    new_ids = {x["id"] for x in BeautifulSoup(f"{header}{main_inner}{footer}", "html.parser").select("[id]")}
    for old_id, new_id in ALIAS_REMAP.items():  # 現行ページの id のうち、型の並びで行き先が変わったもの
        if old_id not in new_ids:
            mapping.setdefault(old_id, new_id)
    old_ids = {x["id"] for x in src.select("[id]")}
    for old_id, new_id in {**_old_id_targets(old_ids, new_ids), **{k: v for k, v in ALIAS_ADD.items() if k in old_ids and k not in new_ids}}.items():
        mapping.setdefault(old_id, new_id)  # 型の並びで無くなった旧ページのアンカーの行き先
    # 注意：「素の論点ID」（#ai-copyright-learning-data）を読み替え表に入れない。山なみは読み込み時に自分で着地して
    # アドレスをその形に書き換える（何も指定していない通常の表示でも）。読み替え表に入れると、誰が開いても論点の欄まで画面が動いてしまう。
    # 旧ページで共有された素のIDのアドレスは、下の legacy_hash（山なみより前に #issue-… へ書き換える）が受ける
    mapping = dict(sorted(mapping.items()))
    for target in set(mapping.values()):
        if target not in new_ids:
            raise ValueError(f"型のページ: 読み替えの行き先が無い id です {target}")
    alias = alias.replace(m.group(1), json.dumps(mapping, ensure_ascii=False))
    reading_shim = (
        "window.AiCopyrightReading={select:function(id){var t=document.getElementById('issue-'+id);if(!t)return false;"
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
        "var clicked='';document.addEventListener('click',function(ev){var a=ev.target.closest&&ev.target.closest('a[href^=\"#issue-\"]');"
        "if(!a)return;clicked=a.getAttribute('href').slice(1);setTimeout(function(){clicked='';},1000);},true);"
        "function openHash(){var h=clicked||decodeURIComponent(location.hash.slice(1));var el=h&&document.getElementById(h);if(!el)return;"
        "if(clicked){history.replaceState(null,'','#'+clicked);clicked='';}"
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
    # 旧ページで共有された「素の論点ID」のアドレスは、山なみが読み込み時に自分で着地して画面を動かしてしまう。
    # 山なみより前に、読書面の場所のアドレス（#issue-…）へ書き換えておく（書き換えるだけで、移動はしない）
    issue_ids = json.dumps([i[len("issue-"):] for i in sorted(new_ids) if i.startswith("issue-")], ensure_ascii=False)
    legacy_hash = (f"(function(){{var ids={issue_ids},h=decodeURIComponent(location.hash.slice(1));"
                   "if(ids.indexOf(h)>=0)history.replaceState(null,'','#issue-'+h);})();")
    body = (f'<body class="ai-copyright-type">\n<script>{legacy_hash}</script>\n{header}\n<div class="st st-page">\n<main class="wrap wide" id="top">\n{main_inner}</main>\n</div>\n{footer}\n'
            f"<script>{reading_shim}</script>\n<script>{vote_js}</script>\n<script>{glue}</script>\n"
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
