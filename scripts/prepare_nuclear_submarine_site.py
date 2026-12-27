#!/usr/bin/env python3
"""原潜のサイト登録とサイトマップを、公開日未定の非公開候補として準備する。"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
try:
    from .seo.generate_seo_assets import page_entries, sitemap_xml
except ImportError:
    from seo.generate_seo_assets import page_entries, sitemap_xml
ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--modified-date',required=True,help='今回の編集確認日 YYYY-MM-DD（公開日ではありません）')
    a=p.parse_args();out=a.output.resolve();staging=(ROOT/'.staging').resolve()
    if out==staging or not out.is_relative_to(staging):raise SystemExit('.staging配下だけに出力できます')
    out.mkdir(parents=True,exist_ok=True)
    cases=json.loads((ROOT/'configs/site-cases.json').read_text(encoding='utf-8'))
    case=json.loads((ROOT/'configs/release-drafts/nuclear-submarine-case.json').read_text(encoding='utf-8'))
    cases['cases']=[x for x in cases['cases'] if x.get('id')!='nuclear-submarine']+[case]
    seo=json.loads((ROOT/'configs/theme-seo.json').read_text(encoding='utf-8'))
    draft=json.loads((ROOT/'configs/release-drafts/nuclear-submarine-seo.json').read_text(encoding='utf-8'))
    draft['dateModified']=a.modified_date
    seo['themes']=[x for x in seo['themes'] if x.get('id')!='nuclear-submarine']+[draft]
    pages=page_entries(cases,seo,ROOT/'docs')
    (out/'site-cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'theme-seo.json').write_text(json.dumps(seo,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'sitemap.xml').write_text(sitemap_xml('https://sns-reaction-map.jp/',pages),encoding='utf-8')
    print(f'非公開候補 {out} / URL {len(pages)}件 / 公開日は未設定')

if __name__=='__main__':main()
