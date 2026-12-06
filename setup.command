#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ -x .venv/bin/python ]]; then
  task_python=.venv/bin/python
elif command -v python3.12 >/dev/null 2>&1; then
  task_python=$(command -v python3.12)
elif command -v python3.11 >/dev/null 2>&1; then
  task_python=$(command -v python3.11)
elif [[ -x "$HOME/miniconda3/bin/python" ]]; then
  task_python="$HOME/miniconda3/bin/python"
else
  task_python=$(command -v python3)
fi
"$task_python" -c 'import sys; assert sys.version_info >= (3,11), "需要 Python 3.11 或以上"'
if [[ ! -x .venv/bin/python ]]; then "$task_python" -m venv .venv; fi
.venv/bin/python -m pip install -e '.[dev]'
print '安装完成。双击 start.command 启动桌面端。'
