"""Internal team authentication for Taha Marketing Brain; standard library only."""
from __future__ import annotations
import base64, hashlib, hmac, json, os, secrets, sqlite3, time
from pathlib import Path
from typing import Any
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

def _database_path() -> Path:
    """Resolve the database path at connection time so backend/.env is honored."""
    return Path(os.getenv("AUTH_DB_PATH", str(Path(__file__).resolve().parent / "data" / "auth.sqlite3")))


_ITERATIONS = 310_000

def _connect():
    if os.getenv("AUTH_STORAGE", "sqlite").lower() == "postgres":
        from postgres_auth_storage import Connection
        url = os.getenv("SUPABASE_DATABASE_URL", "")
        if not url:
            raise RuntimeError("SUPABASE_DATABASE_URL is required for PostgreSQL auth")
        return Connection(url)
    db_path = _database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(db_path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
      name TEXT NOT NULL, password_hash TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN ('admin','marketer')),
      active INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL)""")
    db.execute("CREATE TABLE IF NOT EXISTS sessions (jti TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)")
    return db

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def _secret() -> bytes:
    value = os.getenv("AUTH_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("AUTH_SECRET must be a random value of at least 32 characters")
    return value.encode()

def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (_ITERATIONS, _b64(salt), _b64(digest))

def _verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256": return False
        actual = _b64(hashlib.pbkdf2_hmac("sha256", password.encode(),
            base64.urlsafe_b64decode(salt + "==="), int(rounds)))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError): return False

def first_admin_status() -> dict[str, bool]:
    with _connect() as db:
        return {"setup_required": not bool(db.execute("SELECT 1 FROM users LIMIT 1").fetchone())}

def setup_first_admin(username: str, password: str, code: str) -> dict[str, Any]:
    _secret()
    expected = os.getenv("FIRST_ADMIN_SETUP_CODE", "")
    if len(expected) < 20:
        raise HTTPException(status_code=503, detail="إعداد المدير غير مفعّل على السيرفر")
    if not hmac.compare_digest(expected, code):
        raise HTTPException(status_code=403, detail="رمز الإعداد غير صالح")
    if not 6 <= len(password) <= 1024:
        raise HTTPException(status_code=400, detail="كلمة المرور يجب أن تكون 6 أحرف على الأقل")
    username = username.strip().lower()
    if not username or len(username) > 254 or any(c.isspace() for c in username):
        raise HTTPException(status_code=400, detail="اسم المستخدم غير صالح")
    digest = _hash_password(password)
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise HTTPException(status_code=409, detail="تم إعداد المدير بالفعل")
        db.execute("INSERT INTO users(email,name,password_hash,role,active,created_at) VALUES(?,?,?,?,1,?)",
                   (username, "مدير النظام", digest, "admin", int(time.time())))
    return login(username, password)

def migrate_local_auth_to_postgres() -> int:
    """Copy local team users once; do not overwrite existing durable accounts."""
    if os.getenv("AUTH_STORAGE", "sqlite").lower() != "postgres":
        return 0
    from postgres_auth_storage import Connection
    url = os.getenv("SUPABASE_DATABASE_URL", "")
    if not url:
        raise RuntimeError("SUPABASE_DATABASE_URL is required")
    path = _database_path()
    with Connection(url) as target:
        target.execute("BEGIN IMMEDIATE")
        if target.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return 0
        if not path.is_file():
            return 0
        source = sqlite3.connect(path)
        source.row_factory = sqlite3.Row
        try:
            if not source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
                return 0
            rows = source.execute("SELECT id,email,name,password_hash,role,active,created_at FROM users ORDER BY id").fetchall()
        finally:
            source.close()
        for row in rows:
            target.db.execute(
                "INSERT INTO public.marketing_team_users(id,email,name,password_hash,role,active,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                (row["id"], row["email"], row["name"], row["password_hash"], row["role"], bool(row["active"]), row["created_at"]),
            )
        if rows:
            target.db.execute("SELECT setval(pg_get_serial_sequence('public.marketing_team_users','id'), %s, true)", (max(row["id"] for row in rows),))
        return len(rows)

def bootstrap_admin() -> None:
    email, password = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower(), os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    if not email and not password: return
    if not email or len(password) < 6:
        raise RuntimeError("Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD (14+ chars)")
    with _connect() as db:
        if not db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
            db.execute("INSERT INTO users(email,name,password_hash,role,active,created_at) VALUES(?,?,?,?,1,?)",
                       (email, "مدير النظام", _hash_password(password), "admin", int(time.time())))

def login(email: str, password: str) -> dict[str, Any]:
    _secret()
    with _connect() as db:
        row = db.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE AND active=1", (email.strip(),)).fetchone()
    if not row or not _verify_password(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="البريد الإلكتروني أو كلمة المرور غير صحيحة")
    now = int(time.time())
    jti = secrets.token_urlsafe(24)
    payload = {"sub": row["id"], "role": row["role"], "iat": now, "exp": now + 28800, "jti": jti}
    with _connect() as db:
        db.execute("INSERT INTO sessions(jti,user_id,expires_at,revoked) VALUES(?,?,?,0)", (jti, row["id"], now + 28800))
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return {"access_token": body + "." + sig, "token_type": "bearer", "expires_in": 28800,
            "user": {"id": row["id"], "email": row["email"], "name": row["name"], "role": row["role"]}}

def current_user(request: Request) -> dict[str, Any]:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "): raise HTTPException(status_code=401, detail="يلزم تسجيل الدخول")
    try:
        body, sig = header[7:].strip().split(".", 1)
        expected = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected): raise ValueError("signature")
        payload = json.loads(base64.urlsafe_b64decode(body + "==="))
        if int(payload["exp"]) < int(time.time()): raise ValueError("expired")
        with _connect() as db:
            row = db.execute("SELECT id,email,name,role,active FROM users WHERE id=?", (int(payload["sub"]),)).fetchone()
            session = db.execute("SELECT 1 FROM sessions WHERE jti=? AND user_id=? AND revoked=0 AND expires_at>=?", (payload["jti"], int(payload["sub"]), int(time.time()))).fetchone()
        if not row or not row["active"] or row["role"] != payload["role"] or not session: raise ValueError("inactive")
        return dict(row)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="جلسة الدخول غير صالحة أو منتهية") from exc

def create_user(email: str, name: str, password: str, role: str = "marketer") -> dict[str, Any]:
    if role not in ("admin", "marketer") or len(password) < 14:
        raise HTTPException(status_code=400, detail="الدور غير صالح أو كلمة المرور أقصر من 6 أحرف")
    try:
        with _connect() as db:
            cur = db.execute("INSERT INTO users(email,name,password_hash,role,active,created_at) VALUES(?,?,?,?,1,?)",
                (email.strip().lower(), name.strip(), _hash_password(password), role, int(time.time())))
            return {"id": cur.lastrowid, "email": email.strip().lower(), "name": name.strip(), "role": role, "active": True}
    except Exception as exc:
        if isinstance(exc, sqlite3.IntegrityError) or getattr(exc, "sqlstate", None) == "23505":
            raise HTTPException(status_code=409, detail="هذا البريد مسجل مسبقاً") from exc
        raise

def list_users() -> list[dict[str, Any]]:
    with _connect() as db:
        rows = db.execute("SELECT id,email,name,role,active,created_at FROM users ORDER BY id").fetchall()
    return [dict(row) for row in rows]

def set_user_active(user_id: int, active: bool) -> None:
    with _connect() as db:
        cur = db.execute("UPDATE users SET active=? WHERE id=?", (1 if active else 0, user_id))
        if not cur.rowcount: raise HTTPException(status_code=404, detail="المستخدم غير موجود")


def revoke_session(request: Request) -> None:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "): return
    try:
        body = header[7:].strip().split(".", 1)[0]
        payload = json.loads(base64.urlsafe_b64decode(body + "==="))
        with _connect() as db: db.execute("UPDATE sessions SET revoked=1 WHERE jti=?", (payload.get("jti"),))
    except Exception: return

async def require_team_auth(request: Request, call_next):
    """Authenticate protected API requests and return errors as HTTP responses."""
    path = request.url.path
    if path in {"/api/health", "/api/auth/login", "/api/auth/setup", "/api/auth/setup/status"} or not path.startswith("/api/"):
        return await call_next(request)
    try:
        user = current_user(request)
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)
    request.state.user = user
    if path.startswith("/api/users") and user["role"] != "admin":
        return JSONResponse(status_code=403, content={"detail": "هذه العملية للمدير فقط"})
    return await call_next(request)
