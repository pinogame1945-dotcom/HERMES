# HERMES

日本全国の観光資源を収集・保存し、英語圏向け観光サービスの基礎とするデータプロジェクト。

## 現在の段階: 原本収集・正規化（v7）・名寄せ実体マスター第3版（entity-master-v3）・場所マスター初版（location-master-v1）・同住所・明示座標候補レビュー第2版（candidate-review-v2）・観光資源候補マスター初版（tourism-master-v1）・初期掲載用候補投影（tourism-release-v1）・出典・座標準備差分（tourism-readiness-v1）・座標・出典追加監査（tourism-readiness-audit-v2）・英語ガイド・写真準備差分（tourism-guide-v1）・英語ガイド第2制作バッチ（tourism-guide-v2）・直接原典解説の草稿完了（tourism-guide-v3）・観光庁多言語解説住所一致保留の一次分類（tourism-tagengo-review-v3）・英語原文候補の利用条件・現況確認第3版（tourism-tagengo-readiness-v3）・最終掲載審査第5版（tourism-tagengo-final-review-v5）・ローカル英語観光サイト試作（tourism-site-preview-v1）・実写写真第4バッチ（tourism-photo-v4）・実写写真第5バッチ（tourism-photo-v5）・実写写真第6バッチ（tourism-photo-v6）・実写写真第7バッチ（tourism-photo-v7）・実写写真第8バッチ（tourism-photo-v8）

累計（2026-12-30、`data/manifests/coverage.json`）：原本 15,605 ファイル、770,287,368 バイト、CSVデータ行 192,044 行。

### 実写写真第8バッチ tourism-photo-v8（2027-01-02）

Commons・Flickr原典・環境省地方事務所ページからJPEG20候補を取得、9枚採用。**累計616枚・41都道府県・149.9 MB、653ガイドの94.3%に写真付与**。残り37件（団体案内15件、写真優先22件）。関連景観2枚を区別して記録。Flickr出典表示追加、新規9件は実草稿による詳細生成試験済み。サイト全体再生成・公開なし。[写真素材庫](data/media/tourism-photo-v8/README.md)・[未取得台帳](data/media/tourism-photo-v8/holds.json)・[判定基準](docs/TOURISM_PHOTO_V8.md)。

### 実写写真第7バッチ tourism-photo-v7（2027-01-01）

代替名称・直接ファイル照会・環境省地方事務所ページからJPEG26候補を取得、15枚採用。**累計607枚・41都道府県・148.3 MB、653ガイドの93.0%に写真付与**。残り46件（団体案内15件、写真優先31件）。施設外観と区別する資料写真を含む。画像・資源ID重複なし、新規15個別ページの生成関数試験済み。全サイト再生成・一般公開なし。[写真素材庫](data/media/tourism-photo-v7/README.md)・[未取得台帳](data/media/tourism-photo-v7/holds.json)・[判定基準](docs/TOURISM_PHOTO_V7.md)。

### 実写写真第6バッチ tourism-photo-v6（2026-12-31）

第5バッチで取得済みの未目視確認129枚を確認し、104枚採用。権利関連フィールドの実値を確認し、個人名表記・人物・展示物・民間宿泊施設等25枚保留。**累計592枚・40都道府県・142.9 MB、653ガイドの90.7%に写真付与**。未取得61件。サイト一般公開なし。[写真素材庫](data/media/tourism-photo-v6/README.md)・[収集記録](docs/TOURISM_PHOTO_V6.md)。

### 実写写真第5バッチ tourism-photo-v5（2026-12-31）

環境省国立公園公式ガイド33ページから241写真候補を取得、112枚を一次目視確認、102枚採用。PDL1.0のサイト既定・第三者権利の例外・撮影者未確定を記録。**累計488枚・40都道府県・115.0 MB、653ガイドの74.7%に写真付与**。未取得165件。サイト一般公開なし。[写真素材庫](data/media/tourism-photo-v5/README.md)・[収集記録](docs/TOURISM_PHOTO_V5.md)。

### 実写写真第4バッチ tourism-photo-v4（2026-12-31）

別名・カテゴリ・日本語Wikipedia記事による追加探索。51件採用（26都道府県・種参考写真3枚を含む）、7候補保留。**累計386枚・40都道府県・87.6 MB、653ガイドの59.1%に写真付与**。未取得267件。Commons別名検索80件中41件でAPIエラーがあり、探索を完了できていない。一般公開なし。[写真素材庫](data/media/tourism-photo-v4/README.md)・[収集記録](docs/TOURISM_PHOTO_V4.md)。

### 実写写真第3バッチ tourism-photo-v3（2026-12-31）

未取得460件すべてのCommons直接検索・カテゴリ名照合、Wikipedia本文画像の探索を実施。150地点の候補から148画像を取得、142件を採用（36都道府県、撮影地点未確認の種参考写真3枚を含む）。**累計335枚・39都道府県・74.9 MB、653ガイドの51.3%に写真付与**。未取得318件。全335画像の実ファイル・ハッシュ・クレジット、再生成・HTML/検索検証済み。一般公開なし。[写真素材庫](data/media/tourism-photo-v3/README.md)・[収集記録](docs/TOURISM_PHOTO_V3.md)。

### 実写写真第2バッチ tourism-photo-v2（2026-12-31）

未取得586件を日本語・英語版Wikipediaから探索し、写真候補161件・Commons実写ダウンロード133件から126件を採用（37都道府県、うち10件は撮影地点未確認の種・自然現象の参考写真）。今回は35候補を保留。**累計193件・37都道府県・44.6 MB、653ガイドの29.6%に写真付与**。前回67件を保持し、CC0/作者のパブリックドメイン宣言も対象に追加。画像・個別出典・ライセンス・ハッシュ、写真範囲注記を保存。ローカルプレビュー再生成・HTML/検索・全193写真と出典検証済み、一般公開なし。[写真素材庫](data/media/tourism-photo-v2/README.md)・[収集記録](docs/TOURISM_PHOTO_V2.md)。

### 実写写真第1バッチ tourism-photo-v1（2026-12-31）

96候補を調査し、67件の現地実写JPEG（26都道府県、国立公園草稿51件・観光庁解説16件）を取得。重複・地図・対象不一致・利用条件不明等の29件は保留。個別作者・出典・CC BY/CC BY-SA・SHA-256を保持し、写真本体は[写真ディレクトリ](data/media/tourism-photo-v1/README.md)へ。ローカルサイト生成に `--photos` を追加し、67件の詳細ページで写真と出典を表示可能。一般公開は未実施。詳細：[収集記録](docs/TOURISM_PHOTO_V1.md)。

### ローカル英語観光サイト試作 tourism-site-preview-v1（2026-12-31）

既存の英語草稿613件と条件付き観光庁解説40件を、重複なしの653件・41都道府県の静的プレビューへ統合。個別ページ653件、検索・都道府県/出典種別絞り込み・ページ送り対応。個別出典・編集/事業制作表示、全ページnoindex。原本・20,751候補・既存保留台帳は変更なし。実写写真・地図ピン・公開承認は未追加。HTML検証とNodeによる検索処理検証、二回の再生成一致済み（実ブラウザの表示検証は環境不備により未実施）。生成ページはリポジトリ外に出力し公開しない。詳細：[構築・テスト手順](docs/TOURISM_SITE_PREVIEW_V1.md)。

### 観光庁英語原文候補の最終掲載審査 tourism-tagengo-final-review-v5（2026-12-31）

非優先の残る23件（滋賀4・大阪1・岡山1・広島6・山口1・香川1・熊本2・大分5・鹿児島2）の個別審査を完了。**今回条件付き統合候補10件・編集保留13件、累計130件（条件付き40件・編集保留90件）、未審査0件**。前版107判定を維持し、原典表示段落・制作年度23件一致、全130件の保存原文・抜粋ハッシュ再検証、条件付き40件のローカルHTMLパース試験通過。厳島神社宝物館の建築年と文化財区分、深入山の2026年度山焼き中止、重富海岸の潮干狩り制限等を判定根拠に記録。菊ヶ浜の選定外地図リンク除外も維持。原文抜粋130件の編集審査は終了だが、第三者権利の個別最終確認・実サイト表示・公開は0件。一次個別保留38件、既存613草稿・保留3件、住所・座標・写真は変更なし。成果物：[summary.json](data/normalized/tourism-tagengo-final-review-v5/summary.json)、[個別判定台帳](data/editorial/tourism-tagengo-final-review-v5/individual-review.tsv)、[利用条件](data/editorial/tourism-tagengo-final-review-v5/policy-review.json)、[判定基準・再生成](docs/TOURISM_TAGENGO_FINAL_REVIEW_V5.md)。

### 観光庁英語原文候補の最終掲載審査 tourism-tagengo-final-review-v4（2026-12-31）

非優先46件のうち先頭23件（宮城9・山形1・愛知2・三重1・滋賀10）を個別審査。**今回条件付き統合候補7件、編集保留16件、累計107件審査済み（条件付き30件・編集保留77件）**。優先84件の既存判定を維持、残り非優先23件。原典表示段落・制作年度23件一致。釣石神社の巨石寸法、海辺の文学記念館の診療所建築年、大通寺の最後の彦根藩主の説明に資料差を確認して保留。登米懐古館の選定外三訓英訳・竹島の神社固有段落は除外を維持。原文ハッシュ130件再検証・条件付き30件HTMLパース試験通過。第三者権利の個別最終確認、実サイト表示、公開は0件。一次保留38件、既存613草稿・保留3件、住所・座標・写真・既存候補は変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-final-review-v4/summary.json)、[個別判定台帳](data/editorial/tourism-tagengo-final-review-v4/individual-review.tsv)、[利用条件](data/editorial/tourism-tagengo-final-review-v4/policy-review.json)、[判定基準・再生成](docs/TOURISM_TAGENGO_FINAL_REVIEW_V4.md)。

### 観光庁英語原文候補の最終掲載審査 tourism-tagengo-final-review-v3（2026-12-31）

残る優先22件（京都17・長崎5）を個別審査。今回**条件付き統合候補8件、編集保留14件、優先原文抜粋84件の個別審査完了**。累計84件（条件付き23件、編集保留61件）、未審査は非優先46件のみ。全22件の原典表示段落・制作年度一致、魚三楼の選定外取材発言・サービス段落の手動除外保持。禅定寺の改宗年・本堂年代の不一致等、歴史的事実や訪問制約を判定根拠に記録。原文ハッシュ130件再検証・条件付き23件HTMLパース試験通過。第三者権利の個別最終確認・実サイト表示・公開は0件。一次個別保留38件、既存613草稿・保留3件、住所・座標・写真・既存候補を変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-final-review-v3/summary.json)、[個別判定台帳](data/editorial/tourism-tagengo-final-review-v3/individual-review.tsv)、[利用条件](data/editorial/tourism-tagengo-final-review-v3/policy-review.json)、[判定基準・再生成](docs/TOURISM_TAGENGO_FINAL_REVIEW_V3.md)。

### 観光庁英語原文候補の最終掲載審査 tourism-tagengo-final-review-v2（2026-12-31）

残る優先53件のうち京都の31件を個別審査。今回**条件付き統合候補8件、編集保留23件**。累計62件審査済み（条件付き15件、編集保留47件）、未審査68件（優先22・非優先46）。選定段落と制作年度の表示は今回31件すべて一致。選定外の翻訳者名明記1件・英訳詩1件を除外範囲として維持。歴史年代の異説・最古表現の比較範囲・一般見学非対応等を記録した。原文ハッシュ全130件再検証、条件付き15件ローカルHTMLパース試験通過。第三者権利の最終判定・実サイト表示・公開は引き続き0件。一次保留38件、既存613草稿・保留3件、住所・座標・写真・既存候補は変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-final-review-v2/summary.json)、[個別判定台帳](data/editorial/tourism-tagengo-final-review-v2/individual-review.tsv)、[利用条件](data/editorial/tourism-tagengo-final-review-v2/policy-review.json)、[判定基準・再生成](docs/TOURISM_TAGENGO_FINAL_REVIEW_V2.md)。

### 観光庁英語原文候補の最終掲載審査 tourism-tagengo-final-review-v1（2026-12-31）

前版の原文抜粋130候補を最終審査台帳に投影し、最初の優先31件を個別確認。**条件付き統合候補7件、編集保留24件、個別未審査99件。** 全130件の保存原文・抜粋ハッシュを検証、31件の観光庁ページの選定段落・制作年度を照合。歴史の細部、数値・指定区分・相対年数、長期休館、文脈依存等の追加確認事項を記録した。7件は原文・出典リンク・制作表示のローカルHTMLパース試験を通過。第三者権利の最終判定・実サイト表示確認・公開は0件。一次個別保留38件、既存613草稿／保留3件・住所・座標・写真・初期掲載候補は変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-final-review-v1/summary.json)、[個別判定台帳](data/editorial/tourism-tagengo-final-review-v1/individual-review.tsv)、[利用条件](data/editorial/tourism-tagengo-final-review-v1/policy-review.json)、[判定基準と再生成](docs/TOURISM_TAGENGO_FINAL_REVIEW_V1.md)。

### 観光庁英語原文候補の利用条件・現況確認 tourism-tagengo-readiness-v3（2026-12-31）

非優先の残り68件を個別照合し、**全168件の一次個別確認完了（130原文抜粋候補・38個別保留、未確認0件）**。今回68原典ページの英語表示・制作年度取得、67全保存行一致、1一部一致（選定段落は一致）。46候補に原文抜粋範囲、22候補は保留。閉鎖・休館、展示や催事の更新、歴史記述の不一致、施設の対象範囲などを記録。累計原典表示取得166、全保存行一致162・一部一致4・未取得2。既存の84抜粋候補・16保留および全5補助フラグを保持し、追加の手動除外4件（累計8件）。全記載事実、第三者権利、訪問可否、掲載条件の最終確認は引き続き必要。公開0件、既存613草稿・保留3件・住所・座標・写真・初期掲載ディレクトリは変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-readiness-v3/summary.json)、[手動確認台帳](data/editorial/tourism-tagengo-readiness-v3/individual-review.tsv)、[段落除外台帳](data/editorial/tourism-tagengo-readiness-v3/passage-exclusions.tsv)、[判定基準・再生成手順](docs/TOURISM_TAGENGO_READINESS_V3.md)。

### 観光庁英語原文候補の利用条件・現況確認 tourism-tagengo-readiness-v2（2026-12-31）

前版168候補（優先100）の残る優先60件を個別照合。今回は観光庁原典の英語表示取得・保存全行一致60件、53件で原文候補段落を選定、7件は個別保留。**累計優先100件の一次個別確認完了、84抜粋候補・16個別保留・優先未確認0件**。非優先68件は個別確認待ち。全168件に翻訳・翻案等の追加キーワード確認を適用、5候補に補助フラグ、4候補に手動の除外範囲。第三者の英訳詩などは選定範囲に含めず、第三者権利・全事実・訪問可否は最終確認前。掲載0件、既存613草稿・保留3件・座標・写真・初期掲載ディレクトリは変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-readiness-v2/summary.json)、[手動確認台帳](data/editorial/tourism-tagengo-readiness-v2/individual-review.tsv)、[段落除外台帳](data/editorial/tourism-tagengo-readiness-v2/passage-exclusions.tsv)、[判定基準・再生成手順](docs/TOURISM_TAGENGO_READINESS_V2.md)。

### 観光庁英語原文候補の利用条件・現況確認 tourism-tagengo-readiness-v1（2026-12-31）

単一支持・既存草稿／保留なしの168候補（優先100）を対象に、全件の原典ハッシュ・制作年度・媒体・利用条件と変動情報のキーワード確認箇所を台帳化。優先40件を観光庁個別ページと自治体・運営者等の現行案内で個別照合（原典表示取得38件、うち保存全行一致35・一部一致3、未取得2）。**31件を原文の候補段落として選定（本文再保存なし、ハッシュ・文字オフセット・出典・制作表示付き）、9件は個別保留**。残り128件（優先60）を個別確認待ちとする。第三者権利・全事実・訪問可否は最終確認前、掲載0件。既存613草稿・保留3件・座標・写真・ディレクトリは変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-readiness-v1/summary.json)、[手動確認台帳](data/editorial/tourism-tagengo-readiness-v1/individual-review.tsv)、[判定基準・再生成手順](docs/TOURISM_TAGENGO_READINESS_V1.md)。

### 観光庁多言語解説住所一致保留の一次分類 tourism-tagengo-review-v3（2026-12-31）

前版の住所一致保留880参照を一次分類（日本語タイトル・英語冒頭行を全件確認し、48参照は選定本文も確認）。**26参照で対象対応を支持、235参照を施設内建物・展示・歴史等の補足解説候補台帳へ分離**。その他326参照は広域・周辺・テーマ等、289参照は別名称・範囲で自動リンクせず、4参照はナビゲーション等。前版住所保留の未スクリーニングは0件。累計1,608参照・356観光候補を一次分類、**308支持参照・268対象候補（優先190、21候補増）**。単一支持・既存草稿/保留なし等の条件を満たす168候補（優先100）を原文利用の個別権利・現況確認へ送る。

全候補の本文・権利・現況を確認したものではない。補足候補も対象との関係や本文・権利等の確認前は公開に使わない。613草稿、保留3件、初期掲載20,751・優先13,980候補および前版成果物は変更しない。成果物：[summary.json](data/normalized/tourism-tagengo-review-v3/summary.json)、[個別分類入力](data/editorial/tourism-tagengo-review-v3/pair-review.tsv)、[再生成手順・判定基準](docs/TOURISM_TAGENGO_REVIEW_V3.md)。

### 観光庁多言語解説追加照合 tourism-tagengo-review-v2（2026-12-31）

住所・別名・異体字・本文冒頭等を手掛かりに、新規1,380参照を抽出し、500参照を個別スクリーニング。122参照の対象対応を支持、36参照は関連文脈、338参照は対象範囲追加確認、2参照は別対象、2参照は矛盾保留。住所のみの未精査880参照は別台帳。累計728参照を精査し、**282支持参照・247対象候補（優先182）**。前版から97候補増。単一支持参照・既存草稿/保留なし等の条件を満たす155候補（優先95）を原文利用の個別権利・現況確認へ送る。613草稿、保留3件、初期掲載20,751候補、優先13,980候補は変更しない。

関連住所の一致だけでは同一性や地点を確定せず、原典本文・座標の転記、権利最終判定、ウェブ公開は行わない。前版レビューと利用条件確認を継承。成果物：[summary.json](data/normalized/tourism-tagengo-review-v2/summary.json)、[個別レビュー入力](data/editorial/tourism-tagengo-review-v2/pair-review.tsv)、[再生成手順と判定基準](docs/TOURISM_TAGENGO_REVIEW_V2.md)。

### 観光庁多言語解説照合 tourism-tagengo-review-v1（2026-12-31）

保存済み観光庁原典**9,310解説（全件日本語・英語本文あり、2018〜2024年）**を初期掲載20,751候補へ照合。前版143参照と新規85表記差参照、計228参照（168候補）を個別レビュー。**160参照・150候補で解説対象の対応を支持**（優先候補100件）。56参照は展示題材・関連文脈等、9参照は別対象、3参照は原典住所と本文の矛盾で保留。99候補（優先53）は既存草稿・原典保留がなく単一の支持参照を持ち、英語原文利用の個別確認へ進める。613草稿・保留3件は更新せず、清津峡の観光庁原典は代替出典候補として記録した。

観光庁の一般規約は商用利用を条件付きで認めるが、具体的注意事項では改変の制限、特定変更の事前承認、他言語翻訳の通知、制作事業の表示を求めている。原文の非改変利用を優先し、全参照の最終権利・現況確認を残す。原典関連住所を物理地点とみなさず、名寄せ・座標・原本・写真・ウェブ公開に変更なし。原文本文は既存原典ZIPの参照とハッシュを保持し、新たに全文転載しない。

成果物：[summary.json](data/normalized/tourism-tagengo-review-v1/summary.json)、[個別照合入力](data/editorial/tourism-tagengo-review-v1/pair-review.tsv)、[利用条件確認](data/editorial/tourism-tagengo-review-v1/policy-review.json)、[再生成手順](docs/TOURISM_TAGENGO_REVIEW_V1.md)。全成果物再生成のバイト一致を検証済み。

### 直接原典解説の草稿完了 tourism-guide-v3（2026-12-31）

残る直接日本語原典解説320件を処理。**319件を追加し、英語ガイド草稿は累計613件（34国立公園・39都道府県）**。616件中3件は原典の住所のみ・第三者出典明記・別地点説明の完全重複のため保留。通常の直接解説翻訳待ちは0件。新規草稿は場所127・施設93・テーマ48・エリア35・組織10・ルート6。清津峡の原典本文が大沼池の説明と一致することを検証し、元データは上書きせず両観測の参照証跡を保留台帳へ保存した。別の公式情報源候補は独立台帳に記録し、未確認のまま草稿へ混ぜない。

成果物：[summary.json](data/normalized/tourism-guide-v3/summary.json)、[追加英語草稿](data/editorial/tourism-guide-v3/national-park-drafts-batch03.tsv)、[原典確認保留](data/editorial/tourism-guide-v3/source-review-holds.tsv)、[代替出典候補](data/editorial/tourism-guide-v3/alternate-source-review-candidates.tsv)、[再生成手順](docs/TOURISM_GUIDE_V3.md)。初期候補20,751件・優先13,980件は不変。草稿は公開前レビュー待ち、個別利用条件・現況・写真・地図座標の最終確認は未完了。今回の写真追加・ウェブ公開はなし。

### 英語ガイド第2制作バッチ tourism-guide-v2（2026-12-31）

既存68草稿・写真候補10件・初期掲載20,751件を保持し、公式日本語解説を根拠とした英語ガイド草稿を**226件追加、累計294件（34国立公園・30都道府県）**へ。12国立公園の未処理候補を対象にし、追加草稿の対象種別（場所89・施設74・エリア30・テーマ22・組織6・ルート5）を付記。単一施設ではない観光テーマ等を訪問地点と断定しない。直接原典解説616件の残り320件は草稿未作成、2件は原典説明が住所のみ・第三者サイトの明示引用のため追加確認へ分離する。既存名寄せ・優先候補13,980件・座標・利用条件の判定は変更せず、写真追加・画像取得・ウェブ公開なし。

成果物：[summary.json](data/normalized/tourism-guide-v2/summary.json)、[追加英語草稿](data/editorial/tourism-guide-v2/national-park-drafts-batch02.tsv)、[原典確認保留](data/editorial/tourism-guide-v2/source-review-holds.tsv)、[再生成手順](docs/TOURISM_GUIDE_V2.md)。英語名称案と英語本文は公開前レビュー待ち。v1の再生成互換性とv2のバイト一致、既存草稿・写真・照合候補の不変性を検証。

### 英語ガイド・写真準備差分 tourism-guide-v1（2026-12-31）

初期掲載候補20,751件・全国47都道府県を、優先13,980件とそれ以外を維持したまま英語ガイド・写真の作業台帳へ投影。公式日本語解説が直接対応する国立公園の616候補中、**68件（34国立公園・26都道府県）**に原典根拠を併記した独自英語ガイド草稿を作成。548件は未翻訳。原典英語名称1,021件（優先157件）と編集英語名称を別項目に保存。英語名称・本文は公開前編集レビュー待ち。

観光庁多言語解説DB等の名称・都道府県一致候補143参照を作成。優先候補87資源・96参照の保存済み原典に英語本文があることを検証。うち観光庁DBとの双方一意な名称・都道府県一致79参照を個別確認候補に区分し、同一施設と自動認定しない。Wikimedia Commonsの作者・CCライセンス・対象説明・サイズを確認できた実写候補10件も写真台帳に登録（画像本体未取得、視覚検査・最終権利確認待ち）。

成果物：[summary.json](data/normalized/tourism-guide-v1/summary.json)、[英語草稿入力](data/editorial/tourism-guide-v1/national-park-drafts.tsv)、[写真候補入力](data/editorial/tourism-guide-v1/photo-candidates.tsv)、[説明・再生成手順](docs/TOURISM_GUIDE_V1.md)。既存のID・原典・座標・利用条件判定を変更せず、ウェブ未公開。

### 座標・出典追加監査 tourism-readiness-audit-v2（2026-12-31）

先行のtourism-readiness-v1と既存ID・候補・原本を維持。原典点のある候補が参照する全256出典キーを対象に、254原典コピーでサイズ・SHA-256一致を確認（v1未検証104件、v1取得コピー不一致から復元1件、既確認149件）。福崎町のCP932原典を元ハッシュに一致する形で復元し、前回取得コピー不一致だった174候補の追加確認証拠とした。熊本県・天草市の2キーは取得コピー不一致のまま、原典を変更せず保留。v1の90件の座標はID・原典行・元点・変換後点が全数一致し、今回の追加地図点は0。

全20,751候補を横断して、異なる原典点数値がある19件、他候補と単一点数値が同じ856件を明示した。数値一致は同一地点の確定ではない。個別公式カタログの表示再確認を新たに6出典キー（760候補）へ追加、観光連盟由来の権利確認2,544候補および静岡県のFAQと規約の版差確認288候補を追加レビュー理由として記録。出典監査263行・候補追加監査4,381行（理由重複あり）。v1の編集準備状態や許諾・座標を上書きしない。写真・英語本文・ウェブ公開なし。

成果物：[summary.json](data/normalized/tourism-readiness-audit-v2/summary.json)、[追加確認証跡](catalog/tourism_readiness_audit_evidence_v2.json)、[再生成手順](docs/NORMALIZATION.md)。全成果物の再生成バイト一致を確認済み。

### 出典・座標準備差分 tourism-readiness-v1（2026-12-31）

初期掲載候補20,751件の全411出典キーについて、取得時原本台帳12件のSHA-256を検証し、原典URL・バイト数・SHA-256・利用条件の版を照合（原典ライセンスID表記のみの別名2件、同一版）。うち153出典は収集時の公式カタログ発見台帳とも照合、207原典は実バイトを再検証。CC BY 4.0・CC BY 2.1 JP・PDL1.0の公式規約本文、提供元標準規約・FAQ8ページ、公式データセット11ページを参照し、出典・版・利用条件・加工表示・第三者権利確認の項目を整理。ウェブの参照はページ表示内容の確認であり、現行ファイルのバイト一致や個別例外の解消を保証しない。

**13,980件（全47都道府県）**は取得台帳に加え全参照元の公式カタログ表示または提供元の標準利用条件を追加照合したため編集準備の優先候補へ。6,201件は取得台帳・規約本文のみ、570件は3原典の取得コピーがGit blobハッシュと一致しなかったため再取得確認待ち。原典自体の不一致と断定せず、コピーを除外した。原本・既存ID・全20,751ディレクトリ候補を変更しない。商用公開の最終権利確認、写真の利用許諾、訪問可能性は未確定。

原典点がある候補の参照256出典中149原典を再検証・座標系記載の探索対象とした。東京都教育庁の博物館・博物館類似施設CSV2原典では、原典の「座標系」列がJGD2011である90掲載について、行位置・名称・住所・緯度経度を元候補と完全一致で確認。**90掲載の明示原典CRS（EPSG:6668）を復元し、EPSG:9936（公称変換精度1m）を明示指定してWGS84（EPSG:4326）へ変換**。原典座標・測地系・行参照・変換後座標を併記する。1mは座標変換操作の精度で、施設の実位置精度ではない。座標の実在・現況確認は未実施。残り11,303件の原典点はCRS等の確認待ち、9,358件は原典点なし。推定座標の追加は行わない。原典名称に記号マーカーのある89件も編集レビュー指定。

成果物：[summary.json](data/normalized/tourism-readiness-v1/summary.json)、[statistics.json](data/normalized/tourism-readiness-v1/statistics.json)、[公式規約・座標根拠台帳](catalog/tourism_readiness_evidence_v1.json)、[再生成・検証手順](docs/NORMALIZATION.md)。全成果物の再生成時バイト一致を確認済み。次は編集準備優先候補について観光地の現況・個別利用条件を確認しつつ写真・英語ガイドの準備へ。この段階では写真取得・翻訳・ウェブ公開は未着手。

### 初期掲載用候補投影 tourism-release-v1（2026-12-31）

観光資源候補46,586件から、**初期掲載用候補20,751件（旅行先19,912・体験839、全国47都道府県）**を切り出した。残り25,835件は理由付き編集レビュー台帳へ分離。前版保留17,344件と合わせ、保留は43,179件。既存マスター・元観測・ID・原本は不変。

同一県内の同名候補・未確定の候補間関連が複数掲載に及ぶ22,389件、利用条件の記録上の版やURL再確認1,876件、混在カタログの行種別再確認2,327件等を保留。理由は重複計数。高松市の観光施設名義カタログには文化財の物品等、大阪府の観光カタログには景観賞受賞の病院等が含まれるため、対象3原典キーは行別の訪問先判定待ちとした。名称の部分一致で削除・統合は行わない。候補間関連が残るが他の初版候補との競合がない1,805件は、参考資料との関係が未確定であることを明示して掲載候補に残した。

候補は事実項目のみ（日本語名称、原典英語名称1,021件、単一原典住所値19,361件、県、分類、原典参照）。住所は街区・訪問方法の確認済み情報ではない。411出典キーに原典利用条件、SHA-256、出典表記を保持し、原典の出典表記がない167出典は提供者と原典ページURLから生成した表記と明示した。CC BY 4.0・2.1 JP、PDL1.0の記録と版付き利用条件URLの対応を初期判定に使い、商用公開の最終法的判断は未実施。写真・説明文・翻訳は追加しない。

地図用の確定座標は今回は0件。11,393候補に原典点のCRS・役割確認が必要、9,358候補は原典点なし。座標を推測せず地図用項目を空欄とした。所在地・公開可否・訪問可能性・現況は未確認。ウェブ公開は行っていない。次工程は原典に基づく利用条件・座標の確認、写真・翻訳の準備対象の決定。公開用候補投影は全保留の強制統合を前提としない。

成果物：[summary.json](data/normalized/tourism-release-v1/summary.json)、[statistics.json](data/normalized/tourism-release-v1/statistics.json)、[再生成・検証手順](docs/NORMALIZATION.md)。入力候補との完全な排他・網羅性、ハッシュ、全成果物の再生成バイト一致を確認。

### 観光資源候補マスター tourism-master-v1（2026-12-31）

全755,779正規化レコード（289アーカイブ）と出典台帳14アーカイブをSHA-256照合し、全14,482参照出典キーを解決した。v1〜v3の既存所属と2,001の検証済みカタログ複製・掲載対応を可逆的に適用した結果、全役割を通じ736,050掲載グループとなる。これは物理地点数ではない。既知の34品質隔離観測・関連保留実体を公開候補から除外した。

**旅行先候補45,615件・体験候補971件、合計46,586件（全47都道府県）**を候補マスターに収録。残る候補17,344件はライセンス・特別条件確認6,075件、名称または都道府県不足11,269件として保留台帳へ分離した。対象は原典上で観光地点・訪問体験と判断できる掲載。交通318,016観測、自然環境・GIS197,681観測、文化財参考92,746観測などは元正規化を参照する別役割に分類し、施設候補へ無条件に加えない。

候補の24,474グループには未確定名寄せ関係がある。座標のない29,954件、原典点数値のみでCRS不明16,577件、明示CRS付き点とCRS不明観測が併存する55件を区別。CRSの推測を行わず、地図公開用座標の確定は別工程とする。利用条件の初期スクリーニングは商用公開・翻訳・写真利用の最終許諾確認ではない。現在性・訪問可能性も未確認。

成果物: [候補マスター概要](data/normalized/tourism-master-v1/summary.json)、[県別・分類別集計](data/normalized/tourism-master-v1/statistics.json)、[再生成・検証手順](docs/NORMALIZATION.md)。全成果物の再生成時のバイト一致を確認済み。原本・既存IDは不変。次は候補の権利・座標・名寄せの残課題を優先度付きで分離して、公開用投影の確定へ進む。全候補の強制統合は行わない。写真取得・翻訳・サイト公開は未着手。

### 候補レビュー candidate-review-v2（2026-12-31）

同住所5,006候補を既存複製関係と今回の限定的な原典照合結果で再評価した。**新規カタログ掲載対応1,548件（3,096ノード）**：八王子市の公園786件（名称・住所・面積・自治体コード一致）、静岡県の文化財338件（全県シートとCSVの全47列投影の一意一致913行中575行は既存実体に集約済み）、鳥取県の文化財424件（異版の一意原典ID・名称・住所・指定日・分類等一致）。版差や数値差を含む不一致は保留。前回の453複製関係とは別に保存し、既存実体を結合しない。

同住所候補の全ノード対応確認は累計1,115組（今回787）、残余**3,891組**（今回部分対応321、その他3,570）。同明示座標候補450組も精査完了。448組は環境省巨樹・巨木林調査の元観測1,596件について、46原典のDBF上の調査連番とSHP点座標・測地系を再照合し、座標一致でも異なる調査連番の6,023観測対を統合せず維持した。物理的な樹木数の確定ではない。残る上侍塚古墳・下侍塚古墳は大田原市の独立2カタログのGeoJSON原典記載の名称・住所・明示点座標一致、および文化財指定・施設分類の整合により共通掲載場所2件へ4掲載実体IDを結び付けた。**共通掲載場所は累計7件**。

原典54件・正規化41アーカイブ（188,194レコード）・出典台帳10アーカイブを検証。沖縄県の2025年5月版CSVは取得経路で原典SHA-256が一致しないため今回の照合から除外（リポジトリ原本を改変していない）。原本数、既存ID、v3掲載実体数、品質隔離は不変。固有観光地数は未確定。

成果物: [candidate-review-v2 summary.json](data/normalized/candidate-review-v2/summary.json)、[再生成・検証手順](docs/NORMALIZATION.md)。再生成の全成果物のバイト一致を確認済み。今後は同住所残余3,891組の精査、異種型混在、同名候補の保守的な処理へ進む。

### 同住所候補レビュー address-review-v1・石川中央都市圏カタログ複製関係（2026-12-31）

v3の同住所残余**5,006グループ・住所バケット内の14,228観測**を、品質隔離・既存所属適用後に再評価。178,979正規化レコード（47アーカイブ）をハッシュ検証付きで走査した。判定の内訳は広域カタログ複製関係で全生存ノード集約328、部分関係確認67、未解決4,611（後二者の4,678グループは未確定ノードが残る）。点数値・測地系の相違、同一原典内別行、原典ID相違・不足、異種型等を理由別に記録。住所一致のみでは統合しない。

石川中央都市圏の広域CSV2件と6市町（金沢、かほく、白山、野々市、津幡、内灘）の市町別CSV12件について、全14原典のサイズ・SHA-256を検証。自治体コードと原典IDをキーに全行対応を確認し、各対の共通列は空欄も含め完全一致した。**文化財356件・観光施設97件、合計453件のカタログ複製関係（元観測906）**を別レイヤーに記録。住所候補外の原典行も全行対応という証拠の範囲に含む。各文化財が物理的な訪問先とは限らず、掲載実体ID・原本・品質隔離・物理場所マスターは変更していない。v3の17,728重複観測解消とは別計数。

成果物: [address-review-v1 summary.json](data/normalized/address-review-v1/summary.json)、[再生成・検証手順](docs/NORMALIZATION.md)。再生成時の全成果物のバイト一致を検証済み。次は同住所残余の原典ID照合と明示点座標候補450グループの精査を進める。

### 名寄せ実体マスター entity-master-v3・品質隔離（2026-12-30）

自治体正規化155,252行・35アーカイブを再点検。公式ダウンロードURLに拡張子を含まない資料も、同一提供者・公式カタログ、異なるリソースURL、一意な原典ID、名称・県・型・明示住所の完全一致、座標・日付・分類の矛盾なしで行単位照合した。**新規906掲載実体、追加所属2,336、重複観測1,430解消。累計16,293掲載実体、34,021所属、17,728重複観測解消（隔離対象を含む履歴計数）**。既存ID不変、別カタログ統合0。

公式テンプレートの記載例・作成例シート32行、プレースホルダ名称と住所がともにある2行の計34行を隔離指定し、既存マスター3実体も保留指定した。原典行を直接検証済み。原本・正規化レコード・履歴マスターは保存し、将来の公開用・検索用投影では隔離レコードと保留実体を除外する。候補レビュー更新727グループ、全グループの再集計では同一カタログ集約8,560、同住所残余5,006。場所マスターv1は別レイヤーとして保持。公開可能な固有地点数ではない。

成果物: [entity-master-v3 summary.json](data/normalized/entity-master-v3/summary.json)、[再生成・検証手順](docs/NORMALIZATION.md)。原典72件のハッシュ・サイズ確認、原典34行確認、再生成時の全成果物のバイト一致を検証済み。

### 名寄せ実体マスター entity-master-v2・場所マスター location-master-v1（2026-12-30）

`data/normalized/entity-master-v2/` はv1の差分。全755,779正規化レコードの289アーカイブ・出典台帳14アーカイブをハッシュ検証付きで再走査し、候補106,254レコードを対象に、全行一致しなかった同一公式カタログの原典も行単位で照合した。明示原典IDの一意一致、名称・県・型と住所の一致、同一ファイル名幹の数値座標一致、原典項目の矛盾なしを組み合わせる。座標の測地系は補完せず、別カタログの実体は統合しない。

新規掲載実体7,720、既存実体502を拡張、追加所属16,274レコード、**累計掲載実体15,387、所属31,685、並行・同一カタログ重複観測16,298解消（今回8,554）**。既存IDは不変。関連原本163件をSHA-256・サイズ再検証。38,113候補のうち同一カタログ掲載の完全集約8,301、残余29,812（同住所・同明示点座標5、同住所5,317、同明示点座標450、混合型5,347、同名同県のみ18,693）。別カタログの場所・実体の全件確定ではない。

`data/normalized/location-master-v1/` はこの残余の同住所・同明示点座標5グループを大田原市のGeoJSON原本4件・10地物で照合し、名称・住所・郵便番号・点座標の原典値の一致と、施設カテゴリまたは関連URLの一致を確認。5共通場所IDに10掲載実体（元観測30）を紐付け、v2の最強候補5グループの場所関係確認を完了した。宿泊・温泉等の異なる掲載区分を保存し、掲載実体IDは削除・変更しない。「滝沢神社／不動の滝」は複合掲載のまま保持。全国のユニーク物理施設数、現在の営業・訪問可否を断定しない。

成果物: [entity-master-v2 summary.json](data/normalized/entity-master-v2/summary.json)、[location-master-v1 summary.json](data/normalized/location-master-v1/summary.json)、[再生成・検証手順](docs/NORMALIZATION.md)。原本15,605件・正規化レコード755,779件は不変。

### 名寄せ実体マスター entity-master-v1（2026-12-30）

`data/normalized/entity-master-v1/` に、同一提供者・同一公式カタログ・同一ファイル名幹の別形式原典の正規化投影が全行で一対一対応することを確認した**7,667掲載実体**を作成（文化財5,357、公園1,037、自治体掲載1,273）。133カタログ・279原本の15,411正規化レコードを共通のマスターIDに結び付け、並行形式による重複観測7,744件を可逆的に集約した。原本・既存レコードIDは保持。全国のユニーク観光地数ではない。

matching-v1の38,113候補グループについて再評価し、4,475グループは並行形式の同一掲載に完全集約、2,469グループは部分集約、33,638グループは独立実体の判定を保留。残余の優先度は同住所・同明示点座標183、同住所6,739、同明示点座標469、混合型5,252、同名同県のみ20,995。異なる独立カタログ間の実体統合は0件。

原典URL・出典・利用条件・取得日時・SHA-256・原典内行位置への参照を保持し、279原本のバイト数・SHA-256を再検証。並行形式の照合台帳、全候補再評価台帳、マスター所属台帳を別々に保存した。未統合レコードは観測として保持し、固有施設と断定しない。累計755,779正規化レコード・15,605原本は不変。

成果物: [entity-master-v1 summary.json](data/normalized/entity-master-v1/summary.json)、[再生成・検証手順](docs/NORMALIZATION.md)。

### 正規化 v7・名寄せ候補 matching-v1（2026-12-30）

`data/normalized/v7/` に356レコード（4系統）を追加し、累計755,779件（148系統）。離島振興指定一覧255島（2026年4月版）、広域地形33掲載、農山漁村の宝32地域選定行、文字マッピングが破損していた福井・大分の卸売市場PDF36掲載を原本表示から名称・所在地を転記。離島の市町村欄は行数・役割を照合できた192島分のみ採用し、残る63島は都道府県のみ。原本14件のSHA-256とサイズを再検証し、v6の専用変換待ち10件・旧版4件を構造化した。

郷土料理3年度の1,365掲載と食文化ミュージアム149掲載は別の並行索引（既存レコードへの同名同県候補1,498掲載、完全一致候補なし16掲載）、大分市の文化財旧版4年度883掲載は別の履歴台帳とし、いずれも累計に加算しない。別台帳は同一実体の確定ではない。参考文書30・参考索引等212、197案内ページの追加本文・動的内容、その他未抽出項目・未取得資料は残る。

`data/normalized/matching-v1/` はv1～v7全755,779レコードのハッシュ検証付き横断走査から、対象型・日本語名・都道府県が明示される210,625件を候補対象とした。NFKC・空白除去・casefold後の名称と都道府県が一致する38,113候補グループ（異なるデータセットを含む29,891、同一データセット内のみ8,222）、候補対象の一意ID106,254。住所文字列の一致を含む9,185グループ、同じ明示測地系の直接点座標一致を含む785グループも候補証拠として記録。自動統合0件。交通網・バス停・広域環境GIS等の対象外型480,096件、対象型の日本語名なし38,174件、都道府県なし26,884件は別工程で扱う。観光地の同一性・営業・公開可否は未確定。

成果物: [v7 summary.json](data/normalized/v7/summary.json)、[matching-v1 summary.json](data/normalized/matching-v1/summary.json)、[再生成・検証手順](docs/NORMALIZATION.md)。

### 正規化 v6 追加レイヤー（2026-12-30）

`data/normalized/v6/` に6,343レコード（41系統）を追加し、累計755,423件（144系統）。歴史まちづくり事業2,217、レクリエーションの森575、山梨の温泉利用施設451、熊本観光コース経路432、長岡京市公園296、長崎直売所292（年度別名簿）、自然公園集団施設地区200、歴史の道百選の県別・選定時点別掲載172、港湾157、岐阜自然歩道の線分148、国民保養温泉地79、国定公園58、国立公園35など。指定・事業・経路・旧版資料も含む原典上の掲載数であり、ユニークな観光地数ではない。

v5の残余595原典を全件SHA-256・サイズ再検証し、116原典からレコードを生成、1原典を並行形式として参照を追加。197原典の索引・案内・背景ページは見出し・既処理原典へのリンク情報を別の `source-navigation.zip` に収録（観光地件数に含めない）。統計等25、参考文書確認30、参考索引・利用条件等212、旧版4、専用変換待ち10。索引分類は全本文の変換済みを意味しない。原本・既存レイヤーの変更なし、異資料間の実体名寄せ・写真・翻訳・サイト構築は未実施。[v6集計](data/normalized/v6/summary.json)。

### 正規化 v5 追加レイヤー（2026-12-30）

`data/normalized/v5/` に21,076レコード（27系統）を追加し、累計749,080件。自治体公園・緑地等9,678行（緑地構成筆398行を含む）、登録ホテル・旅館の2018年末日本語・英語別資料3,338行、山岳標高点1,059、歴史街道の線分545、ダムカード配布資料866、灯台カード提供場所161、ため池百選100、快水浴場百選100、ラムサール条約湿地54、世界遺産27、棚田246など。地物・掲載・資料時点別レコードであり、ユニークな観光地数ではない。

v4残余780台帳行を全件SHA-256・サイズ再検証。84原典から新規レコードを生成し、2原典は明示項目が一対一で一致する並行形式として両出典を保持、97原典は統計・観光対象外等、2原典は仕様書として区分。専用変換待ち379、参考索引・利用条件等212、旧版4は保留。現行性・全項目変換は未保証。異資料間の実体名寄せ、写真・翻訳・サイト構築は未実施。原本は改変なし。[v5集計](data/normalized/v5/summary.json)。

### 正規化 v4 追加レイヤー（2026-12-30）

`data/normalized/v4/` に14,694レコード（28系統）を追加し、累計728,004件。道の駅1,234、漁港2,768、歴史的風致913、歴史的風致形成建造物2,038（原典の名称空欄1行は除外）、農泊666、六次産業化認定計画2,653、100年フード329、食文化ミュージアム149、卸売市場819など。日本遺産ストーリーと構成文化財4,651関係は別の関係台帳であり、観光場所数には加算していない。

v3の残余1,192台帳行は全件原本SHA-256・バイト数を再照合し、308行からレコード、103行から関係データを変換、1行は同一バイト列で既処理と確認。未変換・参考索引等は780行（専用意味変換待ち568、参照索引・規約・補足資料の確認212）。変換済み原典にも未抽出の表・列があり、全項目変換を保証しない。異資料間の名寄せ、写真収集、翻訳、サイト構築は未実施。原本は改変なし。詳細：[v4集計](data/normalized/v4/summary.json)、[正規化仕様](docs/NORMALIZATION.md)。

### 正規化 v3 追加レイヤー（2026-12-30）

`data/normalized/v3/` に238,832レコードを追加し、v1・v2と合わせて713,310レコード（原典上の掲載、解説、交通・自然GIS、文化財メタデータ。ユニーク観光地数ではない）。自治体表・地理データ36,739、自然・海洋・空港等のGIS地物索引194,801、ジャパンサーチCC0メタデータ3,688、公式HTMLの追加項目3,604。原本2,165件のSHA-256照合を実施。原本の点・線・面を区別し、GISの図形は原本内地物番号と座標系・範囲で参照する。写真・翻訳・サイト構築・異なる資料間の名寄せは未実施。

`original-inventory-*.zip` にマニフェストの取得済み・保留・未取得・変換済み等の状態を収録。未対応形式・手動変換・個別確認待ちは計1,192台帳行（未対応989、その他形式3、要確認・同一原本候補200）。変換済みステータスは原典の少なくとも一部が変換されたことを示し、全ページ・全列の完全変換を意味しない。統計・範囲確認447行、権利確認待ちなどの未保存候補は別状態。詳細は [正規化仕様](docs/NORMALIZATION.md) と [v3集計](data/normalized/v3/summary.json)。データの完全正規化・名寄せは継続課題。

### 正規化 v2 追加レイヤー（2026-12-30）

`data/normalized/v2/` に自治体CSV 118,513掲載レコード、鉄道駅10,234地物、鉄道路線21,933地物、バス停278,515地物を追加。追加429,195、v1と合わせて474,478レコード（交通地物を含むため観光地数ではない）。CSV 1,397原本を監査し1,101原本から変換。公式英語名称7,800、自治体CSV座標53,622、住所掲載104,623。名称と住所の一致候補6,554組は未統合。原本1,399件をSHA-256検証済み。

v2成果物: [summary.json](data/normalized/v2/summary.json)、変換・検証手順: [docs/NORMALIZATION.md](docs/NORMALIZATION.md)。v1とv2は差分を重複なく読み込む。現行営業・開催状況は未確認。自治体XLSX、未対応CSV、その他GISは次工程。

### 正規化 v1（2026-12-30）

原本は保持し、別レイヤー `data/normalized/v1/` に10系統・45,283レコードを生成した。公式英語本文9,404件、出典原本10,897件（SHA-256照合済み）、横断名寄せ候補699組。47都道府県の掲載を含む。観光地・解説文・地域・ルート・文化財・過去の施設情報を区別し、実際の一意観光地数はまだ確定していない。

仕様・未処理領域は [docs/NORMALIZATION.md](docs/NORMALIZATION.md)、件数と成果物SHA-256は [summary.json](data/normalized/v1/summary.json) を参照。原本にない英語名称・住所・座標は補完していない。自動横断統合は0件。自治体現行CSV/XLSX・大型GIS等は今後の対象。

```bash
python scripts/normalize_v1.py --out data/normalized/rebuilt
python scripts/verify_normalized_v1.py --out data/normalized/rebuilt --verify-raw
```


- `catalog/prefectures.json` — 47都道府県の一次調査台帳（全自治体を網羅したものではない）
- `catalog/*_discovery.json` — 各公式カタログのデータセット・リソース・利用条件
- `data/raw/bodik/` — BODIK公式CSV原本
- `data/raw/national/` — 省庁の全国交通・自然公園・温泉・文化財の原本と利用条件の証跡
- `data/raw/japansearch/cb1/` — ジャパンサーチの文化財コンテンツバンクCC0メタデータ（APIレスポンス原本、画像・動画なし）
- `data/archives/kcloud/` — 総務省公共クラウドの観光情報（2016～2017年頃の旧カタログ、CC BY 2.1 JP）。現在の施設・営業情報としては未検証。
- `catalog/municipal_cross_discovery.zip` — 横断検索で発見した2,937候補（利用条件は原典で再確認）
- `catalog/candidate_round_audit.json` — DATA-Nの発見台帳、候補の形式・タイトルによる絞り込み、および到達できなかったカタログの試行記録。
- `data/archives/municipal_batch/` — 現行自治体カタログの観光施設・文化財等の原本。全リソース単位の取得結果と出典は `data/manifests/municipal_batch_records.zip` を参照。
- `data/archives/candidate_round/` — DATA-N等で発見した公式データカタログの文化財・観光施設等の原本、国際観光ホテル整備法の登録施設（2018年版日英CSV、現行の公式PDF）。取得結果・出典・利用条件は `data/manifests/candidate_round_records.zip` を参照。
- `data/archives/nature_round/` — 環境省の第6回巨樹・巨木林調査の都道府県別GIS原本、林野庁の森林一覧、国土地理院の山岳標高CSV。名水百選・平成の名水百選の索引2原本は個別サイトの利用条件確認により現行公開対象から除外し、200詳細URLを確認待ち台帳（`catalog/meisui_license_review.json`）に記録。過去のコミット履歴は改変していない。調査年代・出典・地物数・取得結果は `data/manifests/nature_round_records.zip` を参照。古い自然資源調査の位置は現状・立入可否を保証しない。
- `data/archives/water_heritage/` — 国土数値情報の全国湖沼GIS（2005年版、原本は `data/raw/national/mlit/W09-05_GML.zip`）、重要湿地の都道府県別一覧・景観選定一覧、棚田・ため池・ダムカード一覧、日本遺産のストーリーおよび構成文化財の公式検索結果（段階取得）、文化庁の認定変更一覧。出典・利用条件・取得結果は `data/manifests/water_heritage_records.zip`。GIS地物や文化財レコードは一意な観光地数ではない。
- `data/archives/heritage_catalog/` — 日本遺産の構成文化財検索結果の続き。全ページの到達・ID重複・件数を検証した結果は `data/manifests/heritage_catalog.json`、原本別証跡は `data/manifests/heritage_catalog_records.zip`。写真と詳細ページは対象外。
- `data/archives/heritage_stories/` — 文化庁日本遺産の公式索引104ストーリーと実リンクを照合し、ストーリー詳細102件、基本情報103件、構成文化財一覧ページ103件（構成文化財ID延べ4,651、ユニーク4,651）。3種揃ったストーリー102件。個別権利等の確認待ち4件、検証・取得失敗0件。個別文化財詳細・民間施設などは未保存。画像・動画本体・添付資料なし。今回の構成文化財IDは全4,651件が既存の全国索引4,687件に一致しており、新規の一意ID数ではない。構成文化財ID数は全国の一意観光地数ではない。原本別証跡：`data/manifests/heritage_stories_records.zip`、出典台帳：`catalog/heritage_stories_sources.json`。
- `data/archives/culture_supplement/` — 農林水産省の郷土料理の都道府県別索引と公式一覧、文化庁の食文化関連一覧（各取得状況は `data/manifests/culture_supplement_records.zip`）。博物館の全国CSVと、画像を含む歴史的風致維持向上計画の認定都市一覧PDFは確認待ち。
- `data/archives/marine_round/` — 環境省の水浴場水質調査（2022–2026年）、水産庁の全国漁港一覧（2026年、2,768港）、国土交通省の離島振興対策実施地域一覧（2026年）・指定地域GIS（2017年、旧約款の商用可）・みなと一覧、東京湾・伊勢湾の藻場・干潟GIS。原典・利用条件・除外理由は `data/manifests/marine_round_records.zip`。漁港登録・GIS地物は一般の立入や利用、現在の航路を保証しない。
- `data/archives/marine_tourism/` — 国土交通省の旅客船・フェリー事業者・航路案内とみなとオアシスの公開索引、環境省の有明海・八代海GIS（同一SHAの配布物は重複保存しない）。出典は `data/manifests/marine_tourism_records.zip`。
- `data/archives/industry_round/` — 農林水産省GI登録一覧と全183登録番号の詳細（消除3件を含む）、農泊地域別一覧（8地域ブロック、666掲載行。沖縄は未取得）、国税庁の酒類GI指定一覧・生産基準、地域別酒蔵マップのHTML索引・一部法人番号／施設一覧、三重県・栃木県等の工芸・農業体験CSV。画像・地図PDF・ボトルラベル等は取得対象外。全国の酒蔵・観光施設数ではない。原本単位の証跡は `data/manifests/industry_round_records.zip`、未取得候補は `catalog/industry_round_sources.json` を参照。
- `data/archives/industry_supplement/`、`data/raw/regional/okinawa_crafts/` — 国交省のインフラツーリズム一覧（491掲載、都道府県タグ・タイトル・サブタイトルの組合せ482）と全国インフラ施設108掲載・全108詳細HTML、明治期公共土木施設292掲載、農水省の世界かんがい施設遺産60施設索引・水土里の足跡65リンク中64詳細、農村活性化事例、岡山県工芸品索引、沖縄県の工芸品GIS3原本・116地物（旧指定情報、主要生産地域の参考データ）。原本別証跡は `data/manifests/industry_supplement_records.zip`、権利確認待ち・取得不能・画像混在懸念の候補は `catalog/industry_supplement_sources.json` とマニフェストを参照。掲載件数・地物数は固有観光地数や現在の見学可能数ではない。
- `data/archives/local_experience/` — 農水省・地方農政局の農林漁業体験・食品工場見学索引（関東10都県228掲載）、林野庁の森林サービス産業60地域、水産庁の海業推進109地区・実証10地区・モデル12地区、六次産業化認定計画一覧223ページ（認定年月で始まる抽出テキスト行2,653。全認定件数との一致は未照合）、地方卸売市場44都道府県分・中央卸売市場一覧、自治体の直売所・地産地消・農業体験・工芸関連45原本。原本・利用条件証跡・SHA-256は `data/manifests/local_experience_records.zip`、候補は `catalog/local_experience_sources.json` と `catalog/local_experience_discovery.json`。画像・埋込図形混在5原本を含む権利確認待ちは未保存。掲載・計画・市場件数は観光地数や一般見学可能数ではない。
- `data/archives/historic_places/` — 文化庁の歴史の道百選114件、重要文化的景観74件、重伝建131地区一覧（既取得原本とSHA一致、原典番号102重複・101欠番を確認）。国総研の歴まち102都市詳細・歴史的風致913掲載・重点区域164掲載・建造物2,039掲載・整備事業2,224掲載、自治体の歴史街道・寺社・文化資産等10原本。観光庁多言語解説文DBは47都道府県検索131ページ（10,592掲載、重複URLを除く9,314詳細URL、茨城県は0件表示）、歴史関連等の詳細HTML92ページ（英語本文あり）。全件XLSM（9,418行）は画像9点・VBA混在につき未保存。原本別証跡は `data/manifests/historic_places_records.zip`、候補は `catalog/historic_places_sources.json` と `catalog/historic_places_discovery.json`。HTMLは元レスポンスのみ、参照画像・地図・PDF等は取得しない。史跡・建造物・解説文の掲載は固有観光地数、営業・見学可能数ではない。
- `data/archives/tagengo_details/batch-01/` — 観光庁の多言語解説文詳細HTML追加800原本。前回分を含む収集済み詳細URL892/9,314（索引上の一意URL）。索引に掲載がある都道府県のうち全URL取得済み：佐賀県、千葉県、埼玉県、大阪府、富山県、山形県、愛媛県、福井県、静岡県、高知県。全件XLSM・参照画像・添付資料は今回も未保存。英語本文の存在、出典URL、利用条件証跡、SHA-256、取得結果は `data/manifests/tagengo_detail_01_records.zip`、県別進捗は `data/manifests/tagengo_detail_01.json`。データは解説文であり、観光地数や現在の施設情報ではない。
- `data/archives/tagengo_details/batch-02/` — 観光庁の多言語解説文詳細HTML追加1,000原本。前回分を含む収集済み詳細URL1,892/9,314（索引上の一意URL）。索引に掲載がある都道府県のうち全URL取得済み：佐賀県、千葉県、埼玉県、大阪府、宮城県、富山県、山口県、山形県、山梨県、徳島県、愛媛県、福井県、福島県、群馬県、静岡県、香川県、高知県。全件XLSM・参照画像・添付資料は今回も未保存。英語本文の存在、出典URL、利用条件証跡、SHA-256、取得結果は `data/manifests/tagengo_detail_02_records.zip`、県別進捗は `data/manifests/tagengo_detail_02.json`。データは解説文であり、観光地数や現在の施設情報ではない。
- `data/archives/tagengo_details/batch-03/` — 観光庁の多言語解説文詳細HTML追加1,000原本。前回分を含む収集済み詳細URL2,892/9,314（索引上の一意URL）。索引に掲載がある都道府県のうち全URL取得済み：佐賀県、千葉県、和歌山県、埼玉県、大阪府、宮城県、富山県、山口県、山形県、山梨県、岡山県、徳島県、愛媛県、愛知県、石川県、神奈川県、福井県、福島県、群馬県、静岡県、香川県、高知県、鳥取県。全件XLSM・参照画像・添付資料は今回も未保存。英語本文の存在、出典URL、利用条件証跡、SHA-256、取得結果は `data/manifests/tagengo_detail_03_records.zip`、県別進捗は `data/manifests/tagengo_detail_03.json`。データは解説文であり、観光地数や現在の施設情報ではない。
- `data/archives/tagengo_details/batch-04/` — 観光庁の多言語解説文詳細HTML追加1,000原本。前回分を含む収集済み詳細URL3,892/9,314（索引上の一意URL）。索引に掲載がある都道府県のうち全URL取得済み：三重県、佐賀県、千葉県、和歌山県、埼玉県、大阪府、宮城県、富山県、山口県、山形県、山梨県、岡山県、島根県、徳島県、愛媛県、愛知県、栃木県、石川県、神奈川県、福井県、福岡県、福島県、群馬県、青森県、静岡県、香川県、高知県、鳥取県。全件XLSM・参照画像・添付資料は今回も未保存。英語本文の存在、出典URL、利用条件証跡、SHA-256、取得結果は `data/manifests/tagengo_detail_04_records.zip`、県別進捗は `data/manifests/tagengo_detail_04.json`。データは解説文であり、観光地数や現在の施設情報ではない。
- `data/archives/tagengo_details/batch-05/` — 観光庁の多言語解説文詳細HTML追加999原本（権利確認待ち1件は未保存、取得失敗0件）。全収集済み詳細URL4,891/9,314、未取得4,423件。全URL取得済みの非空都道府県：33。全件XLSM・参照画像・添付資料は未保存。原本別証跡：`data/manifests/tagengo_detail_05_records.zip`、県別進捗：`data/manifests/tagengo_detail_05.json`。
- `data/archives/tagengo_details/batch-06/` — 観光庁の多言語解説文詳細HTML追加1,000原本（権利確認待ち0件は未保存、取得失敗0件）。全収集済み詳細URL5,891/9,314、未取得3,423件。全URL取得済みの非空都道府県：36。全件XLSM・参照画像・添付資料は未保存。原本別証跡：`data/manifests/tagengo_detail_06_records.zip`、県別進捗：`data/manifests/tagengo_detail_06.json`。
- `data/archives/tagengo_details/batch-07/` — 観光庁の多言語解説文詳細HTML追加1,000原本（権利確認待ち0件、取得失敗0件）。全収集済み詳細URL6,891/9,314、未取得2,423件。全URL取得済みの非空都道府県：40。全件XLSM・参照画像・添付資料は未保存。原本別証跡：`data/manifests/tagengo_detail_07_records.zip`、県別進捗：`data/manifests/tagengo_detail_07.json`。
- `data/archives/tagengo_details/batch-08/` — 観光庁の多言語解説文詳細HTML追加997原本（権利確認待ち3件、取得失敗0件）。全収集済み詳細URL7,888/9,314、未取得1,426件。全URL取得済みの非空都道府県：41。全件XLSM・参照画像・添付資料は未保存。原本別証跡：`data/manifests/tagengo_detail_08_records.zip`、県別進捗：`data/manifests/tagengo_detail_08.json`。
- `data/archives/tagengo_details/batch-09/` — 観光庁の多言語解説文詳細HTML追加1,000原本（権利確認待ち0件、取得失敗0件）。全収集済み詳細URL8,888/9,314、未取得426件。全URL取得済みの非空都道府県：42。全件XLSM・参照画像・添付資料は未保存。原本別証跡：`data/manifests/tagengo_detail_09_records.zip`、県別進捗：`data/manifests/tagengo_detail_09.json`。
- `data/archives/tagengo_details/batch-10/` — 観光庁の多言語解説文詳細HTML追加422原本（京都府の通常未取得全422件、権利確認待ち新規0件、取得失敗0件）。全収集済み詳細URL9,310/9,314（99.96%）、通常未取得0件。過去の権利確認待ち4件のみ（東京都1、長野県2、長崎県1）。全URL取得済みの非空都道府県：43、茨城県は索引0件。現行索引の通常取得は完了したため、次回は他分野の収集を優先。全件XLSM・参照画像・添付資料は未保存。原本別証跡：`data/manifests/tagengo_detail_10_records.zip`、県別進捗：`data/manifests/tagengo_detail_10.json`。
- `data/archives/forest_tourism/` — 林野庁「日本美しの森 お薦め国有林」日英公式索引各94掲載、日英詳細各94ページ、ID対応94組、所在地欄あり188詳細、相互言語リンク188詳細、外部地図iframe参照187詳細。所在地・活動・施設・アクセス本文を含む公式HTMLを原本のまま保存。写真・PDF・外部地図・動画本体は未取得。索引の94掲載は当初の93選定箇所と別集計（屋久島の地区別掲載を含む）。原本別証跡：`data/manifests/forest_tourism_records.zip`、出典台帳：`catalog/forest_tourism_sources.json`。
- `data/archives/tourism_organizations/` — 観光庁の2026年12月15日現在の登録DMO一覧PDF（331掲載行、再掲16行、固有315法人）・候補DMO一覧PDF（18法人）。両PDFとも画像・添付ファイルなし。DMO形成・確立計画HTML索引には319PDFリンク（登録法人総数とは別集計）、認定観光圏11地域・公式サイト11リンク・整備計画PDF11リンク。個別PDF・外部サイトは権利等の確認待ち候補、原本未保存。原本別証跡：`data/manifests/tourism_organizations_records.zip`、出典台帳：`catalog/tourism_organizations_sources.json`。
- `data/archives/satoyama/` — 環境省の2015年選定「重要里地里山500」。47都道府県索引と地域索引、選定地詳細URL507件（索引名称500件、複数県掲載6名称、超過掲載7URL）を照合。詳細原典507URL、所在地欄507件、選定理由欄507件、保全活用状況欄507件。権利確認待ち0件、取得・検証失敗0件。画像・位置図・PDF・動画本体を未取得。選定地は生物多様性保全上の区域であり、一般公開や観光利用・立入の可否を保証しない。原本別証跡：`data/manifests/satoyama_records.zip`、候補台帳：`catalog/satoyama_sources.json`。
- `data/archives/agri_heritage/` — 農林水産省の世界農業遺産・日本農業遺産の概要ページ4件（新規原本3件、既存SHA一致1件）。地域詳細URL31件のうち0件保存。写真等の個別記載がある31件は確認待ち（第三者権利があるとの確定判断ではない）、PDF192候補は未取得。原本別証跡：`data/manifests/agri_heritage_records.zip`、候補台帳：`catalog/agri_heritage_sources.json`。
- `data/archives/gsi_landforms/` — 国土地理院「日本の典型地形」。47都道府県、地域別索引10ページの地形3,923固有ID、所在地・座標リンク各3,922件。分類別6ページも保存、第三者資料の出典記載がある分類1ページは確認待ち。地形IDはユニークな観光施設数ではない。原本別証跡：`data/manifests/gsi_landforms_records.zip`。
- `data/archives/disaster_lore/` — 国土地理院 全国自然災害伝承碑（2026-12-24版）。原本CSV・GeoJSONの2,523固有ID・座標の一致を検証。利用条件・立入制限欄も保存（写真再利用制限199件、立入制限6件）。写真本体未取得、一般公開を保証しない。原本別証跡：`data/manifests/disaster_lore_records.zip`。
- `data/archives/lighthouses/` — 海上保安庁の明治期灯台一覧64掲載、旧一覧64掲載、デザイン灯台一覧41掲載、灯台カード配布場所6地域161掲載（住所欄・QR設置場所欄あり）、明治期詳細2ページ。重複を含む掲載数であり、灯台カード画像やパノラマ本体は未取得。参観灯台一覧1ページは連絡先表記確認待ち。原本別証跡：`data/manifests/lighthouses_records.zip`。
- `data/archives/water_source_forests/` — 林野庁「水源の森百選」の索引100地点、詳細HTML100件、所在地・アクセス欄各100件、森林・水源・地域概況各100件、地図参照リンク100件。外部地図・写真・添付PDFは未取得。森林の面積ある区域の概略位置であり、観光施設数や現行立入可否を保証しない。原本別証跡：`data/manifests/water_source_forests_records.zip`。
- `data/archives/water_towns/` — 国土交通省「水の郷百選」の歴史的な認定地域索引107地域、詳細HTML107件。見どころ欄107件、祭り・イベント等の記載107件、特産品欄107件、アクセスの記載107件。権利等確認待ち0件、検証・取得失敗0件。旧市町村名・旧情報を含み、現行の施設や開催情報としては未検証。写真・添付資料・外部リンク先は未取得。原本別証跡：`data/manifests/water_towns_records.zip`。
- `catalog/traditional_crafts_candidates.json` — 経済産業省の全国伝統的工芸品指定品目一覧（2025-10-27時点の報道発表では244品目）。公式原典へのアクセスがHTTP 403のため取得停止。未保存候補であり累計には加算していない。
- `data/archives/kawamachi/` — 国土交通省「かわまちづくり」全国MAP索引9地域の一意詳細URL297件、保存済み詳細292件（座標値を抽出確認288件、アクセス欄292件）。詳細の確認待ち1件（携帯連絡先）、404は4件。別途、画像混在を理由に2025年報道発表1原本は除外。登録案内は303箇所表記、2026-08-07報道発表は314箇所（11件新規登録）であり、詳細索引297URLとは別集計。河川整備計画には予定段階も含む。写真・添付資料・外部地図未取得。証跡：`data/manifests/kawamachi_records.zip`。
- `data/archives/park_airport_gis/` — 国土数値情報の自然公園地域GIS（2015年版、CC BY 4.0、岡山県は非商用のため未取得）46都道府県原本。自然公園地域8,644、特別地域8,840、特別保護地区1,477、計18,961面地物。2021年版空港GIS（旧利用約款・商用可）原本も保存。空港区域108、空港標点97、ターミナル建物96地物。文字コード別収録の二重計上なし。指定区域・空港施設地物はユニーク観光地数、現行の指定・運用・立入可否ではない。原本のSHA-256及びSHP・DBF・SHX地物数一致を検証。証跡：`data/manifests/park_airport_gis_records.zip`。
- `catalog/park_roadstation_candidates.json` — 国土数値情報の都市公園・公共施設・文化施設・集客施設・道の駅・世界文化遺産・観光資源・地域資源は公式カタログの最新版が非商用表示のため保留。東北道の駅の宮城県索引はHTTP 503のため未取得。
- `data/archives/designated_nature/` — 環境省の世界自然遺産の日英索引（各5件）、ジオパーク48地域（ユネスコ世界ジオパーク11、国立公園重複29）、環境白書によるユネスコエコパーク10地域、エコツーリズム全体構想認定協議会31件・詳細31件、水鳥・湿地センター12件・詳細12件。文化庁の世界遺産一覧27件（文化22・自然5）、ラムサール条約湿地一覧54件は既取得原本とSHA一致のため再保存なし。写真の権利表記があるHTML3件、画像混在確認待ちPDF等114候補は未保存。原本別証跡：`data/manifests/designated_nature_records.zip`、候補台帳：`catalog/designated_nature_sources.json`。掲載・認定数は一意の観光地数ではない。
- `data/archives/national_park_tourism/` — 環境省の国立公園観光案内（日本語35・英語35公園概要、見どころ35公園の詳細項目1,164件、スライダーから直接参照される項目1,162件、参照のない項目2件。アクセス34公園、体験紹介34公園、モデルコース詳細URL48件）、かおり風景100選100件。掲載情報は固有観光施設数や最新の通行・営業可否を保証しない。瀬戸内海国立公園のアクセス案内は公式リンク404、日高山脈襟裳十勝の体験紹介は公式索引にリンクなし。フォトスポットは写真収集工程へ保留、音風景の画像混在PDFは未保存。モデルコースHTMLの単純な三角形ナビゲーションSVGのみ残置し、写真・地図・動画は取得対象外。原本別証跡は `data/manifests/national_park_tourism_records.zip`。
- `data/archives/tourism_routes/` — 国交省日本風景街道の日英ルートマスタ（149ルート、座標項目あり149、日英ID一致：True）、詳細JSON149件。ナショナルサイクルルート既存6ルートと2026年第3次指定6ルートの告知。環境省長距離自然歩道の全10路線索引、8地域HTMLで1,275コース掲載、北海道の23路線詳細で289計画・整備区間等の掲載。いずれも掲載件数であり現在の通行可能性・固有観光地数を保証しない。原本別証跡：`data/manifests/tourism_routes_records.zip`。写真用JSON、リンク画像・地図・動画は取得対象外。画像を内包する風景街道PDFは未保存。
- `data/archives/ibaraki_supplement/` — 茨城県の自治体公開原本13件（ひたちなか市の観光統計CSV4件、つくば市の観光施設・文化財等PDF9件）。日立市の観光施設一覧は既収集原本とのSHA-256一致を確認し再保存せず。神栖市指定文化財CSVは管理者欄の個人名を理由に公開保留。マニフェスト：`data/manifests/ibaraki_supplement_records.zip`。観光庁DBの茨城0件について全件XLSM（9,418データ行）も照合し、県欄の該当なし。`catalog/tagengo_ibaraki_audit.json` に記録。
- `data/raw/jta/` — 観光庁集計表の公式Excel原本
- `data/archives/regional/` — 地域別ZIPに梱包した公式原本（原本自体は変更なし）
- `data/manifests/` — 原典URL、提供者、ライセンス、取得日時、原本SHA-256、取得結果。地域別ZIP内のパスは `archive_member` を参照。
- `scripts/` — 収集・検証用ツール（原則Python標準ライブラリ。candidate_round系収集は lxml を使用）

公開原本は再配布可能と確認できた範囲に限定。その他の候補・取得失敗・追加確認対象も台帳に記録する。各データの出典、ライセンス、第三者権利・個別条件をマニフェストおよび提供元で確認すること。写真の原本・契約を必要とする原本はこの公開リポジトリに混在させない。

実行例:

```sh
python3 scripts/collect_bodik.py --out .
python3 scripts/collect_jta.py --out .
python3 scripts/collect_national.py --out .
python3 scripts/collect_kcloud.py --out .
python3 scripts/discover_municipal_cross.py --out .
python3 scripts/collect_municipal.py --out .
python3 scripts/collect_shirasagi.py --out .
python3 scripts/finalize_municipal_batch.py --out . --snapshots municipal,shirasagi
python3 scripts/collect_candidate_round.py --out .
python3 scripts/collect_east_mikawa.py --out .
python3 scripts/collect_hotel_reference.py --out .
python3 scripts/finalize_candidate_round.py --out .
python3 scripts/collect_nature_round.py
python3 scripts/collect_water_heritage.py
python3 scripts/collect_heritage_catalog.py
python3 scripts/collect_heritage_stories.py
python3 scripts/collect_culture_supplement.py
python3 scripts/collect_culture_supplement.py --apply-coverage
python3 scripts/collect_marine_round.py
python3 scripts/review_marine_round.py
python3 scripts/collect_marine_tourism.py
python3 scripts/collect_industry_round.py
python3 scripts/collect_industry_supplement.py
python3 scripts/collect_local_experience.py
python3 scripts/collect_historic_places.py
# 多言語解説文はbatch-10で現行索引の通常取得を完了。確認待ち4件は再取得しない。
# 索引を更新して新規URLが確認できた場合のみ未使用のバッチ番号で再開する。
python3 scripts/collect_forest_tourism.py
python3 scripts/collect_tourism_organizations.py
python3 scripts/collect_designated_nature.py
python3 scripts/collect_satoyama.py
python3 scripts/collect_agri_heritage.py
python3 scripts/collect_gsi_landforms.py
python3 scripts/collect_disaster_lore.py
python3 scripts/collect_lighthouses.py
python3 scripts/collect_water_sites.py --series forest
python3 scripts/collect_water_sites.py --series water
python3 scripts/collect_kawamachi.py
python3 scripts/collect_park_gis.py
python3 scripts/collect_national_park_tourism.py
python3 scripts/collect_tourism_routes.py
python3 scripts/collect_ibaraki_supplement.py
python3 scripts/append_dam_xlsx.py
python3 scripts/append_ksj_lake.py
python3 scripts/collect_japansearch.py --out .
python3 scripts/collect_regional.py --out .
python3 scripts/collect_regional_supplement.py --out .
```

GitHub Actionsとローカルの取得可否が異なる場合がある。原本を失わないようハッシュを確認し、取得済みデータを保持する。

行数はCSVのデータ行数であり、ユニーク観光地数ではない。英語化は草稿段階、サイト構築は後工程。原本からの正規化は上記の差分レイヤーを参照。

全国GISの地物数は`data/manifests/national.json`に別掲する。駅ジオメトリ・バス停地物は一意の物理施設数ではない。

ジャパンサーチの取得件数・APIレスポンスページ数はダウンロード原本数やCSV行数とは別集計。
