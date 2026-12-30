# 課題55: カスタムドメイン移行と公開元の一本化（課題54・15-Cの前提）


**状態**: 進行中。ドメイン移行・投票・GA4取得は復旧済み。10/31、検索施策8ページがクロール済み未登録。11/1に残り6件も登録依頼の受付を確認。登録回復は未確認。
**優先度**: **最優先の基盤作業**。課題54の公開実装および課題15-Cより先に完了する
**正式URL**: `https://sns-reaction-map.jp/`

**公開元（2026-08-31 確定）**: `issue-stance-lab/sns-reaction-map` の GitHub Pages（GitHub Actions公開・`.github/workflows/deploy.yml`）。
`docs/` がサイトのルートになる。旧ルートリポジトリを同一内容の第二公開元にしない。

**採用しなかった案**: `quality/designs/domain-migration-2026-08-30.md` は「公開専用リポジトリ `issue-stance-lab.github.io` から公開し、
このリポジトリのPagesを止める」設計だった。2026-08-31 に実際に行われた設定はこれと違い、プロジェクトリポジトリ側に
カスタムドメインを付けている。実測の結果**現行構成のほうが優れているため、現行構成を採用し、設計書の「切り替え順序」「旧URLの扱い」
「安定後の公開データ基盤」は破棄する**。理由は、現行構成では旧URLがパスを保ったまま本物の301転送になること（実測: 
`/sns-reaction-map/bukatsu-chiiki-reaction-map.html` → `https://sns-reaction-map.jp/bukatsu-chiiki-reaction-map.html`、`sitemap.xml` も同様）。
設計書案では GitHub Pages がページ単位の301を出せず、meta refresh による弱い代替になる。設計書の Search Console 節・AdSense 節は引き続き有効。

**実装ブランチ（未マージ・要修正）**: `task/domain-migration`（929ebc9 "Prepare custom domain migration"）。
公開HTML・configs・スクリプト・テストの書き換えは大半が実装済みで流用できる。ただし次の3点は破棄した設計に属するため**そのままマージしてはいけない**。
- `.github/workflows/deploy.yml` の削除 → 現行構成ではこれが唯一の公開経路。削除すると公開が止まる
- `scripts/sync_public_site.py` と `tests/test_sync_public_site.py` の新設 → 公開専用リポジトリへ同期する前提の道具。不要
- `tests/test_domain_migration.py` の `test_source_repository_has_no_pages_deploy_workflow` → 上と同じ前提。削除して差し替える

**Hermes/Codexレビュー反映**: 2リポジトリの存在だけでなく、数字・URL・生成物を複数箇所で手編集できることが再発の原因。正典の一元化、自動検査、承認済み生成物の固定をセットで行う

**2026-08-31 に実画面・公開URLで確認済み**:
- GitHub Pages のDNSチェック成功、HTTPS強制が有効
- `sns-reaction-map.jp` と `www.sns-reaction-map.jp` は到達でき、wwwは正式URLへ転送される
- 旧URL `https://issue-stance-lab.github.io/sns-reaction-map/` は新しい正式URLへ**パスを保ったまま301で**転送される
- ただし公開HTMLの canonical / OGP / JSON-LD、`robots.txt`、`sitemap.xml` は旧URLのまま
- 新ドメインではサイトをルート `/` で公開するため、`/sns-reaction-map/` が404になること自体は想定どおり
- 旧ルート `https://issue-stance-lab.github.io/` は200のまま生きており、中のリンクは全て新ドメインへ301する

**2026-08-31 のレビューで検出した「すでに本番で壊れているもの」**:
- **投票が新ドメインで動かない。** Supabase Edge Function の許可オリジンに新ドメインが無い。
  実測: `Origin: https://sns-reaction-map.jp` で preflight を送ると `access-control-allow-origin: https://issue-stance-lab.github.io` が返り、ブラウザが拒否する。
  実際に効いているのは**デプロイ済みの環境変数 `VOTE_ALLOWED_ORIGINS`** で、`supabase/functions/cast-vote/index.ts` の既定値を直すだけでは復旧しない
- **GA4が新ドメインで1件も計測していない。** 公開中のHTMLに `var allowedHosts = ["issue-stance-lab.github.io"];` のホスト判定が入っており、
  新ドメインでは計測タグ自体が読み込まれない。書き手は `scripts/seo/apply_ga_tags.py`。
  あわせて `scripts/fetch_ga4_metrics.py`（DEFAULT_HOST_NAME）と `scripts/fetch_gsc_metrics.py`（DEFAULT_SITE_URL）も旧ホスト固定で、数字が0のまま静かに続く

**修正範囲**:
1. 正式ドメインとベースパスを1つの設定へ集約し、生成器がそこだけを参照する
2. canonical、`og:url`、JSON-LD、絶対画像URL、robots、sitemap、404、内部リンクを一括生成・検査する
3. 公開対象10テーマ、トップ、共通ページについて、旧URL残存とリンク切れを機械検査する
4. 旧URLから対応する新URLへの転送を確認し、旧ルートリポジトリは重複コンテンツを配信しない役割に整理する
5. 公開後にSearch Consoleへ新ドメインのサイトマップを登録し、旧プロパティも移行確認のため当面残す
6. **投票（Supabase許可オリジン）とGA4計測ホストを新ドメインで復旧する**
7. **再生成で旧URLが復活する経路を塞ぐ。** `scripts/refresh_topic.py` と `scripts/refresh_bukatsu_pilot.py` の `SITE_URL`、
   `scripts/admin_dashboard/{jobs,render}.py` の `PUBLIC_BASE`、`scripts/build_bukatsu_arena.py` と `scripts/build_consumption_tax_page.py` の共有URL
8. **旧URLを埋め込む手順書を直す。** `README.md`（公開URL）、`.claude/skills/release/SKILL.md`（後述の永久ループ）、
   `.claude/skills/new-topic/SKILL.md` と `.claude/skills/new-topic/scripts/check_launch.py`（旧ルートへの追記手順）、
   `.claude/skills/note-operation/SKILL.md`（UTM URL）、`X_POSTING_GUIDE.md`
9. **旧URLを正解として固定しているテストを更新する。** `tests/test_theme_hero_assets.py`、`tests/test_image_policy.py`、`tests/test_admin_dashboard.py`
10. **公開対象外の11ページ目 `docs/takaichi-reaction-map-standard.html` の扱いを決める。**
   新ドメインで200で開けるがサイトマップには載っていない。方針は「URLだけ新ドメインへ直し、`noindex` は付けない現状維持」

**実施順**（段階をまたいで先に進まない。各段階の「成功の形」が出てから次へ）

**段階0: すでに壊れている2つを復旧する（CEO操作1つ＋先行公開の判断）**
0-1. 投票の復旧。**2026-08-31 CEO実施・確認済み。** Supabaseダッシュボード → Edge Functions → cast-vote → Secrets の
    `VOTE_ALLOWED_ORIGINS` に新ドメインを追加する。値は新旧を並べる（移行期間中は両方許可する）:
    `https://sns-reaction-map.jp,https://issue-stance-lab.github.io,http://localhost:8000,http://127.0.0.1:8000`
    成功の形: 下のコマンドで `access-control-allow-origin: https://sns-reaction-map.jp` が返る。
    ```sh
    curl -sS -X OPTIONS -H "Origin: https://sns-reaction-map.jp" -H "Access-Control-Request-Method: POST" \
      -D - -o /dev/null https://qslrlprzoucrlptnhsmi.supabase.co/functions/v1/cast-vote | grep -i access-control-allow-origin
    ```
    **2026-08-31 に実行して確認済み**（新旧どちらのOriginでも `access-control-allow-origin` が自分自身の値で返ることを確認）。
    **残作業**: 新ドメインの公開ページで実際に1票入れ、やり直しボタンまで動くことをブラウザで目視確認する（未実施）
0-2. GA4の復旧は**原則として段階3の一括公開に同梱する**（公開回数を増やさないため）。
    ただし段階3が2026-09-03 より後ろにずれる場合は、`apply_ga_tags.py` の許可ホスト1行だけを先行公開する承認案件を出す。
    判断者はCEO。計測が止まっている日数と、公開を1回増やす手間の比較で決める

**段階1: 作業ツリーを作り、実装ブランチを現行構成へ直す。2026-08-31 完了**
1-1. **完了。** `git worktree add ../isa-wt-domain-cutover -b task/domain-cutover task/domain-migration` で `929ebc9` から分岐した
    （main から作り直していない。コード側の大半は既に実装済みだったため）
1-2. **完了。** 破棄した設計に属する3点を戻した: `.github/workflows/deploy.yml` を復活、`scripts/sync_public_site.py` と
    `tests/test_sync_public_site.py` を削除、`tests/test_domain_migration.py` から
    `test_source_repository_has_no_pages_deploy_workflow` を削除
1-3. **完了。** 修正範囲 6〜10 を確認・実装した。**6・7・9・10 は `929ebc9` の時点で既に実装済みだった**
    （`cast-vote/index.ts` の既定値、GA許可ホスト、`refresh_topic.py` 等のSITE_URL、テスト、`takaichi-...standard.html` のURLはすべて新ドメイン）。
    **8（旧URLを埋め込む手順書）は未着手で今回直した**: `README.md`（公開先の説明を1リポジトリ構成へ書き換え、
    `sync_public_site.py` への言及を削除）、`.claude/skills/release/SKILL.md`（段階3-2で指示された確認コマンドの修正を先取り）、
    `.claude/skills/new-topic/SKILL.md` と `check_launch.py`（別リポジトリへの追記手順を削除。公開元一本化で不要になったため）、
    `.claude/skills/note-operation/SKILL.md`、`X_POSTING_GUIDE.md`（UTM付きURL例）
1-4. **完了。** `quality/designs/domain-migration-2026-08-30.md` の冒頭に破棄の経緯を追記した
1-5. （計画外の追加対応）新しい作業ツリーに非公開の正典データ `social-samples/` が無く、フルテストが13件エラーになったため、
    分岐元の `isa-wt-domain-migration` からrsyncで同期した。
    同期後のフルテストは1件失敗のみで、これは `929ebc9` の時点から存在する無関係な既存差分
    （`test_portal_stats.test_top_page_matches_canonical_stats`、トップページの集計値ずれ）と確認した。段階1の変更が原因ではない
    コミット: `56cb9b8`（`task/domain-cutover` ブランチ、作業ツリー `../isa-wt-domain-cutover`）

**段階2: 公開前の機械検査を足し、候補を固める。2026-08-31 完了**
2-1. **完了。** `tests/test_domain_migration.py` に4件追加した（9→10件）:
    ①公開HTMLのGA許可ホストが新ドメインであること ②`docs/CNAME` が存在し中身が `sns-reaction-map.jp` であること
    ③`scripts/` 配下に旧オリジンのURL定数が残っていないこと ④`docs/ads.txt` が存在すること。
    `docs/CNAME` はこの段階で新設した（段階4-3が確認する対象。デプロイでカスタムドメインが外れないことの検査対象にする目的）
2-2. **完了。** 検査を通した。フルテストは310件中、既存の無関係な1件のみ失敗（`test_top_page_matches_canonical_stats`、
    データ更新待ちで `929ebc9` の時点から存在）。`verify_top_page.py` と全10テーマの `verify_theme_page.py` にもNGが出たが、
    いずれも本移行と無関係と確認した：collect_at期限超過3テーマ・次回更新日の表示ズレ（today=2026-08-31になったことによる
    既存の日付ドリフト、`929ebc9` でも再現）、外部リンクチェックの一時的失敗2件（対象URLは実際は200、再実行で消えた）
2-3. **完了。** `generate_seo_assets.py` を2回連続実行し、`docs/` に差分が出ないことを確認した（既にコミット済みの内容と完全一致）
2-4. **完了。** Claudeの独立レビュー（5観点のエージェントで最大30候補→検証、8件生存）を受けた。
    **見つかった主な問題**: 廃止した「公開専用リポジトリへの同期」設計への言及が、コードでなく会社のガバナンス文書
    （`company/APPROVALS.yaml` の承認待ち案件、`company/HANDOFFS.yaml` の引き継ぎ、設計書の「公開前ゲート」節）に
    4箇所残っていた。削除済みファイル（`tests/test_sync_public_site.py`）を承認の証拠に挙げたままの箇所もあった。
    いずれも修正済み。あわせて `deploy.yml`（唯一の公開経路）の存在を検査するテストが無かったので追加した。
    残り2件は対象外として記録のみ（`scripts/admin_dashboard/jobs.py` の公開後確認が `docs/` 抜きでindex.htmlを読む
    既存バグ＝mainにも存在し本移行が原因ではない。ドメイン定数が7スクリプトに重複している設計上の改善余地）
2-5. **完了。** `company/APPROVALS.yaml` の `approval-20260830-003`（既存のpending案件。新規追加ではなく、
    廃止済み設計を書いたままだったこれを訂正して使った）に、公開候補コミット
    `77782e719f2c9e0209aba0e58823be13c0816c06`（`task/domain-cutover`、承認対象は「このSHAの `docs/` の中身」）と
    検査・レビュー結果をevidenceとして記録した。CEO承認はまだ得ていない（`status: pending` のまま）
    コミット: `bb30a35`（2-1）→ `77782e7`（2-4）→ `d7a0fe9`（2-5）→ `bc52a74`（承認案件の説明を
    非エンジニアのオーナーが判断できる粒度へ書き直し。`docs/` は変更していないので、公開候補SHAは
    `77782e719f2c9e0209aba0e58823be13c0816c06` のまま。`task/domain-cutover` ブランチ）

**段階3: CEO承認後に一度だけ公開する。2026-08-31 完了**
3-1. **完了。** CEO承認。`APPROVALS.yaml` の `approval-20260830-003` を `approved` にした
3-2. **完了。** `release` スキルでマージ・push。**マージ時に3ファイルで衝突した**
    （`TASK_BOARD.md` / `company/HANDOFFS.yaml` / `quality/designs/domain-migration-2026-08-30.md`。
    作業ブランチが8/30の古い時点から分かれていたため、この会話の中でmain側を直接更新した内容と競合した）。
    手順どおり一度中止してオーナーへ報告し、承認を得てから手作業で解決した。コード・テスト・`docs/` は無傷で衝突していない。
    マージコミット `cb50227`。`.claude/skills/release/SKILL.md` ⑥の確認コマンドは段階1で先に直してあったのでそのまま使えた。
    push: `3ea6dbd..b9e22b9`
3-3. **完了。** 承認したSHA（`77782e7`）と実際に公開されたコミットの `docs/` を比較したところ、
    `docs/index.html` に1箇所差分があった。原因は、承認後の作業ブランチが古い分岐元のままだったため、
    main側で別途進んでいたX投稿日の更新（`xpost` の日付が2箇所で08-29→08-30）が自動マージで取り込まれたこと。
    **ドメイン移行に関する内容は無傷で一致**。承認から公開までの間に競合するpushは無かった

**段階4: 本番で確かめる。2026-08-31 完了**
4-1. **完了。** 転送・メタデータ・robots・sitemap・404を本番URLで直接確認した：canonical/og:url（トップ・bukatsu-chiiki・
    ai-copyright・consumption-tax-cut・takaichi-standard）、robots.txt、sitemap.xml、旧URL→新URLの301転送、404（正しく404を返す）
4-2. **完了。** 投票のCORS preflightを本番Supabaseエンドポイントに送り、`access-control-allow-origin: https://sns-reaction-map.jp`
    を確認した。GA4のリアルタイムに実アクセスが出ることは、ブラウザでの目視確認が必要なため未実施
    （GA4計測自体の復旧は元々段階3の一括公開に同梱する予定で、今回のpushに含まれている）
4-3. **完了。** `docs/CNAME`（中身 `sns-reaction-map.jp`）がリポジトリに残っており、デプロイ後も
    `https://sns-reaction-map.jp/` がHTTPSで正しく応答することを確認した（カスタムドメイン設定は外れていない）

**段階5: 検索エンジンとAdSenseの移行**
5-1. **完了（2026-08-31）。** Search Console に `sns-reaction-map.jp` のドメインプロパティを追加し、DNS TXTレコードで所有権を確認した。
    `https://sns-reaction-map.jp/sitemap.xml` を送信し、同日「成功しました」・検出ページ数16件を確認。旧プロパティは移行確認のため当面残す。**「アドレス変更ツール」は使えない**（パス単位の移転は対象外のため）
5-2. **実施しない（CEO指示、2026-08-31）。** AdSenseへの新ドメインサイト追加・所有権確認・再審査は行わない。既存サイトの `ads.txt` 承認状態を維持する。
5-3. 4週間、週1回インデックス状況を見る。移行確認後に課題54と15-Cを進める

**完了条件**:
- 公開物の canonical / OGP / JSON-LD / robots / sitemap がすべて正式URLを示す
- 公開対象10テーマ、トップ、about等の共通ページが新ドメインのルート配下で開く
- 旧URLが対応する新URLへ転送され、新旧2か所で同じ本文を公開していない
- 旧オリジン文字列は、転送設定・移行記録など明示的な許可箇所以外の公開物で0件（`docs/takaichi-reaction-map-standard.html` を含む）
- 公開直前に承認されたコミットSHAの `docs/` と、実際に公開されたコミットSHAの `docs/` が同一である
- Search Consoleで新ドメインのサイトマップが受理される
- **新ドメインの公開ページで投票が成立する**（preflightが新ドメインを許可し、実際に1票入る）
- **新ドメインでGA4が計測される**（公開HTMLの許可ホストが新ドメインで、リアルタイムに反映される）
- **収集・更新スクリプトを再実行しても旧URLが復活しない**（`refresh_topic.py` 実行後の `sitemap.xml`・`robots.txt` が新ドメインのまま）
- **旧URLを埋め込む手順書が残っていない**（README・release・new-topic・note-operation・X_POSTING_GUIDE）
- **`docs/CNAME` がリポジトリにあり、デプロイ後もカスタムドメインが外れない**
- 上記のうち機械で見られるものが `tests/test_domain_migration.py` で検査され、検査を消さない限り再発しない

**CEO決定（2026-08-31）**: 旧ルート `issue-stance-lab.github.io` をどうするか → **(A) に決定**。
旧ルートのトップを `noindex` + 新ドメインへの案内1枚に置き換え、AdSenseの審査対象を新ドメインへ移す。
**未着手。** 旧ルートは別リポジトリ（`issue-stance-lab/issue-stance-lab.github.io`）なので、
本リポジトリの作業ツリーでは着手できない。別途そちらのリポジトリで作業する
**CEO決定（2026-08-31）**: GA4の復旧タイミング → **段階3の一括公開に同梱する**（0-2の既定どおり）。先行公開はしない

**対象外**: 3D実装、AdSense再申請そのもの、記事内容の改稿、収集データの数字修正
**状態（更新）**: **2026-08-31、段階0〜5-2が完了し `sns-reaction-map.jp` を正式URLとして本番公開した。**
CEO承認（段階3-1）→ AIがマージ・push・本番確認（段階3-2〜3-3、段階4）まで実行済み。**ここで一区切り。**
**次にすること**（優先度順。いずれも着手可能・急ぎではない）:
1. 段階5-3: 4週間、週1回Search Consoleのインデックス状況を見る。**2026-09-15、課題54段階11の監査で `fetch_gsc_metrics.py` を試したところGSC APIが403（権限不足）を返し自動確認できなかった**。
   **2026-09-20に原因特定・修正済み。** 権限不足ではなかった（GSC画面の「設定 > ユーザーと権限」で `politicstokyo@gmail.com` は既にオーナー・確認済みとオーナーが確認）。
   実際の原因は `scripts/fetch_gsc_metrics.py` の `DEFAULT_SITE_URL` が `https://sns-reaction-map.jp/` という通常URL形式だったこと。
   `sns-reaction-map.jp` はSearch Console上で「ドメインプロパティ」として登録されており、APIには `sc-domain:sns-reaction-map.jp` という専用書式を渡す必要がある（画面のオーナー権限とは無関係にURL形式だけで403になる）。
   `sc-domain:sns-reaction-map.jp` を指定して再実行し、200 OKで28日間 clicks 0 / impressions 0 を取得できることを確認した
   （2026-09-17に収集開始したばかりのため、直近28日間の値自体はまだ0。エラーが直ったことの確認が目的）。
   `DEFAULT_SITE_URL` を修正し、`content/website/internal/gsc-automation.md` に経緯を記録した（詳細は「よくある失敗」節）。
   次回以降は通常の週次確認（`fetch_gsc_metrics.py --days 28 --json`）で数字が返るはずなので、1〜2週後にimpressionsが0から動いているか見る
   **2026-09-21、3週目の確認。** オーナーがSearch Console「ページのインデックス登録」レポートで新しい要因
   「ページにリダイレクトがあります」の通知メールを受け取り、対応を確認した。URL検査API
   （`urlInspection.index:inspect`、`scripts/fetch_gsc_metrics.py` と同じOAuthトークンを流用）でサイト内の
   既知URL18件（サイトマップ16件＋`/`＋`www.`）を個別に検査した結果、**リダイレクト判定は
   `https://www.sns-reaction-map.jp/` の1件のみ**で、Googleが判定した正規URLは
   `https://sns-reaction-map.jp/`（8/31に設定・確認済みのwww→正式URL転送が想定どおり機能しているだけ）。
   **修正不要。バグではない。**
   内訳（18件中）: 登録済み5件（`/`・bike-blue-ticket・constitutional-amendment・disclaimer・image-policy、
   スクリーンショットの「登録済み5」と一致）／Discovered・未クロール4件（bukatsu-chiiki・consumption-tax-cut・
   koshitsu-tenpakai・school-nickname-ban。サイトマップ経由で発見済みだがGoogleがまだ本文を取りに来ていない状態）／
   URL自体が未認識7件（index.html・about・ai-copyright・elderly-license-revocation・fukushuto・
   henoko-student-accident・privacy・usage。一度もクロールされていない）／www冒頭のリダイレクト1件。
   公開から3週間というドメインの若さを踏まえると異常な遅れではなく、4週間観測の範囲内と判断。
   次回4週目（目安1週間後）に登録済み件数が5件から増えているかを見る。早めたい場合はオーナーが
   Search Console画面から該当ページを開き「インデックス登録をリクエスト」を押す方法があるが、必須ではない
   **2026-10-07、4週目の確認。サイトマップの16ページすべてが「登録済み」になっていた（9/21は18件中5件）。**
   方法は9/21と同じURL検査API（`urlInspection.index:inspect`、`fetch_gsc_metrics.py` の認証を流用、
   サイトは `sc-domain:sns-reaction-map.jp`）。対象はサイトマップ16件＋`/index.html`＋`https://www.sns-reaction-map.jp/`の18件。
   専用スクリプトは無く、使い捨ての読み取り専用呼び出しで実行した（再現するなら同じ18件を同じAPIで検査する）。
   結果: 16件すべてが判定PASS「送信して登録されました」・取得状態SUCCESSFUL・Googleが選んだ正規URLは自分自身（ずれなし）。
   テーマ10件・トップ・運営者情報（about）も全部ここに含まれる。残る2件は想定どおりで修正不要:
   `/index.html` は「代替ページ（適切なcanonicalタグあり）」（正規URLは `/`）、`www.` は「ページにリダイレクトがあります」（正規URLは `/`）。
   前回のクロール日: 8テーマ（ai-copyright・bukatsu-chiiki・consumption-tax-cut・elderly-license-revocation・fukushuto・
   henoko-student-accident・koshitsu-tenpakai・school-nickname-ban）は9/24、bike-blue-ticketは9/23、constitutional-amendmentは9/15、
   about・privacy・usageは10/1、`/` は10/6、disclaimer 9/1、image-policy 9/16。9/24にオーナーがインデックス登録をリクエストした9件は、
   同日以降に読まれて登録された。
   注意: 管理画面の「ページのインデックス登録」レポートは更新が遅れる（9/21時点のまま9/24に見えていた）ため、画面の件数はこれより少なく出る可能性がある。
   4週間の観測はこれで完了。残る作業は旧ルートの案内ページへの置き換え（CEO決定A）のみで、急ぎではない
2. 旧ルート（別リポジトリ `issue-stance-lab/issue-stance-lab.github.io`）を案内ページへ置き換え（CEO決定A、未着手）
3. ~~新ドメインでGA4のリアルタイムに実アクセスが出ることをブラウザで目視確認する~~ **2026-09-15、課題54段階11の監査で`fetch_ga4_metrics.py`を実行し解消**。直近7日: activeUsers 28 / screenPageViews 126 / sessions 55 / eventCount 321（ホストは既定で新ドメイン）。ブラウザでの目視ではないが実データ取得により計測機能を確認できたため完了扱いとする


## 2026-10-31 検索施策の判定で未登録を再検出

[10/31判定記録](../quality/reviews/2026-10-31-search-campaign-review.md)と集計JSONを参照。対象8ページのURL検査はNEUTRAL、クロール済み未登録。全件で取得成功・登録許可・正規URL一致。最終クロールは10/16。10/7の16ページ登録済みは当時の記録として残すが、現在値として扱わない。未登録の理由と発生日、他24URLの登録状態は未確認。公開内容の変更・再登録リクエストはしていない。

11/7に再確認し、その前に登録状態の変化・公開変更履歴・Googleの保存状態とライブページを突き合わせる。8施策の効果判定は登録回復後に再開。旧ルート案内化の残作業は維持。

## 2026-10-31 原因調査と追跡の整備

[詳細調査](../quality/reviews/2026-10-31-index-recovery-investigation.md)・[32URLの検査値](../quality/reviews/2026-10-31-index-status.json)。登録2・クロール済み未登録25・未認識5。全10テーマが未登録。HTTP正常、登録禁止なし、正規URL一致、サイトマップ取得済み、手動対策・セキュリティ問題・削除申請なし。憲法改正のGoogle公開テストも正常。登録見送りの具体的理由と発生日は不明で、設定やタイトルを原因と断定しない。直前の「他24URL未確認」は今回解消した。

憲法改正は最終取得後に更新があり、登録依頼を試行。初回はreCAPTCHA接続エラーだったが、オーナーの指示で再試行し「インデックス登録をリクエスト済み」を確認した。優先クロールキューへの追加は完了、登録回復は未確認。

週次確認に `fetch_gsc_index_status.py` による全URL検査を追加。11/7に今回の保存値と比較する。継続する場合は憲法改正1ページの回答・独自分析・出典・引用重複を精査する。登録回復後に8施策の28日再観測を開始。復旧は未確認のため課題55は進行中を維持する。

## 2026-10-31 残り7ページの登録依頼

オーナーの「残りの7ページも登録リクエストして」の指示で、Search ConsoleのURL検査画面から全7件を試行した。結果は**受付済み1件・日次上限で未受付5件・認証接続エラーで受付未確認1件**。憲法改正の先行分と合わせ、8施策中2ページの受付を確認した。Googleの「登録リクエスト済み」は検索登録回復を意味しない。

| ページ | 最終結果 |
|---|---|
| 生成AIと著作権 | 日次割り当て量超過で未受付。公開URLテストは「URLはGoogleに登録できます」 |
| 自転車の青切符 | 「インデックス登録をリクエスト済み」「優先クロールキューに追加」を確認 |
| 部活動の地域移行 | 送信エラー・reCAPTCHAサービスへの接続失敗。受付完了は未確認 |
| 消費税減税 | 日次割り当て量超過で未受付 |
| 高齢者免許返納 | 日次割り当て量超過で未受付 |
| 皇室典範 | 日次割り当て量超過で未受付 |
| 学校あだ名禁止 | 日次割り当て量超過で未受付 |

初回に認証接続エラーが発生したため、未受付のページだけ画面再読み込み後に再試行した。生成AIは先行の憲法改正で成功した公開URLテスト後の依頼も試した。最終的にGoogleが「1日の割り当て量を超えたため、明日もう一度」と明示したので追加送信を停止。上限の数値やリセット時刻は表示されておらず断定しない。CAPTCHA課題を解く操作は発生していない。

[URL別の結果JSON](../quality/reviews/2026-10-31-index-request-results.json)。各受付・エラー画面は調査の証拠フォルダに保存した。

**次**: 11/1以降、未受付・受付未確認の6ページだけ再試行する。憲法改正・自転車は繰り返し送信しない。11/7に全32URLの実際の登録状態を再検査する。自動再実行は設定していない。課題55は進行中。

## 2026-10-31 翌日の別セッションを予約

オーナー指示で、2026-11-01 13:00（日本時間）に残り6件を再依頼し、この課題へ結果を記録する独立セッションの一回限りの予約を作成した。予約名「課題55 残り6ページの検索登録を再依頼」、ID `55-6`、ACTIVEを確認。受付済みの憲法改正・自転車は再送しない。上限が再発したら停止し未試行分も記録する。前節の「自動再実行は設定していない」はこの予約前の記録。


## 2026-11-01 残り6ページの再依頼はすべて受付完了

予約 `55-6` の独立セッションで実施。予定は13:00（日本時間）だったが、実際の開始は22:00頃、受付確認は22:01〜22:04。遅延の原因は未確認。着手前に共通手順・索引・本課題・10/31の結果と最新記録を確認し、対象6件の追加受付記録がないことを確認した。

ChromeのPoliticsプロファイル、Search Console `sc-domain:sns-reaction-map.jp` の実際のURL検査画面で1ページずつ依頼した。最初に前日の上限通知が残っていたので読み直してから操作し、今回の結果と区別した。

| ページ | 今回の結果 | 受付確認時刻（日本時間） |
|---|---|---|
| 生成AIと著作権 | 受付完了 | 22:01 |
| 部活動の地域移行 | 受付完了 | 22:01 |
| 消費税減税 | 受付完了 | 22:02 |
| 高齢者免許返納 | 受付完了 | 22:03 |
| 皇室典範 | 受付完了 | 22:04 |
| 学校あだ名禁止 | 受付完了 | 22:04 |

全6件で「インデックス登録をリクエスト済み」「URLを優先クロールキューに追加」を確認し、各受付画面を保存した。今回の割り当て上限0件、reCAPTCHA接続エラー0件、未試行0件。ログインやCAPTCHAの本人操作は求められなかった。10/31受付済みの憲法改正・自転車は再送していない。

[URL別結果と証拠の参照先](../quality/reviews/2026-11-01-index-request-results.json)。10/31の結果は当時の記録として維持する。これで8施策すべて依頼の受付は確認できたが、検索登録回復は未確認。部活動ほか5件の依頼前の画面では引き続き「クロール済み - インデックス未登録」。生成AIは前日の公開テスト画面から依頼しており、「登録できます」を登録済みとは扱わない。

公開ページの変更・新たな繰り返し予約は行っていない。記録のみ手元のmainに取り込み、別作業の未送信9コミットを保護するためpushしない。直ちに必要なユーザー操作はなし。次は11/7に全32URLを検査し、登録回復と8施策の再観測可否を判定する。課題55は進行中を維持。

## 2026-11-26 急減の再調査

Search Consoleの集計は11/16更新で登録済み5件。11/26に公開サイトマップの32URLを個別検査すると、登録1件（トップ）、取得済み未登録27件、未認識4件だった。10/31に登録済みだった高齢者免許の義務化記事は未登録に移った。11月に7テーマが再取得されたが、10テーマすべて未登録。公開32件はすべてHTTP 200で、登録を禁止する設定やGoogleが別URLを正規と判断した例は見つからなかった。

トップへ戻る内部リンクの行き先を `/index.html` から正規URLの `/` に揃えた。Googleはすでにトップを正規URLで登録しており、この修正が急減の解消につながるかは確認できていない。憲法改正の冒頭で検索者の疑問に答えられているか、一次資料で裏付けた独自の分析が伝わるかを先に点検する。検索登録の回復は次回の週次URL検査で追う。今回の登録リクエストは行っていない。

調査報告とURL別の検査結果は、プロジェクト共用の `調査/2026-11-26_インデックス急減調査/report.md` と同じフォルダに保存。

## 2026-11-28 憲法改正ページの冒頭見直し案

10月4日版、現行版、コベカツと自転車の青切符の記事を比較した。憲法改正ページの冒頭に、今国会での議題、発議と国民投票の条件、論点別のSNS集計、一次資料へのリンクを置いた。下書きは `politicstokyo-sys/constitutional-amendment-intro-draft` に保存。本番反映とGoogleへの登録依頼は行っていない。

比較表と画面は、プロジェクト共用の `調査/2026-11-28_憲法改正_冒頭見直し/report.md` と同じフォルダに保存。課題55は進行中。12月3日の週次確認でURL別の登録状況を追う。

### 12月3日のURL別確認

Search ConsoleのURL検査で、憲法改正・皇室典範・学校あだ名禁止の正規URLを同日に確認する。各URLについて検査日時、最終クロール日時、登録状態とその理由、Googleが選択した正規URLを記録する。憲法改正は最終クロール日時が公開日時より後か確認する。比較ページに更新があった場合は、その更新日も添える。具体的なURLと記録欄は調査報告に置いた。

### 11月29日の公開前確認

日付が変わったため、衆参の憲法審査会の資料と衆院の議案一覧で発議前と再確認し、冒頭の確認日を11月29日に更新した。最新のmainを取り込んだ作業ブランチでは、PC幅1440pxとスマホ幅375pxの最初の画面に確認日と出典3本を表示した。トップページを再生成して次回更新の表示を同期した後も、高齢者免許返納と部活動の地域移行の収集期限超過でサイト全体の公開前検査が停止中。公開日時は本番での反映確認後に記録する。

## 2026-11-29 憲法改正の冒頭を公開

公開日時は2026年11月29日15:27:49（日本時間）。公開コミットは `4dc47170`。オプションなしの公開前検査5本とGitHub上の公開ファイルの検査が合格した。[Pagesの公開記録](https://github.com/issue-stance-lab/sns-reaction-map/actions/runs/46233528451)・[公開ファイルの検査](https://github.com/issue-stance-lab/sns-reaction-map/actions/runs/46233528452)

本番のPC幅1440pxとスマホ幅375pxで、最初の画面に見出し・「いまの段階」・11月29日の確認日・出典3本を表示した。横スクロールは発生せず、出典の衆院会議日誌・憲法96条・国民投票法はすべてHTTP 200で応答した。計測タグ・広告タグ・canonical・サイトマップは前回公開版と一致した。[本番ページ](https://sns-reaction-map.jp/constitutional-amendment-reaction-map.html)

12月3日は、この公開日時を基準に憲法改正の最終クロール日時と登録状態を確認する。同じ日に皇室典範と学校あだ名禁止も調べ、URLごとの結果を並べる。登録リクエストは窓口のクロードが担当する。

## 2026-12-11 検索対策第2週：記事2本の題名を変更

`articles/bukatsu-chiiki-cities.html` と `articles/kobe-katsu.html` の題名を変えた。10/17に始めた記事URL別の数字の比較（tasks/task-98.md）は、この2本について12/11で区切る。対象ページは12/10の調査時点で検索に登録されておらず、表示がほぼ無いため、変更前との比較は成り立たない。12/11以降の数字は新しい題名のものとして数える。テーマページの題名は変えていないので、テーマの30日計測は対象外。

## 2026-12-30 入口案Bの非公開見本

新3テーマの補強、内部リンク、トップと構造化データの更新日を非公開で準備。公開は別途承認待ち。詳細と見本画像は `調査/2026-12-30_入口案Bの見本/`。
