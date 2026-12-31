# HERMES — 実写写真第3バッチ tourism-photo-v3

2026-12-31。前版の193件を維持し、未取得460件の英語ガイドを追加探索。

- 全460件の日本語名でCommons直接検索、必要に応じ英語名検索。検索エラー0件。
- 全460件の別途カテゴリ名一致探索、32カテゴリのファイル一覧探索、以前のWikipedia記事70行の本文画像探索を実施。
- 150地点に候補を選定、148画像を取得。6件は対象不一致または利用条件上の再確認のため除外し、142件を採用。選定したうち未解決8地点、保留ファイル試行13件（代替画像が採用された試行を含む）。
- 今回36都道府県、30,333,835バイト。種の参考写真3枚は撮影地点未確認を明示。
- 累計335枚、39都道府県、74,943,130バイト。653ガイドの51.3%に写真を付与（参考写真を含む）。残り318ガイド。
- 取得画像はWikimedia Commons提供の縮小画像。CC BY/CC BY-SA/CC0/作者のPD宣言を原典APIから確認し、個別作者・ライセンス・出典・SHA-256を保存。第三者権利の最終確認は別工程。生成画像なし。
- 画像の対象は原典記述・カテゴリとコンタクトシートで一次照合。展望・施設内展示・植物参考画像には内容注記。一般公開なし。

## 成果物

- [写真本体・クレジット](../data/media/tourism-photo-v3/README.md)
- [マニフェスト](../data/media/tourism-photo-v3/manifest.json)
- [保留](../data/media/tourism-photo-v3/holds.json)
- [探索履歴](../data/media/tourism-photo-v3/discovery.json)

## 再生成

```sh
python scripts/build_tourism_site_preview_v1.py --photos --out /tmp/hermes-photo-preview-v3
python scripts/test_tourism_site_preview_v1.py /tmp/hermes-photo-preview-v3
```

653詳細ページ、654 HTML、noindex、613草稿・40原文抜粋、検索・絞り込みを検証。
335画像の実ファイル・SHA-256・作者・原典/ライセンス/範囲注記も検証済み。
実ブラウザ表示は未試験。原本、初期候補20,751件、英語本文に変更なし。

次回は未取得318ガイドの別名・地理条件・公式オープン素材庫を優先する。
