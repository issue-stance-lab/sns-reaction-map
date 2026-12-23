"""憲法改正論議・型のページ（scripts/constitutional_type_page.py）に出る件数を、公開JSON・再読データ・設定から独立に数え直して照合する。

旧デザインの照合（scripts/constitutional_redesign_provenance.py）は、冒頭の件数欄・論点の欄ごとの立場の帯・主張の欄など、
型の並びでは無くなった部品を見ていた。こちらは型のページにある次の欄を、ページの数字を読まずに元データから数え直して、
1つでも違えば ValueError で止める。消費税減税（scripts/consumption_tax_type_provenance.py）と同じ作り。
- #split … 全体と論点ごとの、立場ごとの件数（公開JSONの論点×立場）。帯の文字・表・帯の読み上げ文
- #top-reasons … 両側の一番多い理由の件数（再読データの明細を、設定の論点で数え直す）
- #issue-{論点} … 理由の件数と立場の内訳（再読データの明細）、理由の説明文
- #check … 主張・重なる心配・資料にしかない話の件数
- 図解（比較表・9条・緊急事態条項・国民投票の詳説）の集計と理由の件数（data-cav-count・data-cav-reason）
意見の推移（前回と今回の2回分）は、公開データに履歴が無いため、ページ内の推移の数字をそれ自身の合計と突き合わせる（#trend）。
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from scripts.constitutional_redesign_provenance import (LEDGER, PLANET, PUBLIC, READING, REREAD, STANCES, _check, _confirmed_numbers,
                                                        _fmt, _norm, _numbers, _strings)
from scripts.consumption_tax_redesign_provenance import _note_parts

ST_ORDER = ("改正推進", "手続き重視", "慎重・反対", "中立")
SHORT = {"改正推進": "推進", "手続き重視": "手続き", "慎重・反対": "慎重・反対", "中立": "中立"}
TOPIC = "constitutional-amendment"


def _stance_text(counts: dict[str, int]) -> str:
    return "、".join(f"{k}{counts.get(k, 0)}件" for k in ST_ORDER)


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    public = json.loads((root / PUBLIC).read_text(encoding="utf-8"))
    raw = json.loads((root / REREAD).read_text(encoding="utf-8"))
    planet = yaml.safe_load((root / PLANET).read_text(encoding="utf-8"))
    reading = json.loads((root / READING).read_text(encoding="utf-8"))
    ledger = json.loads((root / LEDGER).read_text(encoding="utf-8"))
    table = json.loads((root / STANCES).read_text(encoding="utf-8"))["stances"]
    first_view = json.loads((root / "configs/first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
    opinions = int(public["opinion_count"])
    collected = int(public["collected_count"])
    id_of_key = {s["key"]: s["id"] for s in planet["stances"]}
    label_of_id = {s["id"]: s["label"] for s in planet["stances"]}
    _check(set(label_of_id.values()) == set(ST_ORDER), "立場の名前が型のページの想定と違う")
    reread = {label: {"buckets": raw["buckets"][label], "items": [i for i in raw["items"] if i.get("main_issue") == label]}
              for label in (planet.get("sub_issues") or {})}

    def stance_of(item):
        key = table[item["post_key"]]
        return label_of_id[id_of_key.get(key, key)]

    result: dict[str, str] = {}

    # ---- #split：公開JSONの論点×立場から数え直す
    by_issue = {i["id"]: {s["label"]: int(s["count"]) for s in i["stances"]} for i in public["issues"]}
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
    by_href = {}
    for li in rows[1:]:
        a = li.select_one("a[href^='#issue-']")
        _check(a is not None, "分かれ方の行に論点へのリンクが無い")
        by_href[a["href"][len("#issue-"):]] = li
    _check(set(by_href) == set(by_issue), "分かれ方の論点がそろっていない")
    expected_rows = [("全体", opinions, dict(totals), None)] + [(None, counts_of[iid], by_issue[iid], iid) for iid in by_issue]
    for label, n, counts, iid in expected_rows:
        li = rows[0] if iid is None else by_href[iid]
        where = label or iid
        _check(_fmt(n) + "件" in li.select_one(".nm small").get_text(), f"{where} の件数")
        aria = li.select_one(".sbar")["aria-label"]
        _check(aria.endswith("。" + _stance_text(counts)) and f"{n}件" in aria, f"{where} の立場の帯（期待「{_stance_text(counts)}」）")
        flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
        _check(flex == [counts[k] for k in ST_ORDER if counts.get(k)], f"{where} の帯の幅")
        top = max(ST_ORDER, key=lambda k: counts.get(k, 0))
        pct = f"{counts[top] * 100 / n:.1f}%"
        em = li.select_one(".sbar em")
        want = f"{SHORT[top]} {pct}" if counts[top] * 100 / n >= 40 else pct
        _check(em is not None and em.get_text() == want, f"{where} の帯の文字（最多の立場。期待「{want}」）")
    tbl = soup.select_one("div.col table.counts")
    _check(tbl is not None, "件数の表が無い")
    shown = {}
    shown_pct = {}
    for tr in tbl.select("tbody tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        shown[tr.th.get_text(strip=True)] = [int(re.match(r"[\d,]+", c).group().replace(",", "")) for c in cells]
        shown_pct[tr.th.get_text(strip=True)] = [
            float(m.group(1)) if (m := re.search(r"([\d.]+)%", td.get_text(" ", strip=True))) else None for td in tr.select("td")
        ]
    for iid, counts in by_issue.items():
        key = next((i["key"] for i in planet["issues"] if i["id"] == iid), None)
        _check(key in shown, f"表に {iid} の行が無い")
        _check(shown[key] == [counts[s] for s in ST_ORDER] + [counts_of[iid]], f"表の {iid} の行")
    _check(shown["全体"] == [totals[s] for s in ST_ORDER] + [opinions], "表の全体の行")
    # 表の割合（各セルの小さい数字）は、その行の件数に対する割合を数え直す
    pct_rows = {key: next(i["id"] for i in planet["issues"] if i["key"] == key) for key in shown if key != "全体"}
    for key, cells in shown_pct.items():
        total = opinions if key == "全体" else counts_of[pct_rows[key]]
        counts = dict(totals) if key == "全体" else by_issue[pct_rows[key]]
        for k, got in zip(ST_ORDER, cells[:4]):
            want = counts.get(k, 0) * 100 / total
            _check(got is not None and abs(got - want) <= 0.051, f"表の {key} の「{k}」の割合（期待 {want:.1f}%、ページ {got}%）")
    note = split[0].get_text(" ", strip=True).replace(" ", "")
    _check(f"意見{opinions:,}件" in note and f"収集{collected:,}件" in note, "分かれ方の母数の文")
    result["#split"] = f"{PUBLIC} / 論点×立場（立場の合計・論点の件数・帯・表を数え直した）"
    result["div.col table.counts"] = result["#split"]

    # ---- #top-reasons：設定の論点で、両側の一番多い理由
    reasons_cfg = first_view["reasons"]
    labels_of_issue = {i["id"]: i["label"] for i in public["issues"]}
    issue_label = labels_of_issue[f"{TOPIC}-{reasons_cfg['issue']}"]
    rr_issue = reread[issue_label]
    cards = soup.select("#top-reasons article.reason")
    _check(len(cards) == len(reasons_cfg["sides"]), "両側の理由のカードの数")
    for side, card in zip(reasons_cfg["sides"], cards):
        per_reason: Counter = Counter()
        for bid, bucket in rr_issue["buckets"].items():
            if bucket["label"] in reasons_cfg["exclude"] or bucket["label"].startswith("その他"):
                continue
            per_reason[bucket["label"]] += sum(1 for i in rr_issue["items"] if i["bucket"] == bid and stance_of(i) == side["stance"])
        top = max(per_reason.values())
        _check(per_reason.get(side["expect_reason"]) == top, f"{side['tag']} の一番多い理由が設定と違う")
        _check(card.select_one("small").get_text() == f"{side['tag']}の{top:,}件", f"{side['tag']} の理由の件数（期待 {top}）")
        _check(card.select_one("strong").get_text() == side["head"], f"{side['tag']} の理由の見出し")
        _check(card.select_one("a")["href"] == "#issue-" + f"{TOPIC}-{reasons_cfg['issue']}", f"{side['tag']} の理由の行き先")
    _check(f"{counts_of[f'{TOPIC}-{reasons_cfg['issue']}']:,}件" in soup.select_one("#top-reasons > p.note").get_text(), "両側の理由の注記の件数")
    result["#top-reasons"] = f"{REREAD} / {STANCES}（設定の論点の明細から、立場ごとに一番多い理由の件数を数え直した）"

    # ---- 論点の欄
    common = _strings({k: v for k, v in reading.items() if k != "issues"})
    for issue in public["issues"]:
        iid, label, n = issue["id"], issue["label"], int(issue["count"])
        icfg = reading["issues"].get(iid, {})
        panel = soup.find(id="issue-" + iid)
        _check(panel is not None, f"論点 {iid} の欄が無い")
        _check(_fmt(n) + "件" in panel.select_one("summary small").get_text(), f"{iid} の件数")
        shown_text = _norm(panel.get_text())
        allowed = {n, opinions}
        rr = reread.get(label)
        rows_ = {d["data-reason"]: d for d in panel.select("details.rs[data-reason]")}
        if rr:
            _check(len(rows_) == len(rr["buckets"]), f"{iid} の理由の数")
            for bid, bucket in rr["buckets"].items():
                items = [i for i in rr["items"] if i["bucket"] == bid]
                d = rows_.get(bid)
                _check(d is not None, f"{iid} の理由 {bid} の行が無い")
                count = int(d.select_one("summary b").get_text().replace(",", "").replace("件", ""))
                _check(count == len(items) == int(bucket["count"]), f"{iid} の理由 {bid}（期待 {len(items)}）")
                per = Counter(stance_of(i) for i in items)
                breakdown = d.select_one("p.note").get_text(" ", strip=True)
                shown_per = {k: int(m[1].replace(",", "")) for k in ST_ORDER if (m := re.search(re.escape(k) + r"\s*([\d,]+)", breakdown))}
                _check(breakdown.startswith("立場の内訳：") and shown_per == {k: per.get(k, 0) for k in ST_ORDER},
                       f"{iid} の理由 {bid} の立場の内訳（期待 {dict(per)}）")
                _check(sum(per.values()) == count, f"{iid} の理由 {bid} の立場の合計")
                voice = d.select("p")[0].get_text(strip=True)
                expected_voice = icfg.get("reasons", {}).get(bid, {}).get("voice", "")
                _check(bool(expected_voice) and _norm(expected_voice) in _norm(voice), f"{iid} の理由 {bid} の説明文が設定と違う")
                allowed |= {len(items), *per.values()}
        else:
            _check("理由は未公開です" in panel.get_text(), f"{iid} は理由区分が無いのに未公開の表示が無い")
            _check(not rows_, f"{iid} は理由区分が無いのに理由の行がある")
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
        result["#issue-" + iid] = f"{PUBLIC} / {REREAD}（明細の数え直し）/ {STANCES} / {READING}（{iid}）"

    # ---- 資料との照合：主張に当たる投稿数、重なる心配の読んだ投稿数、資料にしかない話の検索記録
    check = soup.select_one("#check")
    _check(check is not None, "資料との照合の欄が無い")
    allowed = {opinions, collected}
    for claim in public["claim_verification"]["claims"]:
        node = check.select_one(f'[data-claim="{claim["id"]}"]')
        _check(node is not None and _fmt(int(claim["matched_post_count"])) + "件" in node.get_text(), f"主張 {claim['id']} の投稿数")
        allowed.add(int(claim["matched_post_count"]))
        allowed |= _confirmed_numbers([claim["claim"], claim["finding"]], _norm(node.get_text()))
    for sunk in public["ocean_layer"]["sunk_continents"]:
        node = check.select_one(f'[data-sunk="{sunk["id"]}"]')
        _check(node is not None, f"資料にしかない話 {sunk['id']} が無い")
        _check(all(_norm(x) in _norm(node.get_text()) for x in _note_parts(sunk["sns_note"])), f"資料にしかない話 {sunk['id']} の検索記録")
        allowed.update({int(sunk["sns_base"]), int(sunk["sns_count"])})
        allowed |= _confirmed_numbers([sunk["sns_note"], sunk["life_impact"], sunk["topic"]], _norm(node.get_text()))
    for vein in public["ocean_layer"].get("veins", []):
        node = check.select_one(f'[data-vein="{vein["id"]}"]')
        _check(node is not None, f"重なる心配 {vein['id']} が無い")
        sides = "・".join(f'{x["stance_label"]}{_fmt(int(x["post_count"]))}件' for x in vein["sides"])
        _check(sides in node.get_text(), f"重なる心配 {vein['id']} の読んだ投稿の数")
        allowed.update(int(x["post_count"]) for x in vein["sides"])
        allowed |= _confirmed_numbers([vein["shared_concern"], vein["diverging_reason"]], _norm(node.get_text()))
    check_text = _norm(check.get_text())
    for c in ledger["checklist"]["items"]:
        allowed |= _confirmed_numbers([c["ask"], c["found"]], check_text)
    for icfg in reading["issues"].values():
        allowed |= _confirmed_numbers(_strings(icfg) + common, check_text)
    extra = set(_numbers(check)) - allowed
    _check(not extra, f"資料との照合の欄に説明できない件数 {sorted(extra)}")
    result["#check"] = f"{PUBLIC} / claim_verification・ocean_layer（主張に当たる投稿数・読んだ投稿の数・検索記録）"

    # ---- 図解（比較表・9条・緊急事態条項・国民投票の詳説）：集計と理由の件数
    prefix = TOPIC + "-"
    by_key = {i["id"].removeprefix(prefix): i for i in public["issues"]}
    bases = {key: int(issue["count"]) for key, issue in by_key.items()}
    bases.update(collected=collected, opinions=opinions, issues=len(by_key), reasons=sum(len(rr["buckets"]) for rr in reread.values()))
    guide_nodes = [n for sel in ("#comparison", "#article9-block", "#emergency-block", "#referendum-block") for n in soup.select(sel)]
    for node in guide_nodes:
        for field in node.select("[data-cav-count]"):
            key = field["data-cav-count"]
            _check(key in bases and field.get_text() == _fmt(bases[key]), f"図解の集計 {key}")
    allowed = set(bases.values())
    for node in soup.select("[data-cav-reason]"):
        key, reason = node["data-cav-reason"].split("/")
        issue = by_key[key]
        rr = reread.get(issue["label"], {"items": [], "buckets": {}})
        if reason not in rr["buckets"]:
            _check(not _numbers(node), f"図解の未掲載理由 {reason}")
            continue
        n = sum(item["bucket"] == reason for item in rr["items"])
        percent = f"{100 * n / bases[key]:.1f}" if bases[key] else "0.0"
        _check(node.p is not None and node.p.get_text() == f"{_fmt(n)}件・この論点の{percent}％", f"図解の理由件数 {reason}")
        allowed.add(n)
        cfg = reading["issues"][issue["id"]].get("reasons", {}).get(reason, {})
        allowed |= _confirmed_numbers(_strings(cfg), _norm(node.get_text()))
    for node in guide_nodes:
        extra = set(_numbers(node)) - allowed
        _check(not extra, f"図解（{node.get('id')}）に説明できない件数 {sorted(extra)}")
    for node in guide_nodes:  # 上で数え直した範囲（比較表と、3つの詳説の折りたたみ）
        result["#" + node["id"]] = f"{PUBLIC} / {REREAD}（明細の数え直し）"

    # ---- 推移：前回と今回の2回分の帯・表・論点の変化を、ページ内の数字の整合で確かめる
    trend = soup.select_one("#trend")
    _check(trend is not None, "推移の欄が無い")
    bars = trend.select("ul.stack.two > li")
    _check(len(bars) == 2, "推移の帯が2回分ではない")
    tstance = trend.select_one("#constitutional-amendment-trend-stance")
    _check(tstance is not None, "推移の立場の表が無い")
    sizes = []
    for li in bars:
        n = int(re.search(r"([\d,]+)件", li.select_one(".nm small").get_text()).group(1).replace(",", ""))
        flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
        _check(abs(sum(flex) - n) <= 1, "推移の帯の件数の合計が各回の意見数と合わない")
        sizes.append(n)
    cap = tstance.select_one("caption").get_text()
    _check(f"前回{sizes[0]}件、今回{sizes[1]}件" in cap, "推移の表の件数が帯と合わない")
    flexes = [[int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))] for li in bars]

    def _cells(table):
        out = {}
        for tr in table.select("tbody tr"):
            out[tr.th.get_text(strip=True)] = [
                (float(re.search(r"([\d.]+)%", td.get_text(" ", strip=True)).group(1)), int(re.search(r"(\d+)件", td.get_text(" ", strip=True)).group(1)))
                for td in tr.select("td")
            ]
        return out

    stance_cells = _cells(tstance)
    _check(len(stance_cells) == 4, "推移の立場の表の行が4つではない")
    for col in (0, 1):
        got = [v[col][1] for v in stance_cells.values()]
        _check(got == flexes[col], f"推移の立場の表の件数が帯と合わない（{col + 1}回目）")
        _check(sum(got) == sizes[col], f"推移の立場の表の合計が各回の意見数と合わない（{col + 1}回目）")
        for name, v in stance_cells.items():
            want = v[col][1] * 100 / sizes[col]
            _check(abs(v[col][0] - want) <= 0.051, f"推移の立場の表の割合（{name}、期待 {want:.1f}%）")
    issue_table = trend.select_one("#constitutional-amendment-trend-issue table, table:not(#constitutional-amendment-trend-stance)")
    _check(issue_table is not None, "推移の論点の表が無い")
    issue_cells = _cells(issue_table)
    for col in (0, 1):
        got = [v[col][1] for v in issue_cells.values()]
        base = sum(got)
        _check(base <= sizes[col], f"推移の論点の表の合計が各回の意見数を超えている（{col + 1}回目）")
        for name, v in issue_cells.items():
            want = v[col][1] * 100 / base
            _check(abs(v[col][0] - want) <= 0.051, f"推移の論点の表の割合（{name}、期待 {want:.1f}%）")
    result["#trend"] = "ページ内の推移の帯・表の件数の整合（各回の意見数と立場の件数の合計）"
    return result
