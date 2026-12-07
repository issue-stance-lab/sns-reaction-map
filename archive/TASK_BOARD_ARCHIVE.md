# TASK_BOARD アーカイブ — 完了済み・移管済み課題

移動日: 2026-07-05
元ファイル: TASK_BOARD.md（git履歴で全文参照可能）

---

## 完了済み課題

| 課題 | 担当 | 完了日 | 概要 |
|------|------|--------|------|
| 課題1: 公開準備 | Hermes | 2026-06-27 | ポータル・トピックページの品質を公開レベルに |
| 課題2: 投票バックエンド | Antigravity2 | 2026-06-24 | Supabaseバックエンド導入 |
| 課題3: 集客基盤 | Codex | 2026-06-27 | SEO・GA4・Search Console導入 |
| 課題4: パイプライン効率化 | Claude Code | 2026-06-24 | run_pipeline.py ワンコマンド化 |
| 課題5: 収益化 | Hermes→Claude/Antigravity | 2026-06-27 | Buy Me a Coffee・AdSense申請・ads.txt |
| 課題7: データ補充 | Codex/Claude Code | 2026-06-28 | 5テーマの追加収集・再分類。継続はLOOP.md④で管理 |
| 課題8: UI/UX改善 | Claude Code | 2026-06-27 | マガジン風UI・ツイート埋め込み・AI画像 |
| 課題9: テーマ別分類設計 | Claude Code | 2026-06-28 | school/henoko再設計完了 |
| 課題10: 投票導線改善 | Hermes | 2026-06-27 | 投票ガイドライン策定・全テーマ文言刷新 |
| 課題11: 投票エラー修正 | Claude Code | 2026-06-27 | スクリプト断片化+23505判定漏れ修正 |
| 課題12: 正式公開 | Claude Code | 2026-06-28 | GitHub Pages・SEO・GA4・OGP全適用 |
| 課題16: OGP画像 | Antigravity | 2026-07-01 | 8テーマOGP画像作成・適用 |
| 課題21: データ再分類 | Hermes | 2026-07-02 | school・elderly両テーマの保留率改善 |
| 課題22: BMC URL修正 | Claude Code | 2026-07-02 | 全ページのBuy Me a Coffee URL統一 |
| 課題25: スタンスマップ統一 | Claude Code | 2026-07-04 | 半円図→2Dマップ一括移行 |
| 課題26: v3構成改革 | ワーカーAI/Claude Code | 2026-07-05 | Phase A〜F全完了 |
| 課題64: 部活動テーマ「学習指導要領上の位置づけ」の未照合 | Claude Code | 2026-09-07 | 未照合だった第7節を照合し、第8節（制度の枠組み）・第9節（事故の補償）を新設。誤り3件を訂正し、未解決リスト8項目をすべて解消。全9節が本文照合済みに |

---

## 完了済み課題（2026-08〜09、詳細ファイルつき）

移動日: 2026-09-03。索引（`TASK_BOARD.md`）を小さく保つため、完了した課題は本文ごとここへ移す。
本文は `archive/tasks/task-{番号}.md` に残してあるので、経緯を追いたいときだけ開けばよい。

| 課題 | 担当 | 完了日 | 概要 | 詳細 |
|------|------|--------|------|------|
| 課題29: ページ内件数表示と sample_file の突き合わせ | Claude Code | 2026-08-08 | 全11テーマの論点件数を正典 `sample_file` から再現できる状態にし、`data/issue-counts/` を削除 | [archive/tasks/task-29.md](tasks/task-29.md) |
| 課題31: 「世論の潮目」ウィジェットの合成データ残存 | Claude Code | 2026-08-12 | koshitsu-tenpakai のウィジェットを実データへ差し替え | [archive/tasks/task-31.md](tasks/task-31.md) |
| 課題34: ページ更新スクリプトが再実行できないテーマの整備 | Claude Code | 2026-08-18 | 11テーマ全件をadapter化（同じ入力で2回実行しても差分が出ない） | [archive/tasks/task-34.md](tasks/task-34.md) |
| 課題35: デザインシステム同期の実験が宙に浮いている | Claude Code | 2026-08-27 | 休止実験として `archive/design-system-experiment/` へ格納 | [archive/tasks/task-35.md](tasks/task-35.md) |
| 課題36: 放置された作業ツリー3本 | Claude Code | 2026-08-08 | 3本とも削除。中間成果物4件は担当ブランチへ保全 | [archive/tasks/task-36.md](tasks/task-36.md) |
| 課題39: ポータルのカウントダウンが毎日ズレる | Claude Code | 2026-08-10 | 生成側で日付を計算するよう修正 | [archive/tasks/task-39.md](tasks/task-39.md) |
| 課題41: AI生成画像の制作方針と問い合わせ窓口を公開する | Claude Code | 2026-08-09 | 方針ページと窓口を公開 | [archive/tasks/task-41.md](tasks/task-41.md) |
| 課題42: AI生成画像を用途別方針へ移行する | Claude Code | 2026-08-09 | 全11テーマのヒーロー画像を統一 | [archive/tasks/task-42.md](tasks/task-42.md) |
| 課題44: SNS反応マップの共通デザインを再設計する | Claude Code | 2026-08-30 | 課題54へ統合。既存2Dは3D完成までのフォールバックとして維持 | [archive/tasks/task-44.md](tasks/task-44.md) |
| 課題57: 公開データ基盤と公開承認物の一本化 | Claude Code | 2026-08-31 | 段階4完了。トップページと公開10テーマすべてを公開データ基盤へ接続 | [archive/tasks/task-57.md](tasks/task-57.md) |
| 課題60: セッション開始時に読む文書を小さく保つ | Claude Code | 2026-09-04 | `TASK_BOARD.md` 索引化に続き `THEMES.yaml` を分割（44KB→9KB）。経緯は `themes/{テーマ名}.md` へ | [archive/tasks/task-60.md](tasks/task-60.md) |
| 課題62: 読み直しの「4割まで残してよい」が読み飛ばしに使われている | Claude Code | 2026-09-06 | `independence_gate` の未読判定を「読み飛ばし」と「読了後に増えた分」に分離。読み飛ばしは0件を要求。部活動「教員の働き方」の読み飛ばし54件で不合格になることを確認。読む作業自体は別作業（`quality/designs/2026-09-06-stage9a-reread-brief.md`） | [archive/tasks/task-62.md](tasks/task-62.md) |
| 課題63: 公開ファイル検査が非公開正典を読んで失敗する | Codex | 2026-09-06 | 課題62で非公開正典を読むようになった `test_planet_data` を GitHub Actions の公開ファイル検査から除外。非公開データ無しの370件と、手元の対象テス56件が通ることを確認 | [archive/tasks/task-63.md](tasks/task-63.md) |

| 課題70: 公開中の図解を一次資料と表現ルールに照らして点検する | Codex | 2026-09-22 | 公開中70枚を全数監査。指摘した皇室典範4枚に施行予定日を追記し、学校ページの件数表示も修正して本番確認 | [archive/tasks/task-70.md](tasks/task-70.md) |
| 課題95: 全テーマページの字体を共通化する | Codex | 2026-09-27 | 見出しをNoto Serif JP、本文・操作をNoto Sans JPへ統一。全10テーマと生成元へ反映し、本番確認 | [archive/tasks/task-95.md](tasks/task-95.md) |
| 課題104: よみやすを公開文章の標準推敲工程へ組み込む | Codex | 2026-10-02 | note・Website・SEO・Xの公開文章によみやすを自動適用し、数字とURLの変更を防ぐ検査を追加 | [archive/tasks/task-104.md](tasks/task-104.md) |

---

## グロース課題（GROWTH.yaml へ移管）

以下の課題はグロースループで管理する。詳細は `GROWTH.yaml` / `GROWTH_LOOP.md` を参照。

| 旧課題 | 対応する GROWTH.yaml 項目 |
|--------|--------------------------|
| 課題6: X初期フォロワー獲得・集客強化（@sns_hannou_ma 0→100） | recurring.x-posting |
| 課題14: ページ表示速度最適化（Lighthouse計測・Twitter widgets.js遅延読み込み） | capabilities（未起票、必要時に追加） |
| 課題20: テーマ別問題提起LP | capabilities（未起票、必要時に追加） |

---

## テーマ個別課題（THEMES.yaml へ移管）

以下の課題はテーマ工程として THEMES.yaml で管理する。

| 旧課題 | 対応する THEMES.yaml 工程 |
|--------|--------------------------|
| 課題23: ai-copyright 2D分類 | classify2d（done） |
| 課題24: 漫画コンテンツ追加 | manga_data / manga_img |
| 課題27: bukatsu-chiiki 画像生成 | manga_img（blocked） |
| 課題28: 旧3テーマ v3化 | classify2d → page_v3 |
| 課題46: 運用メモの公開停止 | Claude Code | 2026-08-13 | `docs/` 直下の運用メモ10件を `content/website/internal/` へ移動。verify_top_page.py に再発防止の検査を追加 |
| 課題76: 会話フォローが計測リストに出ない | Claude Code | 2026-09-20 | `x_post_views.py` の見出し正規表現が `（投稿済み）` 等の括弧書きで外れていた。括弧を許容し、テスト2本を追加。取りこぼしていた会話フォロー4本を計測 |
| 課題67: 定期計測が通常ポスト・引用RTを拾わない | Claude Code | 2026-09-22 | `x_post_views.py` の計測待ち抽出を、`投稿URL:`＋`表示回数:` 形式の通常ポスト・流入投稿・引用RTにも適用。旧形式は対象外のまま。未知の「○○実績」見出しに未計測があれば警告。テスト3本追加 |

---

## 旧チーム構成（参考）

| AI | 役割 | 得意分野 |
|----|------|---------|
| Claude Code | ハブ（司令塔） | 対話的設計・既存コード改善・git統合・ローカル実行 |
| Codex (GPT-5.5) | ワーカー | PR作成・テスト・長期実行タスク |
| Antigravity2 (Gemini 3.5 Flash) | ワーカー | フルスタックアプリ生成・バックエンド |
| Hermes (Kimi K2.6) | ワーカー | フロントエンド生成・UI品質 |

---

## 旧連絡メモ（完了済み）

| 日付 | 発信AI | 宛先AI | 内容 |
|------|--------|--------|------|
| [課題107: 投票接続障害](tasks/task-107.md) | Codex | 2026-10-31 | 停止中プロジェクトを再開。公開ブラウザの投票・結果表示・保存・重複防止を確認。試験票は集計外へ移動 |
| 2026-06-24 | Codex | Hermes/Claude Code | SEOツール追加。docs/seo-setup.mdの手順で適用 |
| 2026-06-24 | Codex | Claude Code | 課題4クロスレビュー。P1対応依頼 |
| 2026-06-24 | Claude Code | Codex | レビュー全6項目対応完了 |
| 2026-06-24 | Codex | Claude Code | 再レビュー。P3指摘 |
| 2026-06-24 | Claude Code | Codex | P3対応完了（try/finally化） |
| 2026-08-15 | Claude | 全員 | **ルート（`issue-stance-lab.github.io/`）は入口。説明を書き足さないこと。** 調査方法・編集方針・数字の読み方は `docs/about.html` に一本化する。ルートは `scripts/build_root_index.py` が正典から生成するので手で編集せず、変更後は `--check` で一致を確認する。読者にとってのトップは `/sns-reaction-map/` 側。詳細は課題48 |
| 2026-08-30 | Codex | 全員 | **上の2026-08-15ルールは廃止。** `sns-reaction-map.jp/` を唯一のトップにし、`issue-stance-lab/issue-stance-lab.github.io` を唯一の公開専用リポジトリとする。公開物は `docs/` から `scripts/sync_public_site.py` で同期する。詳細は課題48と `quality/designs/domain-migration-2026-08-30.md` |

| 2026-07-01 | Antigravity | 全員 | 課題16 OGP対応完了。build_reaction_map.pyにOGP自動挿入機能を追加済み |
| 2026-08-01 | Claude | 全員 | `archive/planning-2026-08/WORK_PLAN_2026-08.md` と `archive/planning-2026-08/WORK_PLAN_2026-08_SESSIONS.md` を追加。8月はこの計画に従い、S1〜S5 のセッション単位で進める。発注書は `configs/prompts/codex/` に置く |
| 2026-09-16 | Claude | 全員 | CI「公開ファイルの検査」が9/15夜から2回連続で失敗していたのを修正しmainへ反映（`9f065db`）。原因は9/15のbukatsu-chiiki更新（課題69）で `docs/sitemap.xml` の該当lastmod更新と `company/data-assets.json` の再生成が漏れていたため。`DATA_REFRESH.md` のsitemapチェックリストに `validate_theme_seo.py` のローカル実行を追記済み（課題69残り7テーマでの再発防止）。`verify_top_page.py` は課題69の収集停止8テーマ起因で従来どおりrc=1のまま（今回の修正と無関係、既知） |


---

## 課題46 の詳細（2026-08-13 完了）
### 課題46: 運用メモ9件が公開サイトから配信されている
**状態**: 未着手（2026-08-10 記録）
**きっかけ**: 課題45で `x-posts.md` をサイト配信から外した際、`docs/` 直下に
運用メモの `.md` が残っていることに気づいた。**9件すべて HTTP 200 で配信中**
（`https://issue-stance-lab.github.io/sns-reaction-map/<ファイル名>` で誰でも読める）。

| ファイル | 行数 | 内容 |
|---|---|---|
| `ga4-automation.md` | 334 | GA4の自動取得手順（OAuth設定を含む） |
| `gsc-automation.md` | 258 | Search Console の自動取得手順 |
| `voting_design_guideline.md` | 135 | 投票設問・選択肢の設計方針 |
| `growth-kpi-automation.md` | 107 | KPI取得の自動化メモ |
| `seo-setup.md` | 88 | SEO・X共有のセットアップ |
| `adsense-setup.md` | 84 | AdSense導入手順 |
| `supabase-votes-automation.md` | 84 | 投票数の自動取得メモ |
| `kpi-snapshot-request-2026-07-07.md` | 60 | KPI取得依頼（未対応のまま） |
| `substack-takaichi-reaction-table.md` | 43 | Substack貼り付け用の分類表 |

**調査済み（作業前に読むこと）**:
- **鍵・トークンは無い。** `client_secret` / `refresh_token` / APIキーはいずれも不在。
  `adsense-setup.md` の `ca-pub-1234567890123456` はプレースホルダで実IDではない。
  `ga4-automation.md` の `G-K10S4YCZFH` はページに埋まる公開値
- **課題45と同じく「漏洩」ではなく「見え方」の課題。** 運用の手順が読める状態
- **サイト内からリンクされていない**（`docs/*.html` に参照なし）。URL直打ちでのみ到達する
- 相互参照は `docs/` 内で閉じている（`ga4-automation` を2件、`gsc-automation` と
  `growth-kpi-automation` を各1件が参照）。**リポジトリ外からの参照は無い**
- `docs/images/README.md` はサブディレクトリなので別途判断（画像素材の説明）

**取るべき方法**: 課題45と同じ `git rm --cached` ＋ `.gitignore`。
ただし**それだけではサイト配信は止まらない**。デプロイは `docs/` を丸ごと
アップロードするため、**追跡を外してもローカルにファイルが残っていれば配信され続ける**
（課題45の `x-posts.md` はリポジトリ直下へ「移動」したので止まった）。

→ **この課題では「`docs/` の外へ移す」方が確実。** 移動先の候補は `content/website/internal/` など。
   相互参照が `docs/` 内で閉じているので、まとめて移せばリンクは壊れない。

**判断が要る点**: `substack-takaichi-reaction-table.md` は外部貼り付け用に作ったもので、
公開前提だった可能性がある。移す前にオーナーに確認すること。

**完了**: 2026-08-13。`git mv` で10件（9件＋`docs/images/README.md`）を `content/website/internal/` へ移動。
相互参照の書き換えは5行のみ。`substack-takaichi-reaction-table.md` も移動した（貼り付け元の作業ファイルで
リンク0件、かつ記載183件が現行正典447件と食い違うため）。機密は無かったが、`ga4-automation.md` と
`gsc-automation.md` にオーナーのローカルパスが含まれ、リポジトリが public のため git 履歴には残る。
- [task-65.md](tasks/task-65.md): URL付き通常ポストが自動計測から漏れ、台帳にも記録されない (課題67へ統合のためアーカイブ)
- [task-68.md](tasks/task-68.md): ai-copyright採用台帳の指紋不一致でCIが赤い (2026-09-15完了。実際はconsumption-tax-cut・koshitsu-tenpakaiも同時に不一致だったと判明し、3テーマとも`build_adoption_registry.py`で再生成・本番反映)
- [task-72.md](tasks/task-72.md): 論点タブUI（山なみへ戻らず他の論点へ切り替え） (2026-09-20完了。山なみ変換済み全10テーマへ本番反映。takaichiは山なみ未変換のため対象外のまま)
- [task-79.md](tasks/task-79.md): 山なみ10テーマの構成監査 (2026-09-20完了。A-3「議論の中心」3テーマ追加・B系の数字食い違い2テーマ訂正・C系の空マーカー7テーマ分削除・C-5「調査条件」ボックス2テーマ追加をすべて本番反映。henoko-student-accidentだけ2026-09-13のオーナーの明示決定によりC-5対象外。**番号は当初「課題76」で登録したが、同日に別セッションが同じ番号で別件（会話フォローの計測漏れ）を登録・完了・アーカイブしたため、この課題を課題79へ採番し直した**)
- [task-83.md](tasks/task-83.md): GROWTH.yamlのrecurring(x-profile・gsc-review等)がダッシュボードの遅れ検知に入っていなかった (2026-09-21完了。旧LOOP.md/GROWTH_LOOP.md廃止時の課題管理棚卸しで発見。cadence欄が自由記述で機械解析できないため、項目ごとにstale_after_daysを明示させる方式でrender.pyに汎用の遅延アラートを実装しOPERATIONS.mdへ反映。副産物でx-profileのlast_run更新漏れ74日を発見・訂正。gsc-reviewは実データ確認の結果、直近90日の表示回数が全サイトで2件のみと判明し、独自ドメイン移行（課題55、Search Console物件を作り直し中）による母数不足で改善候補なしと結論。次回は課題55の登録件数回復後に再確認)
- [task-84.md](tasks/task-84.md): 公開済みページの構造(ヒートマップCanvas・漫画/投票画像)を定期的に再監査する仕組みが無い (2026-09-21完了。旧LOOP.mdの①監査からの積み残し。実装前にsmCanvasMain/smCanvasHeatが「議論の山なみ」リニューアルで死んだCSSセレクタになっている(実体はwindow.PLANET_DATAというインラインJSON)と判明し、旧チェックリストを流用せず実物に合わせて`verify_page_structure.py`を新設。チャートの実データ有無・画像/スクリプト参照切れ・JS組み立ての論点画像(課題80と同種)を検査しrun_public_checks.py経由でCIへ接続。実装中は`<script>`内JSコードの文字列結合断片(`'+xxxImgPath+'`)をsrc参照と誤検知する問題が出たため、script本文を空白化してから検査するよう修正)
- [task-53.md](tasks/task-53.md): X検索実測を1週間記録し、X API移行費用をレビューする (2026-09-21完了。期限2026-09-05を過ぎて放置されていたのをTASK_BOARD索引確認で発見。台帳(company/dashboard/x-search-usage.json、非公開)への記録自体は8/29から中断なく自動継続していたが、集計してレビューする工程だけが未実施だった。実測23日間・68回のデータで費用試算した結果、投稿のみAPI化なら月額上限3,000円の3〜4割、投稿者情報まで含めると23日平均では上限内・直近7日ペースではわずかに超える水準。切り替えるべき技術的な困りごとが記録上見当たらないため、API移行見送り・ブラウザ運用継続と結論して完了)
- [task-78.md](tasks/task-78.md): 高齢者免許返納・高市文春問題の正典がGit（公開リポジトリ）に追跡されたまま残っていた (2026-09-21完了。2026-09-20に追跡解消・外付けバックアップ・CI緑化は完了済みだったが、過去にpush済みの履歴からの完全削除だけが残っていた。影響を調査したところ、対象コミットが2,378件（全履歴の97%）、書き換えると作業ツリー25個・並行セッション36個すべてに影響することが判明。対象2ファイルは過去の使い捨てデータではなく`THEMES.yaml`の`sample_file`として現在も使用中の現役データであることも確認。投稿自体が元々公開情報・フォーク0件・今後の追跡は既に停止済みという条件と、書き換えのコストを比べ、オーナー承認のうえ履歴書き換えは見送り・現状維持で完了と判断)
- [task-37.md](tasks/task-37.md): validate_theme_seo.pyが1件落ちている (2026-09-21完了。2026-08-07発見のai-copyrightページのdateModified/THEMES.yaml updated_at不一致は、再検査したところ両方とも2026-09-20で一致し解消済みと確認。原因コミットの特定はできなかったが、日付を書き込む4つの経路（refresh_topic.pyのpromote・候補生成・bukatsu-chiiki専用・consumption-tax-cut専用）すべてを調べ、同種の不一致を生む欠陥が無いことを確認。あわせてこの検査がrun_public_checks.py経由の自動検査になったのは2026-09-02（発見時点ではまだ手動実行のみ）だったと判明し、今後の再発は自動検査で捕捉される状態になっていることを確認して完了)
- [task-40.md](tasks/task-40.md): 2026-07-26の一斉収集が正典に統合されていない (2026-09-21完了。副首都・高市・自転車青切符・高齢者免許・辺野古は既に統合済みで、残っていたあだ名禁止テーマの保留投稿1件（「ジャスティス切嗣というあだ名でいじめられた」）をブラウザで実際のX投稿を開いて確認したところ、投稿者が「佐々木小次郎名言bot」というジョーク専用の自動アカウントと判明し、実在のいじめ体験ではない（対象外）と確定して当初対象をすべて解消。同課題内で2026-09-06に見つかっていた自転車青切符の別集合（7/26保存72件中17件が正典に見当たらない問題、未解決）は[課題85](tasks/task-85.md)として切り出した)
- [task-87.md](tasks/task-87.md): takaichi投稿2件の断定的主張を一次資料と照合（誇張・不正確を検出） (2026-09-22完了。2026-09-22更新回・147件新規投稿の本文確認中に見つかった断定調の強い2件を、国会会議録検索システムAPI・週刊現代記事など一次資料と照合。投稿A「高市事務所が文書でZOOM会議・面識を認めた」は文書回答とオンライン会議参加自体は事実だが「面識」「ZOOM会議」「答弁が全て虚偽と確定」は不正確・誇張と判明。投稿B「国会で虚偽答弁を認めた」（週刊現代スクープ引用）は一次資料で確認できず、そもそも該当期間に実質審議自体が開かれていなかった。オーナー承認のうえ投稿Aをeditorial_overrideでarticle_usable=falseに変更（投稿Bは元々false）。同日別コミットで実名侮辱表現1件に適用した処理と同じ手順)
- [task-88.md](tasks/task-88.md): takaichi（高市文春問題）テーマの廃止（このサイト初のテーマ削除） (2026-09-22完了、オーナー承認。課題87の一次資料照合で「unlistedの理由（存命個人実名の疑惑・AdSense上不利）は解消していない」と裏付けられたうえ、`--prepare-promotion`が2026-08-21のunlisted化で削除済みのrefresh_at欄を前提にしておりエラーで停止することが判明。`collect_mode: event-driven`化で定期収集の催促は止めたが、オーナーから「それなら削除と同じ」「催促のループに陥る」と指摘を受けテーマ自体を廃止。公開ページ・画像25枚・専用スクリプト4本・専用テスト・`data/verification/`配下を削除し、`configs/refresh-pipeline.yaml`・`verify_builder_rebuildability.py`のBUILDERSタプル・`test_theme_hero_assets.py`のREMAINING_HEROES・`test_refresh_topic.py`の無条件import等、消しただけでは壊れる箇所を修正。`recompute_public_unreviewed.py`の`expected_canonical_files=11→10`（ユニットテストには捕捉されない静かな罠）、`decision-evidence.json`のtakaichiキー削除（Git履歴には残る）、`run_public_checks.py`のPRIVATE_DATA_TESTS除外リスト整理も対応。Git履歴からの完全消去はできない前提（課題78）で、「削除」は今後の追跡・表示から外すことを意味する。非公開正典（social-samples/）は削除せず維持。手順を[.claude/skills/retire-topic/SKILL.md](../.claude/skills/retire-topic/SKILL.md)として新設)
- [task-90.md](tasks/task-90.md): ai-copyrightの「世論の潮目」が山なみ移行後、通常更新で動かなくなっている (2026-10-08完了。潮目を直す代わりに外し、「意見の推移」に一本化した。8/3〜10/6の9回、更新処理が貼り直し・数字検査が照合。承認 approval-20261007-002)
- [task-82.md](tasks/task-82.md): トップページのテーマカードのラベル表記が実際の形式と食い違っている (2026-10-15完了。課題106でトップページを configs/top-page.json から生成する仕組みにし、ラベルは設定の1か所（format_label「SNS反応マップ」）に統一した)

- [task-109.md](tasks/task-109.md): 部活動の地域移行・自転車の青切符のスマホ表示を短縮（2026-12-07。幅375pxで12,699pxと12,952px）
