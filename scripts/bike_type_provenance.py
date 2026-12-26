"""自転車の青切符・型のページ（scripts/bike_type_page.py）に出る件数を、公開JSON・再読データ・立場の対応表・設定から独立に数え直して照合する。

旧デザインの照合（scripts/bike_redesign_provenance.py）は、冒頭の件数欄・論点の欄の立場の帯など、型の並びでは無くなった部品を見ていた。
こちらは型のページにある次の欄を、ページの数字を読まずに元データから数え直して、1つでも違えば ValueError で止める。
- #split … 全体と論点ごとの、立場ごとの件数（公開JSONの論点×立場）。帯の文字・表・表の割合・帯の読み上げ文
- #top-reasons・#first-view・#vote … 最初の1画面を設定から作り直した結果との一致（scripts/type_first_view_provenance.py）
- #issue-{論点} … 理由の件数（再読データの明細）と理由ごとの立場の内訳（立場の対応表）、理由の説明文、論点×立場
- #check … 主張・資料にしかない話の件数
皇室典範（scripts/koshitsu_type_provenance.py）・生成AIと著作権と同じ作り。
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

from scripts.bike_redesign_provenance import (
    LEDGER, PLANET, PUBLIC, READING, REREAD, STANCES,
    _check, _confirmed_numbers, _fmt, _norm, _numbers, _strings,
)
from scripts.consumption_tax_redesign_provenance import _note_parts
from scripts.type_first_view_provenance import verify as verify_first_view

TOPIC = "bike-blue-ticket"
# 公開JSONの立場の id（planet の立場の並びと同じ）→ 型のページの短い名前
SHORT = {"bike-blue-ticket-enforcement-support": "賛成",
         "bike-blue-ticket-infrastructure-first": "反対",
         "bike-blue-ticket-neutral": "どちらでもない"}
ORDER = ("bike-blue-ticket-enforcement-support", "bike-blue-ticket-infrastructure-first", "bike-blue-ticket-neutral")


def _stance_text(counts: dict[str, int]) -> str:
    return "、".join(f"{SHORT[k]}{counts.get(k, 0)}件" for k in ORDER)


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    public = json.loads((root / PUBLIC).read_text(encoding="utf-8"))
    raw = json.loads((root / REREAD).read_text(encoding="utf-8"))
    planet = yaml.safe_load((root / PLANET).read_text(encoding="utf-8"))
    reading = json.loads((root / READING).read_text(encoding="utf-8"))
    ledger = json.loads((root / LEDGER).read_text(encoding="utf-8"))
    table = json.loads((root / STANCES).read_text(encoding="utf-8"))["stances"]
    opinions, collected = int(public["opinion_count"]), int(public["collected_count"])
    result: dict[str, str] = dict(verify_first_view(source, root, TOPIC, "自転車の青切符"))
    label_of_id = {s["id"]: s["label"] for s in planet["stances"]}
    id_of_label = {s["label"]: s["id"] for s in planet["stances"]}

    # ---- #split：公開JSONの論点×立場から数え直す
    by_issue = {i["id"]: {s["id"]: int(s["count"]) for s in i["stances"]} for i in public["issues"]}
    counts_of = {i["id"]: int(i["count"]) for i in public["issues"]}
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
        _check(_fmt(n) + "件" in li.select_one(".nm small").get_text(), f"{where} の件数")
        aria = li.select_one(".sbar")["aria-label"]
        _check(aria.endswith("。" + _stance_text(counts)) and f"{n}件" in aria, f"{where} の立場の帯（期待「{_stance_text(counts)}」）")
        flex = [int(m) for m in re.findall(r"flex:(\d+) 1 0", str(li.select_one(".sbar")))]
        _check(flex == [counts[k] for k in ORDER if counts.get(k)], f"{where} の帯の幅")
        top = max(ORDER, key=lambda k: counts.get(k, 0))
        pct = f"{counts[top] * 100 / n:.1f}%"
        win = li.select_one(".sbar i.win em")
        want = f"{SHORT[top]} {pct}" if counts[top] * 100 / n >= 40 else None
        if want is None:
            _check(win is None or win.get_text() in (pct, f"{SHORT[top]} {pct}"), f"{where} の帯の文字")
        else:
            _check(win is not None and win.get_text() == want, f"{where} の帯の文字（最多の区分。期待「{want}」）")
    tbl = soup.select_one("#split table.counts") or soup.select_one("table.counts")
    _check(tbl is not None, "件数の表が無い")
    shown = []
    for tr in tbl.select("tbody tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        nums = [int(re.match(r"[\d,]+", c).group().replace(",", "")) for c in cells]
        pcts = [float(m.group(1)) if (m := re.search(r"([\d.]+)%", c)) else None for c in cells]
        shown.append((tr.th.get_text(strip=True), nums, pcts))
    want_rows = [([by_issue[iid].get(k, 0) for k in ORDER] + [counts_of[iid]], by_issue[iid], counts_of[iid]) for iid in by_issue]
    want_rows.append(([totals.get(k, 0) for k in ORDER] + [opinions], dict(totals), opinions))
    _check(sorted(x[1] for x in shown) == sorted(w[0] for w in want_rows), "表の件数が、公開JSONの論点×立場と違う")
    _check(shown[-1][0] == "全体", "表の最後の行が全体ではない")
    by_nums = {tuple(w[0]): w for w in want_rows}
    for _name, nums, pcts in shown:
        _vals, counts, total = by_nums[tuple(nums)]
        for k, got in zip(ORDER, pcts[:3]):
            want = counts.get(k, 0) * 100 / total
            _check(got is not None and abs(got - want) <= 0.051, f"表の割合（期待 {want:.1f}%、ページ {got}%）")
    note = split[0].get_text(" ", strip=True).replace(" ", "")
    _check(f"意見{opinions:,}件" in note and f"収集{collected:,}件" in note, "分かれ方の母数の文")
    result["#split"] = f"{PUBLIC} / 論点×立場（立場の合計・論点の件数・帯・表を数え直した）"

    # ---- 「その他」の中身（理由の区分と件数）：再読データの区分の件数から数え直す
    other_label = next(i["label"] for i in public["issues"] if i["id"] == reading["other_issue_id"])
    cnt = sorted((int(b["count"]) for b in raw[other_label]["buckets"].values()), reverse=True)
    fold_ = tbl.find_parent("details")
    mid = [p for p in (fold_.select("p.note") if fold_ else []) if "「その他」の中身" in p.get_text()]
    _check(len(mid) == 1, "「その他」の中身の文が1つではない")
    tail = f"ほか{len(cnt) - 3}区分{sum(cnt[3:])}件"
    got = [int(m) for m in re.findall(r"(\d+)件", mid[0].get_text().split("（理由の区分）：", 1)[-1])]
    _check(got == [*cnt[:3], sum(cnt[3:])] and tail in mid[0].get_text(), f"「その他」の中身（期待 {cnt[:3]}・{tail}）")
    result["#split-counts"] = f"{PUBLIC} / {REREAD}（「その他」の区分の件数と、論点×立場の表）"

    # ---- 論点の欄
    reread = {label: {"buckets": raw[label]["buckets"],
                      "items": [{"post_key": hashlib.sha256(str(i["tweet_id"]).encode()).hexdigest(), "bucket": i["bucket"]}
                                for i in raw[label]["items"]]}
              for label in (planet.get("sub_issues") or {})}
    common = _strings({k: v for k, v in reading.items() if k != "issues"})
    for issue in public["issues"]:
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
                per = Counter(id_of_label.get(table[i["post_key"]], table[i["post_key"]]) for i in items)
                stance_note = d.select_one("p.note")
                if stance_note is not None:
                    text = stance_note.get_text().split("：", 1)[-1]
                    got = {sid: int(m.group(1)) for lab, sid in id_of_label.items() if (m := re.search(re.escape(lab) + r"(\d+)", text))}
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
        node = check.select_one(f'[data-concern="{vein["id"]}"]')
        _check(node is not None, f"重なる心配 {vein['id']} が無い")
        for x in vein["sides"]:
            _check(f'{_fmt(int(x["post_count"]))}件' in node.get_text(), f"重なる心配 {vein['id']} の読んだ投稿の数")
            allowed.add(int(x["post_count"]))
    allowed |= _confirmed_numbers(_strings(reading), check_text)
    for c in ledger["checklist"]["items"]:
        allowed |= _confirmed_numbers([c.get("ask", ""), c.get("found", "")], check_text)
    for mc in (reading.get("check_rewrites") or {}).values():
        allowed |= _confirmed_numbers(_strings(mc), check_text)
    extra = set(_numbers(check)) - allowed
    _check(not extra, f"資料との照合の欄に説明できない件数 {sorted(extra)}")
    result["#check"] = f"{PUBLIC} / claim_verification・ocean_layer（主張に当たる投稿数・検索記録）"
    # ---- 短答の折りたたみ：中の質問の数
    faq = soup.select_one("#bop-faq")
    if faq is not None:
        _check(faq.select_one("summary small").get_text() == f"{len(faq.select('details.qa1'))}件", "短答の折りたたみの見出しの件数")
        result["#bop-faq"] = "同じ折りたたみ内の質問の数と照合した件数"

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
    _check(len(stance_cells) == 2, "推移の立場の表の行が2つではない")
    for col in (0, 1):
        got = [v[col][1] for v in stance_cells.values()]
        _check(got == flexes[col], f"推移の立場の表の件数が帯と合わない（{col + 1}回目）")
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
