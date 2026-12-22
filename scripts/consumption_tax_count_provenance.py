"""消費税の新しい読書面に出る再読・選定・検索件数を、元記録に照合する。

一般の立場・論点集計とは母集団が違うため、値の許可リストには追加しない。
元記録と完全一致した要素だけを、数字検査へ根拠付きで返す。

「意見の推移」の節の照合は、テーマ共通の scripts/trend_count_provenance.py に移した（部活動の地域移行も使う）。
ここの private_verified_selectors は、消費税減税の設定でそれを呼ぶだけ。
"""
from collections import Counter
import json
from pathlib import Path

from bs4 import BeautifulSoup
import yaml


def private_verified_selectors(source: str, root: Path, *, sample_file: Path | None = None) -> dict[str, str]:
    """推移の節の表の行と「N〜M件」を、非公開正典の数え直しと照合する（本体は trend_count_provenance）。"""
    if 'name="consumption-tax-type"' in source:
        # 型の並びに組み直したページ（scripts/consumption_tax_type_page.py）は、推移の表も型の並びに合わせて数え直す
        from scripts.consumption_tax_type_provenance import private_verified_selectors as type_page
        return type_page(source, root, sample_file=sample_file)
    import trend_count_provenance
    return trend_count_provenance.private_verified_selectors('consumption-tax-cut', source, root, sample_file=sample_file)


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    if 'name="consumption-tax-type"' in source:
        # 型の並びに組み直したページ（scripts/consumption_tax_type_page.py）は、欄ごとに数え直す
        from scripts.consumption_tax_type_provenance import verified_selectors as type_page
        return type_page(source, root)
    if 'name="consumption-tax-layout"' in source:
        # 新デザイン（scripts/consumption_tax_layout.py）は連動表示を持たない。論点の欄ごとに数え直す照合へ渡す
        try:
            from scripts.consumption_tax_redesign_provenance import verified_selectors as redesign
        except ImportError:
            from consumption_tax_redesign_provenance import verified_selectors as redesign  # type: ignore[no-redef]
        return redesign(source, root)
    if '<!-- TAX_CONNECTED_START -->' not in source:
        return {}
    soup = BeautifulSoup(source, 'html.parser')
    result = {}

    def read(path):
        return json.loads((root / path).read_text())

    def verify(element_id, expected, evidence):
        nodes = soup.select('#' + element_id)
        if len(nodes) != 1 or nodes[0].get_text(types=None) != expected:
            raise ValueError(f'連動表示の数字が元記録と一致しません: {element_id} ← {evidence}')
        result['#' + element_id] = evidence
        return nodes[0]

    cfg = yaml.safe_load((root / 'configs/planet/consumption-tax-cut.yaml').read_text())
    public = read('data/public/themes/consumption-tax-cut.json')
    counts = {i['id']: i['count'] for i in public['issues']}
    for issue in cfg['issues']:
        sc = cfg['sub_issues'].get(issue['key'])
        if not sc:
            continue
        raw = read(sc['file'])
        buckets = raw
        for part in sc['path']:
            buckets = buckets[part]
        records = raw
        for part in sc.get('items_path', sc['path'][:-1] + ['items']):
            records = records[part]
        excluded = raw
        excluded_path = sc.get('excluded_items_path', sc['path'][:-1] + ['excluded_items'])
        try:
            for part in excluded_path:
                excluded = excluded[part]
        except (KeyError, TypeError):
            excluded = []
        actual = Counter(r['bucket'] for r in records)
        if set(actual) - set(buckets) or any(actual[k] != b['count'] for k, b in buckets.items()):
            raise ValueError('再読分類の件数と投稿記録が一致しません: ' + issue['id'])
        items = {k: {'label': b['label'], 'count': actual[k]} for k, b in buckets.items()}
        if excluded:
            items['__excluded__'] = {
                'label': '本文確認で理由分類の対象外とした分',
                'count': len(excluded),
            }
        gap = counts[issue['id']] - len(records) - len(excluded)
        if gap < 0:
            raise ValueError('再読記録が論点の母数を超えています: ' + issue['id'])
        if gap:
            items['__unread__'] = {'label': 'まだ読み直していない分', 'count': gap}
        for bid, item in items.items():
            element_id = f'tax-reason-count-{issue["id"]}-{bid}'
            node = verify(element_id, f'{item["count"]:,}件', sc['file'] + ' / ' + '/'.join(sc['path']) + ' / ' + bid)
            label = node.find_previous_sibling('span')
            if label is None or label.get_text(types=None) != item['label']:
                raise ValueError('再読分類のラベルが元記録と一致しません: ' + element_id)
        evidence = sc['file'] + ' / ' + '/'.join(sc['path'][:-1])
        verify('tax-reason-total-' + issue['id'], f'{counts[issue["id"]]:,}件',
               'data/public/themes/consumption-tax-cut.json / issues / ' + issue['id'])
        verify('tax-reason-reviewed-' + issue['id'], f'{len(records) + len(excluded):,}件', evidence)
        verify('tax-reason-classified-' + issue['id'], f'{len(records):,}件', evidence + ' / items')
        if excluded:
            verify('tax-reason-excluded-' + issue['id'], f'{len(excluded):,}件',
                   evidence + ' / excluded_items')

    path = 'data/verification/consumption-tax-cut-veins.json'
    for item in read(path)['items']:
        sides = ' ／ '.join(s['stance_label'] + ' ' + str(len(s['representative_posts'])) + '件' for s in item['sides'])
        verify('tax-concern-count-' + item['id'], f'確認した投稿例: {sides}。確認日 {item["checked_on"]}', path + ' / ' + item['id'])
    path = 'data/verification/consumption-tax-cut-sunk-continents.json'
    for item in read(path)['items']:
        verify('tax-source-note-' + item['id'], item['sns_note'], path + ' / ' + item['id'])
    return result
