# 課題69: 定期データ更新の通常運用の型を確立する

**状態**: 進行中
**担当**: 開発・データ部（収集・表示更新）／編集部（本文確認）
**関連**: 54（山なみ移行本体。完了・一般公開承認済み）/ 63（Xデータの定期収集整備。過去データの品質洗い出しが中心で、この追い込み読みは「担当範囲外」と明記済みのため本課題へ引き継いだ）

## 何を解決するか

課題54（山なみリニューアル）を最優先していたため、8テーマの定期収集が1〜8日超過したまま止まっていた。課題54完了・CEO承認（2026-09-15、`approval-20260915-001`）を受け、定期収集を再開する。

複数テーマを同時に段取りしようとすると、テーマごとに違う詰まりどころに同時対応することになり収拾がつかなくなる（過去に副首都・憲法改正の並行作業で分岐が生じた前例あり）。そのため、**「部活動の地域移行」1テーマだけに絞り、収集→編集再読→表示更新→公開までを一気通貫で実施し、そこで得た手順を「今後どのテーマでも使う標準手順」として`DATA_REFRESH.md`へ固定する**。残り7テーマは、この型を1つずつ当てはめて消化していく。

部活動の地域移行を最初の実例に選んだ理由: 止まっている日数（6日）に加え、編集再読（本文を人が実際に確認する作業）の余裕が2論点とも上限40%まで残り2件相当しかなく、最も切迫していたため。

## 方針

`DATA_REFRESH.md`に2026-09-15付で追記する「定期更新セッションの進め方」「読み込み確認のやり方」に従う。要点:
- 収集（正典への保存まで）と、サイト表示の更新は別工程として扱う。独自性検査（`independence_gate`）は`refresh_topic.py`の収集処理には組み込まれておらず、山なみ区画の表示更新（`refresh_planet_section.py --for-docs`）でだけ効く
- 収集した直後に`verify_reread_headroom.py`でその場の影響を確認する
- 読み込み確認は対象件数÷25件を並列数の目安にし、自動分類スクリプトへの置き換えを禁止、完了後に論点ごと10件以上を抜き取って本文と記録の一致を確認する（消費税減税の使い回し要約の再発防止）

## 実施記録

### 2026-09-15〜16 部活動の地域移行・辺野古高校生死亡事故（1〜2テーマ目）を完了

詳細は[quality/reviews/2026-09-15-task69-bukatsu-henoko-details.md](../quality/reviews/2026-09-15-task69-bukatsu-henoko-details.md)
に切り出した（400行上限のため、2026-09-18）。要点:
- 部活動: 新規223件（意見179件）→正典1,618件。読み込み確認166件。ここで
  「定期更新1回分の実務手順」（`DATA_REFRESH.md`）を確立
- 辺野古: 新規80件（意見72件、API拒否1件除外）→正典552件・意見430件。
  辺野古専用の過剰な指紋チェックを撤去（[[project_henoko_guard_bug]]）
- 両テーマとも本番反映済み。マージ時の`docs/index.html`・`data-backup-status.json`
  衝突は「手で書き換えず`sync_portal_stats.py`／`backup_private_data.py`で
  作り直す」で解消——以後の同型衝突もこの手順が前例になった

### 2026-09-17 fukushuto（3テーマ目）で収集完了、公開候補作成が既存バグで停止

詳細は[quality/reviews/2026-09-17-task69-fukushuto-details.md](../quality/reviews/2026-09-17-task69-fukushuto-details.md)
に切り出した（400行上限のため、2026-09-18）。要点:
- 新規291件（意見229件）→累積正典1,733件・意見1,452件
- 山なみ変換で消えた一次資料照合セクション（FACT_CHECK）を復元。6件の不具合を
  発見・解消して`--apply-promotion`成功、本番反映済み（`a5d9256`）
- 持ち越しで「koshitsu/bike/constitutionalもFACT_CHECK系マーカー0件」と記録したが、
  **2026-09-18に誤りと判明**（koshitsu標準化の節を参照。各テーマ固有のマーカー名
  ではなくfukushuto固有の文字列で検索した誤検知と推測）

### 2026-09-17 fukushutoページの構成をオーナー指示で起承転結型に再編（本番反映済み）

本番反映後、オーナーから「内容に統一感がない、起承転結にしたい」との指摘。診断した
ところ、同じ情報が複数箇所で重複していた（事実整理2回・6論点の説明が2〜3箇所・
数字の再掲）のが原因と判明。オーナー承認のうえ以下へ再編し、mainへ反映済み
（`b3491fe`、作業ツリー`../isa-wt-fukushuto-narrative`は削除済み）。

- 起: 「背景・経緯」と「必要性・制度・場所を分けて確認」を1セクションへ統合
- 承: 山なみはそのまま。論点解説カード（6枚・図解画像）を削除し、画像は各論点の
  詳細パネル（fallback側・実際の操作画面側drawPanel()の両方）へ移設
- 転: 「一次資料照合コーナー」を最後尾から山なみ直後へ前倒し
- 結: 投票＋編集・分析情報はそのまま。スタンス集計（3統計、山なみと数字が重複）は削除

**このテーマ固有の教訓（他の山なみテーマにも起きうる）**: 画像を含む対話的な
可視化部分（山なみ本体・詳細パネル・`drawPanel()`のJS）は`build_planet_page_preview.py`
（10テーマ共通）が`refresh_verified_planet()`のたびに丸ごと作り直すため、そこへ
直接書き込んだ変更は次回の定期更新で消える。一次資料照合コーナーと同じ「後付けの
補完処理」方式（`apply_landing_images()`、`refresh_verified_planet()`の直後に必ず
呼ぶ）で解決した。共通コード（`build_planet_page_preview.py`）自体には手を入れて
いない。あわせて、JS文字列の途中に`src="images/…-'+var+'"`のような未完成パスを
書くと`validate_theme_seo.py`の参照チェックが誤検知することも判明（パスは先に
1つの変数へ組み立ててから埋め込むこと）。

koshitsu-tenpakai・bike-blue-ticket・constitutional-amendmentの定期更新に着手する
際、これらのテーマにも同種の「画像・カード・集計の重複」がないか、着手前に一度
ページ構成を確認する価値がある（今回のような重複はfukushuto固有の可能性が高いが
未確認）。

### 2026-09-18 koshitsu-tenpakai（4テーマ目）着手前の確認で、上記「FACT_CHECKマーカー0件」が3テーマとも誤りと判明

作業ツリー（`../isa-wt-task69-koshitsu`）で着手する前に、上記持ち越し課題の前提
（bike-blue-ticket・constitutional-amendment・koshitsu-tenpakaiもFACT_CHECK系
マーカーが0件）を実機で確認したところ、**3テーマとも該当マーカーは最初から存在し、
一度も欠落していなかった**。

- koshitsu-tenpakai: `KOSHITSU_AUDIT_START/END`が現行ページに存在（1461/1463行）。
  `refresh_adapters/koshitsu.py`の`_run_process_sections`が呼ぶ
  `build_koshitsu_process_sections.py`も存在し、正常に動く経路
- bike-blue-ticket: `PROCESS_SECTIONS_START/END`が存在（1856/1956行）。
  `git log -S`で2026-08-16の導入以来、削除された履歴なし
- constitutional-amendment: `CLAIM_AUDIT_START/END`が存在（2464/2493行）。
  `git log -S`で2026-08-20の導入以来、削除された履歴なし
- koshitsu-tenpakaiは2026-09-15の候補統合（`aba5a18`、課題54側の作業）で
  この山なみページ自体が作られており、fukushutoの調査（2026-09-17）時点でも
  マーカーは既に存在していたはず。それでも「0件」と記録されたのは、おそらく
  各テーマ固有のマーカー名（`KOSHITSU_AUDIT`/`PROCESS_SECTIONS`/`CLAIM_AUDIT`）
  ではなく、fukushuto固有の`FACT_CHECK`という文字列で検索した誤検知と推測される
  （3テーマとも実際のマーカー名がFACT_CHECKとは異なる）

**教訓**: 「他テーマも同じ壊れ方をしているはず」という推測は、そのテーマの実際の
マーカー名で個別に確認するまで確定させない（[[feedback_verify_against_precedent]]
と同じ考え方）。この訂正により、①FACT_CHECK復元は3テーマとも不要と判明。
残る②〜④（apply_public_countsの山なみ分岐漏れ・正典先行差し替え・
number_provenance同期漏れ）は山なみ共通アーキテクチャの論点であり、
個別マーカーの有無とは独立に確認が必要。

### 2026-09-18 koshitsu-tenpakai: 収集は完了・公開はkoshitsu固有の監査ゲートで停止（要オーナー判断）

koshitsu-tenpakai専用の候補統合方式（`koshitsu_production.py`、正典の
未監査変更を検出すると意図的に公開を拒否する設計）を発見し、オーナーへ次の
方針を確認する持ち越しとした経緯。詳細は
[quality/reviews/2026-09-18-task69-koshitsu-audit-gate-details.md](../quality/reviews/2026-09-18-task69-koshitsu-audit-gate-details.md)
に切り出した（400行上限のため、2026-09-19）。この後の展開は次の項目を参照。

### 2026-09-18 consumption-tax-cut（5テーマ目）を収集から本番反映まで実施

[詳細](../quality/reviews/2026-09-18-task69-consumption-tax-details.md)。新規624件→
正典4,386件・意見3,890件。山なみ変換後初のページ生成不具合（5件目の同型）と4論点795件の
編集再読を解消し本番反映。標準検査・unittest 970件・run_public_checks.pyともNG0件。
残り課題: bike-blue-ticket・constitutional-amendment着手時はapply_public_countsの
山なみ分岐漏れ・正典先行差し替え・number_provenance同期漏れの3点を個別確認すること。

### 2026-09-18 consumption-tax-cutをfukushutoと同じ起承転結型へ再編（本番反映済み）

オーナー指摘（「副首都と同じであっちいったりこっちいったりする」）で確認したところ、
副首都の9/17再編前と同じ3種類の重複と判明し、承認のうえ再編した
（`517972f`、作業ツリー`../isa-wt-ctc-narrative`は削除済み）。

- 承: 「6つの論点」解説カード6枚（山なみの論点別パネルと内容重複）を削除し
  画像は各論点パネルへ移設
- 転: 一次資料照合（最後尾＝97%地点にあった）を山なみ直後へ前倒し
- 結: スタンス集計（山なみの凡例と数字が重複）を削除

**fukushutoとの違い**: consumption-tax-cutは`build_consumption_tax_page.py`
（テキスト系）と`refresh_planet_section.py`（PLANET_SECTION）が分業しており、
論点画像の後付け補完（`_inject_ctc_landing_images()`）は後者のTOPIC_ENRICHへ
置いた。一次資料照合は前者側で「マーカーがどこにあっても毎回
PLANET_SECTION_END直後へ動かす」方式にした。標準検査4種・unittest 970件・
`run_public_checks.py`はNG0件、ブラウザでも確認済み。

**残り課題**: 残る3テーマにも同種の重複がないか、着手前に確認する価値がある。

### 2026-09-18 consumption-tax-cut: 投票結果が旧アリーナ地図（空白）へ自動スクロールする不具合を解消

オーナー報告「論点をタップすると前のマップが出てきます」を調査。9/14の山なみ切り替え
（`4b973a4`）で旧アリーナ（`stance-map-section`、canvas散布図）の描画スクリプトが
削除されたのに、HTMLの器とSM_RAWだけが残存し、投票後は毎回この空の器へ自動
スクロールしていた（`6ff0878`）。同じ切り替えを受けたfukushuto・bukatsu-chiiki・
koshitsu-tenpakaiは器ごと撤去済みと確認し、同じ形に揃えて削除
（`getElementById`は元からnullガード済み）。SM_RAWは`build_consumption_tax_page.py`が
毎回検査する対象のため残した。標準検査・unittest 970件・`run_public_checks.py`はNG0件。

### 2026-09-18 koshitsu-tenpakai: 候補統合方式を廃止し、標準adapter経路へ接続・本番反映まで完了（6テーマ目）

オーナーへ「候補統合方式を続けるか、他9テーマと同じ標準の型へ繋ぎ直すか」を確認し、
繋ぎ直しの承認を得た。実施内容は`feef38a`（作業ツリー`../isa-wt-task69-koshitsu`）。

**分かったこと（着手前の想定より深刻だった）**: koshitsu_production.pyは正典が
承認済み候補と一致するかを検査するだけで、**山なみ本体を正典データから作り直す
機能自体を持っていなかった**（2026-09-13に一度だけ作った固定プロトタイプを
毎回貼り直すだけ）。`build_koshitsu_arena.py`自身の`build()`もPLANET_SECTION
判定でこの経路へ委譲するだけで、他9テーマが使う`build_planet_page_preview.py`
（`bpd.build()`・`independence_gate()`・`render_planet()`等）には一度も
繋がっていなかった。

**実施**:
1. `build_koshitsu_arena.py`に`refresh_verified_planet()`（fukushuto等と同型、
   `bpd.build(THEME)`→`independence_gate`→`render_planet`→PLANET_SECTION差し替え）
   を追加し、`build()`・`--public-counts-only`の両方でkoshitsu_production.pyへの
   委譲を置き換えた
2. `apply_koshitsu_extras()`を新設。共通ジェネレータが知らない皇室典範専用の
   3箇所（軸の注記「色は今回案全体への評価です」・論点ジャンプリンク6件・
   「詳細データ」の論点×評価テーブル）を、再生成のたびに差し戻す。3件目の
   詳細データテーブルは`--prepare-promotion`を実際に走らせて初めて発覚した
   （山なみ区画の外にあり件数を持つ箇所、[[reference_planet_regen_wipes_hand_edits]]
   と同型）。公開JSON（`data/public/themes/koshitsu-tenpakai.json`）から
   論点×評価の集計表を作り直す`build_koshitsu_detail_table()`を新設して対応
3. `refresh_adapters/koshitsu.py`の`build()`から冗長な二重分岐を削除し、
   他テーマと同じ`_run_builder→_run_process_sections→_apply_tide`経路へ統一

**実機検証**: `--resume --prepare-promotion`を実行し`status: prepared`まで到達
（2回目、詳細データテーブル修正後）。副産物として、山なみ変換後の共通コード側
修正2件（副首都で発見・修正済みのCSSバグ）が皇室典範の公開ページには未反映
だったことも判明（同じ入力でも再生成のたびに差分が出続ける形で残っていた）。

**独自性検査（軽量版）で実際に必要だった作業**: `independence_gate`が
「語られていない争点」2件（`koshitsu-tenpakai-adoption-age`・`-birth-pressure`、
`data/verification/koshitsu-tenpakai-sunk-continents.json`）の母数(sns_base)が
旧意見数1245のままだとNG。新規280件（意見）を候補語で再検索し、既存の一致条件
（一次資料の論点に直接触れているか）と照らして新規の一致が無いことを確認した
うえで母数を1525へ更新。**全280件の個別監査は不要で、他9テーマと同じ軽量な
再読ルールで足りた**——これが今回オーナーへ確認した本題への回答。

**apply-promotion時に新たなNG33件（number_provenance）を発見・解消**:
標準経路へ繋いだことで初めて効くようになった検査が、他に2種類の見落としを
検出した。①`exclude_selectors`が旧2項目（review-note・article-trust-observations）
のままで、他9テーマ共通の基準セット（`note`・`findings`・`sunk`・`#planet-data`）が
未反映（「本文確認後に追加された投稿N件」の注記6箇所・coverage_note内の
一次監査由来の数字が該当）。②山なみ本体の外にあるのに件数を持つ箇所が
2箇所（ヒーローの`<p class="lead">`・`#issue-cards`の論点別バッジ6件）、
2026-09-13当時の値のまま取り残されていた。`apply_koshitsu_hero_lead()`・
`apply_koshitsu_issue_card_counts()`を新設して解消（`6c5cd47`）。

**本番反映**: 完了。`--apply-promotion`成功（`status: promoted`、正典1,950件・
意見1,525件）。マージ時に`TASK_BOARD.md`・`company/data-assets.json`・
`company/data-backup-status.json`・`data/public/catalog.json`・
`data/verification/adoption/registry.json`・`docs/index.html`・本ファイルで
衝突（consumption-tax-cutの同日反映と同型）。台帳・登録簿類は手で行を
書き換えず`build_adoption_registry.py`・`data_asset_inventory.py`・
`sync_portal_stats.py`で作り直し、文書は両セッションの記述を残す形で解消。
標準検査4種・`unittest`970件（`test_published_page_matches_canonical`含め
全通過）・`run_public_checks.py`いずれも最終的にNG0件。次回収集は9/25。
作業ツリー（`../isa-wt-task69-koshitsu`）は反映後に削除予定。

**残り課題**: bike-blue-ticket・constitutional-amendmentは、koshitsuと同じ
「候補統合方式」ではなく標準adapter経路を最初から使っているため今回の
繋ぎ替え作業は不要。ただし山なみ本体の外にあるのに件数を持つ箇所
（ヒーローのlead・詳細データ表・カード件数バッジ等）は個別に存在しうるため、
着手時に`verify_number_provenance.py`で必ず確認すること。

### 2026-09-18 koshitsu-tenpakai: 「議論の中心」追加・起承転結型へ再編（本番反映済み）

詳細は[quality/reviews/2026-09-18-task69-koshitsu-narrative-details.md](../quality/reviews/2026-09-18-task69-koshitsu-narrative-details.md)
に切り出した（400行上限のため、2026-09-19）。要点:
- オーナー指摘で、他テーマにあるヒーロー内「議論の中心」を追加（`apply_koshitsu_conclusion()`）
- 図解を山の論点パネルへ移し、一次資料照合を山なみ直後へ移動（`apply_koshitsu_landing_images()`）
- 教訓: 差分ベースの点検は「両方に無い要素」を検出できない。他テーマと画面を横並びで見比べる

### 2026-09-18〜19 constitutional-amendment（7テーマ目）を収集から本番反映まで実施

[詳細](../quality/reviews/2026-09-19-task69-constitutional-amendment-details.md)。新規223件（意見199件）→
累積1,779件・意見1,568件、次回9/25。独自性検査は軽量な再読で通過（語られていない争点2件の母数を更新）、
`verify_number_provenance.py` のNG3件（`exclude_selectors` の `note` 漏れ）を解消して本番反映済み。
着手時は他テーマとのページ構成の横並び比較と、`verify_number_provenance.py` の確認を先にすること。

### 2026-09-19 constitutional-amendment: オーナー指示で図解カードを起承転結型へ再編（本番反映済み）

オーナー指示「図解カードをまとめて起承転結型に再編して」を受け着手。他5山なみ
テーマの再編コミットを先に読み、fukushuto/consumption-tax-cutの「解説カードごと
削除」方式をそのまま当てはめようとしたところ、憲法改正論議だけは各カードに
編集部選定の代表投稿2件（`FEATURED_POSTS`、`add_featured_posts()`が正典との
sha256照合込みで管理）が同居しており、他2テーマには無い固有の価値だと判明
（[[feedback_verify_against_precedent]]どおり、前例を鵜呑みにせず実際の構造を
確認して助かった）。カードごと削除は代表投稿の消失につながるため見送り、
koshitsu-tenpakaiの「画像だけ論点パネルへ移設し、代表投稿は残す」方式を採用。

`build_constitutional_arena.py`に`apply_landing_images()`を新設し、画像を
フォールバック側6パネル＋drawPanel()側JSの両方へ差し戻す（fukushutoの
apply_landing_imagesと同型）。旧カードは画像・説明文・賛否一言を削除し見出しを
「論点ごとのX投稿」へ変更。モーダルのクリック判定は静的forEachからイベント委譲
（`closest('.explainer-card[data-img]')`)へ変更し、動的挿入画像でも反応するようにした
（fukushuto・koshitsuと同型）。CSSは`#explainer-section`スコープの`.explainer-card`
関連3ルールを無スコープ化し、論点パネル側の画像にも同じ見た目を適用した。

標準検査4種・unittest 970件・run_public_checks.pyいずれもNG0件。ローカルサーバーで
実機確認: 山を押す→論点パネルに図解表示→タップで拡大モーダル→Escで閉じる、を
デスクトップ・モバイル幅の両方で確認。「論点ごとのX投稿」側はdata-img属性が無く
モーダルが反応しないことも確認済み。マージ・push・CI（デプロイ・公開ファイルの
検査）とも成功、公開ページ・トップページの反映も確認済み。作業ツリー
（`../isa-wt-constitutional-narrative`）は反映後に削除済み。今回はデータ収集を
伴わないため`THEMES.yaml`の日付・件数系フィールドは変更していない。

これで6テーマ中5テーマ（fukushuto・consumption-tax-cut・koshitsu-tenpakai・
constitutional-amendment、bukatsu-chiiki/henokoは元から重複なし）が起承転結型へ
揃った。残るbike-blue-ticketも着手時に同種の重複がないか確認する価値がある。

### 2026-09-19 bike-blue-ticket: 図解カードを起承転結型へ再編（10テーマの構成統一が完了）

データ収集は次回9/26のため行わず、構成の再編だけを実施。公開ページを確認したところ
副首都・消費税減税と同じ重複（「このテーマを読み解く、5つの論点」カードが山の論点
パネルと内容・件数で重複。編集部選定の代表投稿は無い）だったため、カードごと削除した。
一次資料照合（`PROCESS_SECTIONS`）は元から山なみ直後にあり移動不要。

**図解の扱いはオーナー判断**: 5枚中2枚は課題70で誤り（「警告なし→即・反則金」・割合表示）が
見つかっているため「一旦外す」を推奨したが、オーナーは「5枚とも論点パネルへ移す（他テーマと
同じ）」を選択。課題70の点検結果で差し替える前提。

- `refresh_planet_section.py`: 消費税減税専用だった画像差し戻しを`_inject_landing_images()`へ
  一般化し、自転車を`TOPIC_ENRICH`へ追加（消費税減税の出力は変化なしを確認）
- **見つけた罠**: `_sync_lead_and_note()`が自転車だけ旧カードの件数同期（`apply_counts`）を
  呼んでおり、カード削除後は次回の定期更新で必ず止まる状態だった。unittestは`refresh()`を
  一度も通しておらず気づけないため、削除したうえで`tests/test_bike_planet_refresh.py`に
  「公開ページで`refresh()`が止まらず差分ゼロ」の検査を追加
- 共通生成器の改善（強い表現0%の山も押せる透明な操作領域）が自転車ページに未反映だったため、
  今回の作り直しで反映された（[[feedback_shared_fix_needs_republish]]と同型）
- モーダルはイベント委譲へ変更。使われなくなった解説カード用CSS14行を削除

標準検査・unittest・`run_public_checks.py`いずれもNG0件。ローカル配信でデスクトップ・
モバイル幅とも「山を押す→対応する図解→タップで拡大→Escで閉じる」、横スクロールなしを確認。

### 2026-09-19 consumption-tax-cut: 上記「山なみへ統合済み」の判断が誤りと判明、「この争点の背景」を書き直して復元

詳細は[quality/reviews/2026-09-19-task69-consumption-tax-background-details.md](../quality/reviews/2026-09-19-task69-consumption-tax-background-details.md)
に切り出した（400行上限のため、2026-09-19）。要点:
- オーナー報告「経緯が消えた」で発覚。2026-09-18の記録「山なみへ統合済み」は誤りで、
  一次情報4本中3本と説明文の大半が実際には失われていた（[[feedback_verify_against_precedent]]と同型）
- 内容を9/15の大綱閣議決定にあわせて書き直し（`f16d5c6`）、位置をヒーロー直後・山なみ図の
  前へ（`8bcb726`）、形式を他9テーマと同じ`#bukatsu-background`＋`#bukatsu-check`型へ
  （`a88bc5c`）、指摘のたびに3段階で作り直した
- 標準検査4種・unittest 983件・`run_public_checks.py`いずれもNG0件、都度公開確認済み
- 教訓: 消えたものの復元は、git履歴の「過去の自分」でなく他テーマの「今の姿」を先にgrepすべきだった

### 2026-09-19 ai-copyright: 「経緯」が最初から欠落していたと判明、他8テーマと同じ共通の仕組みで新設

オーナー指示で確認。consumption-tax-cutは「復元」だったが、ai-copyrightは山なみ変換
（2026-09-14、8テーマ目）時点から`#bukatsu-background`／`#bukatsu-check`が一度も
存在しなかった（`docs/*.html`を10テーマ横断でgrepし判明）。`data/verification/
ai-copyright-background.json`が未作成で、共通generator（`build_planet_page_preview.
build_background()`）が空文字を返し節ごと省略されていたことが原因。

**前例との相違点**: consumption-tax-cutはこの共通generatorを使わずHTML/CSSを
スクリプト内に手書きする独自方式だった。他8テーマは`data/verification/{topic}-
background.json`を出所とする共通方式で統一されており、CTCが例外だった
（[[feedback_verify_against_precedent]]、前例を鵜呑みにせず確認して発覚）。共通方式へ乗せた。

- 一次資料メモ（資料B-2・C-2・C-4〜C-6・C-8・D・J・K・L）から経緯6段階（2024年3月の
  文化庁「考え方」〜2026年6月の知財推進計画2026）と確認観点4件を作成。AI法の公布日は
  e-Gov法令検索APIで再確認した
- `build_ai_copyright_arena.py`に`apply_background()`を追加。共通generatorの
  `build_background(THEME)`を呼び`RESEARCH_CONDITIONS_END`〜`PLANET_SECTION_START`
  間だけ貼り直す後付け処理。`build()`のplanet_mode分岐から毎回呼び定期更新でも消えない
- `number_provenance.allow`に2,161・99を追加。AI臭検査（「ではなく」3連用）に一度
  落ち、2件を言い換えて解消。標準検査4種・unittest 983件・`run_public_checks.py`
  いずれもNG0件（`9b4b577`・マージ`9d4cced`、作業ツリーは反映後に削除済み）
- 確認済み: elderly-license-revocationは背景JSONが既にあり欠落なし。takaichiは
  glob対象外で山なみ形式かどうかも含め未確認のまま残る

### 2026-09-20 ai-copyright: 定期収集・本番反映（8日超過解消）

[詳細](../quality/reviews/2026-09-20-task69-ai-copyright-details.md)。新規468件→正典4,280件・
意見2,865件、次回9/27。分類器バグ・山なみ区間外の件数同期漏れを発見・解消。標準検査・CI確認済み。

### 2026-09-20〜21 elderly-license-revocation: 定期収集・本番反映（9日超過解消）

詳細は[themes/elderly-license-revocation.md](../themes/elderly-license-revocation.md)の
2026-09-20〜21節を参照。新規96件（意見74件）→正典602件・意見428件、次回9/27。
一次資料照合8件追記、沈んだ大陸4件の母数更新、山なみ区画外の「取得した公開投稿N件」
未同期バグを発見・解消。標準検査5種・unittest 1007件・run_public_checks.py・
verify_data_asset_restore.pyいずれもNG0件、オーナー承認のうえ本番反映。

**残り課題**: bike-blue-ticketのみ（次回収集予定9/26、現時点で超過なし）。

### 2026-09-22 部活動の地域移行（2巡目）を型どおり実施

新規108件（意見82件）→正典1,726件・意見1,401件。未読率最大19.5%で追い読み不要、
語られていない争点は再検索3件を本文確認して該当なし。潮目ラベルの重なり（minGap不足）を
部活動のみ修正。詳細は[themes/bukatsu-chiiki.md](../themes/bukatsu-chiiki.md)。

### 2026-09-28〜29 bike-blue-ticket（最終テーマ）の定期更新・公開

新規83件を収集し、本文確認で意見23件を採用。累積585件・意見415件として公開した。
9/12・9/28の本文再読と既存の論点再読が重なった25投稿は同一記録へ統合し、二重計上を防止。
独立品質監査、全1,237テスト、公開用1,061テスト、マージ後の全テーマ検査、CIの公開検査・
Pages配信、本番テーマページとトップページの反映を確認。非公開303ファイルはバックアップし
復元確認済み。これで通常更新手順の当てはめは全テーマで完了した。

残件: 9/20の生成AIテーマで見つかった分類器不具合を、他9テーマで順に確認・横展開する。

### 2026-10-09 henoko-student-accident: 標準の `--prepare-promotion` に接続（手作業の経路を卒業）

[詳細](../quality/reviews/2026-10-09-task69-henoko-standard-route-details.md)。皇室典範（9/18）と同じ繋ぎ直し。
9/16・9/24・10/8は、新しい回の候補が `henoko_planet_guard` で必ず止まるため手順6〜12の手作業で通していた。
ガードの基準を「ディスクの正典と一致」から「候補が正典を書き換えていない＋候補に対応する公開JSONと
件数・分類・元データの指紋が一致」へ変え、山なみの生成も候補を入力にした（`bpd.build(canonical=, public=)`）。
検証は10/8の保存回で「公開直前」を再現し、`status: prepared` に到達。公開候補は10/8に手作業で公開した
実物と、ページ・公開JSON・検証データ・正典までバイト単位で同一だった（新しい収集と公開はしていない）。

### 2026-10-09 分類と理由整理の一括化を比較し、現行維持を推奨

[比較結果と結論](../quality/reviews/2026-10-09-classification-workflow-decision.md)。
同じ90件で、本文との明確な不一致は二段階18件・一括14件。一括の14件はすべて要確認の印がなく、
確認を省く根拠は得られなかった。AIによる小規模評価であり、人間の正解との比較ではない。
同じ指示での追試も実施し、結果が揃った20件中7件で基本判定が変化。方式の差とAIの揺れを区別する必要がある。
比較調査は完了し、現行維持を推奨する。一括方式を採用待ちのまま残さず、再開条件を検証記録に明記した。
既存の未読解消や分類器不具合の他テーマへの影響確認は、この調査とは別の残件。
`DATA_REFRESH.md` の「収集停止中はほぼ全件の再読が必要」という説明も、実装が同じ4割上限を
使うことを5例で確認して訂正した。確認済みで不変の投稿は読み直さず、追加・変更分を確認する現行手順を維持。
分類器、正式データ、公開ページ、読了記録、4割上限のコードは変更していない。

### 2026-10-09 部活動の126件を全件再読し採否判断を完了

[判断結果](../quality/reviews/2026-10-09-bukatsu-opinion126-review.md)。読了証拠が見つからなかった126件を全件読み、
採用122件・除外4件・保留0件。主担当と独立担当の二重確認を行い、共通台帳へ読了証拠を登録した。
オーナーの「反映して」に基づき除外4件を適用し、意見1,578件へ訂正。9/15・9/22の推移も揃えた。
[適用記録](../quality/reviews/2026-10-09-bukatsu-opinion4-application.md)。詳細理由のグループ分けや全件再読の運用方針は変更していない。

### 2026-10-09 消費税減税の120件で現行方式と一回分類を比較し完了
[比較・考察](../quality/reviews/2026-10-09-consumption-tax-method-comparison.md)。10/3の562件から無作為120件で
Kimi＋Sol再読・Sol一回・Astra一回を比較（採用108/99/98件、未処理0件、独立監査で明確な誤りなし）。Sol一回を候補に推奨したが
下記のオーナー決定で不採用。実験のみで本番方式・正式データ・公開ページは変更していない。

### 2026-10-09 オーナー決定: Kimi＋再読を継続し、今回分を持ち越さない
上記のSol推奨は採用せず、Kimi＋担当AIの再読を継続する。
今回分は意見外も本文確認し、採否・論点と賛否・必要な理由分類・記録まで同じ回に終える。
判断できない投稿は意見外として残す。40％以内を理由に持ち越さない。
`DATA_REFRESH.md`・`OPERATIONS.md`を更新。`refresh_completion.py`で今回分の証拠と候補、
理由記録への接続を検査し、単独・複数テーマの候補作成と適用に組み込んだ。
過去の本文確認済み・理由分類未接続は本文未読と区別し、正式データ・推移グラフは変更しない。
10/10の消費税減税収集は新ルールで行う（この変更作業では未収集）。
### 2026-10-10 オーナー指示: 過去の未反映（未読）2,467件を8テーマ一括で追い読み
[記録](../quality/reviews/2026-10-10-unread-backlog-catchup.md)。読み手19本＋独立確認349件＋要約照合で全論点の未反映0件、警告7件が消えた。
新規収集・正典変更なし。反映手順で手順書に無かった点（prepare --issue、台帳差し替え、部活動新デザインの再生成順）は記録に列挙。
### 2026-10-21 消費税減税を収集・本文確認・公開 — 新規643件を全件確認し、意見546件を追加。累計6,744件・意見5,916件。補正250件、理由区分319件、未確認0件。法案を審議中・未成立として確認し、公開反映。[公開前確認](../quality/reviews/2026-10-21-consumption-tax-cut-refresh-review.md)
### 2026-11-16 皇室典範改正 — 新規305件・意見237件。独立監査後に正式データへ反映。次回11/24。[監査](../quality/reviews/2026-11-16-koshitsu-tenpakai-refresh-review.md)

### 2026-12-06 部活動の地域移行

212件を取得し、既存との重複86件を除いた126件を本文確認した。独立再監査後の判定は意見89件、意見外37件。累計は取得2,757件、意見2,089件。比較グラフは立場89件、論点は「その他」1件を除いた88件。次回収集は12月13日。[本文確認の記録](../quality/reviews/2026-12-06-bukatsu-chiiki-wave-reading.json)。
