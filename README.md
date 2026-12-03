# AutoPatch AI

Adversarial PR security verification: **Red-Team** proves vulnerabilities with independent canary evidence inside isolated Docker sandboxes, and **Blue-Team** patches and re-verifies them before reporting to GitHub.

## Repository Layout

- `backend/` — FastAPI control plane, AST diff extractor (`tree-sitter`), Red/Blue Ollama agents, Docker sandbox runner & canary verifier, and `sample_vuln_app/`.
- `frontend/` — Next.js App Router dashboard with Demo Mode and Live API/SSE integration.
- `docker-compose.yml` — Local orchestration for backend + frontend.

## Quick Start (Local)

### Backend
```bash
cd backend
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest tests -v
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

### Frontend
```bash
cd frontend
npm install
npm run dev   # http://localhost:3000
```

Toggle **DEMO MODE** / **LIVE API** in the top navigation bar to switch between the built-in 4-PR simulation and the live FastAPI + SSE backend.

## Receiving GitHub Webhooks Locally
1. Run the backend on `127.0.0.1:8080` with `GITHUB_WEBHOOK_SECRET` and `GITHUB_TOKEN` exported.
2. Start a local tunnel (`smee`, `cloudflared`, or `ngrok`) forwarding to `http://127.0.0.1:8080/webhooks/github`.
3. Configure your private test repository webhook for `pull_request` events (`application/json`) using the same secret.

## Security Note: Docker Socket Access
Mounting `/var/run/docker.sock` into the backend service grants **root-equivalent control over the host** (any process that can talk to the Docker daemon can start privileged containers or mount host paths).
- **Never** expose the backend control plane to untrusted networks or mount `/var/run/docker.sock` into any PR target or attacker container.
- All PR code and exploit scripts run in separate ephemeral containers on an `internal=True` network with `cap_drop=["ALL"]`, `no-new-privileges:true`, `read_only=True`, `mem_limit="256m"`, and non-root UID `65532`.
- In production, place the Docker daemon behind a restricted socket proxy or run rootless Docker / Firecracker microVMs on a dedicated runner host.
