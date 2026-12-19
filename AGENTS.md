# svg-to-pptx — Codex / Claude Codeプロジェクトガイド

SVGを編集可能なPowerPointの図形・コネクタ・テキストボックスに変換するPythonプロジェクト。
日本語で応答する。概要と操作方法は [README.md](README.md)、設計は
[docs/CONCEPT.md](docs/CONCEPT.md) / [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) を参照。

## 実行環境

- Python 3.12以上。依存管理には **uv** を使い、追加時は `uv add <package>` でロックも更新する。
- セットアップ: `uv sync --locked`。
- macOS / 通常のWindowsでは `uv run python ...` を使う。
- Windowsでvenvランチャーがアプリ制御ポリシーによりブロックされる場合のみ
  `code/run.ps1` を使う。これは元のWindows開発機の制約(ADR-020)であり全環境共通ではない。
- `pywin32`はWindowsだけにインストールする。PPTX生成にはPowerPointは不要。
- `qa_capture.py`の自動PNG出力には **Windows + PowerPoint** が必要。
- `code/config.yaml`のフォントはOS別に自動選択する。計測とPPTXに同じフォントを指定する。
  フォントを固定する場合は`font_file`・`font_file_index`・必要に応じて`default_name`を設定する。

## 構成

- `.agents/skills/svg-to-pptx/SKILL.md`: エージェント共通のプロジェクトスキル正本。
- `.claude/skills/svg-to-pptx/SKILL.md`: Claude Code用の検出入口。共通スキルを参照する。
- `code/svg_elements.py`: SVGパース。
- `code/validate_svg.py`: 生成SVGの入力契約検証(エラーと要確認の警告を区別)。
- `code/mapping.py`: テキストとコンテナ図形の対応付け。
- `code/concat_text.py`: 隣接するテキストの集約。
- `code/fit_text.py`: フォント選択、Pillowによる幅計測・折り返し・サイズ調整。
- `code/build_pptx.py`: パイプライン本体・CLI。
- `code/qa_capture.py`: Windows PowerPointによるPNG出力。
- `code/regression_test.py`: `input/test/`全件の変換・構造回帰テスト。
- `code/global_skill.py`: グローバルスキルのsetup/update/status。
- `code/global_skill_runner.py`: ローカルに置く起動プログラム。グローバルSKILL.mdから参照し、呼び出し元の入力・出力を扱う。
- `tests/reference/`: フォント別の目視確認済みPPTX・マッピング・QA PNG比較正本。
- `code/config.yaml`: フォント・レイアウト・マッピングの設定。
- `docs/`: 設計・判断記録・変更履歴・QA台帳。
- `input/test/`: Git追跡対象のサンプルSVG。直下にフラットに置く。
- `input/`直下: 利用者の入力。Git管理対象外。
- 入力SVGと同じフォルダ: 利用者向けのPPTX・マッピングJSON・QA PNG。添付物は`input/`で入出力する。
- `.artifacts/regression/`: 開発用回帰テストの再生成可能な成果物。Git管理対象外。

## 変換・検証

```sh
uv run python code/build_pptx.py --session svg-to-pptx \
  --no-text input/test/svg-to-pptx.svg \
  --text-only input/test/svg-to-pptx.svg
```

単一SVGは両引数に同じパスを渡す。ペア形式は`*_no_text.svg`と`*_text_only.svg`を指定する。
変換依頼ではプロジェクトスキルの手順と既知のSVG制約を参照する。
終了コードだけでなく、警告、マッピングJSON、PPTX内の編集可能なテキストを確認する。

SVGを新規生成・再生成する場合は`docs/SVG_PROMPT.md`に従い、
`uv run python code/validate_svg.py <svg> --json`で診断し、変換時にも
`--validation-profile generated`を指定する。エラーは入力修正・再生成で解消する。
自動検証だけで推奨プロンプトの全要件を満たすとは判断しない。新規生成では全面imageを使用せず、
写真・ロゴ・複雑なイラストは必要領域だけクロップする。CSSクラスやグラデーションに依存せず、属性を直接指定する。
画像からSVGを作る場合は、SVGをPNGにレンダリングし、実際に画像を開いて元画像と比較する。
問題があれば修正・再レンダリング・再検証する。SVGの検証とPPTXの視覚QAを区別する。
元画像の計算誤りは勝手に直さず、原値・矛盾・再計算結果・修正案を報告する。
明らかなレイアウト不備を補正した場合は補正箇所を記録する。
画像ごとにSVGファイル・確認用PNG・検証結果(要素/属性数、補正、数値矛盾、未検証項目と理由)を出力する。
SVGソースをチャットへ全文貼り付けず、ファイルとして渡す。原則Meiryo UIを使い、利用できない場合は使用書体と差異を報告する。
既存SVGは従来の変換を使い、生成規約を理由にtranslate等の対応範囲を狭めない。

Windows + PowerPointでは次も実行し、生成PNGを目視確認する。

```sh
uv run python code/qa_capture.py input/test/svg-to-pptx_native.pptx
```

macOSなど自動PNG出力が使えない環境では、PPTX生成・構造検証と視覚QAを区別する。
画像を確認していない結果を「視覚QA合格」にしない。

## 大きな変更時の回帰テスト

変換ロジックの変更・リファクタリング、レイアウト設定や依存関係の更新など、
出力に広く影響する変更の前後には次を実行する。

```sh
uv run python code/regression_test.py --with-unit-tests
```

`input/test/`のSVGはすべてテスト用入力として扱う。単一SVGとペア形式を自動検出する。
警告・文字欠落・正本PPTXとの差分・正本未登録は失敗とし、`.artifacts/regression/`のレポートと差分を確認する。
意図した変更の場合だけ生成PPTXを目視確認して`--update-references`で正本PPTXとJSONを更新する。
テストを通す目的で無条件に正本を上書きしない。詳細は`docs/TEST_CASES.md`を参照。
このコマンドは設計原則・入力検証・ランナー自身のテストも実行する。
テストのみの実行は`uv run python -m unittest discover -s tests -v`。
文字結合時はcontained・アンカー・サイズ・ウェイト・色を保つ。経験的な閾値は境界テストの合格だけで妥当とみなさず、
実データと描画結果で評価する。出典・採否・保留事項は`docs/UPSTREAM_DESIGN.md`を参照する。

## ドキュメント更新

グローバル利用の配置・更新方法は`docs/GLOBAL_SKILL.md`を参照。
コード・規約・起動プログラムの正本はローカルに置き、グローバルには絶対パスを埋め込んだSKILL.mdだけを配置する。
管理プログラムの検証は一時的なskillsフォルダで行い、ユーザーのグローバル配置先をテストで変更しない。

- `code/`の`.py` / `.yaml`を変更したら`docs/CHANGELOG.md`の`[Unreleased]`を更新する。
- モジュールの追加・責務・データフローを変更したら`docs/ARCHITECTURE.md`を更新する。
- サンプルSVGの追加・QA実施時は`docs/TEST_CASES.md`に環境と実際に確認した範囲を記録する。
- 重要な設計判断・トレードオフは`docs/DECISIONS.md`に連番のADRを追加する。
- 過去のWindows QA結果とADRは履歴として保持する。
