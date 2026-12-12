# 賃貸の退去費用（rental-restoration）の作業記録

`THEMES.yaml` の工程の状態はあちらが正典。ここには経緯だけを置く。

## 2026-12-12 新規テーマとして初回収集・公開準備

大澤さんの指示（2026-12-12）で、4週間計画を2週間に圧縮した一環として追加。
目的は「困って検索する疑問形」のテーマを検索の入口にすること。
候補メモは `Projects/副業/ニーズ調査/2026-11-26_SNS反応まっぷ次テーマ候補/report.md` の3位「引っ越し・賃貸」
（知恵袋で退去費用・原状回復が20件、負担範囲・高額請求）。

### 作りの方針

- 1ページで、疑問ごとの見出しに答える。疑問は6つ（敷金は戻る・どこまで負担・クリーニング特約・立会い・見積もりが高いと感じたとき・争い方）。
  論点（main_issue）をこの6つに対応させた。公開データの論点IDは `rental-restoration-deposit` など。
- 最初の1画面は、既存10テーマと同じ `scripts/first_view.py` の部品で作る。
  設定は `configs/first-view.json`、投票は新しい投票ID `rental-restoration-stance-v1`（4択）。
- ページ生成は `scripts/build_rental_restoration_page.py`（同じ入力から同じ出力。2回流して差分ゼロを確認）。
  手書きの文言と出典は `configs/rental-restoration-content.json`。件数と割合は分類結果から数える。
- テンプレート元のテーマは無い（既存ページを写さず、小さく作った）。読書面（理由の詳細）・山なみ・潮目・図解・漫画は今回は作っていない。

### 収集（2026-12-12、Yahooリアルタイム検索）

- 検索語16語（`configs/topics/rental-restoration.yaml`。後から変えない）。不満の語（高い・おかしい・払いたくない）だけでなく、
  制度の語（原状回復 ガイドライン・特約・立会い・敷金 返還）も混ぜた。
- 取得287件（重複は tweet_id で除外済み）。全件に `fetched_at` あり。投稿日は記録していないため、
  `sample_period` は収集日だけ（`2026-12-12`、`sample_period_source: fetched_at_only`）。
- 本文のハイライト印（START/END）は分類に送る前に取り除いた。

### 分類

- モデル: DeepSeek V4.1 Flash（OpenCode Go、hermes の既定設定）。Codexは使っていない（週枠が90%のため）。
  分類器は消費税減税のものを写して作った（`scripts/classify_rental_restoration_arena_hermes.py`）。
- 試しの12件で体系外のラベルが出ないことを確認してから全件を流した。残りは4並列。
- 関連264件、意見148件。意見の立場は 借主の負担は重すぎる93・借主が負担するのが筋11・場合による13・中立・情報31。
- 論点は 請求額・見積もり41、線引き40、敷金21、立会い15、争い方・相談先14、クリーニング特約14、その他3。
- 借主側が63%、貸主側が7%と大きく偏る。X上で退去費用を話題にするのは請求された側が多いためで、世論の割合ではない。
  ページは「まだ少ない」「世論調査ではない」を明記し、立場で見せ方を変えない。
- 同じ文面の投稿は2種類・計4件（同文の連投）。まとめず1件ずつ数えた。
- 理由の区分（借主側4つ・貸主側4つ）は、同じモデルで意見ごとに付けた（`scripts/classify_rental_restoration_reasons.py`、
  結果は非公開の `social-samples/rental-restoration_reasons.json`）。

### 確認していないこと

- 今回は新テーマの初回なので、読み手2名の伏せ読み・全件本文確認（theme-refresh の新ルール）は行っていない。
  代わりに「貸主側」「場合による」の全24件の要旨を目で見て、立場の誤りが大きくないことだけ確認した。
  次回の定期収集（2026-12-26）で、全件本文確認を通すこと。
- 一次資料で確かめられなかったこと: 敷金の返還期限を法律が日数で決めているか、少額訴訟の今の上限額、2011年より後の判決、請求額の相場の公的統計。

### 公開の登録

- `configs/site-cases.json` と `configs/theme-seo.json`（URL集合が一致）、`configs/top-page.json`（4番目に挿入）、
  `configs/public-data-taxonomy.json`、`scripts/public_registry_common.py` の QUESTIONS、`.gitignore`（投稿本文を含む `social-samples/rental-restoration_*`）。
- OGPは文字だけの仮画像（`docs/ogp/rental-restoration.png`）。差し替える場合はオーナーが画像を作る。
- `supabase/functions/cast-vote/index.ts` の許可リストに `rental-restoration-stance-v1: 4` を足した。
  **関数をデプロイしないと、投票は `invalid_topic` で弾かれる。** デプロイはオーナーが管理画面で行う。

### 既存の検査に合わせて足したもの（2026-12-12）

新しいテーマを足すと、全テーマ共通の検査が「10テーマ」前提で落ちるため、次を追加・更新した。

- 授業・ディベート節の設定 `configs/classroom/rental-restoration.json`（生成は `build_rental_restoration_page.py` から呼ぶ）。
- 主張の資料照合 7件（`scripts/rental_restoration_fact_checks.py`、投稿との対応は `data/rental-restoration_claim_posts.json`
  と `data/verification/rental-restoration-claims.json`。tweet_id だけで本文は入れていない）。照合は AI による確認で、人間の監査ではない。
- 更新の登録 `configs/refresh-pipeline.yaml` と `scripts/refresh_adapters/rental_restoration.py`。
  当面は手動更新（`page_update_mode: manual`）。理由の区分づけが更新の候補ツリーの外にあるため、`build()` は止まって手順を案内する。
- 検査側の変更（弱めてはいない）: `verify_top_page.py` にカードを1枚、`verify_page_structure.py` に「図なし」宣言の例外
  （`<meta name="page-structure" content="no-chart">`）、`sync_issue_counts.py` に専用ビルダの例外、
  `verify_theme_page.py` の投票フック（最初の1画面の `data-fv-topic`）、各テストの「10→11」。
