# テストケースと回帰検証

## 公開用サンプル

回帰テスト用SVGは`input/test/svg-to-pptx.svg`の1件だけを使用する。

- 単一SVG形式で、複数のパスアイコン、円・曲線、図形、コネクタ、日本語テキストを含む。
- 全面画像、不可視OCR、image、transform、禁止要素を含まない。
- `generated`入力検証に合格している。
- svg-to-pptx自身の処理フローを表すため、公開リポジトリで用途を説明できる。

旧サンプルとその構造JSON基準は削除済み。テストに必要な属性別の小さなSVGは、各ユニットテスト内で
一時ファイルとして生成し、公開サンプルへ混在させない。

## 比較正本

フォントプロファイルごとに、目視確認済みのPPTXそのものを比較正本としてGit管理する。

```text
tests/reference/<font-profile>/<case>/
├── <case>_native.pptx
├── <case>_mapping.json
├── <case>_native_qa_slide1.png
└── reference.json
```

現在の正本はWindowsのMeiryo UIプロファイル
`meiryo-ui-2-13481d4a393d/svg-to-pptx`。
PNGはPowerPointで正本PPTXを描画した目視比較用で、自動ピクセル比較には使わない。

## 自動回帰テスト

```sh
uv run python code/regression_test.py --with-unit-tests
```

Windowsでvenvランチャーがブロックされる環境:

```powershell
.\code\run.ps1 code\regression_test.py --with-unit-tests
```

回帰テストは次を確認する。

- `input/test/`の単一SVG・ペアSVGを検出し、`generated`入力契約、不完全・重複入力を検証する。
- 変換警告、エラー、入力・マッピング・PPTX間の文字欠落を失敗にする。
- 正本PPTXと今回生成したPPTXの`ppt/`配下XML・リレーションシップ・画像ハッシュを比較する。
- 正本と今回のマッピングJSONを比較する。
- ZIP日時と`docProps/`は比較対象外にする。
- フォント名・index・ファイルハッシュが異なる環境の正本を混同しない。
- 差分を`.artifacts/regression/<case>/snapshot.diff`へ出力する。

結果は`.artifacts/regression/report.json`、生成PPTX・JSON・ログ・比較用JSONはケース別フォルダに残る。
正本がないフォントプロファイルは失敗とし、無確認で正本を自動作成しない。

## 正本の更新

変換ロジックの意図した変更や新しいフォントプロファイルを採用するときだけ更新する。

1. 通常の回帰テストで差分を確認する。
2. `.artifacts/regression/<case>/`のPPTXをアプリで開き、下のQA項目を確認する。
3. Windows + PowerPointでは`qa_capture.py`でPNGを出力し、現在の正本PNGと見比べる。
4. 問題がない場合だけ次を実行する。

```sh
uv run python code/regression_test.py --case svg-to-pptx --update-references
```

`--update-references`はPPTXとマッピングJSONを置き換える。QA PNGと`reference.json`は自動更新しない。
新しいPPTXを実際に確認してからPNG・検証記録を更新すること。

## 視覚QAチェックリスト

- 元SVGの文字・図形・矢印・色・情報構造が欠落していない。
- テキストが編集可能で、画像やパスに置き換わっていない。
- 文字化け、文字欠け、意図しない改行、はみ出しがない。
- テキスト同士、罫線、カード境界に意図しない重なりがない。
- 英単語が途中で分割されていない。
- 図形とラベルの対応、中央揃え、余白が自然である。
- PPTXの図形・テキストを選択して編集できる。

## 現在の確認記録

2026-12-19、Windows + PowerPoint、Meiryo UIで
`svg-to-pptx_native.pptx`を生成し、PNG描画を目視確認した。

- generated検証: エラー・警告0件
- SVG構造: 208要素、text 39、path 20、circle 14、image 0、transform 0、禁止要素0
- PPTX生成: 警告なし
- 編集可能テキストとマッピング: 一致
- 視覚QA: アイコン、文字、矢印、円・曲線、色に欠け・はみ出し・意図しない重なりを認めず合格
- macOS実描画: 未検証。別フォントプロファイルの正本は、実機確認後に追加する
