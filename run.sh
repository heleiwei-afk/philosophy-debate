#!/usr/bin/env bash
# 一键启动脚本
set -e

cd "$(dirname "$0")"

# 创建虚拟环境
if [ ! -d ".venv" ]; then
    echo "==> 创建虚拟环境..."
    python3.11 -m venv .venv || python3 -m venv .venv
fi

# 安装依赖
if [ ! -f ".venv/.installed" ]; then
    echo "==> 安装依赖..."
    .venv/bin/pip install --upgrade pip -q
    .venv/bin/pip install -r requirements.txt
    touch .venv/.installed
fi

# 复制 .env
if [ ! -f ".env" ]; then
    echo "==> 首次运行：复制 .env.example → .env，请编辑填入你的 API Key"
    cp .env.example .env
fi

# 启动
PORT=${PORT:-8000}
echo ""
echo "==> 哲学辩论启动在 http://localhost:${PORT}"
echo ""
exec .venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port "${PORT}" --reload
