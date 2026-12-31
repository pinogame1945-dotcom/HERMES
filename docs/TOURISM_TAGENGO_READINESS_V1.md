# tourism-tagengo-readiness-v1

2026-12-31。tourism-tagengo-review-v3 で単一支持・既存草稿／保留なしとして送られた168件（優先100）を対象にする。新しいサイト公開用原文ではなく、権利・現況確認の準備差分。

## 利用条件

観光庁の[利用規約](https://www.mlit.go.jp/tagengo-db/sitepolicy.html)と[解説文の注意事項](https://www.mlit.go.jp/tagengo-db/attention.html)を再確認。条件を守る限り、原文の全部または一部を一字一句変更せず商用利用でき、通知も不要。出典と指定された制作事業表示を必須とする。第三者の権利はなお個別確認が必要。原文の想定媒体は変更・加工の包括許可ではない。客観的な事実変更を除く改変の例外には事前協議、別言語への翻訳には通知が必要。本版では変更・翻訳しない。FY2024表記とその他の指定表記を保存。公開時には最新規約と適用表記を再確認する。

## 判定・成果物

- 全168件：原典アーカイブ、登録SHA-256、本文SHA-256、年度・媒体、出典・制作表示、キーワード確認箇所、先行レビュー対応を検証。キーワードは確認の手掛かりであり、未検出を権利・鮮度確認と見なさない。
- 優先40件：観光庁の個別ページの英語表示と保存原文を空白正規化した行単位で照合し、自治体・運営者・公式観光案内の情報で対象と選択した主題を確認。表示取得38件（保存全行一致35、表示上で一部の行のみ一致3）、未取得2件。スクレイピングで取得したHTTP原本のバイト一致ではなく、検索サービスのレンダリング表示を用いた照合。取得不能は削除と断定しない。公式情報の全主張を検証したものではない。
- 31件は原文の候補段落を1件ずつ選定。タイトル・他文脈・変動しやすい料金、営業、予約、安全性の段落を回避し、個別の現況確認の留意点を記録。9件は個別保留。未個別確認128件（優先60・その他68）。
- 原文本文は重複保存せず、既存アーカイブ内ID、UTF-8 SHA-256、Python文字列の0始まり・終点除外オフセット、1始まり行番号、抜粋SHA-256を保存する。行境界の改行のみ範囲外。本文を抽出する場合は元本文と抜粋の両ハッシュを照合する。抜粋の候補指定は公開承認ではない。
- 公開前に全選定文の事実、現在の訪問可能性、個別第三者権利、表示・出典、Web上の文脈と原文の無改変を再確認する。住所、座標、写真、既存草稿613件・保留3件を変更しない。

入力：`data/editorial/tourism-tagengo-readiness-v1/individual-review.tsv`（手動確認記録）、`policy-review.json`（規約確認）。外部Web照合は当日の手動記録であり、再生成時にネットワーク再取得は行わない。

出力：`data/normalized/tourism-tagengo-readiness-v1/` の `guide-rights-currentness-queue-*.zip`、`verbatim-excerpt-candidates-*.zip`、`summary.json`。依存入力のハッシュと成果物の件数・ハッシュを収録。

## 再生成

```sh
python3 scripts/build_tourism_tagengo_readiness_v1.py
python3 scripts/build_tourism_tagengo_readiness_v1.py --out /tmp/hermes-tagengo-readiness-v1
diff -r data/normalized/tourism-tagengo-readiness-v1 /tmp/hermes-tagengo-readiness-v1
```
