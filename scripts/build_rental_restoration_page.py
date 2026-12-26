#!/usr/bin/env python3
"""賃貸の退去費用（rental-restoration）のテーマページを作る。

    python3 scripts/build_rental_restoration_page.py            # docs/rental-restoration-reaction-map.html を書き直す
    python3 scripts/build_rental_restoration_page.py --check    # 書き直した結果が今のファイルと同じかだけ見る

入力:
  configs/rental-restoration-content.json   手書きの文言と出典（確認日つき）
  social-samples/rental-restoration_hermes_arena_classified.json   分類結果（非公開）
  social-samples/rental-restoration_reasons.json                   理由の区分（非公開）
  configs/first-view.json / configs/theme-seo.json                 最初の1画面とSEOの文言

件数と割合はすべて分類結果から数える。同じ入力から必ず同じ出力になる（2回流して差分ゼロ）。
生成後に、SEOの題名・構造化データ・「このページの作り方」を scripts/seo/apply_theme_trust.py の関数で付け、
最初の1画面を scripts/first_view.py で付ける（どちらも既存テーマと同じ部品）。
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "seo"))

import first_view  # noqa: E402
import apply_classroom_section as classroom  # noqa: E402
from public_registry_common import is_opinion_record  # noqa: E402
from x_embed import period_label  # noqa: E402

THEME = "rental-restoration"
PAGE = ROOT / "docs" / f"{THEME}-reaction-map.html"
CONTENT = ROOT / "configs" / "rental-restoration-content.json"
CLASSIFIED = ROOT / "social-samples" / "rental-restoration_hermes_arena_classified.json"
REASONS = ROOT / "social-samples" / "rental-restoration_reasons.json"
STANCES = [
    ("借主の負担は重すぎる", "yes", "借主の負担は重すぎる"),
    ("借主が負担するのが筋", "no", "借主が負担するのが筋"),
    ("場合による", "cond", "場合による"),
    ("中立・情報", "mid", "中立・情報"),
]
SIDE_STANCE = {"tenant": "借主の負担は重すぎる", "landlord": "借主が負担するのが筋"}
FEW = 15  # この件数に満たない論点は、割合を出さず「まだ少ない」と書く
# 型（docs/site-type.css）の並びに組み直すか。免許返納・消費税減税・憲法改正・生成AIと著作権と同じ。旧形式の部品の検査だけを回すテストは False にする
TYPE_LAYOUT = True

HEAD = """<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="rental-layout" content="static-qa">
<meta name="page-structure" content="no-chart">
<title>退去費用</title>
<!-- SEO_META_START -->
<!-- SEO_META_END -->
<meta content="ca-pub-2542211932832864" name="google-adsense-account"/>
<link href="https://fonts.googleapis.com" rel="preconnect"/>
<link crossorigin="" href="https://fonts.gstatic.com" rel="preconnect"/>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;700;900&amp;family=Noto+Serif+JP:wght@700;900&amp;display=swap" rel="stylesheet"/>
<link rel="stylesheet" href="site-tokens.css?v=3">
<link rel="stylesheet" href="topic-modern.css?v=32">
<link rel="stylesheet" href="site-header-footer.css">
<link rel="stylesheet" href="rental-restoration.css?v=1">
<script src="topic-modern.js?v=13" defer></script>
<script src="vote-config.js?v=1"></script>
<script>window.SNS_REDESIGN_PRODUCTION=location.hostname==='sns-reaction-map.jp';if(!window.SNS_REDESIGN_PRODUCTION)window.SNS_VOTE_CONFIG={};</script>
<script src="vote-store.js?v=1"></script>
<!-- ADSENSE_TAG_START -->
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-2542211932832864" crossorigin="anonymous"></script>
<!-- ADSENSE_TAG_END -->
<!-- GA_TAG_START -->
  <script>
    (function(){
      var allowedHosts = ["sns-reaction-map.jp"];
      if (allowedHosts.indexOf(window.location.hostname) === -1) return;
      window.dataLayer = window.dataLayer || [];
      window.gtag = window.gtag || function(){window.dataLayer.push(arguments);};
      var script = document.createElement('script');
      script.async = true;
      script.src = 'https://www.googletagmanager.com/gtag/js?id=G-K10S4YCZFH';
      document.head.appendChild(script);
      window.gtag('js', new Date());
      window.gtag('config', 'G-K10S4YCZFH');
    })();
  </script>
<!-- GA_TAG_END -->
<!-- FAQ_JSON_LD_START -->
{faq}
<!-- FAQ_JSON_LD_END -->
</head>
<body class="rental-layout" style="--topic-hero-image:url('images/topics/rental-restoration/rental-restoration-hero.webp')">
<header class="site-header modern-site-header theme-site-header"><div class="shell header-inner"><a class="logo" href="./" aria-label="SNS反応まっぷ トップ"><img class="logo-mark" src="images/brand/mark.svg" alt=""><span class="logo-text">SNS反応まっぷ</span></a><nav class="main-nav" aria-label="メインナビゲーション"><a href="./#topics">テーマ一覧</a><a class="primary-button" href="./#entries">疑問から探す</a></nav></div></header>
<main>
"""

FOOT = """</main>
<footer class="site-footer"><img class="footer-landscape" src="images/site-v2/footer-map.svg" alt="" loading="lazy"><div class="footer-inner"><div><div class="footer-brand"><img src="images/brand/mark.svg" alt=""><h3>SNS反応まっぷ</h3></div><p>SNSの公開投稿サンプルから、意見が割れる理由と論点を整理する独立メディアプロジェクトです。</p></div><div><h4>テーマ</h4><div class="footer-links"><a href="consumption-tax-cut-reaction-map.html">消費税減税</a><a href="elderly-license-revocation-reaction-map.html">高齢者の運転免許返納</a><a href="constitutional-amendment-reaction-map.html">憲法改正論議</a></div></div><div><h4>サイト情報</h4><div class="footer-links"><a href="about.html">サイトについて</a><a href="/">Issue Stance Labについて</a><a href="about.html#operator">運営者情報</a><a href="about.html#method">調査・編集方法</a><a href="https://docs.google.com/forms/d/e/1FAIpQLSdySbMYxEsLOYmI4jsqjIkSGl6WHF78qLlypOmXAg9tVDy2FQ/viewform" target="_blank" rel="noopener">お問い合わせ・訂正依頼</a><a href="privacy.html">プライバシーポリシー</a><a href="disclaimer.html">免責事項</a><a href="image-policy.html">画像制作方針</a></div></div></div><div class="footer-bottom"><span>&copy; 2025–2026 SNS反応まっぷ</span><span>公開投稿のサンプルをAIで論点整理</span></div></footer>
</body>
</html>
"""


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def jp(iso: str) -> str:
    year, month, day = iso.split("-")
    return f"{int(year)}年{int(month)}月{int(day)}日"


def norm_text(text: str) -> str:
    text = re.sub(r"\s*\t?(START|END)\t?\s*", "", str(text or ""))
    text = re.sub(r"https?://\S+|@\w+", "", text)
    return re.sub(r"\s+", "", text)


def collect(classified: list[dict], reasons: dict[str, str], content: dict) -> dict:
    """分類結果から、ページに出す数をすべて数える。"""
    opinions = [r for r in classified if is_opinion_record(r)]
    issue_names = [q["issue"] for q in content["questions"]]
    stance_names = [s[0] for s in STANCES]
    per_issue = {name: Counter() for name in issue_names}
    per_reason = {name: Counter() for name in issue_names}
    other = Counter()
    for row in opinions:
        c = row["classification"]
        if c["main_issue"] in per_issue:
            per_issue[c["main_issue"]][c["stance"]] += 1
            code = reasons.get(str(row["tweet_id"]))
            if code and code != "X":
                per_reason[c["main_issue"]][(c["stance"], code)] += 1
        else:
            other[c["stance"]] += 1
    groups = Counter(norm_text(r["text"]) for r in opinions)
    repeated = {k: v for k, v in groups.items() if v > 1 and k}
    return {
        "collected": len(classified),
        "opinions": len(opinions),
        "per_issue": per_issue,
        "per_reason": per_reason,
        "other": sum(other.values()),
        "stance_names": stance_names,
        "repeat_groups": len(repeated),
        "repeat_posts": sum(repeated.values()),
    }


def stance_bar(counts: Counter) -> str:
    total = sum(counts.values())
    parts, legend = [], []
    for name, key, label in STANCES:
        n = counts.get(name, 0)
        legend.append(f'<span style="--c:{first_view.COLORS[key]}">{esc(label)}<b>{n * 100 / total:.0f}%{'（0件）' if n == 0 else ''}</b></span>')
        parts.append(f'<i style="width:{n * 100 / total:.1f}%;background:{first_view.COLORS[key]}"></i>')
    return (f'<div class="rr-bar" aria-hidden="true">{"".join(parts)}</div>'
            f'<div class="rr-legend">{"".join(legend)}</div>')


def reason_articles(data: dict, content: dict, issue: str) -> str:
    out = []
    for side in ("tenant", "landlord"):
        stance = SIDE_STANCE[side]
        for r in content["reasons"][side]:
            n = data["per_reason"][issue].get((stance, r["code"]), 0)
            if not n:
                continue
            total_stance = data["per_issue"][issue].get(stance, 0)
            label = f"{stance} {n}件"
            out.append(
                f'<article class="fr-reason-detail" data-reason="{r["code"]}">'
                f'<h5>{esc(r["name"])}</h5>'
                f'<p class="fr-reason-stance"><span aria-label="{esc(label)}" class="fr-mini" role="img">'
                f'<i style="width:{n * 100 / max(total_stance, 1):.1f}%;background:{first_view.COLORS["yes" if side == "tenant" else "no"]}"></i></span>'
                f'<span>{esc(stance)}の{n}</span></p></article>')
    if not out:
        return ""
    return ('<details class="rr-reasons"><summary>理由の内訳を見る</summary>' + "".join(out) + "</details>")


def question_section(q: dict, data: dict, content: dict) -> str:
    counts = data["per_issue"][q["issue"]]
    total = sum(counts.values())
    sources = content["sources"]
    cite = "".join(
        f'<a href="{esc(sources[k]["url"])}" rel="noopener noreferrer" target="_blank">{esc(sources[k]["name"])}</a>'
        for k in q["cite"])
    points = "".join(f"<li>{esc(p)}</li>" for p in q["points"])
    not_confirmed = (f'<p class="rr-unknown"><b>確かめられていないこと</b>{esc(q["not_confirmed"])}</p>'
                     if q["not_confirmed"] else "")
    count_span = f'<span class="explainer-count" id="issue-count-{THEME}-{q["id"]}">{total}件</span>'
    if total < FEW:
        sns = (f'<p class="rr-few"><b>まだ少ない</b>この疑問に分類した投稿は{count_span}です。割合は出しません。'
               f'借主の負担は重すぎる{counts.get("借主の負担は重すぎる", 0)}件、'
               f'借主が負担するのが筋{counts.get("借主が負担するのが筋", 0)}件、'
               f'場合による{counts.get("場合による", 0)}件、中立・情報{counts.get("中立・情報", 0)}件です。</p>')
    else:
        sns = (f'<p class="rr-sns-title">SNSの声は、どう割れた？（この疑問に分類した投稿{count_span}）</p>'
               f'{stance_bar(counts)}')
    return f"""<section class="rr-q" id="issue-{THEME}-{q["id"]}" data-issue-panel="{THEME}-{q["id"]}" aria-labelledby="q-{q["id"]}">
<h2 id="q-{q["id"]}">{esc(q["q"])}</h2>
<p class="rr-short">{esc(q["short"])}</p>
<div class="rr-sns">{sns}{reason_articles(data, content, q["issue"])}</div>
<details class="rr-basis"><summary>根拠と出典を読む</summary>
<ul class="rr-points">{points}</ul>
{not_confirmed}
<p class="rr-cite"><b>出典</b>{cite}</p>
</details>
</section>
"""


def faq_jsonld(content: dict) -> str:
    body = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
        for f in content["faq"]]}
    return '<script type="application/ld+json">\n' + json.dumps(body, ensure_ascii=False, indent=2) + "\n</script>"


def build_body(data: dict, content: dict, theme_seo: dict, period: str) -> str:
    checked = jp(content["checked_on"])
    index = "".join(f'<li><a href="#issue-{THEME}-{q["id"]}">{esc(q["q"])}</a></li>' for q in content["questions"])
    sections = "".join(question_section(q, data, content) for q in content["questions"])
    sources = "".join(
        f'<li><a href="{esc(s["url"])}" rel="noopener noreferrer" target="_blank">{esc(s["name"])}</a>'
        f'<small>{esc(s["note"])}。{checked}に確認</small></li>'
        for s in content["sources"].values())
    repeat = (f"同じ文面の投稿が{data['repeat_groups']}種類あり、計{data['repeat_posts']}件でした（同文の連投）。"
              "まとめずに、1件ずつ数えています。" if data["repeat_groups"] else "同じ文面の連投は見つかりませんでした。")
    related = "".join(
        f'<li><a href="{t}-reaction-map.html">{esc(name)}</a></li>'
        for t, name in (("bike-blue-ticket", "自転車の青切符"), ("consumption-tax-cut", "消費税減税"),
                        ("elderly-license-revocation", "高齢者の運転免許返納")))
    return f"""<nav class="theme-breadcrumb" aria-label="パンくずリスト"><a href="./">トップ</a> <span aria-hidden="true">›</span> <a href="./#topics">暮らし・お金</a> <span aria-hidden="true">›</span> <span aria-current="page">賃貸の退去費用</span></nav>
<div class="rr-page">
<header class="rr-head"><p class="rr-crumb">暮らし・お金 ／ 賃貸の退去費用</p><h1>退去費用</h1>
<div class="theme-byline"><b>SNS反応まっぷ編集部</b><span>更新 <time datetime="{theme_seo['dateModified']}">{jp(theme_seo['dateModified'])}</time></span><span>収集 {data['collected']}件・意見 {data['opinions']}件</span><a href="about.html#method">調査方法 ›</a></div>
<p class="rr-lead">困ったときに検索する6つの疑問に、民法と国土交通省のガイドラインで答えます。そのあとに並べたのは、SNSの意見の割れ方です。</p>
<!-- RESEARCH_CONDITIONS_START --><div class="cap-research" id="research-conditions"><p class="caution" id="caution">Yahoo!リアルタイム検索で集めた公開投稿のサンプルです。社会全体の世論調査ではありません。<br/>取得期間: {period}／収集{data['collected']}件・<b>意見{data['opinions']}件</b>／更新 {theme_seo['dateModified']}</p></div><!-- RESEARCH_CONDITIONS_END -->
<nav class="rr-index" aria-label="この記事で答える疑問"><ol>{index}</ol></nav></header>
{vote_tools()}{sections}
<section class="stats rr-q" id="rr-method" aria-labelledby="q-method">
<h2 id="q-method">この数え方で、何が言える？</h2>
<ul class="rr-points">
<li>Yahooリアルタイム検索で取得した公開投稿 {data['collected']}件です。16の検索語を使い、{jp('2026-12-12')}に集めました。</li>
<li>6つの疑問に当てはまらない投稿が{data['other']}件あります。割合は、各疑問に分類した投稿の中での割合です。</li>
<li>{esc(repeat)}</li>
<li>投稿の日付は記録していません。集めた日を、収集期間として表示しています。</li>
<li>世論調査ではありません。借主・貸主どちらかの数を代表するものでも、請求の当否を決めるものでもありません。</li>
</ul>
</section>
<section class="rr-q" id="rr-sources" aria-labelledby="q-sources">
<h2 id="q-sources">出典（{checked}確認）</h2>
<ul class="rr-sources">{sources}</ul>
</section>
<!-- ARTICLE_TRUST_START -->
<!-- ARTICLE_TRUST_END -->
<section class="rr-q" id="rr-related" aria-labelledby="q-related"><h2 id="q-related">ほかのテーマも読む</h2><ul class="rr-related">{related}</ul></section>
</div>
"""


def build(root: Path = ROOT, classified_path: Path | None = None, reasons_path: Path | None = None) -> str:
    import apply_theme_trust as seo  # scripts/seo

    content = load_json(root / "configs" / "rental-restoration-content.json")
    classified = load_json(classified_path or root / "social-samples" / "rental-restoration_hermes_arena_classified.json")
    reasons = load_json(reasons_path or root / "social-samples" / "rental-restoration_reasons.json")
    seo_config = load_json(root / "configs" / "theme-seo.json")
    theme_seo = next(t for t in seo_config["themes"] if t["id"] == THEME)
    data = collect(classified, reasons, content)
    public = load_json(root / "docs" / "data" / "themes" / f"{THEME}.json")
    period = period_label(public["collection_period"]["start"])
    page = HEAD.replace("{faq}", faq_jsonld(content)) + build_body(data, content, theme_seo, period) + FOOT
    page = seo.apply_theme(page, theme_seo, seo_config)
    page = classroom.apply_theme(page, THEME, load_json(root / "configs" / "classroom" / f"{THEME}.json"), load_json(root / "data" / "public" / "themes" / f"{THEME}.json"))
    page = first_view.apply(page, THEME, root)
    if TYPE_LAYOUT:
        from rental_type_page import render as to_type_page  # noqa: PLC0415
        page = to_type_page(page, root)  # 型（docs/site-type.css）の並びに組み直す
    return page


VOTE_TOOLS = (
    '<p class="rr-vote-tools"><a id="share-x" class="rr-share" rel="noopener" target="_blank" '
    'href="https://x.com/intent/post?text={text}&amp;url={url}">𝕏 でシェア</a> '
    '<button type="button" id="vote-redo-btn" class="rr-redo">投票をやり直す</button></p>\n'
    '<script>(function(){{var v=document.querySelector(".fv-vote");if(!v)return;'
    'var b=document.getElementById("vote-redo-btn");if(!b)return;'
    'b.addEventListener("click",function(){{var t=v.getAttribute("data-fv-topic");'
    'if(window.VoteStore&&window.VoteStore.clear)window.VoteStore.clear("sns_vote_"+t+"_my");'
    'v.querySelectorAll("button[data-fv-choice]").forEach(function(x){{x.setAttribute("aria-pressed","false");}});'
    'document.querySelectorAll(".fv-reason.fv-opposite").forEach(function(c){{c.classList.remove("fv-opposite");}});'
    'var m=v.querySelector(".fv-msg");if(m)m.textContent="選び直せます。同じ回答の集計は24時間に1回までです。";}});}})();</script>'
)


def vote_tools() -> str:
    """first-view の投票欄の下に置く、共有ボタンとやり直しボタン（投票の仕組み自体は変えない）。"""
    from urllib.parse import quote
    url = f"https://sns-reaction-map.jp/{THEME}-reaction-map.html?utm_source=share_button&utm_medium=social&utm_campaign=vote_share"
    text = "退去費用は、どこまで払うの？ SNSの声の分かれ方を見てみて。\n\n#SNS反応まっぷ"
    return '<section class="rr-vote-section" id="vote-section" aria-label="投票のあとに">\n' + VOTE_TOOLS.format(text=quote(text, safe=""), url=quote(url, safe="")) + "\n</section>\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="書き込まず、今のファイルと同じ内容になるかだけ見る")
    parser.add_argument("--output", type=Path, default=PAGE)
    args = parser.parse_args()
    page = build()
    if args.check:
        same = args.output.exists() and args.output.read_text(encoding="utf-8") == page
        print("一致" if same else "古い、または未生成")
        return 0 if same else 1
    args.output.write_text(page, encoding="utf-8")
    print(f"書き出し: {args.output.relative_to(ROOT) if args.output.is_relative_to(ROOT) else args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
