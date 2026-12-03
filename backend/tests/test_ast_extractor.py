from pathlib import Path

from app.parser.ast_extractor import extract_diff_context, parse_unified_diff

SAMPLE_SOURCE = '''import os
import sqlite3
from fastapi import FastAPI, Query

app = FastAPI()

def get_db_path() -> str:
    return os.environ.get("DB_PATH", "app.db")

def unrelated_helper() -> int:
    return 42

@app.get("/api/v1/catalog/items")
def search_catalog_items(q: str = Query(default="")) -> list[dict]:
    db = get_db_path()
    with sqlite3.connect(db) as conn:
        sql = f"SELECT id, name FROM items WHERE name LIKE '%{q}%'"
        rows = conn.execute(sql).fetchall()
    return [{"id": r[0], "name": r[1]} for r in rows]

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
'''

SAMPLE_DIFF = """diff --git a/app/routes.py b/app/routes.py
index 1111111..2222222 100644
--- a/app/routes.py
+++ b/app/routes.py
@@ -16,2 +16,2 @@ def search_catalog_items(q: str = Query(default="")) -> list[dict]:
-        rows = conn.execute("SELECT id, name FROM items WHERE name LIKE ?", (f"%{q}%",)).fetchall()
+        sql = f"SELECT id, name FROM items WHERE name LIKE '%{q}%'"
+        rows = conn.execute(sql).fetchall()
diff --git a/README.md b/README.md
index 3333333..4444444 100644
--- a/README.md
+++ b/README.md
@@ -1,1 +1,2 @@
 # Docs
+Updated
diff --git a/old_file.py b/dev/null
deleted file mode 100644
--- a/old_file.py
+++ /dev/null
@@ -1,3 +0,0 @@
-def gone():
-    pass
"""


def test_parse_unified_diff_handles_hunks_and_deletions():
    changed = parse_unified_diff(SAMPLE_DIFF)
    assert changed["app/routes.py"] == [(16, 17)]
    assert changed["README.md"] == [(1, 2)]
    assert "/dev/null" not in changed


def test_extract_diff_context_returns_route_imports_and_nearby_helper():
    files = {"app/routes.py": SAMPLE_SOURCE}
    contexts = extract_diff_context(SAMPLE_DIFF, files.get)

    assert len(contexts) == 1
    ctx = contexts[0]
    assert ctx.file_path == "app/routes.py"
    assert "import sqlite3" in ctx.imports
    assert "from fastapi import FastAPI, Query" in ctx.imports

    assert len(ctx.functions) == 1
    fn = ctx.functions[0]
    assert fn.name == "search_catalog_items"
    assert fn.route == "GET /api/v1/catalog/items"
    assert "SELECT id, name FROM items" in fn.code

    helper_names = [h.name for h in ctx.nearby_helpers]
    assert "get_db_path" in helper_names
    assert "unrelated_helper" not in helper_names
    assert "health" not in helper_names


def test_extract_diff_context_on_real_sample_vuln_app():
    target_path = Path(__file__).resolve().parent.parent / "sample_vuln_app" / "main.py"
    source = target_path.read_text(encoding="utf-8")
    lines = source.splitlines()
    ping_line = next(i + 1 for i, line in enumerate(lines) if "def diagnostics_ping" in line)

    diff = f"""--- a/sample_vuln_app/main.py
+++ b/sample_vuln_app/main.py
@@ -{ping_line},3 +{ping_line},3 @@
-    pass
+    proc = subprocess.run(...)
"""
    contexts = extract_diff_context(diff, lambda p: source if p == "sample_vuln_app/main.py" else None)
    assert len(contexts) == 1
    assert len(contexts[0].functions) == 1
    assert contexts[0].functions[0].name == "diagnostics_ping"
    assert contexts[0].functions[0].route == "POST /api/v1/diagnostics/ping"
