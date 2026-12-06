#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  print '请先运行 setup.command 安装环境。'
  read -k 1
  exit 1
fi
exec .venv/bin/python -m app.main
