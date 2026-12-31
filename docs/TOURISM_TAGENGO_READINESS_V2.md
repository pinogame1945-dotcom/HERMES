# tourism-tagengo-readiness-v2

2026-12-31。前版の168候補（優先100）のうち未個別確認だった優先60件を追加確認。前版の判定・31抜粋候補は保持し、別レイヤーで累計を投影。

## 結果

- 今回60件の観光庁原典ページの英語表示を取得。保存原文の全行が空白のみ正規化した比較で一致し、制作年度の表示も一致した。自治体・施設運営者・公式観光案内等の外部情報で対象と選択した主題を照合。
- 53候補に各1段落の原文抜粋範囲を指定、7候補は個別保留。累計100件の優先候補を個別確認し、84抜粋候補・16個別保留、優先の未個別確認0件。残り68件は非優先の未個別確認。
- 累計原典ページ表示取得98件、全保存行一致95件、レンダリング表示の一部一致3件、未取得2件。生HTTP原本のバイト照合ではない。全記載事実・現況・第三者権利・現在の訪問可否まで確定したものではない。
- 京都・長崎の寺社、史跡、酒蔵等のうち、営業・見学・季節・料金・展示情報の変動や歴史の不一致／解釈の差を記録。施設が現在存在することと一般旅行者が訪問できることは別に扱う。
- 十輪寺の第三者訳者表示付き英訳詩、大原野神社・松本酒造の英訳詩歌、魚三楼の取材発言等の段落を手動除外。追加キーワード（translated by, adapted from 等）を全168件に適用し、5候補を補助確認台帳に記録。4候補に明示的な手動除外範囲。歴史上の翻案の説明は第三者権利の存在そのものを示すわけではなく、キーワードは確認の手掛かりに限定する。前版候補の選定範囲への新規キーワード重複なし。
- 観光庁の条件付き原文利用方針・制作事業表示・個別権利確認は前版から継承。利用条件と現況の最終ゲート全件未完了。新規公開0件、既存草稿613件、既存の原典保留3件、初期掲載20,751件・優先13,980件、住所、座標、写真は変更しない。

## 再生成

```sh
python3 scripts/build_tourism_tagengo_readiness_v2.py
python3 scripts/build_tourism_tagengo_readiness_v2.py --out /tmp/hermes-tagengo-readiness-v2
diff -r data/normalized/tourism-tagengo-readiness-v2 /tmp/hermes-tagengo-readiness-v2
```

入力は前版のハッシュ付き成果物と保存原文、`data/editorial/tourism-tagengo-readiness-v2/individual-review.tsv`、`passage-exclusions.tsv`。Web照合は当日の手動記録から再生成するため、再生成中のネット取得は行わない。本文は新たに保存せず、元のアーカイブのID・文字オフセット・SHA-256で抜粋を再現できる。

成果物：`guide-rights-currentness-queue-*.zip`、`verbatim-excerpt-candidates-*.zip`、`additional-passage-screen-*.zip`、`summary.json`。前版の31抜粋を変更せず継承する。
