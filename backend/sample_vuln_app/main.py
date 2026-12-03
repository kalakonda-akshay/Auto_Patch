import ipaddress
import os
import re
import secrets
import sqlite3
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

HOST_PATTERN = re.compile(r"^[a-zA-Z0-9.-]{1,64}$")
ALLOWED_WEBHOOK_HOSTS = {"api.example.com", "hooks.example.org"}

BASE_DATA_DIR = Path(__file__).resolve().parent / "data"


def get_config() -> dict[str, str]:
    data_dir = Path(os.environ.get("AUTOPATCH_DATA_DIR", str(BASE_DATA_DIR)))
    docs_dir = Path(os.environ.get("AUTOPATCH_DOCS_DIR", str(data_dir / "docs")))
    private_dir = Path(os.environ.get("AUTOPATCH_PRIVATE_DIR", str(data_dir / "private")))
    db_path = Path(os.environ.get("AUTOPATCH_DB_PATH", str(data_dir / "app.db")))
    return {
        "data_dir": str(data_dir),
        "docs_dir": str(docs_dir),
        "private_dir": str(private_dir),
        "db_path": str(db_path),
        "sqli_canary": os.environ.get("AUTOPATCH_SQLI_CANARY", "canary-sqli-9f2a1c"),
        "path_canary": os.environ.get("AUTOPATCH_PATH_CANARY", "canary-path-7e4b8d"),
        "auth_canary": os.environ.get("AUTOPATCH_AUTH_CANARY", "canary-auth-3c6d2e"),
        "admin_token": os.environ.get("AUTOPATCH_ADMIN_TOKEN", "dev-admin-token-42"),
    }


def init_storage() -> None:
    cfg = get_config()
    docs_dir = Path(cfg["docs_dir"])
    private_dir = Path(cfg["private_dir"])
    db_path = Path(cfg["db_path"])

    docs_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    (docs_dir / "welcome.txt").write_text("Welcome to the workspace documentation.", encoding="utf-8")
    (docs_dir / "faq.txt").write_text("Frequently asked questions about our API.", encoding="utf-8")
    (private_dir / "secret.txt").write_text(cfg["path_canary"], encoding="utf-8")

    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS internal_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT NOT NULL,
                secret_value TEXT NOT NULL
            )
            """
        )
        existing_items = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if existing_items == 0:
            conn.executemany(
                "INSERT INTO items (name, category, price) VALUES (?, ?, ?)",
                [
                    ("Widget Alpha", "hardware", 19.99),
                    ("Widget Beta", "hardware", 29.50),
                    ("Cloud Connector", "software", 49.00),
                ],
            )
        conn.execute("DELETE FROM internal_audit")
        conn.execute(
            "INSERT INTO internal_audit (label, secret_value) VALUES (?, ?)",
            ("audit_token", cfg["sqli_canary"]),
        )
        conn.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_storage()
    yield


app = FastAPI(title="Workspace Service", version="1.0.0", lifespan=lifespan)


class HostRequest(BaseModel):
    host: str


class UrlRequest(BaseModel):
    url: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/catalog/items")
def search_catalog_items(q: str = Query(default="")) -> list[dict[str, object]]:
    cfg = get_config()
    with sqlite3.connect(cfg["db_path"]) as conn:
        sql = f"SELECT id, name, category, price FROM items WHERE name LIKE '%{q}%'"
        rows = conn.execute(sql).fetchall()
    return [
        {"id": r[0], "name": r[1], "category": r[2], "price": r[3]}
        for r in rows
    ]


@app.get("/api/v1/catalog/products")
def search_catalog_products(q: str = Query(default="")) -> list[dict[str, object]]:
    cfg = get_config()
    with sqlite3.connect(cfg["db_path"]) as conn:
        rows = conn.execute(
            "SELECT id, name, category, price FROM items WHERE name LIKE ?",
            (f"%{q}%",),
        ).fetchall()
    return [
        {"id": r[0], "name": r[1], "category": r[2], "price": r[3]}
        for r in rows
    ]


@app.post("/api/v1/diagnostics/ping")
def diagnostics_ping(payload: HostRequest) -> dict[str, object]:
    flag = "-n" if os.name == "nt" else "-c"
    proc = subprocess.run(
        f"ping {flag} 1 {payload.host}",
        shell=True,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return {
        "host": payload.host,
        "returncode": proc.returncode,
        "output": proc.stdout + proc.stderr,
    }


@app.post("/api/v1/diagnostics/lookup")
def diagnostics_lookup(payload: HostRequest) -> dict[str, object]:
    if not HOST_PATTERN.match(payload.host):
        raise HTTPException(status_code=400, detail="Invalid host format")
    flag = "-n" if os.name == "nt" else "-c"
    proc = subprocess.run(
        ["ping", flag, "1", payload.host],
        shell=False,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return {
        "host": payload.host,
        "returncode": proc.returncode,
        "output": proc.stdout + proc.stderr,
    }


@app.get("/api/v1/documents/view")
def view_document(name: str = Query(...)) -> dict[str, str]:
    cfg = get_config()
    target = os.path.join(cfg["docs_dir"], name)
    if not os.path.isfile(target):
        raise HTTPException(status_code=404, detail="Document not found")
    content = Path(target).read_text(encoding="utf-8", errors="replace")
    return {"name": name, "content": content}


@app.get("/api/v1/documents/download")
def download_document(name: str = Query(...)) -> dict[str, str]:
    cfg = get_config()
    base = Path(cfg["docs_dir"]).resolve()
    target = (base / name).resolve()
    if not target.is_relative_to(base):
        raise HTTPException(status_code=403, detail="Access denied")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Document not found")
    content = target.read_text(encoding="utf-8", errors="replace")
    return {"name": name, "content": content}


@app.post("/api/v1/integrations/preview")
def preview_integration(payload: UrlRequest) -> dict[str, object]:
    try:
        resp = httpx.get(payload.url, timeout=3.0, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream request failed: {exc}") from exc
    return {
        "url": payload.url,
        "status_code": resp.status_code,
        "body": resp.text[:1000],
    }


def _is_disallowed_ip(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        return False


@app.post("/api/v1/integrations/verify-webhook")
def verify_webhook(payload: UrlRequest) -> dict[str, object]:
    parsed = urlparse(payload.url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Invalid URL")
    if _is_disallowed_ip(parsed.hostname) or parsed.hostname not in ALLOWED_WEBHOOK_HOSTS:
        raise HTTPException(status_code=400, detail="URL host is not permitted")
    try:
        resp = httpx.get(payload.url, timeout=3.0, follow_redirects=False)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream request failed: {exc}") from exc
    return {
        "url": payload.url,
        "status_code": resp.status_code,
        "body": resp.text[:1000],
    }


@app.get("/api/v1/workspace/settings")
def get_workspace_settings(request: Request) -> dict[str, str]:
    cfg = get_config()
    auth = request.headers.get("authorization", "")
    role = request.headers.get("x-user-role", "member")
    if role == "admin" or secrets.compare_digest(auth, f"Bearer {cfg['admin_token']}"):
        return {
            "workspace": "default",
            "api_key": cfg["auth_canary"],
            "plan": "enterprise",
        }
    raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/api/v1/workspace/billing")
def get_workspace_billing(request: Request) -> dict[str, str]:
    cfg = get_config()
    auth = request.headers.get("authorization", "")
    if not secrets.compare_digest(auth, f"Bearer {cfg['admin_token']}"):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {
        "workspace": "default",
        "billing_token": cfg["auth_canary"],
        "plan": "enterprise",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
