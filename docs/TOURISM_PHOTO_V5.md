# HERMES — 実写写真第5バッチ tourism-photo-v5

2026-12-31。残267ガイドのうち国立公園由来260件について環境省の現行公式ページ33件と保存済み原典のスポットIDを照合。241候補のJPEGを取得した。

- 14候補に埋め込み権利関連メタデータを検出し保留。組織・施設の適合性、重複、画像の有無を選別。
- 112枚のコンタクトシート一次目視確認。第三者表記、人物、展示物、図版等10枚は除外。
- 102枚採用、23都道府県、27,403,406バイト。158件の国立公園ガイドは未採用で、未目視の候補も含む。
- 累計**488枚・40都道府県・115,038,485バイト・74.7%**。残り165件。
- 画像本体は取得元提供JPEGを無加工保存。利用条件は[環境省サイト規約](https://www.env.go.jp/nature/nationalparks/terms/)のPDL1.0のサイト既定を記録。画像内及び埋め込み権利情報を一次確認したが、第三者の権利に例外がある。出典は環境省、個別撮影者の確定ではない。テーマ写真の正確な撮影地点は独立検証していない。一般公開は実施しない。

[写真と出典](../data/media/tourism-photo-v5/README.md)・[マニフェスト](../data/media/tourism-photo-v5/manifest.json)・[保留](../data/media/tourism-photo-v5/holds.json)・[探索記録](../data/media/tourism-photo-v5/discovery.json)。

## 再生成

```sh
python scripts/build_tourism_site_preview_v1.py --photos --out /tmp/hermes-photo-preview-v5
python scripts/test_tourism_site_preview_v1.py /tmp/hermes-photo-preview-v5
```

## 検証結果

653詳細ページ・654 HTML・488写真を生成。HTMLパーサー、原文・出典照合、検索・絞り込み・ページ送りのNode DOMスタブ検証に成功。全488画像のSHA-256とHTML画像参照・出典・利用条件URLを照合。実ブラウザ表示試験・一般公開前の最終権利確認は未実施。
