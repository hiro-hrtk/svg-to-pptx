# グローバルスキルのセットアップと更新

## 方式

`code/global_skill.py`で、ローカルのこのリポジトリを参照するCodexスキルを配置する。
プロジェクトのコード・プロンプト・仮想環境をグローバルへ複製しない。
グローバル側に置くのは次の3ファイルのみ。

```text
svg-to-pptx/
├── SKILL.md                 ローカルの正本への参照と起動手順
├── local-project.json       ローカルリポジトリの絶対パス・管理情報
└── scripts/run.py           標準ライブラリだけの起動プログラム
```

グローバルのスキル名は`svg-to-pptx`。別プロジェクトから`$svg-to-pptx`を呼び出して使う。
このリポジトリ内では同名のローカルスキルと両方が表示される場合がある。両方とも同じローカル規約を参照する。

## セットアップ

このリポジトリのルートで実行する。管理プログラム自体は標準ライブラリだけで動作する。
変換実行にはuvとローカル側のPython依存関係が必要。

```sh
# 配置内容だけ確認。書き込みは行わない
uv run python code/global_skill.py setup --dry-run

# グローバルへ配置
uv run python code/global_skill.py setup

# 参照先と入口の更新要否を確認
uv run python code/global_skill.py status
```

既定の配置先は`$CODEX_HOME/skills/svg-to-pptx`。
`CODEX_HOME`が未指定なら、このCodex環境で使用している`~/.codex/skills/svg-to-pptx`を使う。
配置結果はJSONで表示される。別の場所を使う場合は`--skills-dir`でskillsフォルダを指定する。

[Codexの公式ドキュメント](https://developers.openai.com/codex/skills/)に記載されている
ユーザー用の`~/.agents/skills`へ配置する場合も同じプログラムを使える。

```sh
uv run python code/global_skill.py setup --skills-dir ~/.agents/skills
uv run python code/global_skill.py status --skills-dir ~/.agents/skills
```

配置先を変更した場合、後続のupdate/statusにも同じ`--skills-dir`を指定する。
同じスキルを複数のグローバル配置先へ重複登録する必要はない。
スキルが表示されない場合はCodexを開き直す。

## 更新

```sh
uv run python code/global_skill.py update
uv run python code/global_skill.py status
```

- ローカルのコード・`docs/SVG_PROMPT.md`・ローカルSKILL.mdの変更は、実行時の参照でそのまま反映される。
  ファイルを編集するたびに再インストールする必要はない。
- updateはグローバルの入口・起動プログラム・参照情報を更新する。`git pull`や依存更新を自動実行するコマンドではない。
- リポジトリを移動した場合は、移動先のルートでupdateを実行する。
  別のチェックアウトを参照する場合は`update --project-root <絶対パス>`で切り替える。
- setupは同じ管理対象なら再実行可能。updateは未セットアップの配置先を作らない。
- 本プログラムが管理していない既存スキルや、リンクされた管理ファイルは上書きしない。
  管理対象外のファイルを削除せず、自分が配置した3ファイルだけを更新する。

## 別プロジェクトからの利用

実際の配置先はsetup/statusの`destination`を確認する。
以下は既定の`~/.codex/skills`へ配置したmacOS/Linuxの例。
Windowsは`python3`を`python`に読み替え、配置先のパスを使用する。

```sh
# 呼び出し元プロジェクトのフォルダで実行
python3 ~/.codex/skills/svg-to-pptx/scripts/run.py doctor

python3 ~/.codex/skills/svg-to-pptx/scripts/run.py build \
  --session example --no-text input/example.svg --text-only input/example.svg

python3 ~/.codex/skills/svg-to-pptx/scripts/run.py validate input/example.svg --json
```

- 入力の相対パスは呼び出し元フォルダから解釈する。空白や日本語を含むパスも引数として扱う。
- buildの既定出力は呼び出し元の`output/<session>/`。`--output-dir`で明示指定もできる。
- 依存関係は`uv run --project <ローカルリポジトリ> --locked`で読み込み、ローカルリポジトリの`.venv`を使う。
  呼び出し元の仮想環境へインストールしない。
- 新規生成SVGにはbuildに`--validation-profile generated`を付け、推奨プロンプトと画像確認も実施する。
- `qa <pptx>`はWindows + PowerPointのPNG出力を呼ぶ。`regression --with-unit-tests`はエンジン自身の開発検証を呼ぶ。
  regressionの対象と既定出力先はエンジン側であり、一般の変換利用では実行不要。
- 制御ポリシーでuvのvenvランチャーを実行できないWindowsでは、ローカル`AGENTS.md`のrun.ps1手順に従い、入出力を絶対パスで渡す。
- doctorは参照先・uvの存在を確認する。フォント・PowerPoint・SVGの実描画までの動作保証ではない。

## テスト

```sh
uv run python -m unittest discover -s tests -p test_global_skill.py -v
uv run python code/regression_test.py --with-unit-tests
```

一時的なskillsフォルダでsetup/update/statusと上書き防止・移動後の再登録を確認し、
別の呼び出し元フォルダから日本語・空白を含む相対パスのSVGを実際に変換して出力先を確認する。
テストはユーザーのグローバルスキル置き場に書き込まない。
