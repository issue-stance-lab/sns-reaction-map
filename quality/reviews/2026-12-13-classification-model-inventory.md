# 分類モデルの実測一覧（2026-12-13）

作成: 2026-12-13 / 範囲: `data/verification/updates/*/*/report.json` 121回（10テーマ）。
数字はすべて各回の `provenance.model.name` の実測。再現: `python3 scripts/build_model_inventory.py`（読むだけ）。
非公開側 `social-samples/updates/` の report.json も121回で、公開側と同じ件数だった（内容の突き合わせはしていない）。

## 結論

- **いま使われているモデルは `deepseek-v4.1-flash`（provider `opencode-go`）。** `~/.hermes/config.yaml` の `model.default`（2026-12-09 22:37 更新）と、
  直近の回（2026-12-10 憲法改正・228件）の記録が一致した。12/10の指示（DeepSeek V4.1 Flashで続ける）とも食い違いなし。
- 古い一覧（kimi-k2.7-code 59 / 記録なし 40 / kimi-k2.6 15）との差: 実測は **記録なし 41・kimi-k2.6 14**。
  理由は推測だが、1回の分類の数え方の違い（作業ツリーの版差）と思われる。実測を正とする。
- **「記録なし」41回はすべて 2026-09-05 以前**（記録が必須になった `REQUIRED_FROM` = 2026-09-07 より前）。さかのぼって埋めない。
- **`mixed` が2回**（消費税減税 12/2・副首都 12/3）。中身は `model_breakdown` に別記されているが、`model.name` としては1つに決まらない。書き換えない。
- **Kimiの週枠切れ中の暫定分類**が6回（12/2〜12/7）: mixed 2、codex/gpt-6.2-sol-low 3、claude-haiku-5-5 1。いずれもオーナーの12/3暫定決定の範囲。
- 2026-09-16・09-23 の辺野古は、全体の切替（9/28）より前に `--model kimi-k2.7-code`（分類器の引数）で先行して使っていた。
  全体の `model.default` で見ると誤読するので、系列は日付ではなく**回の記録**で分ける。

## A. 回ごとの一覧（テーマ・日付・モデル・新規件数）

| テーマ | 日付 | モデル | 新規件数 |
|---|---|---|---:|
| bukatsu-chiiki | 2026-08-02 | （記録なし） | 159 |
| ai-copyright | 2026-08-03 | （記録なし） | 457 |
| consumption-tax-cut | 2026-08-03 | （記録なし） | 673 |
| bukatsu-chiiki | 2026-08-08 | （記録なし） | 106 |
| constitutional-amendment | 2026-08-08 | （記録なし） | 227 |
| fukushuto | 2026-08-08 | （記録なし） | 297 |
| ai-copyright | 2026-08-09 | （記録なし） | 409 |
| bike-blue-ticket | 2026-08-10 | （記録なし） | 153 |
| consumption-tax-cut | 2026-08-10 | （記録なし） | 691 |
| koshitsu-tenpakai | 2026-08-10 | （記録なし） | 325 |
| bukatsu-chiiki | 2026-08-14 | （記録なし） | 118 |
| elderly-license-revocation | 2026-08-14 | （記録なし） | 110 |
| ai-copyright | 2026-08-16 | （記録なし） | 433 |
| constitutional-amendment | 2026-08-16 | （記録なし） | 230 |
| fukushuto | 2026-08-16 | （記録なし） | 270 |
| bike-blue-ticket | 2026-08-17 | （記録なし） | 152 |
| consumption-tax-cut | 2026-08-17 | （記録なし） | 717 |
| koshitsu-tenpakai | 2026-08-17 | （記録なし） | 295 |
| school-nickname-ban | 2026-08-17 | （記録なし） | 46 |
| henoko-student-accident | 2026-08-18 | （記録なし） | 68 |
| bukatsu-chiiki | 2026-08-20 | （記録なし） | 104 |
| elderly-license-revocation | 2026-08-20 | （記録なし） | 30 |
| ai-copyright | 2026-08-23 | （記録なし） | 456 |
| constitutional-amendment | 2026-08-23 | （記録なし） | 229 |
| fukushuto | 2026-08-23 | （記録なし） | 274 |
| bike-blue-ticket | 2026-08-24 | （記録なし） | 29 |
| consumption-tax-cut | 2026-08-24 | （記録なし） | 580 |
| henoko-student-accident | 2026-08-24 | （記録なし） | 14 |
| koshitsu-tenpakai | 2026-08-24 | （記録なし） | 322 |
| bukatsu-chiiki | 2026-08-27 | （記録なし） | 262 |
| ai-copyright | 2026-08-31 | （記録なし） | 450 |
| constitutional-amendment | 2026-08-31 | （記録なし） | 225 |
| fukushuto | 2026-08-31 | （記録なし） | 292 |
| consumption-tax-cut | 2026-09-01 | （記録なし） | 568 |
| koshitsu-tenpakai | 2026-09-01 | （記録なし） | 316 |
| school-nickname-ban | 2026-09-01 | （記録なし） | 12 |
| bukatsu-chiiki | 2026-09-02 | （記録なし） | 179 |
| elderly-license-revocation | 2026-09-04 | （記録なし） | 112 |
| ai-copyright | 2026-09-05 | （記録なし） | 458 |
| bike-blue-ticket | 2026-09-05 | （記録なし） | 84 |
| constitutional-amendment | 2026-09-05 | （記録なし） | 226 |
| bike-blue-ticket | 2026-09-12 | kimi-k2.6 | 39 |
| bukatsu-chiiki | 2026-09-15 | kimi-k2.6 | 223 |
| henoko-student-accident | 2026-09-16 | kimi-k2.7-code | 72 |
| consumption-tax-cut | 2026-09-17 | kimi-k2.6 | 624 |
| fukushuto | 2026-09-17 | kimi-k2.6 | 291 |
| constitutional-amendment | 2026-09-18 | kimi-k2.6 | 223 |
| koshitsu-tenpakai | 2026-09-18 | kimi-k2.6 | 345 |
| ai-copyright | 2026-09-20 | kimi-k2.6 | 468 |
| elderly-license-revocation | 2026-09-20 | kimi-k2.6 | 96 |
| school-nickname-ban | 2026-09-20 | kimi-k2.6 | 21 |
| bukatsu-chiiki | 2026-09-22 | kimi-k2.6 | 108 |
| henoko-student-accident | 2026-09-23 | kimi-k2.7-code | 42 |
| consumption-tax-cut | 2026-09-24 | kimi-k2.6 | 511 |
| fukushuto | 2026-09-24 | kimi-k2.6 | 271 |
| constitutional-amendment | 2026-09-26 | kimi-k2.6 | 224 |
| koshitsu-tenpakai | 2026-09-27 | kimi-k2.6 | 321 |
| bike-blue-ticket | 2026-09-28 | kimi-k2.7-code | 83 |
| ai-copyright | 2026-09-29 | kimi-k2.7-code | 454 |
| elderly-license-revocation | 2026-09-30 | kimi-k2.7-code | 60 |
| bukatsu-chiiki | 2026-10-01 | kimi-k2.7-code | 139 |
| consumption-tax-cut | 2026-10-03 | kimi-k2.7-code | 562 |
| fukushuto | 2026-10-03 | kimi-k2.7-code | 283 |
| constitutional-amendment | 2026-10-04 | kimi-k2.7-code | 225 |
| koshitsu-tenpakai | 2026-10-05 | kimi-k2.7-code | 294 |
| ai-copyright | 2026-10-06 | kimi-k2.7-code | 441 |
| bukatsu-chiiki | 2026-10-08 | kimi-k2.7-code | 121 |
| henoko-student-accident | 2026-10-08 | kimi-k2.7-code | 42 |
| fukushuto | 2026-10-10 | kimi-k2.7-code | 282 |
| bike-blue-ticket | 2026-10-11 | kimi-k2.7-code | 97 |
| consumption-tax-cut | 2026-10-11 | kimi-k2.7-code | 642 |
| constitutional-amendment | 2026-10-13 | kimi-k2.7-code | 219 |
| elderly-license-revocation | 2026-10-13 | kimi-k2.7-code | 83 |
| koshitsu-tenpakai | 2026-10-14 | kimi-k2.7-code | 298 |
| ai-copyright | 2026-10-15 | kimi-k2.7-code | 467 |
| bukatsu-chiiki | 2026-10-18 | kimi-k2.7-code | 143 |
| school-nickname-ban | 2026-10-18 | kimi-k2.7-code | 24 |
| fukushuto | 2026-10-19 | kimi-k2.7-code | 245 |
| consumption-tax-cut | 2026-10-21 | kimi-k2.7-code | 643 |
| bike-blue-ticket | 2026-10-23 | kimi-k2.7-code | 49 |
| constitutional-amendment | 2026-10-24 | kimi-k2.7-code | 225 |
| elderly-license-revocation | 2026-10-24 | kimi-k2.7-code | 81 |
| henoko-student-accident | 2026-10-24 | kimi-k2.7-code | 22 |
| fukushuto | 2026-10-26 | kimi-k2.7-code | 207 |
| ai-copyright | 2026-10-27 | kimi-k2.7-code | 451 |
| koshitsu-tenpakai | 2026-10-27 | kimi-k2.7-code | 310 |
| bukatsu-chiiki | 2026-10-31 | kimi-k2.7-code | 153 |
| consumption-tax-cut | 2026-10-31 | kimi-k2.7-code | 642 |
| elderly-license-revocation | 2026-10-31 | kimi-k2.7-code | 58 |
| constitutional-amendment | 2026-11-03 | kimi-k2.7-code | 223 |
| fukushuto | 2026-11-03 | kimi-k2.7-code | 275 |
| koshitsu-tenpakai | 2026-11-04 | kimi-k2.7-code | 320 |
| ai-copyright | 2026-11-05 | kimi-k2.7-code | 458 |
| bike-blue-ticket | 2026-11-07 | kimi-k2.7-code | 85 |
| henoko-student-accident | 2026-11-07 | kimi-k2.7-code | 19 |
| bukatsu-chiiki | 2026-11-09 | kimi-k2.7-code | 114 |
| bike-blue-ticket | 2026-11-11 | kimi-k2.7-code | 55 |
| consumption-tax-cut | 2026-11-13 | kimi-k2.7-code | 693 |
| constitutional-amendment | 2026-11-15 | kimi-k2.7-code | 232 |
| fukushuto | 2026-11-15 | kimi-k2.7-code | 302 |
| koshitsu-tenpakai | 2026-11-16 | kimi-k2.7-code | 305 |
| ai-copyright | 2026-11-17 | kimi-k2.7-code | 440 |
| elderly-license-revocation | 2026-11-18 | kimi-k2.7-code | 78 |
| school-nickname-ban | 2026-11-19 | kimi-k2.7-code | 38 |
| bukatsu-chiiki | 2026-11-20 | kimi-k2.7-code | 132 |
| consumption-tax-cut | 2026-11-21 | kimi-k2.7-code | 659 |
| constitutional-amendment | 2026-11-23 | kimi-k2.7-code | 217 |
| fukushuto | 2026-11-24 | kimi-k2.7-code | 246 |
| koshitsu-tenpakai | 2026-11-25 | kimi-k2.7-code | 296 |
| henoko-student-accident | 2026-11-26 | kimi-k2.7-code | 20 |
| ai-copyright | 2026-11-27 | kimi-k2.7-code | 453 |
| bike-blue-ticket | 2026-11-27 | kimi-k2.7-code | 49 |
| elderly-license-revocation | 2026-11-28 | kimi-k2.7-code | 69 |
| bukatsu-chiiki | 2026-11-29 | kimi-k2.7-code | 103 |
| consumption-tax-cut | 2026-12-02 | mixed | 677 |
| fukushuto | 2026-12-03 | mixed | 273 |
| ai-copyright | 2026-12-05 | claude-haiku-5-5 | 447 |
| bukatsu-chiiki | 2026-12-06 | codex/gpt-6.2-sol-low | 126 |
| elderly-license-revocation | 2026-12-06 | codex/gpt-6.2-sol-low | 40 |
| bike-blue-ticket | 2026-12-07 | codex/gpt-6.2-sol-low | 64 |
| constitutional-amendment | 2026-12-10 | deepseek-v4.1-flash | 228 |

## B. モデル別の集計

| モデル | 回数 | 新規件数 | 最初 | 最後 |
|---|---:|---:|---|---|
| kimi-k2.7-code | 59 | 14040 | 2026-09-16 | 2026-11-29 |
| （記録なし） | 41 | 11158 | 2026-08-02 | 2026-09-05 |
| kimi-k2.6 | 14 | 3765 | 2026-09-12 | 2026-09-27 |
| codex/gpt-6.2-sol-low | 3 | 230 | 2026-12-06 | 2026-12-07 |
| mixed | 2 | 950 | 2026-12-02 | 2026-12-03 |
| claude-haiku-5-5 | 1 | 447 | 2026-12-05 | 2026-12-05 |
| deepseek-v4.1-flash | 1 | 228 | 2026-12-10 | 2026-12-10 |

## C. テーマごとの「同一モデルの連続区間」

| テーマ | 区間 | モデル | 回数 | 新規件数 |
|---|---|---|---:|---:|
| ai-copyright | 2026-08-03〜2026-09-05 | （記録なし） | 6 | 2663 |
| ai-copyright | 2026-09-20〜2026-09-20 | kimi-k2.6 | 1 | 468 |
| ai-copyright | 2026-09-29〜2026-11-27 | kimi-k2.7-code | 7 | 3164 |
| ai-copyright | 2026-12-05〜2026-12-05 | claude-haiku-5-5 | 1 | 447 |
| bike-blue-ticket | 2026-08-10〜2026-09-05 | （記録なし） | 4 | 418 |
| bike-blue-ticket | 2026-09-12〜2026-09-12 | kimi-k2.6 | 1 | 39 |
| bike-blue-ticket | 2026-09-28〜2026-11-27 | kimi-k2.7-code | 6 | 418 |
| bike-blue-ticket | 2026-12-07〜2026-12-07 | codex/gpt-6.2-sol-low | 1 | 64 |
| bukatsu-chiiki | 2026-08-02〜2026-09-02 | （記録なし） | 6 | 928 |
| bukatsu-chiiki | 2026-09-15〜2026-09-22 | kimi-k2.6 | 2 | 331 |
| bukatsu-chiiki | 2026-10-01〜2026-11-29 | kimi-k2.7-code | 7 | 905 |
| bukatsu-chiiki | 2026-12-06〜2026-12-06 | codex/gpt-6.2-sol-low | 1 | 126 |
| constitutional-amendment | 2026-08-08〜2026-09-05 | （記録なし） | 5 | 1137 |
| constitutional-amendment | 2026-09-18〜2026-09-26 | kimi-k2.6 | 2 | 447 |
| constitutional-amendment | 2026-10-04〜2026-11-23 | kimi-k2.7-code | 6 | 1341 |
| constitutional-amendment | 2026-12-10〜2026-12-10 | deepseek-v4.1-flash | 1 | 228 |
| consumption-tax-cut | 2026-08-03〜2026-09-01 | （記録なし） | 5 | 3229 |
| consumption-tax-cut | 2026-09-17〜2026-09-24 | kimi-k2.6 | 2 | 1135 |
| consumption-tax-cut | 2026-10-03〜2026-11-21 | kimi-k2.7-code | 6 | 3841 |
| consumption-tax-cut | 2026-12-02〜2026-12-02 | mixed | 1 | 677 |
| elderly-license-revocation | 2026-08-14〜2026-09-04 | （記録なし） | 3 | 252 |
| elderly-license-revocation | 2026-09-20〜2026-09-20 | kimi-k2.6 | 1 | 96 |
| elderly-license-revocation | 2026-09-30〜2026-11-28 | kimi-k2.7-code | 6 | 429 |
| elderly-license-revocation | 2026-12-06〜2026-12-06 | codex/gpt-6.2-sol-low | 1 | 40 |
| fukushuto | 2026-08-08〜2026-08-31 | （記録なし） | 4 | 1133 |
| fukushuto | 2026-09-17〜2026-09-24 | kimi-k2.6 | 2 | 562 |
| fukushuto | 2026-10-03〜2026-11-24 | kimi-k2.7-code | 7 | 1840 |
| fukushuto | 2026-12-03〜2026-12-03 | mixed | 1 | 273 |
| henoko-student-accident | 2026-08-18〜2026-08-24 | （記録なし） | 2 | 82 |
| henoko-student-accident | 2026-09-16〜2026-11-26 | kimi-k2.7-code | 6 | 217 |
| koshitsu-tenpakai | 2026-08-10〜2026-09-01 | （記録なし） | 4 | 1258 |
| koshitsu-tenpakai | 2026-09-18〜2026-09-27 | kimi-k2.6 | 2 | 666 |
| koshitsu-tenpakai | 2026-10-05〜2026-11-25 | kimi-k2.7-code | 6 | 1823 |
| school-nickname-ban | 2026-08-17〜2026-09-01 | （記録なし） | 2 | 58 |
| school-nickname-ban | 2026-09-20〜2026-09-20 | kimi-k2.6 | 1 | 21 |
| school-nickname-ban | 2026-10-18〜2026-11-19 | kimi-k2.7-code | 2 | 62 |

## D. 系列を分ける案（既存データは書き換えない）

同じ系列の回どうしは、ラベルの引き方が同じモデルなので、潮目・推移の比較に使ってよい。系列をまたぐ比較は、注記をつけるかやり直す。

| 系列 | 期間（実測） | 回数 | 新規件数 | 備考 |
|---|---|---:|---:|---|
| S0 記録なし | 2026-08-02〜09-05 | 41 | 11,158 | モデル不明。推測で埋めない。1系列とは扱わず「不明」として別枠 |
| S1 kimi-k2.6 | 2026-09-12〜09-27 | 14 | 3,765 | 9/6の事故（solar-pro4）のあと、9/12の回から記録が入った |
| S2 kimi-k2.7-code | 2026-09-16〜11-29 | 59 | 14,040 | 9/16・9/23の辺野古は `--model` で先行。全体の切替は9/28 |
| S3 暫定・混在 | 2026-12-02〜12-07 | 6 | 1,627 | mixed 2（950）・codex 3（230）・haiku 1（447）。系列にせず比較から外すのが無難 |
| S4 deepseek-v4.1-flash | 2026-12-10〜（継続中） | 1 | 228 | 固定モデル（configs/classifier-pin.yaml）。ここから先は固定どおりのはず |

S3の内訳はテーマごとに別（ai-copyright 12/5 haiku、bike 12/7 codex、bukatsu 12/6 codex、elderly 12/6 codex、consumption-tax 12/2 mixed、fukushuto 12/3 mixed）。
「同じテーマの連続区間」はC表の通り。

**境界日の案**: テーマごとに「記録上いちばん早い新モデルの回」を境界にする（全体一律の日付にしない）。
全体の目安は 9/12（記録開始）・9/28（K2.7を全体設定に）・12/2（週枠切れ）・12/10（DeepSeek固定）。
注: S1とS2は9/16〜9/27で重なる（辺野古が先行）。テーマ内では必ず時間順に1回だけ切り替わる。

**推測として書く点**: 系列間でラベルの引き方がどれくらい違うかは、K2.6→K2.7の同一30件比較（論点77%・賛否73%一致、DATA_REFRESH.md）しか実測が無い。
DeepSeekとKimiの一致率は測っていないので、S4の初回以降の潮目は注記つきで扱うのが安全（これは提案で、オーナー判断）。
