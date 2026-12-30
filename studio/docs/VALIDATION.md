# Pharos Studio — live validation (OpenShift)

Date: 2026-12-08  
Environment: internal OpenShift hub (details redacted in repo docs)

## MCP connectivity

| Issue | Cause | Fix |
|--------|--------|-----|
| `authConfigured: false` + MCP 401 | Studio API (port 3001) started without `PHAROS_HTTP_TOKEN` while Pharos uses `serve_authed` | Run `./scripts/run-pharos-studio.sh` (writes `studio/.env.local`) or set the same token in env before `npm run dev` |
| Health 200 but no tools | Auth failure on `POST /mcp` only | Tokens must match; `/health` is always exempt |

Smoke test with matching token: **49 tools** discovered, MCP session initializes (streamable HTTP).

## oc baseline vs Pharos

| Check | `oc` | Pharos MCP (same kubeconfig) |
|--------|-----|-------------------------------|
| PipelineRuns count | Non-zero in test namespace | May return **0** when Python client TLS trust differs from `oc` |
| Failed runs | Observed Failed PipelineRuns | Investigate via Studio when MCP cluster dial succeeds |
| Projects visible | Many projects | `list_namespaces` may return **[]** (RBAC, TLS, or stale auth) |

## KubeArchive

Not required for validation clusters without archive adapters. `list_sources` reflects kubeconfig discovery; Studio shows **KubeArchive: not configured** when no enabled source exists.

## Working in Studio (when MCP + cluster API succeed)

- Full-width layout with persistent **cluster**, **source**, and **namespace** selectors
- **Clusters**: grouped API servers/users, connect dialog, auth probe
- **Explorer**: pods, deployments, PipelineRuns, TaskRuns, namespace events
- **Pipeline Investigation**: filter runs, logs (`get_pipelinerun_logs`), RCA (`analyze_failed_pipeline`) with Report / Raw JSON
- **MCP Playground**: dynamic `tools/list`, inject `source`/`namespace`, raw JSON panel
- **History**: session execution log with sensitive key redaction

## Example: Jenkins migration pipeline (sanitized)

A failed **migration** PipelineRun on an internal Jenkins namespace was used as a manual end-to-end check:

- Studio listed the Failed PipelineRun and related TaskRuns via MCP.
- Pod logs were **unavailable** (deleted pods / archive off).
- `analyze_failed_pipeline` returned structured RCA indicating **TaskRun timeout** and incomplete evidence — Studio rendered the report without claiming a definitive infrastructure root cause.

This demonstrates honest partial results, not full RCA proof.

## Blockers / Pharos follow-ups

### TLS verification (high impact)

The Pharos Python client can fail with `SSLCertVerificationError` against some OpenShift API endpoints while **`oc` succeeds** with the same `KUBECONFIG`.

- `list_namespaces` may return `[]` (ambiguous: RBAC or failure)
- Other tools may log exceptions and return empty lists

**Suggested Pharos follow-up:** surface TLS errors explicitly instead of empty lists; align cluster CA handling with `oc`.

**Studio mitigation:** Connect Cluster path augments kubeconfig with cluster CA (from kubeconfig or TLS handshake) before `connect_cluster`.

### OpenShift Projects vs core Namespaces (RBAC)

Some hub users can `oc get projects` / `list project.openshift.io` but **cannot** `list namespaces` (core API 403).

- **Pharos:** `list_namespaces` falls back to OpenShift Projects when core Namespace list returns 403, returning the same `List[str]` of accessible project names.
- **Studio:** Project combobox allows typing a project name even when discovery fails; All Projects still requires a loaded list.

### Duplicate inventory rows for the same API server

Studio groups by **API server + credential identity**. A kubeconfig user and a Studio Connect entry for the same server use different identities (`kubeconfig user` vs `studio:<name>`), so **two inventory rows can appear** (credential isolation by design).

- Prefer the row labeled **(Studio)** after Connect — its `routingSource` is the explicit Pharos source name (e.g. `rdu3`).
- The kubeconfig row may show `routingSource` empty (`""` = Pharos default kubernetes instance).
- Merging those rows automatically needs a product decision (shared vs isolated credentials); not changed in V01.

### Default source discovery

`list_sources` enumerates kubeconfig contexts as kubernetes sources. Studio groups by API server + user instead of listing every namespace-scoped context as a separate “cluster.”

## Recommended run procedure

```bash
export KUBECONFIG="$HOME/.kube/config"
./scripts/run-pharos-studio.sh
```

Open http://127.0.0.1:5173. If namespaces stay empty while `oc get projects` works, inspect Pharos server logs for SSL or 401 errors.

## Smoke script

```bash
PHAROS_HTTP_TOKEN='<same as LUMINO_HTTP_TOKEN>' \
PHAROS_MCP_URL=http://127.0.0.1:8000/mcp \
npx tsx studio/scripts/smoke-mcp.ts
```