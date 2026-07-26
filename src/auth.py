"""
Authentication module for CodeBuddy2API
"""
import secrets

from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer
from config import get_server_password

security = HTTPBearer()


def authenticate(credentials = Depends(security)) -> str:
    """验证用户身份"""
    password = get_server_password()
    if not password:
        raise HTTPException(
            status_code=500, 
            detail="CODEBUDDY_PASSWORD is not configured on the server."
        )
    
    token = credentials.credentials
    # 必须传 bytes：compare_digest 对含非 ASCII 字符的 str 会抛 TypeError，
    # 那样一个非 ASCII 密码就会把 403 变成 500。
    if not secrets.compare_digest(str(token).encode('utf-8'), str(password).encode('utf-8')):
        raise HTTPException(status_code=403, detail="Invalid password")

    return token