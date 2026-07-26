"""
Main Web Service for CodeBuddy2API
"""
import asyncio
import logging
import json
import os
import subprocess
import time
from contextlib import asynccontextmanager

APP_START_TIME = time.time()


from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

# Import the routers
from src.codebuddy_router import router as codebuddy_router, lifecycle_manager
from src.codebuddy_auth_router import router as codebuddy_auth_router
from src.settings_router import router as settings_router
from src.frontend_router import router as frontend_router

from config import get_server_host, get_server_port, get_log_level

# 配置日志
logging.basicConfig(
    level=getattr(logging, get_log_level().upper()),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    logger.info("Starting CodeBuddy2API Service")
    try:
        # 启动时初始化资源
        await lifecycle_manager.startup()
        yield
    finally:
        # 关闭时清理资源
        await lifecycle_manager.shutdown()
        logger.info("CodeBuddy2API Service stopped")


# 创建FastAPI应用
app = FastAPI(
    title="CodeBuddy2API",
    description="CodeBuddy API proxy with OpenAI-compatible interface",
    version="1.0.0",
    lifespan=lifespan
)

# CORS中间件
# allow_credentials 必须为 False：与 allow_origins=["*"] 同时开启时，中间件会反射
# 任意请求 Origin 并附带 Allow-Credentials: true。本服务只用 bearer token 鉴权
# （不依赖 cookie），因此关闭 credentials 不影响任何现有前端。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载前端路由
app.include_router(
    frontend_router,
    tags=["Frontend"]
)

# 挂载CodeBuddy认证路由
app.include_router(
    codebuddy_auth_router,
    prefix="/codebuddy",
    tags=["CodeBuddy OAuth2 Authentication"]
)

# 挂载CodeBuddy API路由
app.include_router(
    codebuddy_router,
    prefix="/codebuddy",
    tags=["CodeBuddy Compatible API"]
)

# 兼容标准 OpenAI 客户端：直接支持 /v1/* 路径
app.include_router(
    codebuddy_router,
    tags=["OpenAI Compatible API"]
)

# 挂载设置路由
app.include_router(
    settings_router,
    prefix="/api",
    tags=["Settings Management"]
)

# 健康检查端点
@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy", "service": "codebuddy2api"}


@app.get("/checkin-dashboard", response_class=FileResponse, include_in_schema=False)
async def checkin_dashboard():
    """Serve the local check-in dashboard in cloud read-only mode."""
    path = os.path.join(os.path.dirname(__file__), "dashboard.html")
    if not os.path.exists(path):
        return PlainTextResponse("dashboard.html not found", status_code=404)
    return FileResponse(path, media_type="text/html", headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


def _mask_phone(value) -> str:
    """脱敏手机号：保留前3后4，中间打码。"""
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if len(digits) >= 7:
        return f"{digits[:3]}****{digits[-4:]}"
    return "***" if str(value or "") else ""


def _mask_nickname(value) -> str:
    """脱敏昵称：仅保留首字符。"""
    s = str(value or "")
    if not s:
        return ""
    return (s[0] + "***") if len(s) > 1 else "*"


@app.get("/api/checkin/accounts")
async def cloud_checkin_accounts():
    """Cloud-side account view: lists synced credential files, not desktop sign-in sessions."""
    result = []
    creds_dir = os.path.join(os.path.dirname(__file__), ".codebuddy_creds")
    if os.path.isdir(creds_dir):
        for name in sorted(os.listdir(creds_dir)):
            if not name.endswith(".json"):
                continue
            if not name.startswith("synced_"):
                continue
            path = os.path.join(creds_dir, name)
            stat = os.stat(path)

            # Extract phone and nickname metadata
            phone = ""
            nickname = ""
            parse_warning = ""
            try:
                import base64
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                phone = data.get("phone") or ""
                nickname = data.get("nickname") or ""
                token = data.get("bearer_token") or ""
                if token.startswith("ck_"):
                    token = token[3:]
                parts = token.split('.')
                if len(parts) >= 3:
                    try:
                        pad = '=' * (4 - len(parts[1]) % 4)
                        payload = base64.urlsafe_b64decode(parts[1] + pad).decode('utf-8', errors='ignore')
                        claims = json.loads(payload)
                        phone = claims.get('preferred_username') or claims.get('phoneNumber') or phone
                        nickname = claims.get('nickname') or nickname
                    except Exception:
                        pass
                if not phone:
                    user_id = data.get("user_id") or ""
                    if user_id == "1ce34459-ba71-4550-89dd-c1c935076745" or "account_4" in name:
                        phone = ""
                        nickname = ""
            except Exception as ex:
                # 解析失败时不要吞掉整个账号——保留账号行并标记警告，
                # 否则单个损坏文件会导致“账号列表显示不全”。
                parse_warning = f"credential parse error: {ex}"

            result.append({
                "name": name[:-5],
                "db_size_kb": stat.st_size / 1024,
                "last_modified": __import__("datetime").datetime.fromtimestamp(stat.st_mtime).strftime("%Y/%m/%d %H:%M:%S"),
                "phone": _mask_phone(phone),
                "nickname": _mask_nickname(nickname),
                "warning": parse_warning
            })
    return result


@app.get("/api/checkin/channels")
async def cloud_checkin_channels():
    """The cloud FastAPI node does not expose NewAPI channels here."""
    return []


@app.get("/api/checkin/history")
async def cloud_checkin_history():
    history_path = os.path.join(os.path.dirname(__file__), "logs", "checkin_history.json")
    if not os.path.exists(history_path):
        return []
    try:
        with open(history_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


@app.get("/api/checkin/schedule")
async def cloud_checkin_schedule():
    return {
        "enabled": False,
        "time": None,
        "next_run": None,
        "status": "cloud-node-read-only"
    }


@app.get("/api/checkin/credits")
async def cloud_checkin_credits():
    script = os.path.join(os.path.dirname(__file__), "get_credits.py")
    if not os.path.exists(script):
        return JSONResponse({"error": "get_credits.py not found"}, status_code=500)
    proc = await asyncio.get_running_loop().run_in_executor(
        None,
        lambda: subprocess.run(["python", script], cwd=os.path.dirname(__file__), capture_output=True, text=True, timeout=45),
    )
    if proc.returncode != 0:
        return JSONResponse({"error": proc.stderr or proc.stdout or "get_credits.py failed"}, status_code=500)
    try:
        data = json.loads(proc.stdout)
        if isinstance(data, list):
            data = [
                item for item in data
                if item.get("source") == "credential" and str(item.get("channel_name", "")).startswith("synced_")
            ]
        return JSONResponse(data)
    except Exception as e:
        return JSONResponse({"error": f"Failed to parse credits JSON: {e}", "raw": proc.stdout}, status_code=500)


@app.get("/api/checkin/stats")
async def cloud_api_stats():

    script = os.path.join(os.path.dirname(__file__), "get_stats.py")
    if not os.path.exists(script):
        return JSONResponse({"error": "get_stats.py not found"}, status_code=500)
    proc = await asyncio.get_running_loop().run_in_executor(
        None,
        lambda: subprocess.run(["python", script], cwd=os.path.dirname(__file__), capture_output=True, text=True, timeout=45),
    )
    if proc.returncode != 0:
        return JSONResponse({"error": proc.stderr or proc.stdout or "get_stats.py failed"}, status_code=500)
    try:
        db_stats = json.loads(proc.stdout)
        db_stats["uptime_seconds"] = int(time.time() - APP_START_TIME)
        db_stats["total_errors"] = 0
        return JSONResponse(db_stats)
    except Exception as e:
        return JSONResponse({"error": f"Failed to parse stats JSON: {e}", "raw": proc.stdout}, status_code=500)



@app.get("/api/checkin/settings")
async def cloud_get_settings():
    settings_path = os.path.join(os.path.dirname(__file__), "logs", "proxy_settings.json")
    if not os.path.exists(settings_path):
        return {"localBypassXianyu": True}
    try:
        with open(settings_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"localBypassXianyu": True}


@app.post("/api/checkin/settings")
async def cloud_post_settings(request: Request):
    try:
        new_settings = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON payload"}, status_code=400)
    
    settings_path = os.path.join(os.path.dirname(__file__), "logs", "proxy_settings.json")
    logs_dir = os.path.dirname(settings_path)
    if not os.path.exists(logs_dir):
        os.makedirs(logs_dir, exist_ok=True)
        
    current = {"localBypassXianyu": True}
    if os.path.exists(settings_path):
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                current = json.load(f)
        except Exception:
            pass
            
    current.update(new_settings)
    
    try:
        with open(settings_path, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)
        return {"ok": True, "settings": current}
    except Exception as e:
        return JSONResponse({"error": f"Failed to save settings: {e}"}, status_code=500)


@app.post("/api/checkin/run")
async def cloud_checkin_run():
    return PlainTextResponse(
        "[Cloud] This server is a Linux API relay node and cannot run WorkBuddy desktop GUI check-in.\n"
        "[Cloud] Run automatic check-in on the local Windows node, then sync credentials to cloud.\n",
        status_code=400
    )


@app.get("/")
async def root():
    """根路径信息"""
    return {
        "service": "CodeBuddy2API",
        "version": "1.0.0",
        "description": "CodeBuddy API proxy with OpenAI-compatible interface",
        "endpoints": {
            "models": "/codebuddy/v1/models",
            "chat": "/codebuddy/v1/chat/completions",
            "credentials": "/codebuddy/v1/credentials",
            "auth_start": "/codebuddy/auth/start",
            "auth_poll": "/codebuddy/auth/poll",
            "auth_callback": "/codebuddy/auth/callback",
            "get_settings": "/api/settings",
            "save_settings": "/api/settings"
        }
    }


if __name__ == "__main__":
    from hypercorn.asyncio import serve
    from hypercorn.config import Config
    
    port = get_server_port()
    host = get_server_host()
    
    logger.info("=" * 60)
    logger.info("Starting CodeBuddy2API")
    logger.info("=" * 60)
    logger.info(f"Main Service: http://{host}:{port}")
    logger.info("=" * 60)
    logger.info("Web Interface:")
    logger.info(f"   Admin Panel: http://{host}:{port}/")
    logger.info("=" * 60)
    logger.info("API Endpoints:")
    logger.info(f"   Models: GET http://{host}:{port}/codebuddy/v1/models")
    logger.info(f"   Chat: POST http://{host}:{port}/codebuddy/v1/chat/completions")
    logger.info(f"   Credentials: GET http://{host}:{port}/codebuddy/v1/credentials")
    logger.info("=" * 60)
    logger.info("Authentication:")
    logger.info("   Set CODEBUDDY_PASSWORD environment variable")
    logger.info("   Use Bearer token in Authorization header")
    logger.info("=" * 60)

    config = Config()
    config.bind = [f"{host}:{port}"]
    config.accesslog = None
    config.errorlog = "-"
    config.loglevel = "INFO"
    config.use_colors = True

    asyncio.run(serve(app, config))
