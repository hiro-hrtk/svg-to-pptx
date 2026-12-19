# グローバルスキルのセットアップと更新

## 方式

`code/global_skill.py`で、ローカルのこのリポジトリを参照するエージェントスキルを配置する。
コード・プロンプト・設定・仮想環境・ランナーはすべてローカルに保持し、グローバル側には
次の1ファイルだけを置く。

```text
svg-to-pptx/
└── SKILL.md    ローカルリポジトリの絶対パス・参照先・起動手順
```

シンボリックリンク、`local-project.json`、ランナーのコピーは使用しない。
グローバルのスキル名は`svg-to-pptx`。別プロジェクトから`$svg-to-pptx`を呼び出して使う。

## セットアップ

このリポジトリのルートで実行する。変換実行にはuvとローカル側のPython依存関係が必要。

```sh
# 配置内容だけ確認。書き込みは行わない
uv run python code/global_skill.py setup --dry-run

# グローバルへSKILL.mdだけを配置
uv run python code/global_skill.py setup

# 参照先と更新要否を確認
uv run python code/global_skill.py status
```

既定の配置先は`$CODEX_HOME/skills/svg-to-pptx`。
`CODEX_HOME`が未指定なら`~/.codex/skills/svg-to-pptx`を使う。
別の場所には`--skills-dir`でskillsフォルダを指定する。

```sh
# Codex共通のagents配置
uv run python code/global_skill.py setup --skills-dir ~/.agents/skills

# Claude Codeの個人スキル配置
uv run python code/global_skill.py setup --skills-dir ~/.claude/skills
```

プロジェクト内だけで使う場合は、リポジトリ同梱の`.agents/skills/`または`.claude/skills/`が
自動検出されるため、グローバル登録は不要。

## 更新と移動

```sh
uv run python code/global_skill.py update
uv run python code/global_skill.py status
```

- ローカルのコード・規約・プロンプト・ランナーの変更は直接参照されるため、再配置は不要。
- updateはローカルリポジトリを移動したときや、別のチェックアウトへ切り替えるときに使う。
- 別の配置先を使った場合、update/statusにも同じ`--skills-dir`を指定する。
- `git pull`や依存更新は自動実行しない。
- 管理マーカーのない既存スキルやシンボリックリンクは上書きしない。
- 旧形式の`SKILL.md`・`local-project.json`・`scripts/run.py`が本プログラムの管理対象なら、
  update時に旧2ファイルだけを削除してSKILL.md単体形式へ移行する。管理対象外のファイルは残す。

## 別プロジェクトからの利用

生成されたSKILL.mdには、ローカルの`code/global_skill_runner.py`を直接呼ぶOS別コマンドが入る。
エージェントは呼び出し元フォルダからそのコマンドを実行する。

- 入力の相対パスは呼び出し元フォルダから解釈する。空白や日本語を含むパスも扱える。
- buildの既定出力は入力SVGと同じフォルダ。添付物を`input/`へ置き、PPTX・JSON・QA画像も`input/`へ返す。
  開発用途などで分離するときだけ`--output-dir`を明示する。
- Windowsはローカルの`code/run.ps1`を使い、Smart App Controlにブロックされるvenvランチャーを起動しない。
- macOS / Linuxは`uv run --project <ローカルリポジトリ> --locked`を使う。
- 新規生成SVGには`--validation-profile generated`を付け、推奨プロンプトと画像確認も実施する。
- `qa <pptx>`はWindows + PowerPointのPNG出力、`regression --with-unit-tests`はエンジンの開発検証。
- `doctor`は参照先とuvを確認する。フォント・PowerPoint・SVG描画までの動作保証ではない。

## テスト

```sh
uv run python -m unittest discover -s tests -p test_global_skill.py -v
uv run python code/regression_test.py --with-unit-tests
```

一時的なskillsフォルダでSKILL.md単体配置、旧形式からの移行、上書き防止、移動後の再登録を確認する。
別の呼び出し元フォルダから日本語・空白を含む相対パスのSVGを実際に変換し、出力先も検証する。
テストはユーザーのグローバルスキル置き場に書き込まない。
