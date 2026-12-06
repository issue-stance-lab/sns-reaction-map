"""投票後の表示を公開済みの論点件数と再読記録から作る。"""

from collections import Counter
from datetime import date
from html import escape
import json
import re

from consumption_tax_reading import item_stance, reason_label, stance_order


def display_date(value):
    day = date.fromisoformat(value)
    return f"{day.year}年{day.month}月{day.day}日"


def render(data, root):
    public = data["public"]
    snapshot = json.loads((root / "configs/consumption-tax-vote-snapshot.json").read_text())
    choices = json.loads((root / "configs/consumption-tax-vote-choices.json").read_text())
    counts = snapshot["counts"]
    slots = len(choices["stances"])
    if snapshot["topic_id"] != choices["topic_id"] or any(
        key not in {str(i) for i in range(len(choices["issues"]) * slots)}
        or type(count) is not int or count < 0 for key, count in counts.items()
    ):
        raise ValueError("サイト投票の集計が選択肢の登録簿と一致しません")
    vote_total = sum(counts.values())
    site_base = f'サイト投票 {vote_total:,}件（{display_date(snapshot["as_of"])}時点の集計）'
    site_counts = {
        issue["id"]: sum(counts.get(str(issue["slot"] * slots + s["slot"]), 0) for s in choices["stances"])
        for issue in choices["issues"]
    }
    period = public["collection_period"]
    sns_base = (f'意見投稿 {public["opinion_count"]:,}件・'
                f'{display_date(period["start"])}〜{display_date(period["end"])}')
    sections = []
    for issue in public["issues"]:
        iid = issue["id"]
        reasons = []
        reread = data["reread"].get(issue["label"])
        if reread:
            raw = json.loads((root / data["cfg"]["reread_json"]).read_text())[reread["key"]]
            posts = {str(post["tweet_id"]): post for post in raw["items"]}
            for stance in stance_order(data):
                sid = stance["id"]
                rows = [row for row in reread["items"] if item_stance(data, row) == sid]
                counts = Counter(row["bucket"] for row in rows)
                if not counts:
                    continue
                bucket = min(counts, key=lambda bid: (-counts[bid], bid))
                label = reason_label(data, data["cfg"]["issues"][iid], bucket, reread["buckets"][bucket])
                candidates = [posts[row["tweet_id"]] for row in rows if row["bucket"] == bucket]
                # 公開済みの再読記録から、立場と理由が一致する投稿を固定規則で選ぶ。
                post = min(candidates, key=lambda row: int(row["tweet_id"]))
                url = post["url"]
                if not re.fullmatch(r"https://(?:x|twitter)\.com/[A-Za-z0-9_]+/status/" + post["tweet_id"], url):
                    raise ValueError(f"投票後の投稿例のURLが不正です: {iid}, {sid}")
                reasons.append((counts[bucket], sid, f"""
<li class="tax-vote-reason" style="--tax-stance:{escape(stance['color'])}">
  <h5>{escape(stance['label'])}</h5>
  <p>{escape(label)} <span class="tax-reason-count">{counts[bucket]:,}件</span></p>
  <div class="tax-vote-links">
    <a href="{escape(url)}" target="_blank" rel="noopener">代表投稿を読む</a>
    <a href="#issue-{escape(iid)}" data-tax-vote-stance="{escape(sid)}">論点の節を読む</a>
  </div>
</li>"""))
        content = '<p>この論点の理由の集計は未公開です</p>'
        if reasons:
            content = ('<p>理由の件数が多い順に表示します。同数の場合は立場IDの順です。</p>'
                       '<ul class="tax-vote-reasons">' + ''.join(row[2] for row in sorted(
                           reasons, key=lambda row: (-row[0], row[1]))) + '</ul>')
        sections.append(f"""
<template id="tax-vote-{escape(iid)}">
  <div class="tax-vote-metric" data-tax-vote-sns="{issue['count']}" data-tax-vote-site="{site_counts[iid]}">
    <span>SNSでその論点を語った投稿</span>
    <strong data-tax-vote-value></strong>
    <meter min="0" max="100" value="0" hidden aria-hidden="true"></meter>
    <small>{sns_base}</small>
  </div>
  <h4>この論点で、立場ごとに一番多く挙がった理由</h4>
  {content}
</template>""")

    return f"""
<section id="tax-vote-comparison" aria-labelledby="tax-vote-comparison-title" hidden>
  <h3 id="tax-vote-comparison-title" tabindex="-1"></h3>
  <div class="tax-vote-metric">
    <span>このサイトで同じ論点を選んだ人</span>
    <strong data-tax-vote-value></strong>
    <meter min="0" max="100" value="0" hidden aria-hidden="true"></meter>
    <small>{site_base}</small>
  </div>
  <p data-tax-vote-notice></p>
  <div data-tax-vote-details></div>
  <p>サイト投票は来訪者の任意回答、SNSは収集した公開投稿の分類で、どちらも世論調査ではありません。</p>
</section>
<div id="tax-vote-templates" data-vote-count="{vote_total}" data-opinion-count="{public['opinion_count']}">
{''.join(sections)}
</div>"""
