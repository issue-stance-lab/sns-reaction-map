"""生成AIと著作権・型のページ（scripts/ai_copyright_type_page.py）に出る件数を、公開JSON・再読データ・設定から独立に数え直して照合する。

旧デザインの照合（scripts/ai_copyright_redesign_provenance.py）は、冒頭の件数欄・論点の欄ごとの立場の帯・主張の欄など、
型の並びでは無くなった部品を見ていた。こちらは型のページにある次の欄を、ページの数字を読まずに元データから数え直して、
1つでも違えば ValueError で止める。憲法改正（scripts/constitutional_type_provenance.py）・消費税減税と同じ作り。
- #split … 全体と論点ごとの、立場ごとの件数（公開JSONの論点×立場）。帯の文字・表・表の割合・帯の読み上げ文
- #top-reasons … 両側の一番多い理由の件数（再読データの明細を、設定の論点で数え直す）
- #issue-{論点} … 理由の件数と立場の内訳（再読データの明細）、理由の説明文
- #check … 主張・重なる心配・資料にしかない話の件数
意見の推移（15回分の表と、前回と今回の2回分の帯）は、公開データに履歴が無いので、ここではページ内の数字の整合
（帯と表の件数・割合・合計）を確かめる（#trend）。正典（social-samples/）からの数え直しは private_verified_selectors が行う。
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from scripts.ai_copyright_redesign_provenance import (LEDGER, PLANET, PUBLIC, READING, REREAD, _check, _confirmed_numbers, _fmt,
                                                      _norm, _numbers, _strings)
from scripts.consumption_tax_redesign_provenance import _note_parts

ST_ORDER = ("推進・活用支持", "規制・制限強化支持", "中立・情報")
SHORT = {"推進・活用支持": "推進", "規制・制限強化支持": "規制", "中立・情報": "中立"}
TOPIC = "ai-copyright"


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
    first_view = json.loads((root / "configs/first-view.json").read_text(encoding="utf-8"))["themes"][TOPIC]
    opinions = int(public["opinion_count"])
    collected = int(public["collected_count"])
    id_of_key = {s["key"]: s["id"] for s in planet["stances"]}
    label_of_id = {s["id"]: s["label"] for s in planet["stances"]}
    _check(set(label_of_id.values()) == set(ST_ORDER), "立場の名前が型のページの想定と違う")
    reread = {label: raw[sub["path"][0]] for label, sub in (planet.get("sub_issues") or {}).items()}

    def stance_of(item):
        return label_of_id[id_of_key.get(item["stance"], item["stance"])]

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
        for k, got in zip(ST_ORDER, cells[:3]):
            want = counts.get(k, 0) * 100 / total
            _check(got is not None and abs(got - want) <= 0.051, f"表の {key} の「{k}」の割合（期待 {want:.1f}%、ページ {got}%）")
    note = split[0].get_text(" ", strip=True).replace(" ", "")
    _check(f"意見{opinions:,}件" in note and f"収集{collected:,}件" in note, "分かれ方の母数の文")
    result["#split"] = f"{PUBLIC} / 論点×立場（立場の合計・論点の件数・帯・表を数え直した）"
    result["div.col table.counts"] = result["#split"]

    # ---- #top-reasons：設定の論点で、両側の一番多い理由
    reasons_cfg = first_view["reasons"]
    issue_id = f"{TOPIC}-{reasons_cfg['issue']}"
    labels_of_issue = {i["id"]: i["label"] for i in public["issues"]}
    rr_issue = reread[labels_of_issue[issue_id]]
    cards = soup.select("#top-reasons article.reason")
    _check(len(cards) == len(reasons_cfg["sides"]), "両側の理由のカードの数")
    for side, card in zip(reasons_cfg["sides"], cards):
        per_reason: Counter = Counter()
        shown_names = reading["issues"].get(issue_id, {}).get("reasons", {})
        for bid, bucket in rr_issue["buckets"].items():
            name = shown_names.get(bid, {}).get("label_override") or bucket["label"]  # 画面に出る理由の名前（設定で言い換えてあることがある）
            if name in reasons_cfg["exclude"] or name.startswith("その他"):
                continue
            per_reason[name] += sum(1 for i in rr_issue["items"] if i["bucket"] == bid and stance_of(i) == side["stance"])
        top = max(per_reason.values())
        _check(per_reason.get(side["expect_reason"]) == top, f"{side['tag']} の一番多い理由が設定と違う")
        _check(card.select_one("small").get_text() == f"{side['tag']}の{top:,}件", f"{side['tag']} の理由の件数（期待 {top}）")
        _check(card.select_one("strong").get_text() == side["head"], f"{side['tag']} の理由の見出し")
        _check(card.select_one("a")["href"] == "#issue-" + issue_id, f"{side['tag']} の理由の行き先")
    _check(f"{counts_of[issue_id]:,}件" in soup.select_one("#top-reasons > p.note").get_text(), "両側の理由の注記の件数")
    result["#top-reasons"] = f"{REREAD} / {PLANET}（設定の論点の明細から、立場ごとに一番多い理由の件数を数え直した）"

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
        result["#issue-" + iid] = f"{PUBLIC} / {REREAD}（明細の数え直し）/ {READING}（{iid}）"

    # ---- 資料との照合：主張に当たる投稿数、重なる心配の読んだ投稿数、資料にしかない話の検索記録
    check = soup.select_one("#check")
    _check(check is not None, "資料との照合の欄が無い")
    allowed = {opinions, collected, len(public["claim_verification"]["claims"])}  # 見出しの下の「主張◯件を確かめました」
    for claim in public["claim_verification"]["claims"]:
        node = check.select_one(f'[data-claim="{claim["id"]}"]')
        _check(node is not None and _fmt(int(claim["matched_post_count"])) + "件" in node.get_text(), f"主張 {claim['id']} の投稿数")
        allowed.add(int(claim["matched_post_count"]))
        allowed |= _confirmed_numbers([claim["claim"], claim["finding"], claim.get("source_summary", "")], _norm(node.get_text()))
    for sunk in public["ocean_layer"]["sunk_continents"]:
        node = check.select_one(f'[data-sunk="{sunk["id"]}"]')
        _check(node is not None, f"資料にしかない話 {sunk['id']} が無い")
        _check(all(_norm(x) in _norm(node.get_text()) for x in _note_parts(sunk["sns_note"])), f"資料にしかない話 {sunk['id']} の検索記録")
        allowed.update({int(sunk["sns_base"]), int(sunk["sns_count"])})
        allowed |= _confirmed_numbers([*_note_parts(sunk["sns_note"]), sunk["life_impact"], sunk["topic"]], _norm(node.get_text()))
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

    # ---- 推移：前回と今回の2回分の帯と、全回の表・論点の表を、ページ内の数字の整合で確かめる
    trend = soup.select_one("#trend")
    _check(trend is not None, "推移の欄が無い")
    bars = trend.select("ul.stack.two > li")
    _check(len(bars) == 2, "推移の帯が2回分ではない")
    stance_panel = trend.select_one("#ai-copyright-trend-panel-stance")
    issue_panel = trend.select_one("#ai-copyright-trend-panel-issue")
    _check(stance_panel is not None and issue_panel is not None, "推移の表（立場・論点）が無い")

    def table_rows(panel, kind):
        out = []
        for tr in panel.select("tbody tr"):
            cells = tr.select("td")
            n = int(re.search(r"([\d,]+)", cells[0].get_text(" ", strip=True)).group(1).replace(",", ""))
            vals = []
            for td in cells[1:]:
                t = td.get_text(" ", strip=True)
                vals.append((float(re.search(r"([\d.]+)%", t).group(1)), int(re.search(r"(\d+)件", t).group(1))))
            out.append((tr.th.get_text(strip=True), n, vals))
        _check(len(out) >= 2, f"推移の表（{kind}）の収集回が2回未満")
        return out

    stance_rows = table_rows(stance_panel, "立場")
    issue_rows = table_rows(issue_panel, "論点")
    for kind, rws in (("立場", stance_rows), ("論点", issue_rows)):
        for day, n, vals in rws:
            _check(sum(c for _, c in vals) == n, f"推移の表（{kind}）{day} の件数の合計が意見数と合わない")
            for pct, c in vals:
                _check(abs(pct - c * 100 / n) <= 0.051, f"推移の表（{kind}）{day} の割合（期待 {c * 100 / n:.1f}%）")
    _check(len(stance_rows) == len(issue_rows) and [r[0] for r in stance_rows] == [r[0] for r in issue_rows], "推移の2つの表の収集回がそろわない")
    for li, (day, n, vals) in zip(bars, stance_rows[-2:]):
        flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
        _check(flex == [c for _, c in vals if c] and li.select_one(".nm").get_text() == f"{day}{n}件", f"推移の帯が表の最後の2回と合わない: {day}")
    for kind, panel, rws in (("stance", stance_panel, stance_rows), ("issue", issue_panel, issue_rows)):
        ns = [r[1] for r in rws]
        span = soup.select(f"#ai-copyright-trend-panel-{kind}-n-range")
        _check(len(span) == 1 and span[0].get_text() == f"{min(ns)}〜{max(ns)}件", f"推移の「各回の意見の件数」の幅（{kind}）")
    result["#trend"] = "ページ内の推移の帯・表の件数と割合の整合（各回の意見数と、立場・論点の件数の合計）"
    return result


def private_verified_selectors(source: str, root: Path, *, sample_file: Path | None = None) -> dict[str, str]:
    """推移の節（#trend と、折りたたみの中の2つの表）を、非公開正典の数え直しと照合する。非公開正典を読むので、公開CIでは呼ばない。"""
    from scripts import trend_count_provenance as tcp

    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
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
            else:  # 立場の表は、見やすく「割合＋件数」を2段にしてある。列の並びは冒頭の並び（推進・規制・中立）
                order = [labels[kind].index(k) for k in ST_ORDER]
                cells = [td.get_text(types=None) for td in row.select("td")]
                _check(row.th.get_text() == f"{int(day[5:7])}月{int(day[8:])}日" and cells[0] == str(n)
                       and cells[1:] == [f"{shares[j]:.1f}%{counts[j]}件" for j in order],
                       f"推移の表の数字が正典の数え直しと一致しません: {row.get('id')}")
            result["#" + row["id"]] = f"THEMES.yaml の sample_file を日本時間の収集日で数え直した{kind}別の件数と割合"
        tcp._check_previous_sentence(soup, panel_id, kind, labels[kind], dates, actual)
        ns = [actual[d][0] for d in dates]
        span = soup.select("#" + panel_id + "-n-range")
        _check(len(span) == 1 and span[0].get_text(types=None) == f"{min(ns)}〜{max(ns)}件", f"推移の「各回の意見の件数」が正典と一致しません: {kind}")
        result["#" + panel_id + "-n-range"] = "同じ数え直しの最小〜最大"
        if kind == "stance":
            order = [labels[kind].index(k) for k in ST_ORDER]
            bars = trend.select("ul.stack.two > li")
            _check(len(bars) == 2, "推移の帯が2回分ではない")
            for li, day in zip(bars, dates[-2:]):
                n, _shares, counts = actual[day]
                flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
                _check(flex == [counts[j] for j in order if counts[j]] and li.select_one(".nm").get_text() == f"{int(day[5:7])}月{int(day[8:])}日{n}件",
                       f"推移の帯が正典の最後の2回と一致しません: {day}")
            result["#trend ul.stack.two"] = "同じ数え直しの最後の2回（意見の件数と立場ごとの件数）"
    return result
