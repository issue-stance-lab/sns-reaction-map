#!/usr/bin/env python3
"""テーマページの「集計で分かったこと」（#findings）の件数を、公開JSONから作り直して照合する。

欄の件数は「論点×立場」の組み合わせで、数字の出所の検査（verify_number_provenance.py）の
一般の照合では確かめられない。許可リストには入れず、configs/{テーマ}-findings.md と公開JSONから
欄を作り直し、ページの欄と一致したときだけ確認済みの範囲にする。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]


def verified_selectors(source: str, root: Path, theme: str) -> dict[str, str]:
    nodes = BeautifulSoup(source, "html.parser").select("#findings")
    if not nodes:
        return {}
    path = Path(root) / "configs" / f"{theme}-findings.md"
    if len(nodes) != 1 or not path.is_file():
        raise ValueError(f"{theme}: #findings が複数あるか、元の原稿がありません")
    body = path.read_text(encoding="utf-8").split("---\n", 2)[2]
    if re.search(r"[0-9０-９][0-9０-９,]*\s*(件|%|％)", re.sub(r"\{\{[^}]*\}\}", "", body)):
        raise ValueError(f"{path.name}: 件数と割合は手で書かず、差し込みで書く")
    from scripts.build_articles import theme_section

    public = json.loads((Path(root) / "data/public/themes" / f"{theme}.json").read_text(encoding="utf-8"))
    expected = BeautifulSoup(theme_section(path, public, "findings"), "html.parser").select_one("#findings")
    if str(nodes[0]) != str(expected):
        raise ValueError(f"{theme}: #findings の内容が、公開JSONから作り直した結果と一致しません")
    return {"#findings": "公開JSONから欄を作り直して一致を確認した件数"}
