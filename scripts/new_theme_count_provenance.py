"""新3テーマの論点×立場の数字を公開データから再生成して照合する。"""
import json
from pathlib import Path
from bs4 import BeautifulSoup
from scripts.new_theme_type_page import stance_issue_counts
from scripts.type_page_lib import split_row


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    soup = BeautifulSoup(source, 'html.parser')
    if soup.select_one('meta[name="new-theme-type"]') is None:
        return {}
    url = soup.select_one('link[rel="canonical"]')['href']
    topic = url.rsplit('/', 1)[-1].removesuffix('-reaction-map.html')
    cfg = json.loads((Path(root) / 'configs/new-theme-type.json').read_text(encoding='utf-8'))
    stances, issues = stance_issue_counts(root, topic)
    names = [s['label'] for s in stances]
    short = cfg['themes'][topic]['stance_short']
    classes = [node.get('class', [None])[0] for node in soup.select('#split .legend4 i')]
    if len(classes) != 4 or set(classes) != {'c-yes', 'c-no', 'c-yes2', 'c-mid'}:
        raise ValueError(f'{topic}: 凡例の色が不正です')
    ordered = sorted(issues, key=lambda i: (i['kind'] == 'other', -i['count']))
    totals = [sum(i['counts'][k] for i in issues) for k in range(len(names))]
    def row(i):
        result = split_row(i['label'], i['count'], i['counts'], names, short, classes, href=f'#issue-{i["id"]}', minpct=40)
        if i['count'] < cfg['few']:
            import re
            result = re.sub(r'<em>.*?</em>', '', result)
            result = result.replace(f'{i["count"]:,}件</small>', f'{i["count"]:,}件・割合なし</small>', 1)
        return result
    expected = split_row('全体', sum(totals), totals, names, short, classes, total_row=True, minpct=40) + ''.join(row(i) for i in ordered)
    expected_nodes = BeautifulSoup('<ul>' + expected + '</ul>', 'html.parser').select('ul > li')
    actual_nodes = soup.select('#split ul.stack > li')
    if len(soup.select('ul.stack')) != 1 or list(map(str, expected_nodes)) != list(map(str, actual_nodes)):
        raise ValueError(f'{topic}: 論点ごとの帯が公開データと一致しません')
    if len(soup.select('ul.issues')) != 1:
        raise ValueError(f'{topic}: 論点の一覧が不正です')
    cards = soup.select('#issues ul.issues article.ic')
    if [a.get('id') for a in cards] != ['issue-' + i['id'] for i in ordered]:
        raise ValueError(f'{topic}: 論点の一覧が公開データと一致しません')
    for card, issue in zip(cards, ordered):
        count = card.select_one('.explainer-count')
        parts = '・'.join(f'{names[k]}{issue["counts"][k]}件' for k in range(len(names)) if issue['counts'][k]) or '立場の内訳なし'
        title = card.select_one('.explainer-card-title')
        label = title.find(string=True, recursive=False).strip() if title else ''
        if (not count or label != issue['label'] or count.get_text(strip=True) != f'{issue["count"]}件'
                or card.select_one('p.note').get_text(strip=True) != parts):
            raise ValueError(f'{topic}: 論点の内訳が公開データと一致しません')
    return {'stack': '論点と立場の帯を公開データから作り直して一致を確認', 'issues': '論点ごとの件数と立場を公開データと照合'}
