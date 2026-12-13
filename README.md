# svg-to-pptx

SVGの図を、編集可能なPowerPointの図形・コネクタ・テキストボックスに変換します。
[hiro-hrtk/svg-to-pptx](https://github.com/hiro-hrtk/svg-to-pptx)を元に、Codex向けのプロジェクト構成とmacOSでの変換に対応させています。

## セットアップ

Python環境・依存関係は[uv](https://docs.astral.sh/uv/)で管理します。

```sh
uv sync --locked
```

Python 3.12以上が必要です。既定のバージョンは`.python-version`で指定しています。
PPTXの生成にPowerPointは必要ありません。

## Codexで使う

このフォルダをCodexで開き、例えば次のように依頼します。

```text
$svg-to-pptx input/test/github-repo-flow.svg をPPTXに変換して
```

プロジェクトルールは[AGENTS.md](AGENTS.md)、変換スキルは
[.agents/skills/svg-to-pptx/SKILL.md](.agents/skills/svg-to-pptx/SKILL.md)です。
スキルが一覧に表示されない場合はプロジェクトを開き直してください。

## コマンドで変換

他のプロジェクトからも使う場合は[グローバルスキルのセットアップと更新](docs/GLOBAL_SKILL.md)を参照してください。
ローカルのコード・規約を参照する方式で、セットアップ・更新・状態確認を実行できます。

```sh
uv run python code/global_skill.py setup
uv run python code/global_skill.py update
uv run python code/global_skill.py status
```

以下は、このリポジトリで直接変換する場合のコマンドです。

```sh
uv run python code/build_pptx.py --session github-repo-flow \
  --no-text input/test/github-repo-flow.svg \
  --text-only input/test/github-repo-flow.svg
```

単一SVGは両方の引数に同じファイルを指定します。図形と文字が別々のSVGなら、それぞれを指定します。
自分のSVGは`input/`直下に置けます。`input/test/`以外の入力と`output/`はGit管理対象外です。

出力は次の2ファイルです。

- `output/github-repo-flow/github-repo-flow_native.pptx`
- `output/github-repo-flow/github-repo-flow_mapping.json`

## フォントと視覚確認

`code/config.yaml`の`font_file: auto`で、WindowsはMeiryo UI、macOSはHiragino Sans、
Linuxは所定の場所のNoto Sans CJKを探します。見つからない場合は日本語フォントをインストールし、
`font_file`と`font_file_index`を指定してください。`default_name: auto`は実際に計測するフォント名をPPTXにも設定します。
OSや閲覧アプリのフォント環境により、配置に差が出る場合があります。

Windows + PowerPointではPNGを自動出力できます。

```sh
uv run python code/qa_capture.py output/github-repo-flow/github-repo-flow_native.pptx
```

macOSのPNG自動出力には対応していません。生成PPTXをKeynoteやPowerPointで開き、
[QAチェックリスト](docs/TEST_CASES.md)に沿って確認してください。
Windowsで`uv run`がアプリ制御ポリシーにより使えない場合は、従来の`code/run.ps1`を使用できます(ADR-020)。

## 回帰テスト

大きな変更の前後には次のコマンドで`input/test/`のSVGを一括検証します。

```sh
uv run python code/regression_test.py --with-unit-tests
```

設計原則・入力検証のテストと、SVG全件の構造比較を実行します。
変換時の警告、文字欠落、図形の座標・色・書式、テキストの改行・サイズ、マッピングの変化を検出します。
結果は`output/regression/report.json`、差分は各ケースの`snapshot.diff`に保存されます。
失敗時は終了コード1を返します。生成PPTXも各ケースのフォルダに残ります。

現在の基準はこのMacのHiragino Sans用です。新しいSVGの追加や別フォントでの実行時は、
生成PPTXを確認して基準を登録します。意図した出力変更で基準を更新する手順も
[テスト手順](docs/TEST_CASES.md#自動回帰テスト)にまとめています。
この検証はPPTX内部構造の比較です。アプリでの表示や重なりを確認する視覚QAは別途必要です。

## SVGを生成する場合

LLMでSVGを作る際は[生成規約](docs/SVG_PROMPT.md)を使用します。
ユーザー提供の推奨プロンプト全文と、自動検証の対応範囲・実行環境についての補足を掲載しています。
元画像の文字・数値・色を確認し、表やグラフの寸法は読み取った数値から計算します。
生成SVGをPNGにレンダリングして実際に開き、修正・再検証した後にSVG・確認用PNG・検証報告を画像ごとに出力します。

```sh
uv run python code/validate_svg.py input/example.svg --json
uv run python code/build_pptx.py --session example \
  --no-text input/example.svg --text-only input/example.svg --validation-profile generated
```

不可視文字・非対応要素などのエラーは変換前に停止します。全面画像や1文字ずつの分割は
現行CLIでは警告ですが、新規生成では推奨プロンプトに従って修正・確認します。
CLIの成功だけでは視覚品質や数値整合性は保証されません。既存SVGは従来のコマンドで変換できます。

## 設計と制約

- [対応SVG要素・既知の制約](docs/CONCEPT.md)
- [モジュール構成](docs/ARCHITECTURE.md)
- [設計判断の記録](docs/DECISIONS.md)
- [変更履歴](docs/CHANGELOG.md)
- [クローン側の設計知識の採否と反映範囲](docs/UPSTREAM_DESIGN.md)

`transform`は`translate`のみ対応しています。`scale`・`rotate`・`matrix`、`use`・`symbol`・
`clipPath`・`mask`などは未対応で、元の見た目を完全には再現できません。
