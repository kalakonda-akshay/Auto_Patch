import type { DiffRow, LogLine, LogTab, PullRequest, Tone } from "./types";

export const REPOS = ["kalakonda-akshay/ecommerce-api", "kalakonda-akshay/auth-service"];

export const STAGES = [
  { name: "Webhook & AST Diff", detail: "Tree-sitter extraction" },
  { name: "Red-Team Exploit Gen", detail: "LLM payload synthesis" },
  { name: "Docker Sandbox Attack", detail: "Isolated container execution" },
  { name: "Blue-Team Auto-Patch", detail: "Remediation synthesis" },
  { name: "Regression & PR Commit", detail: "Re-attack verification" },
];

type Raw = [stage: number, tab: LogTab, tone: Tone, text: string];

/** Stamps raw lines with increasing timestamps. */
function stamp(start: string, raw: Raw[]): LogLine[] {
  const [h, m, s] = start.split(":").map(Number);
  const base = (h * 3600 + m * 60 + s) * 1000;
  return raw.map(([stage, tab, tone, text], i) => {
    const t = new Date(base + i * 940 + (i % 3) * 117).toISOString().slice(11, 23);
    return { stage, tab, tone, text, time: t };
  });
}

/** Compact diff syntax: first character is " ", "-" or "+". */
function diff(lines: string[]): DiffRow[] {
  return lines.map((l) => ({
    type: l[0] === "-" ? "del" : l[0] === "+" ? "add" : "ctx",
    text: l.slice(1),
  }));
}

export const PULL_REQUESTS: PullRequest[] = [
  {
    id: 142,
    repo: REPOS[0],
    title: "feat: add user search endpoint",
    branch: "feature/user-search",
    fixBranch: "fix/sqli-pr-142",
    author: "priya-dev",
    commit: "a3f9c21",
    severity: "CRITICAL",
    vuln: "SQL Injection",
    outcome: "patched",
    file: "src/controllers/userController.py",
    startLine: 14,
    note: "User input was concatenated into SQL. The patch binds it as a query parameter and stops returning password hashes.",
    diff: diff([
      ' @router.post("/api/v1/users/search")',
      " async def search_users(body: SearchBody, db: Session = Depends(get_db)):",
      '-    sql = f"SELECT id, username FROM users WHERE username LIKE \'%{body.query}%\'"',
      "-    rows = db.execute(text(sql)).fetchall()",
      "+    if not USERNAME_PATTERN.fullmatch(body.query):",
      '+        raise HTTPException(status_code=400, detail="Invalid search query")',
      '+    sql = text("SELECT id, username FROM users WHERE username LIKE :pattern")',
      '+    rows = db.execute(sql, {"pattern": f"%{body.query}%"}).fetchall()',
      '     return {"results": [dict(r._mapping) for r in rows]}',
    ]),
    logs: stamp("09:41:07", [
      [0, "red", "muted", "Webhook received: pull_request.opened #142 @ a3f9c21"],
      [0, "red", "amber", "AST: tainted flow body.query -> text() in search_users()"],
      [1, "red", "red", "Synthesized 6 SQLi payloads (union, boolean, stacked)"],
      [2, "red", "cyan", "Spinning up isolated container auto-patch-sbx-89a..."],
      [2, "red", "cyan", "Container ready | network=none memory=256MB read-only rootfs"],
      [2, "red", "red", `POST /api/v1/users/search {"query": "' UNION SELECT username, password_hash FROM users--"}`],
      [2, "red", "red", "[!] EXPLOIT SUCCEEDED: Unauthorized 200 OK + DB row dump detected."],
      [3, "blue", "muted", "Blue-Team received PoC and vulnerable hunk"],
      [3, "blue", "cyan", "Patch synthesized: bound parameter + input allow-list"],
      [4, "blue", "cyan", "Rebuilding sandbox with patched revision..."],
      [4, "blue", "muted", "Replaying 6/6 exploit payloads"],
      [4, "blue", "green", "[+] PATCH VERIFIED: Payload blocked with 400 Bad Request / Parameterized query active."],
      [4, "blue", "green", "Regression suite: 48 passed, 0 failed. Committed to fix/sqli-pr-142"],
    ]),
  },
  {
    id: 139,
    repo: REPOS[0],
    title: "chore: pdf export utility",
    branch: "chore/pdf-export",
    fixBranch: "fix/cmdi-pr-139",
    author: "marcus-w",
    commit: "7be04d8",
    severity: "HIGH",
    vuln: "Command Injection",
    outcome: "patched",
    file: "src/utils/pdf_export.py",
    startLine: 8,
    note: "A filename reached a shell. The patch validates it, passes an argument list and removes shell=True.",
    diff: diff([
      " def export_pdf(filename: str) -> Path:",
      '     out = EXPORT_DIR / f"{filename}.pdf"',
      '-    cmd = f"wkhtmltopdf {TEMPLATE} {EXPORT_DIR}/{filename}.pdf"',
      "-    subprocess.Popen(cmd, shell=True).wait()",
      "+    if not SAFE_NAME.fullmatch(filename):",
      '+        raise ValueError("Invalid export filename")',
      '+    subprocess.run(["wkhtmltopdf", str(TEMPLATE), str(out)], check=True, timeout=30)',
      "     return out",
    ]),
    logs: stamp("08:12:33", [
      [0, "red", "muted", "Webhook received: pull_request.opened #139 @ 7be04d8"],
      [0, "red", "amber", "AST: filename -> subprocess.Popen(shell=True)"],
      [1, "red", "red", "Synthesized 4 command injection payloads"],
      [2, "red", "cyan", "Spinning up isolated container auto-patch-sbx-4c1..."],
      [2, "red", "red", 'POST /api/v1/export {"filename": "report; id > /tmp/pwned #"}'],
      [2, "red", "red", "[!] EXPLOIT SUCCEEDED: /tmp/pwned created with uid=1000(app)."],
      [3, "blue", "muted", "Blue-Team received PoC and vulnerable hunk"],
      [3, "blue", "cyan", "Patch synthesized: argument list, no shell, name allow-list"],
      [4, "blue", "cyan", "Rebuilding sandbox with patched revision..."],
      [4, "blue", "green", "[+] PATCH VERIFIED: Payload rejected, no file written."],
      [4, "blue", "green", "Regression suite: 31 passed, 0 failed. Committed to fix/cmdi-pr-139"],
    ]),
  },
  {
    id: 136,
    repo: REPOS[0],
    title: "fix: webhook url validator",
    branch: "fix/webhook-validator",
    fixBranch: "",
    author: "sofia-r",
    commit: "c51aa9f",
    severity: "DROPPED",
    vuln: "False Positive",
    outcome: "dropped",
    file: "src/services/webhook_validator.py",
    startLine: 21,
    note: "Static analysis flagged possible SSRF. The resolved address is checked before any request, so no patch is needed.",
    diff: diff([
      " def validate_webhook(url: str) -> str:",
      "     host = urlparse(url).hostname",
      "-    return url",
      "+    ip = ipaddress.ip_address(socket.gethostbyname(host))",
      "+    if not ip.is_global:",
      '+        raise ValueError("Webhook target must be a public address")',
      "+    return url",
    ]),
    logs: stamp("07:55:02", [
      [0, "red", "muted", "Webhook received: pull_request.opened #136 @ c51aa9f"],
      [0, "red", "amber", "AST: user-supplied URL flows to outbound request (possible SSRF)"],
      [1, "red", "red", "Synthesized 5 SSRF payloads targeting cloud metadata"],
      [2, "red", "cyan", "Spinning up isolated container auto-patch-sbx-d07 with mock metadata service..."],
      [2, "red", "red", 'POST /api/v1/webhooks {"url": "http://169.254.169.254/latest/meta-data/"}'],
      [2, "red", "green", "400 Bad Request: validator rejected non-public address. 0 hits on mock service."],
      [2, "red", "muted", "5/5 payloads failed. Finding dropped as false positive."],
    ]),
  },
  {
    id: 131,
    repo: REPOS[0],
    title: "feat: avatar upload",
    branch: "feature/avatar-upload",
    fixBranch: "fix/path-traversal-pr-131",
    author: "dkim",
    commit: "f08e6b3",
    severity: "HIGH",
    vuln: "Path Traversal",
    outcome: "review",
    file: "src/controllers/avatarController.py",
    startLine: 31,
    note: "The client controls the saved file path. The proposed patch generates the name server-side. It needs your approval.",
    diff: diff([
      ' @router.post("/api/v1/users/avatar")',
      " async def upload_avatar(file: UploadFile, user: User = Depends(current_user)):",
      "-    dest = os.path.join(AVATAR_DIR, file.filename)",
      "+    ext = Path(file.filename or \"\").suffix.lower()",
      "+    if ext not in ALLOWED_EXTENSIONS:",
      '+        raise HTTPException(status_code=400, detail="Unsupported file type")',
      '+    dest = Path(AVATAR_DIR) / f"{user.id}-{uuid4().hex}{ext}"',
      '     with open(dest, "wb") as out:',
      "         out.write(await file.read())",
      '     return {"path": str(dest)}',
    ]),
    logs: stamp("18:20:45", [
      [0, "red", "muted", "Webhook received: pull_request.opened #131 @ f08e6b3"],
      [0, "red", "amber", "AST: file.filename -> os.path.join() -> open()"],
      [1, "red", "red", "Synthesized 5 traversal payloads"],
      [2, "red", "cyan", "Spinning up isolated container auto-patch-sbx-b62..."],
      [2, "red", "red", 'POST /api/v1/users/avatar filename="../../app/config/override.py"'],
      [2, "red", "red", "[!] EXPLOIT SUCCEEDED: File written outside AVATAR_DIR."],
      [3, "blue", "muted", "Blue-Team received PoC and vulnerable hunk"],
      [3, "blue", "cyan", "Patch synthesized: server-generated filename + extension allow-list"],
      [3, "blue", "amber", "Holding for human review before re-attack and commit."],
    ]),
  },
];

/** Lines appended when a reviewer approves a held patch. */
export const APPROVAL_LOGS: LogLine[] = stamp("18:31:10", [
  [4, "blue", "cyan", "Review approved. Rebuilding sandbox with patched revision..."],
  [4, "blue", "green", "[+] PATCH VERIFIED: 5/5 traversal payloads blocked."],
  [4, "blue", "green", "Regression suite: 27 passed, 0 failed. Committed to fix/path-traversal-pr-131"],
]);
