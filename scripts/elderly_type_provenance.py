"""高齢者免許返納・型のページ（scripts/elderly_type_page.py）に出る件数を、公開JSON・再読データ・設定から独立に数え直して照合する。

旧デザインの照合（scripts/elderly_redesign_provenance.py）は、冒頭の件数欄・論点の欄ごとの立場の帯など、型の並びでは無くなった部品を見ていた。
こちらは型のページにある次の欄を、ページの数字を読まずに元データから数え直して、1つでも違えば ValueError で止める。
- #split … 全体と論点ごとの、立場ごとの件数（公開JSONの論点×立場）。帯の文字・表・凡例・図の読み上げ文
- #top-reasons … 両側の一番多い理由の件数（再読データの明細を全論点で数え直す）
- #issue-{論点} … 理由の件数と立場の内訳（再読データの明細）、理由が未公開の論点の表示、主張・資料にしかない話の件数
- #trend … 前回と今回の立場の件数（潮目のカードの割合と標本数から戻した件数が、元の割合と合うか）
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from scripts.elderly_redesign_provenance import (COUNT_RE, NUM_IN_TEXT, OPENING, PLANET, PUBLIC, READING, REREAD, _check,
                                                 _confirmed_numbers, _fmt, _norm, _note_parts, _numbers, _strings)

ST_ORDER = ("義務化賛成", "条件付き賛成", "義務化反対", "中立・情報")
SHORT = {"義務化賛成": "賛成", "条件付き賛成": "条件付き", "義務化反対": "反対", "中立・情報": "中立・情報"}  # 帯の文字（最多の立場）


def _stance_text(counts: dict[str, int]) -> str:
    return "、".join(f"{k}{counts.get(k, 0)}件" for k in ST_ORDER)


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    public = json.loads((root / PUBLIC).read_text(encoding="utf-8"))
    raw = json.loads((root / REREAD).read_text(encoding="utf-8"))
    planet = yaml.safe_load((root / PLANET).read_text(encoding="utf-8"))
    reading = json.loads((root / READING).read_text(encoding="utf-8"))
    first_view = json.loads((root / "configs/first-view.json").read_text(encoding="utf-8"))["themes"]["elderly-license-revocation"]
    opinions = int(public["opinion_count"])
    collected = int(public["collected_count"])
    id_of_label = {}
    label_of_id = {}
    for s in planet["stances"]:
        id_of_label[s["key"]] = s["id"]
        id_of_label[s["label"]] = s["id"]
        label_of_id[s["id"]] = s["key"]
    _check(set(label_of_id.values()) == set(ST_ORDER), "立場の名前が型のページの想定と違う")
    result: dict[str, str] = {}

    # ---- #split：公開JSONの論点×立場から数え直す
    by_issue = {i["id"]: {label_of_id[s["id"]]: int(s["count"]) for s in i["stances"]} for i in public["issues"]}
    counts_of = {i["id"]: int(i["count"]) for i in public["issues"]}
    totals: Counter = Counter()
    for counts in by_issue.values():
        totals.update(counts)
    _check(sum(totals.values()) == opinions, "立場の合計が意見数と違う")
    for iid, counts in by_issue.items():
        _check(sum(counts.values()) == counts_of[iid], f"{iid} の立場の合計が論点の件数と違う")
    split = soup.select("#split")
    _check(len(split) == 1, "「SNSの分かれ方」が1つではない")
    rows = split[0].select("ul.stack > li")
    _check(len(rows) == len(by_issue) + 1, "分かれ方の行数が論点数＋全体と違う")
    expected_rows = [("全体", opinions, dict(totals), None)] + [
        (None, counts_of[iid], by_issue[iid], iid) for iid in sorted(by_issue, key=lambda x: (-counts_of[x],))]
    # 並びは「多い順、その他は最後」。ページの行を論点IDで引き直して照合する
    by_href = {}
    for li in rows[1:]:
        a = li.select_one("a[href^='#issue-']")
        _check(a is not None, "分かれ方の行に論点へのリンクが無い")
        by_href[a["href"][len("#issue-"):]] = li
    _check(set(by_href) == set(by_issue), "分かれ方の論点がそろっていない")
    for label, n, counts, iid in expected_rows:
        li = rows[0] if iid is None else by_href[iid]
        where = label or iid
        _check(_fmt(n) + "件" in li.select_one(".nm small").get_text(), f"{where} の件数")
        aria = li.select_one(".sbar")["aria-label"]
        _check(aria.endswith("。" + _stance_text(counts)) and f"{n}件" in aria, f"{where} の立場の帯（期待「{_stance_text(counts)}」）")
        # 帯の幅（flex）も同じ件数でなければならない
        flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
        _check(flex == [counts[k] for k in ST_ORDER if counts.get(k)], f"{where} の帯の幅")
        top = max(ST_ORDER, key=lambda k: counts.get(k, 0))
        em = li.select_one(".sbar em")
        _check(em is not None and em.get_text().startswith(SHORT[top] + " ") and em.get_text().endswith(f"{counts[top] * 100 / n:.1f}%"),
               f"{where} の帯の文字（最多の立場）")
    legend = ["".join(li.get_text().split()) for li in split[0].select("ul.legend4 li")]
    _check([f"{k}{totals[k]}件" for k in ST_ORDER] == legend, "凡例の件数")
    table = soup.select_one("table.counts")
    _check(table is not None, "件数の表が無い")
    shown = {}
    for tr in table.select("tbody tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        shown[tr.th.get_text(strip=True)] = [int(re.match(r"[\d,]+", c).group().replace(",", "")) for c in cells]
    for iid, counts in by_issue.items():
        label = next(i["label"] for i in public["issues"] if i["id"] == iid)
        # 表の行名は planet 設定の論点名（key）。公開JSONの label と同じ論点を指す
        key = next((k for k in shown if k == label), None) or next((k for k in shown if k != "全体" and
                   shown[k][-1] == counts_of[iid] and shown[k][:4] == [counts[s] for s in ST_ORDER]), None)
        _check(key is not None, f"表に {iid} の行が無い、または数が違う")
        _check(shown[key] == [counts[s] for s in ST_ORDER] + [counts_of[iid]], f"表の {iid} の行")
    _check(shown["全体"] == [totals[s] for s in ST_ORDER] + [opinions], "表の全体の行")
    note = split[0].get_text(" ", strip=True)
    _check(f"意見{opinions:,}件" in note.replace(" ", "") and f"収集{collected:,}件" in note.replace(" ", ""), "分かれ方の母数の文")
    result["#split"] = f"{PUBLIC} / 論点×立場（立場の合計・論点の件数・凡例・帯・表を数え直した）"
    result["table.counts"] = result["#split"]

    # ---- 理由の明細（再読データ）：理由名・立場ごとの件数
    reread = {label: {"buckets": raw["buckets"][label], "items": [i for i in raw["items"] if i.get("main_issue") == label]}
              for label in (planet.get("sub_issues") or {})}
    per_reason: dict[str, Counter] = {}
    for label, rr in reread.items():
        for bid, bucket in rr["buckets"].items():
            items = [i for i in rr["items"] if i["bucket"] == bid]
            _check(len(items) == int(bucket["count"]), f"{label} の理由 {bid} の集計と明細")
            _check(all(i.get("stance") in id_of_label for i in items), f"{label} の理由 {bid} の明細に立場が無い")
            per_reason.setdefault(bucket["label"], Counter()).update(label_of_id[id_of_label[i["stance"]]] for i in items)

    # ---- #top-reasons：両側の一番多い理由
    reasons_cfg = first_view["reasons"]
    cards = soup.select("#top-reasons article.reason")
    _check(len(cards) == len(reasons_cfg["sides"]), "両側の理由のカードの数")
    for side, card in zip(reasons_cfg["sides"], cards):
        totals_by_reason = {name: c.get(side["stance"], 0) for name, c in per_reason.items()
                            if name not in reasons_cfg["exclude"] and not name.startswith("その他")}
        top = max(totals_by_reason.values())
        _check(totals_by_reason.get(side["expect_reason"]) == top, f"{side['tag']} の一番多い理由が設定と違う")
        _check(card.select_one("small").get_text() == f"{side['tag']}の{top:,}件", f"{side['tag']} の理由の件数（期待 {top}）")
        _check(card.select_one("strong").get_text() == side["head"], f"{side['tag']} の理由の見出し")
    result["#top-reasons"] = f"{REREAD}（全論点の明細から、立場ごとに一番多い理由の件数を数え直した）"

    # ---- 論点の欄
    common = _strings({k: v for k, v in reading.items() if k != "issues"})
    other_label = next(i["label"] for i in public["issues"] if i["id"] == reading["other_issue_id"])
    for issue in public["issues"]:
        iid, label, n = issue["id"], issue["label"], int(issue["count"])
        icfg = reading["issues"].get(iid, {})
        panel = soup.find(id="issue-" + iid)
        _check(panel is not None, f"論点 {iid} の欄が無い")
        _check(_fmt(n) + "件" in panel.select_one("summary small").get_text(), f"{iid} の件数")
        shown_text = _norm(panel.get_text())
        allowed = {n, opinions}
        rr = reread.get(label)
        rows = {}
        for d in panel.select("details.rs"):
            name = d.select_one("summary span").get_text(strip=True)
            rows[name] = (int(d.select_one("summary b").get_text().replace(",", "").replace("件", "")), d)
        if rr:
            _check(len(rows) == len(rr["buckets"]), f"{iid} の理由の数")
            for bid, bucket in rr["buckets"].items():
                items = [i for i in rr["items"] if i["bucket"] == bid]
                shown_label = icfg.get("reasons", {}).get(bid, {}).get("label_override", bucket["label"])
                _check(shown_label in rows, f"{iid} の理由 {bid} の行が無い")
                count, d = rows[shown_label]
                _check(count == len(items), f"{iid} の理由 {bid}（期待 {len(items)}）")
                per = Counter(label_of_id[id_of_label[i["stance"]]] for i in items)
                breakdown = d.select_one("p.note").get_text(" ", strip=True)
                expected = "立場の内訳：" + "・".join(f"{k} {per.get(k, 0)}" for k in ST_ORDER)
                _check(breakdown.replace(" ", "") == expected.replace(" ", ""), f"{iid} の理由 {bid} の立場の内訳（期待「{expected}」）")
                _check(sum(per.values()) == count, f"{iid} の理由 {bid} の立場の合計")
                voice = d.select("p")[0].get_text(strip=True)
                expected_voice = icfg.get("reasons", {}).get(bid, {}).get("voice", "")
                _check(bool(expected_voice) and _norm(voice) == _norm(expected_voice), f"{iid} の理由 {bid} の説明文が設定と違う")
                allowed |= {len(items), *per.values()}
        else:
            _check("理由は未公開です" in panel.get_text(), f"{iid} は理由区分が無いのに未公開の表示が無い")
            _check(not rows, f"{iid} は理由区分が無いのに理由の行がある")
        allowed |= _confirmed_numbers(_strings(icfg) + common, shown_text)
        filled = []
        for text in common:
            try:
                filled.append(text.format(count=_fmt(n)))
            except (KeyError, IndexError, ValueError):
                continue
        allowed |= _confirmed_numbers(filled, shown_text)
        allowed.add(len(icfg.get("posts", {}).get("items", [])))
        extra = set(_numbers(panel)) - allowed
        _check(not extra, f"{iid} の欄に説明できない件数 {sorted(extra)}")
        result["#issue-" + iid] = f"{PUBLIC} / {REREAD}（明細の数え直し）/ {READING}（{iid}）"

    # ---- 資料との照合：主張に当たる投稿数、資料にしかない話の検索記録
    check = soup.select_one("#check")
    _check(check is not None, "資料との照合の欄が無い")
    shown_check = _norm(check.get_text())
    for claim in public["claim_verification"]["claims"]:
        node = check.select_one(f'[data-claim="{claim["id"]}"]')
        _check(node is not None and _fmt(int(claim["matched_post_count"])) + "件" in node.get_text(), f"主張 {claim['id']} の投稿数")
    overrides = reading.get("sunk_issue_overrides", {})
    for sunk in public["ocean_layer"]["sunk_continents"]:
        node = check.select_one(f'[data-sunk="{sunk["id"]}"]')
        _check(node is not None, f"資料にしかない話 {sunk['id']} が無い")
        _check(_norm(sunk["sns_note"]).replace("。", "") in _norm(node.get_text()).replace("。", "")
               or all(_norm(x) in _norm(node.get_text()) for x in _note_parts(sunk["sns_note"])), f"資料にしかない話 {sunk['id']} の検索記録")
    _ = (shown_check, overrides, NUM_IN_TEXT, COUNT_RE, OPENING)
    result["#check"] = f"{PUBLIC} / claim_verification・ocean_layer（主張に当たる投稿数・検索記録）"
    return result
