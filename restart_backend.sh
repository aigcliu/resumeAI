#!/bin/bash
# ResumeAI 后端一键重启

# 自动定位项目根目录（脚本所在目录）
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="${PYTHON:-python}"  # 默认使用 PATH 中的 python，可通过环境变量覆盖
LOG_DIR="${BASE_DIR}/logs"
mkdir -p "${LOG_DIR}"

echo "正在停止后端..."
pkill -f "uvicorn main:app.*8000" 2>/dev/null
sleep 1

echo "正在启动后端..."
cd "${BASE_DIR}/backend"
nohup ${PYTHON} -m uvicorn main:app \
  --host 0.0.0.0 --port 8000 \
  --ssl-keyfile "${BASE_DIR}/certs/key.pem" \
  --ssl-certfile "${BASE_DIR}/certs/cert.pem" \
  >> "${LOG_DIR}/backend.log" 2>&1 &

sleep 2
if pgrep -f "uvicorn main:app.*8000" > /dev/null; then
  echo "后端启动成功 (PID: $(pgrep -f 'uvicorn main:app.*8000'))"
else
  echo "后端启动失败，请检查日志: ${LOG_DIR}/backend.log"
  exit 1
fi
