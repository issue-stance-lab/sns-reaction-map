"""皇室典範改正・型のページ（scripts/koshitsu_type_page.py）に出る件数を、公開JSON・再読データ・設定から独立に数え直して照合する。

旧デザインの照合（scripts/koshitsu_redesign_provenance.py）は、冒頭の立場の図・論点の欄の立場の帯など、型の並びでは無くなった部品を見ていた。
こちらは型のページにある次の欄を、ページの数字を読まずに元データから数え直して、1つでも違えば ValueError で止める。
- #split … 全体と論点ごとの、立場ごとの件数（公開JSONの論点×立場）。帯の文字・表・表の割合・帯の読み上げ文
- #top-reasons・#first-view・#vote … 最初の1画面を設定から作り直した結果との一致（scripts/type_first_view_provenance.py）
- #issue-{論点} … 理由の件数（再読データの明細）、理由の説明文、論点×立場、資料にしかない話・主張に当たる投稿数
- #check … 主張・重なる心配・資料にしかない話の件数
生成AIと著作権（scripts/ai_copyright_type_provenance.py）・憲法改正と同じ作り。
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

from scripts.consumption_tax_redesign_provenance import _note_parts
from scripts.koshitsu_redesign_provenance import OPENING, PUBLIC, READING, REREAD, _check, _fmt, _numbers
from scripts.type_first_view_provenance import verify as verify_first_view

TOPIC = "koshitsu-tenpakai"
KEYS = ("今回案全体を支持", "全体評価は条件付き", "今回案全体に反対", "今回案全体は未表明", "全体評価を読み取れない")
BAND = ("支持", "条件付き", "反対", "書かず", "読み取れず")
NUM_IN_TEXT = re.compile(r"(\d[\d,]*)\s*件")


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _strings(node) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return []


def _confirmed_numbers(texts: list[str], shown: str) -> set[int]:
    """設定・記録の確認済みの文が画面にそのまま出ているときだけ、文中の件数を認める。"""
    found: set[int] = set()
    for text in texts:
        if "件" not in text or "{" in text:
            continue
        if _norm(text) in shown:
            found.update(int(m.replace(",", "")) for m in NUM_IN_TEXT.findall(text))
    return found


def _stance_text(counts: dict[str, int]) -> str:
    return "、".join(f"{k}{counts.get(k, 0)}件" for k in KEYS)


def verified_selectors(source: str, root: Path) -> dict[str, str]:
    root = Path(root)
    soup = BeautifulSoup(source, "html.parser")
    public = json.loads((root / PUBLIC).read_text(encoding="utf-8"))
    reread = json.loads((root / REREAD).read_text(encoding="utf-8"))
    opening = json.loads((root / OPENING).read_text(encoding="utf-8"))
    reading = json.loads((root / READING).read_text(encoding="utf-8"))
    opinions, collected = int(public["opinion_count"]), int(public["collected_count"])
    result: dict[str, str] = dict(verify_first_view(source, root, TOPIC, "皇室典範"))

    # ---- #split：公開JSONの論点×立場から数え直す
    by_issue = {i["id"]: {s["label"]: int(s["count"]) for s in i["stances"]} for i in public["issues"]}
    counts_of = {i["id"]: int(i["count"]) for i in public["issues"]}
    totals: Counter = Counter()
    for counts in by_issue.values():
        totals.update(counts)
    _check(set(totals) == set(KEYS), "立場の名前が型のページの想定と違う")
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
        _check(flex == [counts[k] for k in KEYS if counts.get(k)], f"{where} の帯の幅")
        top = max(KEYS, key=lambda k: counts.get(k, 0))
        pct = f"{counts[top] * 100 / n:.1f}%"
        em = li.select_one(".sbar em")
        want = f"{BAND[KEYS.index(top)]} {pct}" if counts[top] * 100 / n >= 40 else pct
        _check(em is not None and em.get_text() == want, f"{where} の帯の文字（最多の区分。期待「{want}」）")
    tbl = soup.select_one("div.col table.counts")
    _check(tbl is not None, "件数の表が無い")
    shown = []
    for tr in tbl.select("tbody tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.select("td")]
        nums = [int(re.match(r"[\d,]+", c).group().replace(",", "")) for c in cells]
        pcts = [float(m.group(1)) if (m := re.search(r"([\d.]+)%", c)) else None for c in cells]
        shown.append((tr.th.get_text(strip=True), nums, pcts))
    want_rows = [([by_issue[iid][k] for k in KEYS] + [counts_of[iid]], by_issue[iid], counts_of[iid]) for iid in by_issue]
    want_rows.append(([totals[k] for k in KEYS] + [opinions], dict(totals), opinions))
    _check(sorted(x[1] for x in shown) == sorted(w[0] for w in want_rows), "表の件数が、公開JSONの論点×立場と違う")
    _check(shown[-1][0] == "全体", "表の最後の行が全体ではない")
    by_nums = {tuple(w[0]): w for w in want_rows}
    for _name, nums, pcts in shown:
        _vals, counts, total = by_nums[tuple(nums)]
        for k, got in zip(KEYS, pcts[:5]):
            want = counts.get(k, 0) * 100 / total
            _check(got is not None and abs(got - want) <= 0.051, f"表の割合（期待 {want:.1f}%、ページ {got}%）")
    note = split[0].get_text(" ", strip=True).replace(" ", "")
    _check(f"意見{opinions:,}件" in note and f"収集{collected:,}件" in note, "分かれ方の母数の文")
    result["#split"] = f"{PUBLIC} / 論点×立場（立場の合計・論点の件数・帯・表を数え直した）"
    result["div.col table.counts"] = result["#split"]

    # ---- 論点の欄
    recount = Counter((i["main_issue"], i["bucket"]) for i in reread["items"])
    groups = {g["id"]: [s for s in g["stance_ids"]] for g in opening["counts"]["stance_groups"]}
    common = _strings({k: v for k, v in reading.items() if k != "issues"})
    for issue in public["issues"]:
        iid, label, n = issue["id"], issue["label"], int(issue["count"])
        icfg = reading["issues"].get(iid, {})
        panel = soup.find(id="issue-" + iid)
        _check(panel is not None, f"論点 {iid} の欄が無い")
        _check(_fmt(n) + "件" in panel.select_one("summary small").get_text(), f"{iid} の件数")
        shown_text = _norm(panel.get_text())
        allowed = {n, opinions}
        buckets = reread["buckets"].get(label, {})
        rows_ = {d["data-reason"]: d for d in panel.select("details.rs[data-reason]")}
        _check(set(rows_) == set(buckets), f"{iid} の理由の区分が再読データと違う")
        voices = icfg.get("reasons", {})
        for bid, bucket in buckets.items():
            count = recount[(label, bid)]
            _check(count == int(bucket["count"]), f"{iid} の理由 {bid} の集計と明細")
            d = rows_[bid]
            _check(d.select_one("summary b").get_text() == _fmt(count) + "件", f"{iid} の理由 {bid}（期待 {count}）")
            share = d.select_one("summary small")
            _check(share is not None and share.get_text() == f"{count * 100 / n:.1f}%", f"{iid} の理由 {bid} の割合（期待 {count * 100 / n:.1f}%）")
            expected_voice = voices.get(bid, {}).get("voice", "")
            _check(bool(expected_voice) and _norm(expected_voice) in _norm(d.select("p")[0].get_text()), f"{iid} の理由 {bid} の説明文が設定と違う")
            allowed.add(count)
            allowed.update(int(m.replace(",", "")) for m in NUM_IN_TEXT.findall(expected_voice))
        # 数え方の説明文（「1件は1つの区分にだけ」など）：設定の共通文に書いた件数だけ認める
        allowed.update(int(m) for m in re.findall(r"(?<![\d{])(\d+)件", re.sub(r"\{[^}]*\}", "", json.dumps(reading["reasons_common"], ensure_ascii=False))))
        # 論点×立場：公開JSONの論点ごとの立場と、区分ごとの合計
        by = {s["id"]: int(s["count"]) for s in issue["stances"]}
        _check(sum(by.values()) == n, f"{iid} の立場の合計")
        allowed.update(by.values())
        allowed.update(sum(by.get(s, 0) for s in ids) for ids in groups.values())
        # 共通の心配・主張・資料にしかない話
        for vein in public["ocean_layer"]["veins"]:
            if iid in vein["issue_ids"]:
                allowed.update(int(s["post_count"]) for s in vein["sides"])
        for claim in public["claim_verification"]["claims"]:
            if iid in claim["issue_ids"]:
                allowed.add(int(claim["matched_post_count"]))
        for sunk in public["ocean_layer"]["sunk_continents"]:
            if sunk["nearest_issue_id"] == iid:
                allowed.update({int(sunk["sns_base"]), int(sunk["sns_count"])})
        allowed |= _confirmed_numbers(_strings(icfg) + common, shown_text)
        allowed.add(len(icfg.get("posts", {}).get("items", [])))
        extra = set(_numbers(panel)) - allowed
        _check(not extra, f"{iid} の欄に説明できない件数 {sorted(extra)}")
        result["#issue-" + iid] = f"{PUBLIC} / {REREAD}（明細の数え直し）/ {READING}（{iid}）"

    # ---- 資料との照合：主張に当たる投稿数、重なる心配の読んだ投稿数、資料にしかない話の検索記録
    check = soup.select_one("#check")
    _check(check is not None, "資料との照合の欄が無い")
    allowed = {opinions, collected, len(public["claim_verification"]["claims"])}  # 見出しの下の「主張◯件を確かめました」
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
        allowed |= _confirmed_numbers([vein["shared_concern"], vein["diverging_reason"]], _norm(node.get_text()))
    allowed |= _confirmed_numbers(_strings(reading) + _strings(opening), check_text)
    bg = reading.get("background_json")
    if bg and (root / bg).exists():
        ledger = json.loads((root / bg).read_text(encoding="utf-8"))
        for c in ledger.get("checklist", {}).get("items", []):
            allowed |= _confirmed_numbers([c.get("ask", ""), c.get("found", "")], check_text)
    extra = set(_numbers(check)) - allowed
    _check(not extra, f"資料との照合の欄に説明できない件数 {sorted(extra)}")
    result["#check"] = f"{PUBLIC} / claim_verification・ocean_layer（主張に当たる投稿数・読んだ投稿の数・検索記録）"
    return result
