"""辺野古高校生死亡事故・型のページ（scripts/henoko_type_page.py）に出る件数を、公開JSON・再読データ・立場の対応表・設定から独立に数え直して照合する。

旧デザインの照合（scripts/henoko_redesign_provenance.py）は、冒頭の件数欄・論点の欄の立場の帯など、型の並びでは無くなった部品を見ていた。
こちらは型のページにある次の欄を、ページの数字を読まずに元データから数え直して、1つでも違えば ValueError で止める。
- #split … 全体と論点ごとの、立場ごとの件数（公開JSONの論点×立場）。帯の文字・表・表の割合・帯の読み上げ文
- #top-reasons・#first-view・#vote … 最初の1画面を設定から作り直した結果との一致（scripts/type_first_view_provenance.py）
- #issue-{論点} … 理由の件数（再読データの明細）と理由ごとの立場の内訳（立場の対応表）、理由の説明文、論点×立場
- #check … 主張・資料にしかない話の件数
学校のあだ名禁止（scripts/nickname_type_provenance.py）と同じ作り。辺野古はどの論点も10件以上あるので、「少数」の扱いは要らない。
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from scripts.henoko_redesign_provenance import (
    OPENING, PLANET, PUBLIC, READING, REREAD, STANCES,
    _check, _confirmed_numbers, _fmt, _norm, _note_parts, _numbers, _strings,
)
from scripts.type_first_view_provenance import verify as verify_first_view

TOPIC = "henoko-student-accident"
FEW = 0  # 辺野古はどの論点も件数が多く、「少数」の印を付けない
KEYS = ("文科省判断を支持", "文科省判断に反発", "論点を切り分ける", "中立・情報共有")  # 山なみの立場の名前（帯の読み上げの中の名前）
BAND = ("支持", "反発", "別の問題", "中立")  # 帯の中の短い名前


def _stance_text(counts: dict[str, int], order) -> str:
    return "、".join(f"{k}{counts.get(i, 0)}件" for k, i in zip(KEYS, order))


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    public = json.loads((root / PUBLIC).read_text(encoding="utf-8"))
    raw = json.loads((root / REREAD).read_text(encoding="utf-8"))
    planet = yaml.safe_load((root / PLANET).read_text(encoding="utf-8"))
    reading = json.loads((root / READING).read_text(encoding="utf-8"))
    opening = json.loads((root / OPENING).read_text(encoding="utf-8"))
    small = int(opening["count"].get("small_threshold", reading.get("small", {}).get("threshold", 0)) or 0)
    table = json.loads((root / STANCES).read_text(encoding="utf-8"))["stances"]
    opinions, collected = int(public["opinion_count"]), int(public["collected_count"])
    result: dict[str, str] = dict(verify_first_view(source, root, TOPIC, "辺野古"))
    id_of_label = {}
    for st in planet["stances"]:
        id_of_label[st["key"]] = st["id"]
        id_of_label[st["label"]] = st["id"]
    ORDER = tuple(id_of_label[k] for k in KEYS)

    # ---- #split：公開JSONの論点×立場から数え直す
    shown_issues = [i for i in public["issues"] if int(i["count"]) > 0]  # 0件の論点（いまは「その他」）は分かれ方にも欄にも出さない
    by_issue = {i["id"]: {s["id"]: int(s["count"]) for s in i["stances"]} for i in shown_issues}
    counts_of = {i["id"]: int(i["count"]) for i in shown_issues}
    totals: Counter = Counter()
    for counts in by_issue.values():
        totals.update(counts)
    _check(set(totals) <= set(ORDER), "立場の名前が型のページの想定と違う")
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
        small_text = li.select_one(".nm small").get_text()
        _check(_fmt(n) + "件" in small_text, f"{where} の件数")
        _check(("少数" in small_text) == (n < FEW and iid is not None), f"{where} の「少数」の印（{FEW}件未満だけに付く）")
        aria = li.select_one(".sbar")["aria-label"]
        _check(aria.endswith("。" + _stance_text(counts, ORDER)) and f"{n}件" in aria, f"{where} の立場の帯（期待「{_stance_text(counts, ORDER)}」）")
        flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
        _check(flex == [counts[k] for k in ORDER if counts.get(k)], f"{where} の帯の幅")
        top = max(range(4), key=lambda k: counts.get(ORDER[k], 0))
        pct = f"{counts[ORDER[top]] * 100 / n:.1f}%"
        win = li.select_one(".sbar i.win em")
        if iid is not None and n < FEW:
            _check(win is None, f"{where} は{FEW}件未満なので、帯に割合を書かない")
        else:
            want = f"{BAND[top]} {pct}" if counts[ORDER[top]] * 100 / n >= 40 else pct
            _check(win is not None and win.get_text() == want, f"{where} の帯の文字（最多の区分。期待「{want}」）")
    tbl = soup.select_one("#split table.counts") or soup.select_one("table.counts")
    _check(tbl is not None, "件数の表が無い")
    shown = []
    for tr in tbl.select("tbody tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        nums = [int(re.match(r"[\d,]+", c).group().replace(",", "")) for c in cells]
        pcts = [float(m.group(1)) if (m := re.search(r"([\d.]+)%", c)) else None for c in cells]  # 10件未満の行は割合が無い
        shown.append((tr.th.get_text(strip=True), nums, pcts))
    want_rows = [([by_issue[iid].get(k, 0) for k in ORDER] + [counts_of[iid]], by_issue[iid], counts_of[iid]) for iid in by_issue]
    want_rows.append(([totals.get(k, 0) for k in ORDER] + [opinions], dict(totals), opinions))
    _check(sorted(x[1] for x in shown) == sorted(w[0] for w in want_rows), "表の件数が、公開JSONの論点×立場と違う")
    _check(shown[-1][0] == "全体", "表の最後の行が全体ではない")
    by_nums = {tuple(w[0]): w for w in want_rows}
    for _name, nums, pcts in shown:
        _vals, counts, total = by_nums[tuple(nums)]
        for k, got in zip(ORDER, pcts[:4]):
            want = counts.get(k, 0) * 100 / total
            if total < FEW:
                _check(got is None, f"{FEW}件未満の行に割合が書かれている")
            else:
                _check(got is not None and abs(got - want) <= 0.051, f"表の割合（期待 {want:.1f}%、ページ {got}%）")
    note = split[0].get_text(" ", strip=True).replace(" ", "")
    _check(f"意見{opinions:,}件" in note and f"収集{collected:,}件" in note, "分かれ方の母数の文")
    result["#split"] = f"{PUBLIC} / 論点×立場（立場の合計・論点の件数・帯・表を数え直した）"

    # 見出しの「賛否を書いた意見はN件」（文科省判断を支持＋反発）と、論点の冒頭の短答「何が争点？」（多い論点3つの件数・同じ件数）
    decided = totals.get(ORDER[0], 0) + totals.get(ORDER[1], 0)
    h2 = split[0].select_one("h2").get_text(strip=True)
    _check(f"賛否を書いた意見は{decided}件" in h2 or totals.get(ORDER[2], 0) * 2 <= opinions, f"分かれ方の見出しの賛否を書いた意見の件数（期待 {decided}）")
    voice = soup.select_one("#hop-voice")
    _check(voice is not None, "論点の冒頭の短答が無い")
    top3 = sorted((i for i in public["issues"] if i.get("kind") != "other"), key=lambda i: -int(i["count"]))[:3]
    for i in top3:
        _check(f'{i["label"]}（{_fmt(int(i["count"]))}件）' in voice.get_text(), f"短答の論点 {i['label']} の件数")
    _check(f"{_fmt(decided)}件" in voice.get_text(), f"短答の賛否を書いた意見（期待 {decided}）")
    extra = set(_numbers(voice)) - ({int(i["count"]) for i in top3} | {decided})
    _check(not extra, f"論点の冒頭の短答に説明できない件数 {sorted(extra)}")
    result["#hop-voice"] = f"{PUBLIC} / issues[].count の上位3つ・文科省判断を支持と反発の合計"

    fold_ = tbl.find_parent("details")
    _check(fold_ is not None and fold_.get("id") == "split-counts", "件数の表の折りたたみが見つからない")
    result["#split-counts"] = f"{PUBLIC} / 論点×立場（表の件数・割合を数え直した）"

    # ---- 論点の欄
    _check(set(table) == {i["post_key"] for i in raw["items"]}, "立場の対応表と再読データの明細の投稿が一致しない")
    reread = {label: {"buckets": raw["buckets"][label],
                      "items": [dict(i, stance=table.get(i["post_key"])) for i in raw["items"] if i.get("main_issue") == label]}
              for label in (planet.get("sub_issues") or {})}
    common = _strings({k: v for k, v in reading.items() if k != "issues"})
    for issue in shown_issues:
        iid, label, n = issue["id"], issue["label"], int(issue["count"])
        icfg = reading["issues"].get(iid, {})
        panel = soup.find(id="issue-" + iid)
        _check(panel is not None, f"論点 {iid} の欄が無い")
        _check(_fmt(n) + "件" in panel.select_one("summary small").get_text(), f"{iid} の件数")
        shown_text = _norm(panel.get_text())
        allowed = {n, opinions}
        by = {s["id"]: int(s["count"]) for s in issue["stances"]}
        _check(sum(by.values()) == n, f"{iid} の立場の合計")
        allowed.update(by.values())
        rr = reread.get(label)
        if rr:
            rows_ = {d["data-reason"]: d for d in panel.select("details.rs[data-reason]")}
            _check(set(rows_) == set(rr["buckets"]), f"{iid} の理由の区分が再読データと違う")
            voices = icfg.get("reasons", {})
            for bid, bucket in rr["buckets"].items():
                items = [i for i in rr["items"] if i["bucket"] == bid]
                _check(len(items) == int(bucket["count"]), f"{iid} の理由 {bid} の集計と明細")
                d = rows_[bid]
                _check(d.select_one("summary b").get_text() == _fmt(len(items)) + "件", f"{iid} の理由 {bid}（期待 {len(items)}）")
                share = d.select_one("summary small")
                if share is not None:
                    _check(share.get_text() == f"{len(items) * 100 / n:.1f}%", f"{iid} の理由 {bid} の割合（期待 {len(items) * 100 / n:.1f}%）")
                _check(all(i.get("stance") in id_of_label for i in items), f"{iid} の理由 {bid} の明細に立場が無い")
                per = Counter(id_of_label[i["stance"]] for i in items)
                stance_note = d.select_one("p.note")
                if stance_note is not None:
                    text = stance_note.get_text().split("：", 1)[-1]
                    got = {id_of_label[k]: int(m.group(1)) for k in KEYS if (m := re.search(re.escape(k) + r"\s*(\d+)", text))}
                    _check(got == {sid: per.get(sid, 0) for sid in got} and all(per.get(sid, 0) == 0 or sid in got for sid in per),
                           f"{iid} の理由 {bid} の立場の内訳（期待 {dict(per)}）")
                allowed.add(len(items))
                allowed.update(per.get(s["id"], 0) for s in planet["stances"])
                expected_voice = voices.get(bid, {}).get("voice", "")
                if expected_voice:
                    _check(_norm(expected_voice) in _norm(d.get_text()), f"{iid} の理由 {bid} の説明文が設定と違う")
            allowed.add(len(rr["buckets"]))
        else:
            _check(panel.select_one("details.rs") is None, f"{iid} は理由区分が無いのに理由の行がある")
        # 主張・資料にしかない話・心配（この論点に紐づくもの）
        for claim in public["claim_verification"]["claims"]:
            if iid in claim["issue_ids"]:
                node = panel.select_one(f'[data-claim="{claim["id"]}"]')
                if node is not None:
                    _check(_fmt(int(claim["matched_post_count"])) + "件" in node.get_text(), f"{iid} の主張 {claim['id']} の投稿数")
                allowed.add(int(claim["matched_post_count"]))
                allowed |= _confirmed_numbers([claim["claim"], claim["finding"]], shown_text)
        for sunk in public["ocean_layer"]["sunk_continents"]:
            if (sunk["nearest_issue_id"] or reading.get("sunk_issue_overrides", {}).get(sunk["id"])) == iid:
                allowed.update({int(sunk["sns_base"]), int(sunk["sns_count"])})
        for vein in public["ocean_layer"].get("veins", []):
            if iid in vein["issue_ids"]:
                allowed.update(int(x["post_count"]) for x in vein["sides"])
        allowed |= _confirmed_numbers(_strings(icfg) + common, shown_text)
        filled = []
        for text in common:
            try:
                filled.append(text.format(count=_fmt(n)))
            except (KeyError, IndexError, ValueError):
                continue
        allowed |= _confirmed_numbers(filled, shown_text)
        allowed.add(len(icfg.get("posts", {}).get("items", [])))
        allowed.add(small)  # 「少数」の注記に出るしきい値（設定 count.small_threshold）
        allowed.update(int(m) for m in re.findall(r"(?<![\d{])(\d+)件", re.sub(r"\{[^}]*\}", "", json.dumps(reading.get("reasons_common", {}), ensure_ascii=False))))
        extra = set(_numbers(panel)) - allowed
        _check(not extra, f"{iid} の欄に説明できない件数 {sorted(extra)}")
        result["#issue-" + iid] = f"{PUBLIC} / {REREAD}（明細の数え直し）/ {STANCES} / {READING}（{iid}）"

    # ---- 資料との照合：主張に当たる投稿数、資料にしかない話の検索記録
    check = soup.select_one("#check")
    _check(check is not None, "資料との照合の欄が無い")
    allowed = {opinions, collected, len(public["claim_verification"]["claims"])}
    check_text = _norm(check.get_text())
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
        _check("・".join(f'{x["stance_label"]}{_fmt(int(x["post_count"]))}件' for x in vein["sides"]) in node.get_text(), f"重なる心配 {vein['id']} の読んだ投稿の数と立場")
        allowed |= _confirmed_numbers([vein["shared_concern"], vein["diverging_reason"]], _norm(node.get_text()))
        for x in vein["sides"]:
            _check(f'{_fmt(int(x["post_count"]))}件' in node.get_text(), f"重なる心配 {vein['id']} の読んだ投稿の数")
            allowed.add(int(x["post_count"]))
    allowed |= _confirmed_numbers(_strings(reading), check_text)
    bg = reading.get("background_json")
    if bg and (root / bg).exists():
        ledger = json.loads((root / bg).read_text(encoding="utf-8"))
        for c in ledger.get("checklist", {}).get("items", []):
            allowed |= _confirmed_numbers([c.get("ask", ""), c.get("found", "")], check_text)
    allowed.add(small)
    for mc in (reading.get("check_rewrites") or {}).values():
        allowed |= _confirmed_numbers(_strings(mc), check_text)
    extra = set(_numbers(check)) - allowed
    _check(not extra, f"資料との照合の欄に説明できない件数 {sorted(extra)}")
    result["#check"] = f"{PUBLIC} / claim_verification・ocean_layer（主張に当たる投稿数・検索記録）"
    # ---- 推移：前回と今回の2回分の帯・表・論点の変化を、ページ内の数字の整合で確かめる
    trend = soup.select_one("#trend")
    _check(trend is not None, "推移の欄が無い")
    bars = trend.select("ul.stack.two > li")
    _check(len(bars) == 2, "推移の帯が2回分ではない")
    tables = trend.select("table")
    _check(len(tables) == 2, "推移の表が2つではない")
    tstance, issue_table = tables
    sizes = []
    flexes = []
    for li in bars:
        n = int(re.search(r"([\d,]+)件", li.select_one(".nm small").get_text()).group(1).replace(",", ""))
        flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
        _check(abs(sum(flex) - n) <= 1, "推移の帯の件数の合計が各回の意見数と合わない")
        sizes.append(n)
        flexes.append(flex)
    _check(f"前回{sizes[0]}件、今回{sizes[1]}件" in tstance.select_one("caption").get_text(), "推移の表の件数が帯と合わない")

    def _cells(table):
        out = {}
        for tr in table.select("tbody tr"):
            out[tr.th.get_text(strip=True)] = [
                (float(re.search(r"([\d.]+)%", td.get_text(" ", strip=True)).group(1)), int(re.search(r"(\d+)件", td.get_text(" ", strip=True)).group(1)))
                for td in tr.select("td")
            ]
        return out

    stance_cells = _cells(tstance)
    _check(len(stance_cells) == 3, "推移の立場の表の行が3つではない")
    for col in (0, 1):
        got = [v[col][1] for v in stance_cells.values()]
        _check([g for g in got if g] == flexes[col], f"推移の立場の表の件数が帯と合わない（{col + 1}回目）")
        _check(sum(got) == sizes[col], f"推移の立場の表の合計が各回の意見数と合わない（{col + 1}回目）")
        for name, v in stance_cells.items():
            want = v[col][1] * 100 / sizes[col]
            _check(abs(v[col][0] - want) <= 0.051, f"推移の立場の表の割合（{name}、期待 {want:.1f}%）")
    issue_cells = _cells(issue_table)
    bases = []
    for col in (0, 1):
        got = [v[col][1] for v in issue_cells.values()]
        base = sum(got)
        bases.append(base)
        for name, v in issue_cells.items():
            want = v[col][1] * 100 / base
            _check(abs(v[col][0] - want) <= 0.051, f"推移の論点の表の割合（{name}、期待 {want:.1f}%）")
    _check(f"前回{bases[0]}件、今回{bases[1]}件" in issue_table.find_parent("details").select_one("summary small").get_text(), "推移の論点の表の母数が見出しと合わない")
    result["#trend"] = "ページ内の推移の帯・表の件数の整合（各回の意見数と立場・論点の件数の合計）"
    return result
