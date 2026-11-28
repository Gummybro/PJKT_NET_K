# Network Knight · AlphaBuild 4

**Real security events. Multiple enrolled computers. One company-scoped dashboard.**

Network Knight is a FastAPI + React monitoring application for the senior-design project. This release adds individual Windows/Linux agents, company accounts and roles, device-health alerts, response deadlines, normalized evidence exchange, investigation notes, versioned rules and optional local AI. SQLite persists the evidence and configuration.

The included React production build runs directly from FastAPI. **No fake events, sample logs, default password or trained model is installed.** Earlier release folders and databases remain separate.

## Start on your Windows / Lenovo laptop

1. Download this repository using **Code → Download ZIP**, extract it, and open `network_knight_alphabuild4`. Prefer a normal local folder such as `C:\NetworkKnight\network_knight_alphabuild4`; avoid synchronizing a running SQLite database through OneDrive.
2. Install **Python 3.11 or 3.12 for Windows** with the Python launcher (`py`). Node.js is **not needed** to run the included dashboard.
3. If an older Network Knight server is running on port 8787, stop its terminal with **Ctrl+C** first. Do not delete its data.
4. Right-click **Start-Network-Knight.cmd → Run as administrator** for Windows Security log access. Standard launch can read whatever your Windows permissions allow; unavailable channels are reported as degraded.
5. On first launch, enter your company name, administrator username and a password of 12–256 characters. Password typing is hidden. There is no shared/default password.
6. First launch creates `.venv` and installs the pinned Python packages; internet is needed once. Later launches reuse the environment.
7. Your browser opens **http://127.0.0.1:8787/**. Sign in using the account you just created.
8. Open **Devices**. This laptop is enrolled automatically. Check its contact time, source errors and Defender/firewall observations. Genuine recent Windows records begin appearing in **Event logs**.

Keep the terminal open. Closing the browser does not stop collection; closing the server terminal stops the server and its local agent. Windows restart preserves the saved database, accounts and outbox, but this alpha does **not** install a boot service. Start the command again after reboot.

For a different local port:

```powershell
.\Start-Network-Knight.cmd --port 8788
```

Dashboard administration requires an **admin account**, regardless of whether the command window is elevated. Windows elevation governs which OS logs the collector may read. Viewer accounts cannot change settings; analysts can investigate/export; administrators manage devices, users, policies, imports and rules.

## What to show your professor

- **Devices:** authenticated computers, contact status, source errors, protection checks, collection controls and recovery history.
- **Event logs:** search, device/severity/account/IP/source/time filters, expandable source evidence and session views. Admin “Start session from zero” resets only the view boundary; it does not delete events.
- **Alerts:** visible severity/status, linked evidence, assignment, investigation notes and separate Acknowledge / Resolve / Reopen buttons.
- **Overview:** collection health, event counts, overdue response notifications and background-analysis status.
- **Detection rules:** enabled built-in rules, custom rules, historical backtests, versions and rollback.
- **Reports:** filtered event totals, plain-language summary, current company alert counts, collection history and response notifications. Download JSON or print to PDF.
- **Administration:** company users, separate companies, severity policies, optional AI configuration, training/activation and audit history.

For a simple genuine demonstration, lock an authorized Windows lab workstation when its Security auditing permits event 4800, or stop a remote agent and show the missed-contact alert after 90 seconds. Network Knight does not change antivirus/firewall settings. An authorized protection-state test must be performed manually on the lab device and protection restored afterward. A disabled Defender observation creates `WIN-010`; another antivirus product is not assessed by that check.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the requirements mapping, database explanation, code map and professor walkthrough. See [VERIFICATION.md](VERIFICATION.md) for what was actually tested.

## Add a second computer, including another network

The server computer stays on and runs the dashboard. Every monitored computer runs its own agent, which sends events **outbound** to the server. Agents do not need inbound ports. They can be on different physical networks if they can reach the server through a private VPN or another approved route. `127.0.0.1` always means the computer you are currently using; it cannot address your friend's server.

A private VPN such as Tailscale can connect computers across networks; follow its [official setup guide](https://tailscale.com/docs/how-to/quickstart) to join the authorized devices and restrict access. Network Knight still requires HTTPS for remote agents. Do not expose this alpha directly to the public internet.

### Prepare HTTPS on the server

The example below uses **100.64.1.10** as a placeholder server VPN IP. Replace it with the server's actual reachable IP everywhere. A trusted DNS certificate also works.

1. Install Git for Windows if OpenSSL is unavailable. The certificate helper recognizes its standard `C:\Program Files\Git\mingw64\bin\openssl.exe` installation.
2. Stop the local Network Knight terminal. In PowerShell inside the build folder, generate a private lab certificate:

```powershell
py -3 tools/create_lab_certificate.py --hostname knight-lab --ip 100.64.1.10
```

This creates `certs/ca.pem`, `certs/server.pem` and private keys. It does not change firewall rules or install a trusted certificate. Files are excluded from Git. Certificates expire in 180 days; the helper refuses to overwrite existing keys. Protect the folder so only the server operator can read its private keys. **Share only `ca.pem`; never share `ca-key.pem` or `server-key.pem`.**

3. For a lab browser to trust this specific lab CA, inspect the CA from your own server, then run on that browser's Windows computer:

```powershell
certutil -user -addstore Root .\certs\ca.pem
```

This explicitly adds the lab CA to that Windows user's trust store. Only trust a CA you created or received through your team's trusted channel. Agents can instead trust the supplied PEM file without changing the OS trust store.

4. Start the server with HTTPS:

```powershell
.\Start-Network-Knight.cmd --host 0.0.0.0 --hostname 100.64.1.10 --cert certs/server.pem --key certs/server-key.pem --ca certs/ca.pem
```

The local agent uses the same HTTPS endpoint. If your server needs a distinct local route, supply `--agent-url https://127.0.0.1:8787`; the generated certificate includes loopback. The browser URL is **https://100.64.1.10:8787/**.

5. If Windows Firewall blocks access, add a narrow inbound rule **on the server** from an elevated PowerShell. Replace the client example address with your actual authorized client's VPN IP; add more explicitly if required:

```powershell
New-NetFirewallRule -DisplayName 'Network Knight lab HTTPS' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8787 -RemoteAddress 100.64.1.11
```

Network Knight does not create firewall rules itself. Keep the VPN access rules and firewall limited to your test devices. To remove the example rule later:

```powershell
Remove-NetFirewallRule -DisplayName 'Network Knight lab HTTPS'
```

### Configure the second Windows computer

1. On the server dashboard, sign in as admin → **Devices → Enroll a computer**. Give it a recognizable name, choose Windows and copy its one-time credential.
2. On the second computer, install Python and extract a **clean repository download**. Do not copy the server's runtime folders or private certificate keys.
3. Copy only the server's `ca.pem` to a private local location, for example `C:\NetworkKnight\ca.pem`.
4. Right-click **Configure-Agent.cmd → Run as administrator**. Enter the server URL (`https://100.64.1.10:8787`), paste the device credential and enter the CA file's full path. Credential input is hidden. Configuration immediately starts the agent.
5. For subsequent runs, use **Start-Agent.cmd**, elevated when required for OS log access. The agent needs only Python's standard library; it does not need FastAPI, React or Node installed.
6. Keep its terminal open. Confirm the second device's heartbeat and real records on the server dashboard. Do not run both the standalone agent and an automatically started local agent for the same enrollment.

For local certificate validation failures, correct the hostname/SAN or CA path. Certificate verification cannot be bypassed with an “insecure” option. For revocation, rotate the device credential and re-run configuration, or retire the device to revoke it permanently. Existing evidence is preserved.

For a rotated **server laptop's automatically supervised agent**, stop the server, then run `py -3 agent/knight_agent.py --config backend/fleet-data/local-agent/config.json --configure` to update that existing configuration. Stop the standalone configuration run with Ctrl+C and restart the server normally. This is different from configuring a separate remote agent.

### Configure a Linux computer

This release supports **systemd journal (`journalctl`)**, including SSH authentication/system entries available to the service account. Distribution-specific plain-text log-file adapters are not included.

1. Enroll it as Linux in the same company's Devices page.
2. Install Python 3.10+ and copy the clean build plus the server's `ca.pem`.
3. In the build directory, configure/run with an account authorized to read the journal. For a controlled lab demonstration:

```bash
sudo python3 agent/knight_agent.py --configure
```

Enter the HTTPS server URL, the Linux device's own credential and the absolute CA PEM path. Subsequent runs use:

```bash
sudo python3 agent/knight_agent.py
```

Prefer a dedicated journal-reader account for sustained deployment. Protect `agent-data/config.json` and run later launches using the same account/config location. A Linux agent does not run Windows Defender checks. Its logs are normalized to the same shared event fields, and supported SSH/PAM failure messages feed the authentication rules.

## Collection controls and feedback

- Device heartbeat/collection runs roughly every 10 seconds plus OS query time. Server health and SLA checks run every 10 seconds independently of AI. The default missing-contact deadline is 90 seconds.
- A connected quiet source is not called offline. Configure overall/per-source inactivity deadlines in Devices when a source should produce regular events; `0` disables the overall silence check.
- Pause and maintenance retain queued records. On reconnect, the agent receives the saved policy before collecting. It remembers the last policy during outages/restarts.
- Separate local control commands remain: **Disable-Windows-Logging.cmd**, **Disable-Protection-Monitor.cmd**, and **Enable-All-Monitoring.cmd**. They prompt for dashboard admin credentials. Pausing/retiring specific remote devices is done in Devices.
- Standard-account Security-channel denial appears as **degraded**, never as successful monitoring. PowerShell queries are read-only; auditing is not enabled automatically.
- Agent outboxes persist to disk; accepted duplicates are safely acknowledged. The queue stops accepting new collection at its configured 100,000-record safety boundary and reports an error. It is not unlimited storage.
- Unknown account/IP means the source did not provide attribution. A Defender status observation is not evidence of who changed the setting. Network Knight does not invent those fields.

## Optional local AI and anomaly training

The rule engine works immediately. **AI is optional and starts unconfigured**, visibly reported in Overview and the alert investigation panel. No hosted provider/key is configured in this release.

1. Install Ollama using its [official local setup instructions](https://docs.ollama.com/quickstart). Select/download a local model appropriate for your laptop.
2. Disable its cloud features before processing logs. Set the user environment variable `OLLAMA_NO_CLOUD=1`, then fully quit/restart Ollama, as documented in the [local-only FAQ](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features). Keep its listener on loopback. Do not choose a cloud model.
3. In **Administration → Company policy**, set `ai_model` to the exact installed local model name. The integration checks `/api/show` metadata and rejects reported remote models before sending event evidence. It calls the local [generate endpoint](https://docs.ollama.com/api/generate) with bounded, structured requests.
4. Explanations run automatically and show their model, evidence IDs and uncertainty notice. Failed requests remain visible and retry. Scheduled proposals default to every 1,440 minutes and can run sooner on first configuration; no model download or rule generation is disguised as a built-in capability.
5. AI proposals remain inactive by default. Inspect their backtest and approve in Detection rules. Only an explicit `auto_activate: true` policy allows a candidate that passes mechanical validation to activate automatically. Validation is not a claim of detection accuracy.

The trainable anomaly baseline is separate from the language model. After collecting **at least 80 distinct active minutes of reviewed normal activity**, select the period in Administration and train a candidate. Review the saved feature/version/calibration record and activate it. Previous models remain available for rollback. Genuine labeled lab data is still needed to evaluate precision/recall and compare against rule-only detection. The implementation uses a transparent median/MAD model, not an untrained model labeled “AI.” See ARCHITECTURE for training/evaluation details and limitations.

## Response policies and email

Defaults include 20 high-severity alerts each unacknowledged for 120 minutes before a grouped escalation. Acknowledgement and resolution deadlines are independent. Admins can change thresholds per severity; changes also affect existing alert deadlines. Dashboard notifications work without email configuration.

For SMTP delivery, configure the server process environment and the company's `email` policy recipient. Use your approved SMTP service; do not place a password in source control:

```powershell
$env:NK_SMTP_HOST = 'smtp.your-provider.example'
$env:NK_SMTP_PORT = '587'
$env:NK_SMTP_FROM = 'knight@your-domain.example'
$env:NK_SMTP_USER = 'your-smtp-user'
$credential = Get-Credential -UserName $env:NK_SMTP_USER -Message 'SMTP credentials'
$env:NK_SMTP_PASSWORD = $credential.GetNetworkCredential().Password
.\Start-Network-Knight.cmd
```

SMTP requires STARTTLS with certificate verification. Missing configuration/delivery failures remain visible and retry with backoff. Actual provider delivery must be tested with your credentials. This example does not send any message by itself.

## Persistence, exchange and backups

- Server database: `backend/fleet-data/fleet.sqlite`.
- Local supervised agent queue/config: `backend/fleet-data/local-agent/`.
- Standalone agent queue/config: `agent-data/` (or the directory containing `--config`).
- Database backups: stop the server first, then copy the **entire** `backend/fleet-data` folder to protected storage, including any SQLite WAL/SHM files. Copy agent state only when its process is stopped. These folders contain private logs and credentials.
- Earlier builds keep their own databases. Alpha 4 does not silently migrate older logs into a different company or label old records as newly collected events.
- Export uses `format: network-knight-events`, `schema_version: 1`, scope metadata and a continuation cursor. The UI exports one page of up to 200 records; `GET /api/export?before=<next>` with the same filters continues. Files state their total and continuation. Do not mistake one page for a full archive.
- Imports require admin access and a chosen device in that admin's company. They retain original provenance, mark origin `import`, reject invalid rows and deduplicate repeat imports. Importing does not generate current alerts or affect contact status.
- Default event retention is 90 days by receipt time. Events linked to unresolved alerts are protected. Resolved-alert evidence can expire, and the alert view reports missing evidence. Alert/audit/notification history does not yet have its own retention compactor.

## Build and test

Inside this release folder, after setup:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
powershell.exe -NoProfile -ExecutionPolicy Bypass -File backend/tests/windows_rules.test.ps1
```

Unit fixtures use temporary databases only. They never populate the running dashboard. The PowerShell override applies only to that test process; it does not change the computer's saved execution policy.

To rebuild React, install Node.js 22.13+ and run:

```powershell
npm ci
npm run build
```

For a genuine local collection test in a separate, ignored verification database:

```powershell
.\.venv\Scripts\python.exe tools/verify_live.py
```

Use `--tls` after creating the lab certificates. For browser checks, run `tools/verify_live.py --serve` in one terminal, then `node tools/verify_browser.mjs` in another after `npm ci`. The test uses installed Chrome; set `NK_CHROME` to another compatible executable if needed. Verification credentials, screenshots and real records stay in `verification-local/`, excluded from source control.

## Current limits

This is an alpha for an authorized lab, not a production multi-company service. Verified locally: real Windows collection and protection reads, encrypted loopback transport, backend isolation/workflows and browser layouts. **A second physical computer, Linux journal collection on a real Linux host, cross-network operation, actual email delivery and real LLM output still require your configured lab acceptance test.** No throughput, AI accuracy or end-to-end latency guarantee is claimed. No automatic boot installation, remote shell, antivirus remediation, SSO/MFA, automatic model retraining or enterprise device management is included.

Keep runtime data, credentials, certificates, screenshots and `.env` files out of GitHub. The prebuilt dashboard and source are safe to distribute; your runtime folder is not part of the release.
