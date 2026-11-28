# PJKT_NET_K · Network Knight

A senior-design cybersecurity monitoring project built with **FastAPI, React and SQLite**. Network Knight collects genuine operating-system evidence, applies explainable detection rules and presents alerts with the records that support them.

## Current release

**[AlphaBuild 4 — multi-computer monitoring](network_knight_alphabuild4/README.md)** adds enrolled Windows/Linux agents, company accounts and roles, device-health notifications, response deadlines, investigation workflows, normalized import/export, rule versioning and optional local AI integration.

The production dashboard is included. Start `network_knight_alphabuild4/Start-Network-Knight.cmd` on Windows; the first launch creates your administrator account and installs Python dependencies. Remote agents require reachable HTTPS and their own device credentials. No fabricated logs, shared default passwords or pretrained anomaly model are shipped.

Read the [setup guide](network_knight_alphabuild4/README.md), [architecture and requirement mapping](network_knight_alphabuild4/ARCHITECTURE.md), and [verification report](network_knight_alphabuild4/VERIFICATION.md). Real Windows collection, encrypted loopback ingestion, automated backend checks and browser layouts were verified. Real second-host/Linux trials, configured email delivery and real AI-model evaluation remain lab acceptance work; this is not presented as production-ready software.

## Release archive

| Release | Scope |
| --- | --- |
| [AlphaBuild 4](network_knight_alphabuild4/README.md) | Current development release: enrolled agents, company isolation, health/SLA, investigation, rules and optional local AI. |
| [AlphaBuild 3](network_knight_alphabuild3/README.md) | Local Windows monitoring with session-based log views and workstation-lock detection. |
| [AlphaBuild 2](network_knight_alphabuild2/README.md) | Unified startup, collector controls, health indicators and persistent service activity. |
| [AlphaBuild 1](network_knight_alphabuild1/README.md) | Earlier local Windows monitoring dashboard and event detection. |

Each release is preserved in its own folder. AlphaBuild 4 uses a separate database and does not modify older evidence. Runtime data, credentials, private certificates, dependencies and local verification screenshots are excluded from the repository.

## Project documentation

Browse the [documentation index](docs/README.md), [design material](docs/design/README.md), and [historical screenshots](assets/screenshots/). Historical reports describe the build available when they were written; current behavior and limitations are documented inside AlphaBuild 4.

## Provenance

This personal repository preserves builds 1–3 from the [team repository](https://github.com/kosse001/SeniorDesign) at commit `d8bd7c2`, followed by continued project development. It complements the [personal fork](https://github.com/Gummybro/SeniorDesign_alphabuilds). The project incorporates team materials, starter sources and third-party libraries. Library licenses remain those of their respective authors.
