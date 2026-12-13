---
name: svg-to-pptx
description: >
  このプロジェクトのSVGを編集可能なPowerPointの図形・コネクタ・テキストに変換する。
  「SVGをPPTXに変換して」「このSVGをスライドにして」など、input/内や指定されたSVGの変換と結果確認に使う。
---

# SVG → PPTX

プロジェクトルートの`AGENTS.md`と`README.md`に従う。
固定のユーザー名・絶対パスは使わず、このスキルを含むGitリポジトリのルートで実行する。
以下の`code/`・`input/`・`docs/`・`output/`はすべてルート相対。

## 入力とセッション

- ユーザーが指定したSVGを使う。指定がなければ`rg --files --no-ignore input -g '*.svg'`で候補を調べる。
  対象が複数あり文脈で決まらないときに確認する。
- 同じディレクトリに`<base>_no_text.svg`と`<base>_text_only.svg`が揃っていればペアとして使う。
  単一SVGは両引数に同じパスを渡す。
- セッション名はSVGの拡張子と`_no_text` / `_text_only`を除いた名前を基本とする。
  パス区切りや`..`を含めず、明示された出力名は尊重する。
- 入力の未対応機能は[docs/CONCEPT.md](../../../docs/CONCEPT.md)の「既知の制約」で確認する。
  `scale` / `rotate` / `matrix`、`use` / `symbol`、`clipPath` / `mask`、`filter`などは再現できない。
  検出したら出力の制約として報告し、ユーザーが変換を依頼していれば変換を進める。

## 変換

依存関係が未同期なら`uv sync --locked`を実行する。

新規生成・再生成するSVGは[docs/SVG_PROMPT.md](../../../docs/SVG_PROMPT.md)を規約の正本とする。
生成後に`uv run python code/validate_svg.py <svg> --json`で診断し、下の変換コマンドにも
`--validation-profile generated`を追加する。ペアは両ファイルを検証器へ渡す。
エラーは入力修正・再生成で解消する。全面画像・文字分割の警告は写真等の正当な用途か確認する。
静的検証の合格を視覚QA合格として扱わない。
ユーザーから渡された既存SVGには従来の変換を使用し、生成規約を理由にtranslate等の対応範囲を狭めない。

```sh
uv run python code/build_pptx.py --session <session> \
  --no-text <no_text_or_single.svg> --text-only <text_only_or_single.svg>
```

Windowsでvenvランチャーがアプリ制御ポリシーによりブロックされる場合だけ、
`uv run python`の代わりに`.\code\run.ps1`を使う(ADR-020)。

生成物:

- `output/<session>/<session>_native.pptx`
- `output/<session>/<session>_mapping.json`

警告を読み、JSONにテキストが記録されていることと、PPTX内に編集可能な図形・文字があることを確認する。
変換処理は一部要素の配置に失敗しても警告だけで終了するため、終了コードのみで成功としない。
フォントは`code/config.yaml`でOS別に自動選択される。明示指定で失敗したら設定と実在するフォントを確認する。

## QA

Windows + PowerPointが利用できる場合:

```sh
uv run python code/qa_capture.py output/<session>/<session>_native.pptx
```

生成された`<session>_native_qa_slide1.png`を画像表示ツールで開き、
[docs/TEST_CASES.md](../../../docs/TEST_CASES.md)のチェックリストに沿って目視確認する。
特に文字のはみ出し、英単語途中の改行、誤ったテキスト結合、アイコン下ラベル、
浮遊ラベルの白背景、図形の色、グループの移動・色継承を確認する。

macOS / Linuxでは自動PNG出力を実行しない。PPTXとJSONの構造を確認し、
視覚QAが未実施であることを明示する。ユーザーがアプリでの確認を依頼した場合は利用可能な手段で開く。
視覚確認していない出力を視覚QA合格として記録しない。

問題があればマッピングJSONの`block_id` / `shape_id`を調べ、設計書とADRを参照して原因を絞る。
コード修正が必要な場合は該当モジュールを修正し、同じ入力で再変換して検証する。

## 報告と記録

生成PPTX・JSON・実際に生成したQA PNGのパス、検証した範囲、見つかった問題を報告する。
コードを修正した場合やQAを実施した場合は、`AGENTS.md`のルールに従って変更履歴・QA台帳・設計文書を更新する。
変換ロジックや設定を広く変更した場合は`uv run python code/regression_test.py --with-unit-tests`を実行する。
閾値やモジュール構成の変更は[docs/UPSTREAM_DESIGN.md](../../../docs/UPSTREAM_DESIGN.md)と既存ADRの背景を確認して判断する。
