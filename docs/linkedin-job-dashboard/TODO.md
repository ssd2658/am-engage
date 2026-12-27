# TODO — linkedin-job-dashboard

## P0 implementation status

| Todo id | Status | Notes |
| --- | --- | --- |
| scaffold | **done** | Repo, pyproject, `.am.yaml`, Vault mappings |
| linkedin-guest | **done** | Search/detail client + mock + quota |
| library-crud | **done** | Mongo `am_engage.saved_jobs` / in-memory |
| applications | **done** | Score, approve handoff, mark submitted |
| mcp-tools | **done** | FastMCP at `/mcp` |
| flutter-p0 | **done** | engage-portal-ui operator portal (search / library / applications) |
| postman | **done** | `docs/linkedin-job-dashboard/AM-engage.postman_collection.json` |

## P0 rollout

- [ ] Deploy preprod Helm + Vault (`LINKEDIN_*`, `MONGO_URI`)
- [ ] Wire am-platform MCP / `JOB_APPLY_URL`
- [ ] Verify UI + MCP handoff on preprod
- [ ] REPORT.md after verification

## P1 — deferred

- [ ] Official Talent partner job search (if partnership)
- [ ] Batch score / save-all from search page
