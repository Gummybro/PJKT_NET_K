# Network Knight AlphaBuild 4 — implementation map

This release implements the professor's consolidated requirements as an authenticated monitoring server plus enrolled agents. It is a senior-design alpha, with explicit configuration and validation limits.

```mermaid
flowchart LR
  W[Windows Event Log + Defender / Firewall] --> WA[Windows agent]
  L[Linux systemd journal] --> LA[Linux agent]
  WA --> Q1[SQLite disk outbox]
  LA --> Q2[SQLite disk outbox]
  Q1 -->|HTTPS + individual device credential| API[FastAPI server]
  Q2 -->|HTTPS + individual device credential| API
  API --> N[Normalize + tenant/device identity + deduplicate]
  N --> DB[(SQLite evidence and configuration)]
  N --> D[Enabled deterministic rules]
  D --> A[Evidence-linked alerts]
  DB --> H[Independent health and SLA worker]
  DB --> ML[Activated trained baseline]
  DB --> AI[Optional local Ollama worker]
  ML --> A
  AI --> P[Validated rule proposals / explanations]
  P -->|Admin approval or explicit automatic policy| D
  H --> Notify[Dashboard notifications / SMTP retry queue]
  DB --> UI[React dashboard with company-scoped sessions]
  A --> UI
  Notify --> UI
```

## Files and responsibilities

| File | Responsibility |
| --- | --- |
| `bootstrap.py` | Verify/install pinned Python dependencies and invoke the unified launcher. |
| `run.py` | First owner setup, local device enrollment, server/TLS configuration, browser and local-agent startup, shutdown. |
| `backend/fleet.py` | HTTP API, sign-in, role enforcement, tenant scoping, device/rule/model management, search, import/export and reports. |
| `backend/fleet_core.py` | SQLite schema and transactions, credential hashes, company/device records, ingestion, rule invocation, health/SLA evaluation, retention and audit trail. |
| `backend/normalization.py` | Validate common event fields and UTC times while preserving source details. |
| `backend/detection.py` | Explainable Windows and authentication rules. `WIN-010` detects observed disabled Defender state or the supported Defender event. `WIN-012` handles a real workstation lock. |
| `backend/fleet_ai.py` | Normal-activity training, model scoring/evaluation, local LLM explanations, scheduled rule proposals, validation and SMTP retry delivery. |
| `backend/protection_monitor.py` | Read-only PowerShell checks and protection-state transitions; legacy monitor helper tests also remain here. |
| `agent/knight_agent.py` | Remote agent, TLS validation, real OS adapters, persistent cursor/outbox transaction, retry and server-side collector controls. |
| `agent/windows-poll.ps1` | Bounded reads of four Windows channels; returns raw XML and proposed cursors to the agent. |
| `backend/collector/windows-event.ps1` | Windows source mapping, account/IP extraction and source-specific evidence. |
| `src/Fleet.tsx` / `src/fleet.css` | Authenticated responsive React interface, event/session browsing, alerts, devices, reports and administration. |
| `tools/manage_fleet.py` | Separate enable/disable commands using a dashboard administrator's credentials. |
| `tools/create_lab_certificate.py` | Generate private lab CA/server certificates without installing trust or changing firewalls. |
| `tools/verify_live.py` / `tools/verify_browser.mjs` | Isolated genuine-OS collection and browser verification. Runtime artifacts are ignored by Git. |

## Requirements and verification boundaries

| Requirement | Implemented | Remaining acceptance work |
| --- | --- | --- |
| FR1: company access | Separate company records; viewer/analyst/admin roles; owner can create a company; server-side scope on evidence, settings and mutations; hashed device credentials; rotation/revocation; session expiry. | External review before use with real businesses; no SSO/MFA. Server operators with filesystem access remain trusted. |
| FR2: devices and health | Windows/Linux enrollment; pause/resume/maintenance/retire; contact timeout; per-source silence settings; backlog/errors; state history; recovery notifications. | Genuine second-host and Linux distribution acceptance testing. No remote OS shell or arbitrary remediation. Health is collection/protection health, not CPU/disk telemetry. |
| FR3: normalized evidence | Common schema v1; original source details; receipt time; authoritative company/device identity; stable IDs; disk outbox; retries; retention protecting unresolved evidence. | Measured 3-device, 10-events/sec, 30-second latency trial. Linux currently supports systemd journal; other log-file adapters are not included. |
| FR4: investigation | Filters, newest-received paging, session views, admin reset retaining records, evidence, notes/assignment, distinguishable alert actions, versioned exchange, reconciled event reports. | Export UI is paged, 200 records per file; use continuation for full history. Reports label company-wide current alert counts separately from filtered event totals. |
| FR5: automatic analysis | Deterministic detection on ingestion; optional trained statistical baseline; automatic local LLM guidance, evidence-ID checks and visible retry states. | Collect/review genuine normal activity and train/activate a model. Held-out threat accuracy, latency and explanation quality are unmeasured. Live Ollama inference has not been field-tested in this release. |
| FR6: rule management | Versioned rules; enable/disable/device scope; backtest; rollback; scheduled local-model proposals; review or explicit policy activation; audit. | Real model-generated candidate quality and false-positive evaluation. Mechanical backtest is not proof a proposed security rule is accurate. |
| FR7: response deadlines | Severity-based acknowledgement/resolution targets; count thresholds; assigned analyst; persistent, grouped dashboard notices; configured SMTP with backoff. | Actual mail-server delivery and cross-network timing trial. SMTP retry is at-least-once; a crash after delivery can produce a repeated email. |

## Data model and trust

Server storage is `backend/fleet-data/fleet.sqlite`, separate from earlier builds' databases. WAL mode supports local concurrency; the engine serializes its shared connection with a re-entrant lock. `events` and `alerts` carry tenant and device scope. Correlation datasets are internal device IDs, so one company's events cannot contribute to another company's authentication rule. Device credentials determine ownership; payload tenant/host values cannot override it.

Passwords use PBKDF2-SHA256 with a random salt and 600,000 iterations. Browser sessions are random, stored hashed, expire after eight hours and use HttpOnly/SameSite=Strict cookies (Secure under TLS). Roles are checked by the API, not inferred from whether the terminal was elevated. Elevation is still necessary for some **Windows source permissions**. Mutations require a custom same-origin header. Remote launch refuses unencrypted HTTP. Proxy headers are not trusted. Allowed hosts are explicit. Source text is rendered as text, never executable HTML.

Events are real collected records or explicitly marked administrator-imported historical evidence. No sample dataset is bundled. Imported evidence does not generate current alerts, feed the anomaly baseline or update device liveness. Original imported ownership fields remain provenance only; destination ownership is derived from the administrator's company and selected enrolled device. Batches are atomic for live ingestion; imports report individual rejected rows. Agent queue and cursor changes share a transaction; server acknowledgement is required before dequeue. Oversized source records retain a labeled preview, not an unlabeled claim of complete raw evidence. Source rotation before collection or an exhausted 100,000-record outbox can cause a visible collection gap.

Workers run inside the server process. Health/SLA, email and AI have separate loops, so a model timeout cannot stop the contact/deadline loop. Timers and notification membership are persisted. Reopening an alert retains its original creation time; acknowledged/resolved counts as attended for acknowledgement, while acknowledgement alone does not stop the resolution clock. Policy changes apply to existing deadlines. Notification membership changes produce a new grouped notice; unchanged membership does not repeat every poll.

## AI training and ownership

The project team supplies an authorized lab activity timeline and labels real Windows/Linux data. No company's data is pooled with another company. This release chooses an inspectable **median/MAD statistical anomaly baseline**, rather than claiming a trained Isolation Forest exists. Four log-transformed minute features are learned: total events, failed sign-ins, distinct known accounts and high/critical counts. At least 80 active minutes are required. The earliest 75% of minute timestamps fit the baseline; the remainder calibrates a threshold. Zero-event minutes are handled by health monitoring rather than inferred as measured activity.

Training saves the time bounds, feature version, algorithm, dataset fingerprint, parameters and calibration counts. Candidate models need explicit admin activation and retain prior versions. Model scoring begins with records received after model creation and runs independently of the browser. A new model can be trained and activated later; automatic retraining/drift thresholds are **not implemented**. Window features use the full retained event minute for a device. Scores are deviations from normal, not attack probabilities.

`POST /api/models/{id}/evaluate` accepts `cases` containing `device`, a timezone-aware exact `minute`, and boolean `suspicious` labels. The endpoint rejects cross-company/no-evidence cases and periods overlapping training/calibration. It stores confusion counts, precision, recall and false-positive rate. Labels must come from the team's real activity timeline; no accuracy is claimed without that evaluation. A labeled, device-separated final test and a rule-only comparison remain project work.

Optional Ollama assistance is a separate pretrained model. The server checks model metadata before transmitting evidence and refuses reported remote/cloud models. The request uses a fixed loopback endpoint, no proxy, and no redirects. Configure Ollama itself with cloud disabled as described in the README. Generated text is labeled as fallible guidance; validating referenced IDs does not guarantee the prose is factually correct. Explanations use up to 12 linked evidence records, and rule proposals use action-frequency summaries from that company. Scheduled proposals cannot execute scripts. Backtesting checks supported syntax, source action, evidence matches and match-rate limits over up to 10,000 latest real records; it is not a substitute for human threat validation.

## Professor walkthrough

1. Open Devices and show the real agent's last contact, log-source status and protection checks.
2. Open Event logs, expand a genuine record and show the normalized fields plus retained XML/journal evidence.
3. Show `backend/detection.py` → `WIN-010`, `SINGLE` and `detect`; then `backend/protection_monitor.py` → `read_protection` and `protection_events`.
4. On an authorized lab computer, lock the workstation if Security auditing permits it; inspect the resulting `WIN-012` alert. The app never turns off antivirus itself. For an approved Defender-state demonstration, restore protection immediately after observing the real alert.
5. Stop an enrolled remote agent. After its contact deadline, show the device health alert and notification. Restart it and show recovery/history.
6. Explain the SQLite database above. Use an SQLite viewer in **read-only mode** and inspect `devices`, `events`, `alerts`, `health_history`, `notifications` and `audit`.
7. Show two company accounts in separate browser profiles. They must see only their own records; being the server owner does not bypass tenant-scoped evidence APIs.
8. Show the requirements table honestly: local collection is demonstrated, while real cross-network/Linux trials and trained-model accuracy still require the lab setup.
