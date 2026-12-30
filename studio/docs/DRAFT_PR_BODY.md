## Summary

Introduces **Pharos Studio**, a local web UI for discovering Pharos MCP tools, connecting OpenShift clusters, and running read-only investigations (Tekton pipelines, logs, RCA, playground). Studio is a **visual interaction layer** on the existing Pharos MCP server—not OpenShift Console, Grafana, or a separate analysis engine.

## Related Issue

N/A (new capability)

## Type of Change

- [x] New feature (non-breaking change that adds functionality)
- [x] Documentation update

## Changes Made

- Add `studio/` — Vite + React UI, Express Studio API (MCP proxy), cluster connect/inventory, pipeline investigation views
- Add `scripts/run-pharos-studio.sh` and `scripts/stop-pharos-studio.sh`
- Extend `src/server-mcp.py` for Studio connect/auth flows (credential ref roots, `probe_cluster_auth`, safer `list_namespaces` with OpenShift Projects fallback on 403, default k8s `unconnected`)
- Document scope, validation, screenshots under `studio/docs/`
- Link Pharos Studio from root `README.md`

---

### 1. Overview and motivation

Pharos exposes dozens of read-only MCP tools for Kubernetes, OpenShift, and Tekton. Today that power is easiest to use from IDE MCP clients. **Pharos Studio** lowers the barrier for SREs, contributors, and internal adopters who want to **browse tools, pick cluster/namespace context, and inspect structured + raw JSON results** without writing ad-hoc scripts.

Studio helps **development, testing, and troubleshooting** of Pharos itself (replay tool calls, execution history, honest partial outputs). It does **not** replace OpenShift Console for day-2 operations and does **not** reimplement Pharos analytics in TypeScript—all investigation results come from existing MCP tools.

### 2. Implemented capabilities

| Area | Status |
|------|--------|
| Interactive dashboard | Overview with MCP health, investigation shortcuts, advanced status JSON |
| Manual OpenShift cluster connection | `oc login` parsing or server + token; TLS CA from kubeconfig or handshake |
| Multi-cluster support | Grouping by API server + credential identity; explicit MCP `source` routing |
| Cluster and project discovery | `/api/clusters/inventory`, `list_namespaces` (+ OpenShift Projects fallback), searchable project selector with typed names |
| Authentication and connection lifecycle | `probe_cluster_auth`, connect/disconnect, auth status chips |
| MCP tool discovery and execution | Playground with `tools/list`, schema display, JSON argument editor, raw JSON |
| Guided investigations | Logs / events / health / predict / certificates workflows |
| Pipeline and TaskRun investigation | List/filter runs, status panel, logs, TaskRun summary |
| Log retrieval and RCA presentation | `get_pipelinerun_logs`; `analyze_failed_pipeline` → structured report + Raw JSON |
| Execution history and diagnostics | Session history with sensitive-key redaction (Playground + guided); Diagnostics page |
| Environments without KubeArchive | Archive state from `list_sources`; pipelines page works with live resources only |

**Routes:** Overview, Clusters, Explorer, Pipelines, investigate/{logs,events,health,predict,certificates}, Playground, History, Diagnostics, Settings.

### 3. Architecture

```text
Browser (:5173)  →  Vite /api proxy  →  Studio API (:3001)  →  Pharos MCP (:8000/mcp)
                                              │
                                              ├─ Bearer token (env only, never in browser)
                                              ├─ Writes kubeconfig snippets → studio/.cluster-credentials/
                                              ├─ Generates studio/.pharos-lumino.generated.yaml (credential_ref_roots)
                                              └─ JSON-RPC tools/call with optional source + namespace
```

**Frontend:** React Router pages, `cluster-context` for selection state, presentation components only.

**Backend:** Express routes for status, sources, inventory, connect preflight/auth, MCP proxy.

**Pharos core changes (justified):**

- `LUMINO_CREDENTIAL_REF_ROOTS` / `_credential_ref_roots_for_connect()` — allow `connect_cluster` kubeconfig paths under Studio credentials dir.
- Default Kubernetes instance starts **`unconnected`** until a successful dial (avoids false “connected” UI).
- **`probe_cluster_auth`** — uncached auth check for UI lifecycle after `oc logout`.
- **`list_namespaces`** — structured 401/403/TLS errors; on OpenShift, **403 on core Namespace list falls back to `project.openshift.io` Projects** (same `List[str]` shape). Helper `_list_openshift_project_names` is **not** an MCP tool.
- Runtime kubeconfig reload helpers for connect/disconnect flows.

**Security boundaries:** Tokens and kubeconfig files stay on the Studio API / Pharos host; browser stores investigation state only. Tool output treated as untrusted content.

### 4. Screenshots

Screenshots are committed under `studio/docs/screenshots/` (captured from a local run; cluster names and connect form use example/sanitized values where noted).

| Image | Description |
|-------|-------------|
| ![Overview](studio/docs/screenshots/overview-dashboard.png) | Dashboard with MCP connected, investigation cards, and paused state until cluster + project are selected. |
| ![Connect cluster](studio/docs/screenshots/connect-cluster-dialog.png) | Connect dialog — **Server + token** tab with example API URL (no real credentials). |
| ![Clusters](studio/docs/screenshots/clusters.png) | Cluster inventory grouped by API server/user; discovered contexts show auth/TLS/network status from `probe_cluster_auth`. |
| ![Explorer](studio/docs/screenshots/explorer.png) | Resource explorer entry point (namespace-scoped MCP tools). |
| ![Pipelines](studio/docs/screenshots/pipelines.png) | Pipeline Investigation workspace: PipelineRuns, TaskRuns, status, logs, and RCA report panel (Report ↔ Raw JSON). |
| ![Playground](studio/docs/screenshots/playground.png) | MCP Playground — tool picker, arguments, execution, raw response. |
| ![History](studio/docs/screenshots/history.png) | Session execution history. |
| ![Settings](studio/docs/screenshots/settings.png) | MCP URL, auth mode, and run instructions. |
| ![Dark mode](studio/docs/screenshots/dark-mode-overview.png) | Overview in dark theme. |

*RCA populated example:* When a failed PipelineRun is selected and **Run RCA** succeeds, the report panel renders Pharos `analyze_failed_pipeline` fields only (see unit test + golden fixture `tests/characterization/golden/analyze_failed_pipeline.json`). A live capture was validated internally on a Jenkins migration PipelineRun (see §5); root cause was **not** established when pod logs were unavailable.

### 5. Testing and validation

**Studio (local):**

```bash
cd studio && npm test
cd studio && npx tsc -p tsconfig.app.json --noEmit
cd studio && npm run build
```

- **16** Node unit tests across 5 suites (cluster groups incl. Studio vs kubeconfig isolation, auth status mapping, kubeconfig TLS, RCA report mapper, namespace-scope).
- Typecheck clean; production Vite build succeeds.
- No `lint` npm script in Studio V01 (not claimed).

**Pharos (regression spot-check):**

```bash
PYTHONHASHSEED=0 .venv/bin/python -m pytest \
  tests/characterization/test_list_namespaces_openshift_fallback.py \
  tests/characterization/test_disconnect_cluster.py \
  tests/test_source_error_contract.py -q
```

**Manual / OpenShift (2026-12-30, sanitized):**

- MCP streamable HTTP with bearer auth; **50 tools** listed; `_list_openshift_project_names` not registered as a tool.
- Connect Studio-managed cluster to prod-scale hub (`routingSource=rdu3`); prefer **(Studio)** inventory row when a kubeconfig row for the same API also appears.
- `list_namespaces` returned **72** accessible OpenShift projects via Projects fallback (core Namespace list 403).
- `list_pipelineruns` on `dno--reportportal-clusterqe` returned **3** Failed runs (matched `oc`).
- UI routes (`/`, `/clusters`, `/explorer`, `/pipelines`, `/playground`, `/history`, `/diagnostics`, `/settings`, `/investigate/logs`) returned HTTP 200 locally.
- **Not claimed:** full browser E2E, accessibility audit, or GitHub Actions green until CI runs on the PR.

**Sanitized validation example (Jenkins migration):**

On an internal Jenkins namespace, a **Failed** migration PipelineRun was investigated in Studio. Pod logs were unavailable (archived pods / no KubeArchive). Pharos `analyze_failed_pipeline` returned a structured report citing **TaskRun timeout** and incomplete evidence. Studio rendered the report as-is; **no definitive infrastructure root cause was claimed.**

### 6. Known limitations and future improvements

- Overview has investigation shortcuts + advanced MCP status JSON; it does **not** yet show session execution aggregates (History is session-only and only records Playground + guided calls).
- History has view/clear only — no copy/rerun loop yet (SCOPE follow-up).
- Playground shows input schema as JSON and takes freeform JSON args (not a generated form).
- Same API server can appear **twice** in inventory (kubeconfig identity vs Studio Connect) — prefer **(Studio)**; auto-merge needs a product decision.
- Large kubeconfigs produce noisy discovered sources until probed or disconnected.
- Pharos Python client TLS trust can still diverge from `oc` for some clusters — see `studio/docs/VALIDATION.md`.
- Explorer is functional but not full OpenShift Console parity.
- No embedded AI agent in V01.
- Optional: playwright-based screenshot script requires local `playwright` for regeneration (`studio/scripts/capture-pr-screenshots.mjs`).

### 7. Getting started

```bash
git checkout feature/pharos-studio-v01
uv sync   # or existing Pharos venv
cd studio && npm install
cd ..
export KUBECONFIG="$HOME/.kube/config"   # optional
./scripts/run-pharos-studio.sh
```

Open http://127.0.0.1:5173 → Settings should show MCP connected → **Clusters** → **Connect cluster** → select the **(Studio)** cluster and a project → **Pipeline Investigation** or **MCP Playground**.

Stop: `./scripts/stop-pharos-studio.sh`

Full detail: [studio/README.md](studio/README.md)

---

## New MCP Tool Checklist (if applicable)

N/A — no new MCP tools in this PR (`list_namespaces` behavior extended; OpenShift Projects helper is internal only).

## Testing

- [x] Tested locally with MCP client (Studio API proxy)
- [x] Tested with Kubernetes/OpenShift cluster (read-only smoke)
- [x] Added/updated unit tests
- [x] Targeted existing tests pass (see §5)
- [ ] Full Pharos CI suite / GitHub Actions on this PR (await workflow run after push)

## Checklist

- [x] Self-review; no credentials committed (`.cluster-credentials/`, `.env.local`, generated lumino yaml gitignored)
- [x] Documentation updated (`README.md`, `studio/README.md`, `studio/docs/*`)
- [ ] Mark Ready for Review only after CI reports on the PR and maintainer feedback on `server-mcp.py`

## Additional Notes

Please review Pharos core changes in `src/server-mcp.py` for connect/auth behavior and the OpenShift Projects fallback. Draft until GitHub Actions (or org-required checks) produce a visible result on this PR.
