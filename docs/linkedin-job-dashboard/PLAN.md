# PLAN — linkedin-job-dashboard

| Field | Value |
| --- | --- |
| Kind | feature |
| Lead repo | `AM-Portfolio/am-engage` |
| Stack | Python FastAPI (`engage-agent` :4012) + Flutter (`engage-portal-ui` :4013) |
| Branch | `feature/linkedin-job-dashboard` |

## Goal

Operator searches **latest LinkedIn guest job listings**, saves to a per-user library, scores against master resume, and completes **Easy Apply handoff** (open LinkedIn URL manually — no auto-click).

## P0

- Guest search + detail parse (BeautifulSoup/lxml); `LINKEDIN_MOCK=1` for tests
- Compat REST for am-engage MCP: `/jobs`, `/jobs/{id}`, `/profile-config`, applications score/approve/mark-manual-done
- v1 library CRUD + CSV/JSON export; quota banner (`/v1/quota`, remaining 200)
- FastMCP at `/mcp`
- Auth: Keycloak JWT; `ENGAGE_AUTH_BYPASS=1` on laptop

## Corner cases

| Case | Expected |
| --- | --- |
| Empty role/q | 400 keywords required |
| Throttle / auth wall | 429 |
| Duplicate save | one row per owner+jobId |
| Approve LinkedIn | `needs_manual` + `linkedin_easy_apply_handoff` |
| Mark manual done | `submitted` |

## Test plan

- `pytest engage-agent/tests` with `LINKEDIN_MOCK=1` + `ENGAGE_AUTH_BYPASS=1`
- Postman: `docs/linkedin-job-dashboard/AM-engage.postman_collection.json` (`baseUrl=http://127.0.0.1:4012`, `jobId=100000001`)
- Flutter: `cd engage-portal-ui && flutter test`
- MCP: search → score → approve → open apply_url → mark_manual_done

## Local run

```powershell
cd engage-agent
# .env from .env.example — LINKEDIN_MOCK=1, ENGAGE_AUTH_BYPASS=1
$env:PYTHONPATH="..."
python -m composition.main   # :4012
```

Portal: `engage-portal-ui` on :4013 (`npm run ui` / Flutter web).
