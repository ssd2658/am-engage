# am-engage

LinkedIn jobs operator portal — search latest listings, save to a per-user library, Easy Apply handoff.

| Path | Role |
|------|------|
| [`engage-agent/`](engage-agent/) | FastAPI backend `:4012` + FastMCP `/mcp` |
| [`engage-portal-ui/`](engage-portal-ui/) | Flutter operator portal `:4013` |
| [`docs/linkedin-job-dashboard/`](docs/linkedin-job-dashboard/) | Plan, Postman |

Official LinkedIn OAuth **cannot** search jobs (Talent partnership). Listings use LinkedIn public guest job pages. Tokens from `~/.asrax/credentials.d/linkedin.env` identify you and build apply URLs.

## Local

```powershell
cd am-engage

# Persist Saved jobs (Mongo on host :27018)
docker compose -f engage-agent/docker-compose.yml up -d
# MONGO_URI=mongodb://127.0.0.1:27018 in engage-agent/.env

pip install -e ".[dev]"
Copy-Item engage-agent\.env.example engage-agent\.env
$env:PYTHONPATH = "$(Get-Location)\engage-agent"
$env:ENGAGE_AUTH_BYPASS = "1"
python -m composition.main   # :4012

# Portal (separate terminal)
npm --prefix engage-portal-ui run get
npm --prefix engage-portal-ui run run:local
```

Saved jobs land in Mongo DB `am_engage`, collection `saved_jobs`.

Existing Cursor MCP `am-engage` talks to `JOB_APPLY_URL` (default `http://127.0.0.1:4012`).

## Auth / secrets

- Laptop: `ENGAGE_AUTH_BYPASS=1`
- LinkedIn tokens: process env → `engage-agent/.env` → `~/.asrax/credentials.env` → `~/.asrax/credentials.d/linkedin.env`
- Never commit real tokens
