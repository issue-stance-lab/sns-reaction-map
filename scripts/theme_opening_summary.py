"""Render the sourced answer and the comparison of published SNS classifications."""

from datetime import date
from html import escape


def render_summary(config: dict, public: dict) -> str:
    summary = config["opening_summary"]
    issues = {issue["id"]: issue for issue in public["issues"]}
    shares = {}
    for name, (issue_id, stance_id) in summary["shares"].items():
        issue = issues[issue_id]
        count = next(stance["count"] for stance in issue["stances"] if stance["id"] == stance_id)
        shares[name] = f'{count / issue["count"]:.1%}' if issue["count"] else "集計対象なし"

    updated = date.fromisoformat(public["updated_on"])
    checked = date.fromisoformat(summary["checked_on"])
    paragraphs = "".join(f"<p>{escape(line)}</p>" for line in summary["answer"])
    links = "".join(
        f'<a href="{escape(url)}">{escape(label)}</a>'
        for label, url in summary["sources"]
    )
    comparison = escape(summary["comparison"].format(**shares))
    return (
        '<div class="opening-summary">'
        f'<div class="opening-summary__answer">{paragraphs}</div>'
        f'<p class="opening-summary__sources" aria-label="一次資料">{links}'
        f'<time datetime="{checked.isoformat()}">{checked.month}月{checked.day}日確認</time></p>'
        '<section class="opening-summary__analysis" aria-labelledby="opening-analysis-title">'
        f'<h2 id="opening-analysis-title">{escape(summary["analysis_heading"])}</h2>'
        f'<p>{comparison}</p>'
        f'<p class="opening-summary__note">{updated.month}月{updated.day}日更新。収集した公開投稿の分類です。世論調査ではありません。</p>'
        '</section></div>'
    )
