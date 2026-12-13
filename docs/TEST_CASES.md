# テストケース台帳 — svg-to-pptx

## テストSVG一覧

| テストSVG | 種別 | 特徴 | ステータス |
|------------|------|------|-----------|
| テストSVG A | 単一SVG | rect/circle/ellipse/line/polyline/polygon/path(ベジエ・楕円弧)/text混在。アイコン多数、密集レイアウトのインフォグラフィック | ✅ 検証済み |
| テストSVG B | 単一SVG | CSSクラスでスタイル定義(font-size/weight/fill)、`<marker>`によるSVG標準矢じり、base64埋め込み`<image>`(アイコン)16個、tspan不使用(複数行はconcatで再構成)のアーキテクチャ図 | ✅ 検証済み |
| テストSVG C | 単一SVG(`github-repo-flow.svg`) | `<style>`にCSS型セレクタ(`text{...}`)、`<g transform="translate(...)" fill="...">`によるアイコン(fill継承)、角丸ヘッダーを`<path>`で描画するフローチャート図 | ✅ 検証済み |
| テキスト属性 | 単一SVG(`text-attributes.svg`) | 包含/近傍ラベル、同サイズの通常/太字/赤字、塗りなしpath、矢じり | 構造検証済み / 視覚QA未実施 |

> `input/test/` はgit追跡対象(`.gitignore`で`input/*`を除外しつつ`!input/test/`で復活させている)。
> 社内向けの具体的な内容を含むSVGを追加する場合は、都度リポジトリに含めてよいか確認すること。

## 自動回帰テスト

`input/test/`直下のSVGをすべてテスト用入力とする。現在Gitにある実ファイルは
`github-repo-flow.svg`と`text-attributes.svg`の2件。テストSVG A/Bの記録は過去のQA履歴であり、実ファイルは含まれていない。

大きな変更(変換ロジック、リファクタリング、レイアウト設定、依存関係など)の前後に実行する。

```sh
uv run python code/regression_test.py --with-unit-tests
```

- 単一SVGと`*_no_text.svg` / `*_text_only.svg`のペアを自動検出し、ペアは1ケースとして実行する。
- 入力なし・不完全なペア・セッション名重複・指定ケースなしを失敗にする。
- `--with-unit-tests`で原則別・生成入力検証・ランナー自身のテストも実行する。
  `output/regression/unit-tests.log`とレポートの`unit_tests`で結果を確認する。省略時は従来の構造比較のみ。
- 変換エラーだけでなく警告も失敗にする。
- 元SVGのテキスト、マッピングJSON、PPTX内の編集可能テキストの一致を検証する。
- `ppt/`配下のXML・リレーションシップ・画像データとマッピングを保存済みの基準と比較する。
  図形・矢じり・位置・サイズ・色・線・書式・改行・フォント・所属の変化を検出する。
- ZIPのタイムスタンプと`docProps/`は比較しない。
- 異なるOSやフォントバージョンの字幅を混同しないよう、フォント名・index・ファイルハッシュごとに基準を分ける。
  基準なしを自動的に合格させず、未登録として失敗にする。

### 結果の確認

- `output/regression/report.json`: 全ケースの成否・エラー・実行環境。失敗があれば終了コード1。
- `output/regression/<case>/conversion.log`: 変換ログ。
- `output/regression/<case>/<case>_native.pptx`: 今回の生成物。
- `output/regression/<case>/<case>_mapping.json`: 今回のマッピング。
- `output/regression/<case>/actual.json`: 今回の構造スナップショット(入力検証に合格した場合)。
- `output/regression/<case>/snapshot.diff`: 基準との差分があった場合の詳細。

### 基準の追加・意図した変更の反映

初回基準は2026-12-13にmacOS・Hiragino Sansで生成し、テキスト保持と構造の一致を確認したもの。
視覚QA合格を表すものではない。基準は`tests/baselines/<font-profile>/<case>.json`にGit管理する。

1. 通常の回帰テストを実行し、失敗理由と差分、生成PPTXを確認する。
2. 不具合なら修正する。新しい入力・別フォント・意図した出力変更なら、確認したケースの基準を更新する。
3. 通常の回帰テストを再実行し、SVG・基準JSON・必要な設計書を一緒にレビューする。

```sh
# 1件だけ変換・比較
uv run python code/regression_test.py --case github-repo-flow

# 確認済みの1件だけ基準を登録・更新
uv run python code/regression_test.py --case github-repo-flow --update-baselines

# 全件が意図した出力であると確認できた場合だけ一括更新
uv run python code/regression_test.py --update-baselines
```

入力SVGのハッシュも比較するので、テストSVGを編集した場合も基準更新が必要になる。
削除したテストSVGに対応する基準JSONは手動で削除する。
基準更新時も変換警告や文字欠落は失敗になり、そのケースの基準は上書きしない。
`--baseline-dir` / `--output-dir`で一時的な比較先・出力先も指定できる。

テストランナーを変更した場合は次も実行する。実際の生成PPTXの図形移動・テキスト削除、
警告・基準欠落を意図的に発生させ、失敗が検出されることを確認する。

```sh
uv run python -m unittest discover -s tests -v
```

この自動検証ではPNG比較・視覚QAを実施しない。表示の確認には以下のチェックリストを使う。

## 設計原則と生成入力のテスト

`tests/test_global_skill.py`は一時的なskillsフォルダでセットアップ・再実行・更新・状態確認・dry-run、
管理対象外の上書き防止、ローカルの移動後の再登録、ローカル規約の即時反映を検証する。
実際に配置したランナーを別プロジェクトのフォルダから実行し、日本語と空白を含む相対入力を変換して
呼び出し元へPPTXが出ることも確認する。ユーザーのグローバル設定には書き込まない。

`tests/test_text_semantics.py`は座標・アンカー、ADR-009/015の限定補正、包含/近傍/独立、
結合時のcontained・ウェイト・色、通常の同書式結合、60px/120px/背景90%の境界、
英単語/CJKの折り返し、太字幅の保守性、明示的な塗り解除とopacity=0を検証する。
新しいサンプルでは実際のPPTXから包含状態と通常/太字/赤字の保持も確認する。

`tests/test_svg_validation.py`は直接属性・inline style・対応CSS・祖先を通じた不可視文字、
全面画像との組み合わせ、非対応要素・効果・transform、未対応の色/CSS省略記法、tspanの個別配置・書式、
XML・数値・画像・ペア座標系を検証する。拒否時に出力が新規作成されないこと、
正当な写真と可視文字は警告にとどまること、既存translate入力が従来経路で変換できることも確認する。
不正な入力はテスト内の一時ファイルとし、全件変換する`input/test/`へは置かない。

境界テストの合格は、その閾値が全実データで最適であることを証明しない。
太字1.12・近傍60px・画像120px・面積閾値は変更せず、書体・縮尺・実描画による校正は未実施として残す。

## 検証観点チェックリスト

各テストSVGを `build_pptx.py` で変換後、`qa_capture.py` でPNG出力して以下を確認する。

### テキスト配置
- [ ] タイトルがボックスと重複していないか
- [ ] テキストが所属ボックスの内側に収まっているか
- [ ] `anchor='middle'` のテキストが中央揃えになっているか
- [ ] `anchor='end'` のテキストが右揃えになっているか
- [ ] 浮遊テキスト(矢印ラベル等)が正しい位置に出ているか
- [ ] 太字ヘッダーが折り返されてもコンテナからはみ出していないか(ADR-008/009)
- [ ] 英単語混じりのラベルが単語の途中で改行されていないか(ADR-013)
- [ ] アイコン画像・アイコン形状下のラベルが幅に引きずられて不必要に折り返されていないか(ADR-012/014)
- [ ] 小さいコンテナ内の`anchor='middle'`テキストがコンテナ幅いっぱいに中央揃えされているか(ADR-015)
- [ ] `anchor='start'`のキャプションがアイコン等の他要素と重なっていないか(ADR-015のスコープ確認)
- [ ] 同一ボックス内でフォントサイズの異なるテキスト同士が誤って結合されていないか(ADR-016)

### テキストconcat
- [ ] 同一ボックス内の複数行テキストがまとめられているか
- [ ] 無関係な矢印ラベルが結合されていないか
- [ ] 横に離れたテキスト同士が誤って結合されていないか

### 図形変換
- [ ] `<rect>` が角丸/通常矩形として正しく配置されているか
- [ ] `<circle>`/`<ellipse>` がOvalとして正しく配置されているか
- [ ] `<line>` がコネクタとして出力されているか
- [ ] `<polyline>`/`<polygon>`/`<path>` がFreeformとして出力されているか
- [ ] 開いた(塗りなしの)path/polylineがデフォルトの青塗りで残っていないか(ADR-011再発防止)
- [ ] 色・線幅・破線・opacityが元SVGと一致しているか
- [ ] `<g transform="translate(...)">` 内の図形が正しい位置に描画されているか(ADR-018)
- [ ] `<g fill="...">` のように親でまとめて指定された図形が、色が付かず消えていないか(ADR-018)

### 浮遊テキスト背景
- [ ] 矢印線上の浮遊テキストに白背景が敷かれているか
- [ ] 孤立したタイトル・キャプションに不要な白背景がついていないか(ADR-010再発防止)
- [ ] ボックス内のテキストに不要な白背景がついていないか

### フォントフィット
- [ ] テキストがボックスからはみ出していないか
- [ ] フォントサイズが極端に小さくなっているボックスがないか(`min_size_pt=8`未満)

---

## QA手順

macOS / 通常のWindowsでの生成:

```sh
uv run python code/build_pptx.py --session <session_name> \
    --no-text input/test/<svg> --text-only input/test/<svg>
```

Windows + PowerPointでは`uv run python code/qa_capture.py <pptx>`でPNGを出力する。
macOS / LinuxではPPTX・マッピングJSONの構造を確認し、視覚QAは別途アプリで行う。
PNGの目視確認を実施していない場合は視覚QA合格として扱わない。

Windowsのアプリ制御ポリシーで`uv run`がブロックされる場合のみ、次の従来の手順を使う。

```powershell
# 1. PPTX生成
.\code\run.ps1 code\build_pptx.py --session <session_name> `
    --no-text input\test\<svg> --text-only input\test\<svg>

# 2. PNG出力(要 PowerPoint インストール)
.\code\run.ps1 code\qa_capture.py output\<session_name>\<file>.pptx

# 3. 目視確認
#    output/<session_name>/<file>_qa_slide1.png
#    output/<session_name>/<file>_mapping.json (マッピング確認)
```

---

## 過去のQA結果ログ

| 日付 | セッション名 | テストSVG | 結果 | 備考 |
|------|-------------|-----|------|------|
| 2026-12-13 | global-skill | `text-attributes.svg` | 別プロジェクトからの実変換Pass / 視覚QA未実施 | 一時スキル配置先と別の呼び出し元を使用。ローカルの依存関係、相対入力、呼び出し元の出力、編集可能な文字を確認。配置・更新・移動後再登録を含む12テストを実施 |
| 2026-12-13 | design-return | 全2SVG | 構造回帰Pass / 視覚QA未実施 | 既存github-repo-flowの基準は更新せず一致。text-attributesは包含/近傍と通常/太字/赤字のPPTX保持を独立した期待値で確認して新規基準を登録。原則別・入力検証・ランナーのテストも実施。閾値校正・実描画は未実施 |
| 2026-12-13 | regression | `github-repo-flow.svg` | 自動構造回帰Pass / 視覚QA未実施 | macOS・Hiragino Sans。`input/test/`全1ケースの再変換・全テキスト保持・PPTX内部構造/マッピングの基準一致を確認。ランナーの検出テストで位置変更・文字削除・警告・基準未登録が失敗となり、基準が保護されることを確認 |
| 2026-12-13 | codex-setup | `github-repo-flow.svg` | 構造検証Pass / 視覚QA未実施 | macOS・Python 3.12.14・Hiragino Sansで変換。警告なし。1スライド、図形64件とテキストブロック50件(元text要素61件)の計114オブジェクトを確認。入力全テキストとJSON・PPTX内の編集可能テキストが一致。Windows COM非対応のためPNG出力・視覚QAは未実施 |
| 2026-09-13 | (テストSVG A) | テストSVG A | ✅ Pass | スキル・パイプライン再構築後の初回テスト。ADR-007〜011のバグを発見・修正して合格。既知の軽微な制約(密集領域でのアイコン/ラベル近接、最下部キャプションの余白不足、装飾的な箇条書きの行間のわずかな重なり)は docs/CONCEPT.md の「既知の制約」に記載 |
| 2026-09-13 | (テストSVG B) | テストSVG B | ✅ Pass | CSSクラス・SVG標準marker(矢じり)・base64画像への対応を新規実装。ADR-012(小さいimageをコンテナ候補から除外)・ADR-013(トークン単位の折り返し)のバグを発見・修正して合格。既知の限界: アイコン画像に文言が既に焼き込まれておりかつ同じラベルの`<text>`も別途重ねられている箇所で表示が二重になる(入力SVG側の重複、docs/CONCEPT.md参照) |
| 2026-09-18 | (テストSVG C) | テストSVG C | ✅ Pass | CSS型セレクタ・`<g>`のtransform(translate)/fill継承・pathヘッダーへの対応を新規実装。ADR-014〜019のバグを発見・修正して合格。開発機のアプリケーション制御ポリシーでvenvランチャーがブロックされる問題が判明し、`code/run.ps1`(ADR-020)を追加して対処 |
