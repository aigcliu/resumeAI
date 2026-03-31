#!/bin/bash
# ResumeAI 前端一键重启

# 自动定位项目根目录（脚本所在目录）
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
NODE="${NODE:-node}"  # 默认使用 PATH 中的 node，可通过环境变量覆盖
LOG_DIR="${BASE_DIR}/logs"
mkdir -p "${LOG_DIR}"

echo "正在停止前端..."
pkill -f "vite.*--port" 2>/dev/null
sleep 1

echo "正在启动前端..."
cd "${BASE_DIR}/frontend"
nohup ${NODE} ./node_modules/.bin/vite \
  --host 0.0.0.0 --port 8443 \
  >> "${LOG_DIR}/frontend.log" 2>&1 &

sleep 2
if pgrep -f "vite.*--port" > /dev/null; then
  echo "前端启动成功 (PID: $(pgrep -f 'vite.*--port' | head -1))"
else
  echo "前端启动失败，请检查日志: ${LOG_DIR}/frontend.log"
  exit 1
fi
