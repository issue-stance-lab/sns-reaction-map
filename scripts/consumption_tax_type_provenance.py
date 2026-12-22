"""消費税減税・型のページ（scripts/consumption_tax_type_page.py）に出る件数を、公開JSON・再読データ・設定から独立に数え直して照合する。

旧デザインの照合（scripts/consumption_tax_redesign_provenance.py）は、冒頭の件数欄・論点の欄ごとの立場の帯・主張の欄など、
型の並びでは無くなった部品を見ていた。こちらは型のページにある次の欄を、ページの数字を読まずに元データから数え直して、
1つでも違えば ValueError で止める。
- #split … 全体と論点ごとの、立場ごとの件数（公開JSONの論点×立場）。帯の文字・表・凡例・図の読み上げ文
- #top-reasons … 両側の一番多い理由の件数（再読データの明細を、設定の論点で数え直す）
- #issue-{論点} … 理由の件数と立場の内訳（再読データの明細）、理由が未公開の論点の表示、除いた明細の件数
- #check … 主張・重なる心配・資料にしかない話の件数
- #tax-vote-comparison … 投票後の比較（旧デザインと同じ照合を、そのまま使う）
意見の推移は private_verified_selectors が非公開正典（social-samples/）から数え直す（公開CIでは呼ばない）。
"""
from __future__ import annotations

import datetime as dt
import json
import re
from collections import Counter
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from scripts.consumption_tax_redesign_provenance import (PLANET, PUBLIC, READING, REREAD, STANCES, _check, _confirmed_numbers,
                                                         _fmt, _norm, _note_parts, _numbers, _reread, _strings,
                                                         _vote_comparison)

ST_ORDER = ("減税推進", "条件付き賛成・政府案に不満", "減税反対・慎重", "中立・情報")
SHORT = {"減税推進": "推進", "条件付き賛成・政府案に不満": "条件付き", "減税反対・慎重": "反対・慎重", "中立・情報": "中立・情報"}
TOPIC = "consumption-tax-cut"


def _stance_text(counts: dict[str, int]) -> str:
    return "、".join(f"{k}{counts.get(k, 0)}件" for k in ST_ORDER)


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    public = json.loads((root / PUBLIC).read_text(encoding="utf-8"))
    planet = yaml.safe_load((root / PLANET).read_text(encoding="utf-8"))
    reading = json.loads((root / READING).read_text(encoding="utf-8"))
    table = json.loads((root / STANCES).read_text(encoding="utf-8"))["stances"]
    first_view = json.loads((root / "configs/first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
    opinions = int(public["opinion_count"])
    collected = int(public["collected_count"])
    id_of_label, label_of_id, planet_label = {}, {}, {}
    for s in planet["stances"]:
        id_of_label[s["key"]] = s["id"]
        id_of_label[s["label"]] = s["id"]
        label_of_id[s["id"]] = s["key"]
        planet_label[s["key"]] = s["label"]
    _check(set(label_of_id.values()) == set(ST_ORDER), "立場の名前が型のページの想定と違う")
    result: dict[str, str] = {}

    # ---- 投票後の比較（旧デザインと同じ照合）
    reread = _reread(root, planet, table)
    if soup.select_one("#tax-vote-comparison, #tax-vote-templates") is not None:
        result.update(_vote_comparison(soup, root, public, reread, id_of_label))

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
    for tr in tbl.select("tbody tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        shown[tr.th.get_text(strip=True)] = [int(re.match(r"[\d,]+", c).group().replace(",", "")) for c in cells]
    for iid, counts in by_issue.items():
        key = next((i["key"] for i in planet["issues"] if i["id"] == iid), None)
        _check(key in shown, f"表に {iid} の行が無い")
        _check(shown[key] == [counts[s] for s in ST_ORDER] + [counts_of[iid]], f"表の {iid} の行")
    _check(shown["全体"] == [totals[s] for s in ST_ORDER] + [opinions], "表の全体の行")
    note = split[0].get_text(" ", strip=True).replace(" ", "")
    _check(f"意見{opinions:,}件" in note and f"収集{collected:,}件" in note, "分かれ方の母数の文")
    result["#split"] = f"{PUBLIC} / 論点×立場（立場の合計・論点の件数・帯・表を数え直した）"
    result["div.col table.counts"] = result["#split"]

    # ---- 理由の明細（再読データ）：論点・理由名・立場ごとの件数
    labels_of_issue = {i["id"]: i["label"] for i in public["issues"]}

    def stance_of(row):
        return label_of_id[id_of_label[row["stance"]]]

    # ---- #top-reasons：設定の論点で、両側の一番多い理由
    reasons_cfg = first_view["reasons"]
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
        rows_ = {}
        for d in panel.select("details.rs"):
            name = d.select_one("summary span").get_text(strip=True)
            rows_[name] = (int(d.select_one("summary b").get_text().replace(",", "").replace("件", "")), d)
        if rr:
            _check(len(rows_) == len(rr["buckets"]), f"{iid} の理由の数")
            for bid, bucket in rr["buckets"].items():
                items = [i for i in rr["items"] if i["bucket"] == bid]
                shown_label = icfg.get("reasons", {}).get(bid, {}).get("label_override", bucket["label"])
                _check(shown_label in rows_, f"{iid} の理由 {bid} の行が無い")
                count, d = rows_[shown_label]
                _check(count == len(items) == int(bucket["count"]), f"{iid} の理由 {bid}（期待 {len(items)}）")
                _check(all(i.get("stance") in id_of_label for i in items), f"{iid} の理由 {bid} の明細に立場が無い")
                per = Counter(stance_of(i) for i in items)
                breakdown = d.select_one("p.note").get_text(" ", strip=True)
                expected = "立場の内訳：" + "・".join(f"{planet_label[k]}{per.get(k, 0)}" for k in ST_ORDER)
                _check(breakdown.replace(" ", "") == expected.replace(" ", ""), f"{iid} の理由 {bid} の立場の内訳（期待「{expected}」）")
                _check(sum(per.values()) == count, f"{iid} の理由 {bid} の立場の合計")
                voice = d.select("p")[0].get_text(strip=True)
                expected_voice = icfg.get("reasons", {}).get(bid, {}).get("voice", "")
                _check(bool(expected_voice) and _norm(expected_voice) in _norm(voice), f"{iid} の理由 {bid} の説明文が設定と違う")
                allowed |= {len(items), *per.values()}
            _check(sum(int(b["count"]) for b in rr["buckets"].values()) + len(rr["excluded"]) == n,
                   f"{iid} の理由区分の合計と除いた明細が論点の件数と違う")
            if rr["excluded"]:
                node = panel.select_one("[data-excluded]")
                _check(node is not None and node["data-excluded"] == str(len(rr["excluded"]))
                       and _fmt(len(rr["excluded"])) + "件" in node.get_text(), f"{iid} の除いた明細の件数")
                allowed.add(len(rr["excluded"]))
        else:
            _check("理由は未公開です" in panel.get_text(), f"{iid} は理由区分が無いのに未公開の表示が無い")
            _check(not rows_, f"{iid} は理由区分が無いのに理由の行がある")
        allowed |= _confirmed_numbers(_strings(icfg) + common, shown_text)
        allowed.add(len(icfg.get("posts", {}).get("items", [])))
        extra = set(_numbers(panel)) - allowed
        _check(not extra, f"{iid} の欄に説明できない件数 {sorted(extra)}")
        result["#issue-" + iid] = f"{PUBLIC} / {REREAD}（明細の数え直し）/ {STANCES} / {READING}（{iid}）"

    # ---- 資料との照合：主張に当たる投稿数、重なる心配の読んだ投稿数、資料にしかない話の検索記録
    check = soup.select_one("#check")
    _check(check is not None, "資料との照合の欄が無い")
    for claim in public["claim_verification"]["claims"]:
        node = check.select_one(f'[data-claim="{claim["id"]}"]')
        _check(node is not None and _fmt(int(claim["matched_post_count"])) + "件" in node.get_text(), f"主張 {claim['id']} の投稿数")
    overrides = reading.get("sunk_issue_overrides", {})
    for sunk in public["ocean_layer"]["sunk_continents"]:
        node = check.select_one(f'[data-sunk="{sunk["id"]}"]')
        _check(node is not None, f"資料にしかない話 {sunk['id']} が無い")
        _check(all(_norm(x) in _norm(node.get_text()) for x in _note_parts(sunk["sns_note"])), f"資料にしかない話 {sunk['id']} の検索記録")
    _ = overrides
    for vein in public["ocean_layer"].get("veins", []):
        node = check.select_one(f'[data-vein="{vein["id"]}"]')
        _check(node is not None, f"重なる心配 {vein['id']} が無い")
        sides = "・".join(f'{x["stance_label"]}{_fmt(int(x["post_count"]))}件' for x in vein["sides"])
        _check(sides in node.get_text(), f"重なる心配 {vein['id']} の読んだ投稿の数")
    result["#check"] = f"{PUBLIC} / claim_verification・ocean_layer（主張に当たる投稿数・読んだ投稿の数・検索記録）"
    return result


def private_verified_selectors(source: str, root: Path, *, sample_file: Path | None = None) -> dict[str, str]:
    """推移の節（#trend と、折りたたみの中の3つの表）を、非公開正典の数え直しと照合する。非公開正典を読むので、公開CIでは呼ばない。"""
    from scripts import trend_count_provenance as tcp

    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    spec = tcp.SPECS[TOPIC]
    labels = tcp._labels(TOPIC)
    result: dict[str, str] = {}
    trend = soup.select_one("#trend")
    _check(trend is not None, "推移の欄が無い")
    for kind, field in (("stance", "stance"), ("issue", "main_issue")):
        panel_id = f"{TOPIC}-trend-panel-{kind}"
        panel = soup.select_one("#" + panel_id)
        _check(panel is not None, f"推移の表（{kind}）が無い")
        actual = tcp._trend_rounds(TOPIC, root, field, labels[kind], kind, sample_file)
        dates = sorted(actual)
        rows = panel.select("tbody tr")
        _check([r.get("id") for r in rows] == [f"{panel_id}-row-{d}" for d in dates], f"推移の表の収集回が正典と一致しません: {kind}")
        for row, day in zip(rows, dates):
            n, shares, counts = actual[day]
            if kind == "issue":
                expected = f"{int(day[5:7])}月{int(day[8:])}日{n}件" + "".join(f"{s:.1f}%（{c}件）" for s, c in zip(shares, counts))
                _check(row.get_text(types=None) == expected, f"推移の表の数字が正典の数え直しと一致しません: {row.get('id')}")
            else:  # 立場の表は、見やすく「割合＋件数」を2段にしてある
                cells = [td.get_text(types=None) for td in row.select("td")]
                _check(row.th.get_text() == f"{int(day[5:7])}月{int(day[8:])}日" and cells[0] == str(n)
                       and cells[1:] == [f"{s:.1f}%{c}件" for s, c in zip(shares, counts)], f"推移の表の数字が正典の数え直しと一致しません: {row.get('id')}")
            result["#" + row["id"]] = f"THEMES.yaml の sample_file を日本時間の収集日で数え直した{kind}別の件数と割合"
        tcp._check_previous_sentence(soup, panel_id, kind, labels[kind], dates, actual)
        ns = [actual[d][0] for d in dates]
        span = soup.select("#" + panel_id + "-n-range")
        _check(len(span) == 1 and span[0].get_text(types=None) == f"{min(ns)}〜{max(ns)}件", f"推移の「各回の意見の件数」が正典と一致しません: {kind}")
        result["#" + panel_id + "-n-range"] = "同じ数え直しの最小〜最大"
        if kind == "stance":  # 出来事の一覧は、立場の表の欄にだけ置いてある
            first, last = dates[0], dates[-1]
            expected_events = [(d, i, t) for d, i, t in tcp._config_events(root, spec["events_file"]) if first <= d <= last]
            items = panel.select("li.trend-event")
            _check([li.get("id") for li in items] == [f"{panel_id}-event-{i}" for _, i, _ in expected_events], f"推移の出来事が年表と一致しません: {kind}")
            for li, (d, i, title) in zip(items, expected_events):
                head = li.select_one(".trend-event-head")
                _check(head is not None and head.get_text(types=None) == f"{int(d[5:7])}月{int(d[8:])}日 {title}", f"推移の出来事の日付・題名が年表と一致しません: {li.get('id')}")
                result["#" + li["id"]] = f"{spec['events_file']} の年表（{i}）"
        if kind == "stance":
            # 帯（前回と今回の2回分）：最後の2回の件数
            bars = trend.select("ul.stack.two > li")
            _check(len(bars) == 2, "推移の帯が2回分ではない")
            for li, day in zip(bars, dates[-2:]):
                n, _shares, counts = actual[day]
                flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
                _check(flex == [c for c in counts if c] and li.select_one(".nm").get_text() == f"{int(day[5:7])}月{int(day[8:])}日{n}件",
                       f"推移の帯が正典の最後の2回と一致しません: {day}")
            result["#trend ul.stack.two"] = "同じ数え直しの最後の2回（意見の件数と立場ごとの件数）"
            lead_note = trend.select_one(":scope > p.note")
            lo, hi = min(ns), max(ns)
            _check(lead_note is not None and f"{lo}〜{hi}件" in lead_note.get_text(), "推移の注記の件数の幅")
            result["#trend > p.note"] = "同じ数え直しの最小〜最大"
    # 「反対・慎重の理由」の表：注目する立場の投稿が主に語る論点
    panel_id = f"{TOPIC}-trend-panel-reason"
    _check(soup.select_one("#" + panel_id) is not None, "「反対・慎重の理由」の表がありません")
    recount = tcp._reason_recount(TOPIC, root, labels["issue"], spec["focus_stance"], sample_file)
    rows = soup.select(f"#{panel_id} tbody tr")
    _check(len(rows) == len(recount["rows"]), "「反対・慎重の理由」の表の行数が正典と一致しません")
    for index, (row, expected_text) in enumerate(zip(rows, recount["rows"])):
        _check(row.get("id") == f"{panel_id}-row-{index}" and row.get_text(types=None) == expected_text,
               f"「反対・慎重の理由」の表の数字が正典の数え直しと一致しません: {row.get('id')}")
        result["#" + row["id"]] = f"THEMES.yaml の sample_file で「{spec['focus_stance']}」の投稿を論点別に数え直した件数・割合・回ごとの幅"
    for suffix, expected_text in (("total", recount["total"]), ("n-range-lead", recount["spread"]), ("n-range-note", recount["spread"])):
        found = soup.select(f"#{panel_id}-{suffix}")
        _check(len(found) == 1 and found[0].get_text(types=None) == expected_text, f"「反対・慎重の理由」の件数（{suffix}）が正典と一致しません: {expected_text}")
        result[f"#{panel_id}-{suffix}"] = "同じ数え直し"
    _ = dt
    return result
