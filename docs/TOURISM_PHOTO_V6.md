# HERMES — 実写写真第6バッチ tourism-photo-v6

2026-12-31。第5バッチの未目視確認129枚（115枚＋メタデータ保留14枚）を画像・メタデータで再確認。

- 権利関連フィールド14枚を実値まで確認。12枚は空欄又はカメラ既定値、2枚は個人名表記。前者のうち案内標識図版1枚を保留し、11枚採用。通常候補115枚から93枚採用。
- 25枚保留（第三者権利表記、人物、展示物、民間宿泊施設等）。前回の保留10枚、写真なし19件も引き続き保留。
- 今回104枚採用、23都道府県、27,884,234バイト。累計**592枚・40都道府県・142,922,719バイト・90.7%**。残り61件（国立公園由来54件＋原文解説7件）。
- PDL1.0のサイト既定を記録。第三者権利等の最終確認は未実施。個別撮影者は独立確認していない。観光サイト一般公開なし。

[写真と出典](../data/media/tourism-photo-v6/README.md)・[マニフェスト](../data/media/tourism-photo-v6/manifest.json)・[保留](../data/media/tourism-photo-v6/holds.json)・[探索記録](../data/media/tourism-photo-v6/discovery.json)。

## 再生成

```sh
python scripts/build_tourism_site_preview_v1.py --photos --out /tmp/hermes-photo-preview-v6
python scripts/test_tourism_site_preview_v1.py /tmp/hermes-photo-preview-v6
```

## 検証結果

653詳細ページ・654 HTML・592写真を生成。HTMLパーサー、原文・出典照合、検索・絞り込み・ページ送りのNode DOMスタブ検証に成功。全592画像のSHA-256、ページ側画像参照・出典・利用条件URLを照合。一般公開や実ブラウザ表示試験は未実施。
