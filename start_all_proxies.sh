#!/bin/sh
# ============================================
# 双进程启动脚本 - 同时运行 CodeBuddy 代理和 Antigravity 反代
# ============================================

# 清理函数：容器停止时同时终止两个进程
cleanup() {
  echo "[Entrypoint] 正在停止所有代理进程..."
  kill $ANTIGRAVITY_PID 2>/dev/null
  wait $ANTIGRAVITY_PID 2>/dev/null
  echo "[Entrypoint] 所有进程已停止"
  exit 0
}
trap cleanup SIGTERM SIGINT

# 启动 Antigravity 反代 (后台进程，端口 8002)
echo "[Entrypoint] 启动 Antigravity 反代 (端口 8002)..."
cd /app/antigravity-proxy && HOST=127.0.0.1 PORT=8002 node src/index.js &
ANTIGRAVITY_PID=$!
echo "[Entrypoint] Antigravity 反代已启动 (PID: $ANTIGRAVITY_PID)"

# 启动 CodeBuddy 本地代理 (前台进程，端口 8000)
echo "[Entrypoint] 启动 CodeBuddy 本地代理 (端口 8000)..."
cd /app && exec node local_proxy.js
