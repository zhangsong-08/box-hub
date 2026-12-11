from __future__ import annotations

import hashlib
import re
import secrets
import string
import threading
import time
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.security import APIKeyCookie
from itsdangerous import BadSignature, BadTimeSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel
from sqlmodel import Session, select

from app.config import settings
from app.db import SessionDep
from app.models import Setting, User


router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_COOKIE_NAME = "bh_session"
SESSION_MAX_AGE = 7 * 24 * 3600  # 7 天

_signer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="box-hub-session-v1")
_cookie_scheme = APIKeyCookie(name=SESSION_COOKIE_NAME, auto_error=False)

# ============================================================
# 登录失败限流（内存滑动窗口，单进程生效，足够覆盖本地/单机部署）
# ============================================================
_RATE_WINDOW_SEC = 300.0   # 统计窗口：5 分钟
_RATE_MAX_FAILS = 5        # 窗口内允许的最大失败次数
_RATE_BUCKETS: dict[str, list[float]] = {}
_RATE_LOCK = threading.Lock()


def _client_ip(request: Request) -> str:
    """取客户端 IP（反代场景优先 X-Forwarded-For 首段）。"""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _rate_key(scope: str, request: Request, account: str) -> str:
    return f"{scope}:{_client_ip(request)}:{account.lower()}"


def _check_login_rate_limit(key: str) -> None:
    """超过阈值直接 429，并给出 Retry-After。"""
    now = time.monotonic()
    with _RATE_LOCK:
        bucket = [ts for ts in _RATE_BUCKETS.get(key, []) if now - ts < _RATE_WINDOW_SEC]
        _RATE_BUCKETS[key] = bucket
        if len(bucket) >= _RATE_MAX_FAILS:
            retry = int(_RATE_WINDOW_SEC - (now - bucket[0])) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"尝试过于频繁，请 {retry} 秒后再试",
                headers={"Retry-After": str(retry)},
            )


def _record_login_failure(key: str) -> None:
    now = time.monotonic()
    with _RATE_LOCK:
        # 简单清理，防止长期运行后字典无限增长
        if len(_RATE_BUCKETS) > 4096:
            for k in [k for k, v in _RATE_BUCKETS.items() if not v or now - v[-1] > _RATE_WINDOW_SEC]:
                _RATE_BUCKETS.pop(k, None)
        _RATE_BUCKETS.setdefault(key, []).append(now)


def _clear_login_failures(key: str) -> None:
    with _RATE_LOCK:
        _RATE_BUCKETS.pop(key, None)


def _get_admin_password(db: Session) -> str:
    """从 Setting 表取 ADMIN_PASSWORD，不存在则回落到 settings.ADMIN_PASSWORD。"""
    rec = db.get(Setting, "ADMIN_PASSWORD")
    if rec is not None and rec.value:
        return rec.value
    return settings.ADMIN_PASSWORD


def _sign_session(username: str, role: str) -> str:
    payload = {"u": username, "r": role, "v": 1}
    return _signer.dumps(payload)


def _unsign_session(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    try:
        data = _signer.loads(token, max_age=SESSION_MAX_AGE)
    except (SignatureExpired, BadTimeSignature, BadSignature):
        return None
    if not isinstance(data, dict):
        return None
    return data


async def require_local_auth(
    request: Request,
    cookie_token: str | None = Depends(_cookie_scheme),
) -> None:
    """全局依赖：如果 AUTH=local 且不在白名单，则要求已登录。"""
    # 白名单路径
    path: str = request.url.path
    whitelist = (
        "/api/ping",
        "/api/auth/",
        "/api/shares/",  # 公开分享链接：凭 token + 提取码访问
        "/s/",           # 公开分享落地页
        "/docs",
        "/openapi.json",
        "/redoc",
        "/static/",
    )
    if any(path.startswith(p) for p in whitelist):
        return
    # 严格匹配：/api/ping, /docs, /openapi.json
    if path in ("/api/ping", "/docs", "/openapi.json", "/redoc"):
        return

    if settings.BOX_HUB_AUTH != "local":
        return

    session_data = _unsign_session(cookie_token)
    if session_data is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录或会话已过期",
            headers={"WWW-Authenticate": "Cookie"},
        )


def _current_session(
    cookie_token: str | None = Depends(_cookie_scheme),
) -> dict[str, Any] | None:
    """返回当前会话信息（已签名校验）。"""
    return _unsign_session(cookie_token)


CurrentSession = Depends(_current_session)


@router.post("/login")
async def login(
    response: Response,
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: SessionDep = None,  # type: ignore[assignment]
) -> dict[str, Any]:
    """登录。只有 BOX_HUB_AUTH=local 才校验，默认 admin/admin。"""
    if settings.BOX_HUB_AUTH == "none":
        # none 模式：任何用户名都视为登录成功，但仍签 cookie 以便 /me 返回
        pass
    elif settings.BOX_HUB_AUTH == "local":
        rate_key = _rate_key("admin", request, username)
        _check_login_rate_limit(rate_key)
        admin_pwd = _get_admin_password(db)  # type: ignore[arg-type]
        if username != "admin" or password != admin_pwd:
            _record_login_failure(rate_key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="用户名或密码错误",
            )
        _clear_login_failures(rate_key)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"未知的 BOX_HUB_AUTH 模式: {settings.BOX_HUB_AUTH}",
        )

    token = _sign_session("admin", "admin")
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE,
        expires=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=False,  # MVP: 本地部署通常为 http；生产环境按需开启
        path="/",
    )
    return {
        "username": "admin",
        "role": "admin",
        "auth_mode": settings.BOX_HUB_AUTH,
    }


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    """登出：清除会话 cookie。"""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        samesite="lax",
    )
    return {"ok": True}


@router.get("/me")
async def me(session: dict[str, Any] | None = CurrentSession) -> dict[str, Any]:
    """当前登录用户信息。AUTH=none 时即使无 session 也返回 admin 身份。"""
    if settings.BOX_HUB_AUTH == "none":
        return {
            "username": "admin",
            "role": "admin",
            "auth_mode": settings.BOX_HUB_AUTH,
        }
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未登录或会话已过期",
        )
    return {
        "username": session.get("u", "admin"),
        "role": session.get("r", "admin"),
        "auth_mode": settings.BOX_HUB_AUTH,
    }


# ============================================================
# 任务身份：注册 / 账号登录 / 密钥登录
# ============================================================

_USERNAME_RE = re.compile(r"^[A-Za-z]{4,12}$")
_PASSWORD_RE = re.compile(r"^[A-Za-z0-9]{4,32}$")
_KEY_RE = re.compile(r"^[A-Za-z0-9]{11}$")

# 密钥字符集：大写字母 + 数字，排除易混淆的 O/0/I/1
_KEY_ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "O0I1")


class RegisterBody(BaseModel):
    username: str
    password: str


class AccountLoginBody(BaseModel):
    username: str
    password: str


class KeyLoginBody(BaseModel):
    key: str


def _hash_password(password: str) -> str:
    """PBKDF2-SHA256 加盐哈希，格式：salt_hex$hash_hex。"""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, hash_hex = stored.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return secrets.compare_digest(digest.hex(), hash_hex)
    except Exception:  # noqa: BLE001
        return False


def _gen_access_key() -> str:
    return "".join(secrets.choice(_KEY_ALPHABET) for _ in range(11))


def _owner_hash_for_key(key: str) -> str:
    """密钥对应的任务归属哈希，必须与前端算法保持一致。"""
    return hashlib.sha256(f"boxhub:token:{key}".encode("utf-8")).hexdigest()


def _user_payload(user: User) -> dict[str, Any]:
    return {
        "username": user.username,
        "key": user.access_key,
        "owner_hash": _owner_hash_for_key(user.access_key),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterBody, db: SessionDep) -> dict[str, Any]:
    """注册账号，成功后随机生成 11 位密钥供下载与字符串登录。"""
    username = body.username.strip()
    password = body.password

    if not _USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="用户名需为 4-12 位英文")
    if not _PASSWORD_RE.match(password):
        raise HTTPException(status_code=400, detail="密码只能包含字母和数字（4-32 位，禁止特殊字符）")

    exists = db.exec(select(User).where(User.username == username)).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="用户名已存在")

    # 生成不重复的密钥（最多重试 5 次）
    access_key = _gen_access_key()
    for _ in range(5):
        if db.exec(select(User).where(User.access_key == access_key)).first() is None:
            break
        access_key = _gen_access_key()

    user = User(
        username=username,
        password_hash=_hash_password(password),
        access_key=access_key,
        created_at=datetime.utcnow(),
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=409, detail=f"注册失败：{exc}") from exc

    return _user_payload(user)


@router.post("/account-login")
async def account_login(
    body: AccountLoginBody,
    request: Request,
    db: SessionDep,
) -> dict[str, Any]:
    """用户名 + 密码登录，返回该账户的密钥与任务归属哈希。"""
    username = body.username.strip()
    rate_key = _rate_key("account", request, username)
    _check_login_rate_limit(rate_key)

    user = db.exec(select(User).where(User.username == username)).first()
    if user is None or not _verify_password(body.password, user.password_hash):
        _record_login_failure(rate_key)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    _clear_login_failures(rate_key)
    return _user_payload(user)


@router.post("/key-login")
async def key_login(
    body: KeyLoginBody,
    request: Request,
    db: SessionDep,
) -> dict[str, Any]:
    """11 位字符串（密钥）登录。大小写不敏感。"""
    key = body.key.strip().upper()
    if not _KEY_RE.match(key):
        raise HTTPException(status_code=400, detail="字符串需为 11 位字母或数字")

    # 限流 key 使用密钥摘要，避免明文密钥驻留内存
    rate_key = _rate_key("key", request, hashlib.sha256(key.encode("utf-8")).hexdigest()[:16])
    _check_login_rate_limit(rate_key)

    user = db.exec(select(User).where(User.access_key == key)).first()
    if user is None:
        _record_login_failure(rate_key)
        raise HTTPException(status_code=401, detail="密钥不存在，请检查后重试")
    _clear_login_failures(rate_key)
    return _user_payload(user)


@router.post("/key-qr")
async def key_qr(body: KeyLoginBody, db: SessionDep) -> dict[str, str]:
    """把 11 位密钥渲染为 SVG 二维码（仅允许已注册密钥，避免任意文本生成）。"""
    key = body.key.strip().upper()
    if not _KEY_RE.match(key):
        raise HTTPException(status_code=400, detail="字符串需为 11 位字母或数字")
    user = db.exec(select(User).where(User.access_key == key)).first()
    if user is None:
        raise HTTPException(status_code=404, detail="密钥不存在")

    try:
        import io

        import qrcode
        import qrcode.image.svg

        img = qrcode.make(
            key,
            image_factory=qrcode.image.svg.SvgPathImage,
            box_size=8,
            border=2,
        )
        buf = io.BytesIO()
        img.save(buf)
        return {"svg": buf.getvalue().decode("utf-8")}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"二维码生成失败: {exc}") from exc
