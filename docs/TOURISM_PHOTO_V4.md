# HERMES — 実写写真第4バッチ tourism-photo-v4

2026-12-31。既存335写真・653英語ガイドを保持し、未取得318件のうち、複合名・別名・カテゴリ・関連する正式地名を優先して探索。

- 日本語Wikipediaの別名照合（122名称、バッチエラー0件）、Commonsカテゴリ名・ファイル一覧、80別名検索。Commons検索80件中41件はAPIエラーで未完了。検索エラーを結果なしと同一視しない。
- 58地点の写真候補について、原典メタデータ・作者・個別ライセンスを照合。52件のJPEG取得後にコンタクトシートを確認し、51件を採用、7件保留。
- 今回26都道府県、12,691,949バイト。種参考写真3枚は撮影地・群生地の一致が未確認または別地点であることを注記。複合地名・施設の外観・眺望・展示についても写っている範囲を注記。
- 大菩薩峠のパノラマはサムネイル取得に失敗したため原本JPEGを保存し、原本表示ラベルを区別する。他の素材はWikimedia提供縮小版。ローカル加工なし。
- 累計**386枚、40都道府県、87.6 MB、653ガイドの59.1%に写真付与**（種参考写真を含む）。未取得267ガイド。
- 第三者権利・現況は最終確認前。一般公開なし。

## 成果物

- [写真・クレジット](../data/media/tourism-photo-v4/README.md)
- [マニフェスト](../data/media/tourism-photo-v4/manifest.json)
- [保留](../data/media/tourism-photo-v4/holds.json)
- [探索履歴](../data/media/tourism-photo-v4/discovery.json)

## 再生成

```sh
python scripts/build_tourism_site_preview_v1.py --photos --out /tmp/hermes-photo-preview-v4
python scripts/test_tourism_site_preview_v1.py /tmp/hermes-photo-preview-v4
```

原本、初期候補20,751件、英語本文に変更なし。次回は未取得267件のうち取得容易な対象、公式オープン素材庫と、新規ガイドの制作を優先。

## 検証結果

生成処理成功（653詳細ページ、654 HTML、613草稿・40原文抜粋、写真386枚、noindex）。HTMLパーサー・Node DOMスタブによる検索、絞り込み、詳細リンクの検証成功。全386画像のSHA-256、ページ側画像参照・作者・ライセンスURL・範囲注記も照合済み。実ブラウザ表示試験は未実施。
