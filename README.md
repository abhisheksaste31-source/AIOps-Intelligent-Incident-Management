# AIOps Intelligent Incident Management

AI-powered incident investigation and rule-based self-healing on AWS EC2 using Gemini AI, RAG, ChromaDB, Prometheus, Alertmanager, Python Flask, Paramiko and Slack.

![Python](https://img.shields.io/badge/Python-3.9-blue) ![AWS](https://img.shields.io/badge/AWS-EC2-orange) ![Gemini](https://img.shields.io/badge/AI-Gemini-blue) ![Status](https://img.shields.io/badge/Lab-end--to--end%20tested-green)

## Overview

The platform monitors Linux infrastructure, receives Prometheus alerts, gathers live metrics and SSH evidence from the affected server, performs allowlisted recovery when enabled, retrieves operational runbooks and generates an AI-assisted incident report for Slack. Gemini does not execute commands directly. The project is a functional lab, not a production-ready service.

## Architecture

![Project architecture](architucture/architecture.png)

The workflow below describes the implemented Gemini-based lab. The uploaded architecture illustration is provided as a visual reference.

```mermaid
flowchart TD
    A[AWS EC2: TEST-1 and TEST-2] --> B[Node Exporter]
    A --> C[Nginx Exporter on TEST-1]
    B --> D[Prometheus]
    C --> D
    D --> E[Alertmanager]
    E --> F[Flask AIOps webhook]
    F --> G[Prometheus metrics and SSH evidence]
    G --> H[Rule-based remediation and verification]
    H --> I[RAG retrieval]
    K[Nginx runbook] --> L[Gemini embeddings and ChromaDB]
    L --> I
    I --> J[Gemini incident analysis]
    J --> M[Slack incident report]
```

## Project highlights

- Automated EC2 discovery and infrastructure monitoring.
- Evidence-driven incident investigation using PromQL and SSH.
- Gemini-powered root cause analysis with runbook retrieval from ChromaDB.
- Allowlisted self-healing with service and metric verification.
- Slack incident reporting with remediation results.

## Implementation phases

| Phase | Capability |
|---|---|
| 1 | EC2 monitoring, Node Exporter, Prometheus, Alertmanager and Slack |
| 2 | Gemini analysis using live CPU, memory and disk metrics |
| 3 | Paramiko SSH investigation and server-specific evidence |
| 4 | Allowlisted automatic Node Exporter recovery |
| 5 | Nginx monitoring, automatic recovery, Gemini embeddings and ChromaDB runbook retrieval |

## Technology stack

AWS EC2, Amazon Linux, IAM, Prometheus, PromQL, Alertmanager, Node Exporter, Nginx Exporter, Python, Flask, Paramiko, Google Gen AI SDK, Gemini, ChromaDB, LangChain text splitters, systemd and Slack webhooks.

## Repository layout

```text
architucture/             Architecture and project screenshots
aiops/                    Python application and inventory template
knowledge/                Operational runbooks
prometheus/               Scrape configuration and alert rules
alertmanager/             Webhook routing configuration
nginx/                    Local stub_status configuration
systemd/                  AIOps and Nginx Exporter units
.env.example              Environment template
requirements.txt          Captured Python dependencies
```

## Deployment guide

### 1. Infrastructure prerequisites

Use one monitoring EC2 instance and two Linux targets named `TEST-1` and `TEST-2`. Install Prometheus and Alertmanager on the monitoring instance and Node Exporter on both targets. The supplied configurations assume these components are already installed as systemd services. Install compatible binaries from their official releases for your CPU architecture. Set the EC2 tag `monitor=node_server` and the Name tag to the exact inventory name. Attach an IAM role allowing Prometheus to describe EC2 instances (`ec2:DescribeInstances`). Change the region in the supplied configuration if needed.

Allow TCP 22, 9100 and (TEST-1 only) 9113 from the monitoring security group to the targets. Restrict management access to trusted administrators. Keep Flask port 5000 and the Nginx status endpoint on loopback; do not expose Prometheus or Alertmanager publicly.

### 2. Install AIOps on the monitoring server

Clone the repository:

```bash
git clone https://github.com/abhisheksaste31-source/AIOps-Intelligent-Incident-Management.git
cd AIOps-Intelligent-Incident-Management
```

Run the following commands from its root. The current code uses absolute paths under `/opt/aiops` and a dedicated root SSH key. Run the deployment as root on a dedicated lab server.

```bash
mkdir -p /opt/aiops/knowledge
install -m 644 aiops/*.py /opt/aiops/
cp knowledge/*.txt /opt/aiops/knowledge/
install -m 600 .env.example /opt/aiops/.env
install -m 600 aiops/servers.json.example /opt/aiops/servers.json
python3 -m venv /opt/aiops/venv
/opt/aiops/venv/bin/python -m pip install -r requirements.txt
```

Edit `/opt/aiops/.env` with your own Gemini API key and Slack incoming webhook. Replace the inventory placeholders with actual private IPs. The dependency snapshot was tested with Python 3.9; use a compatible environment for reproduction and plan an upgrade to a supported Python release.

| Variable | Purpose |
|---|---|
| GEMINI_API_KEY | Gemini API credential |
| SLACK_WEBHOOK | Slack incoming webhook |
| GEMINI_MODEL | Tested: gemini-3.1-flash-lite |
| GEMINI_EMBEDDING_MODEL | Tested: gemini-embedding-001 |
| GEMINI_FALLBACK_MODELS | Optional comma-separated fallback models |
| PROM_URL | Prometheus API URL |
| AUTO_REMEDIATE | false by default; true enables allowlisted recovery |

Model availability depends on the API account. Use a compatible embedding model consistently for ingestion and retrieval.

### 3. Configure SSH

```bash
ssh-keygen -t rsa -b 4096 -f /root/.ssh/aiops_rsa
```

Do not overwrite an existing key. Append the public key to the `ec2-user` authorized_keys file on each target using your existing trusted access. Verify host fingerprints independently and establish known_hosts entries as root on the monitoring server. Test SSH using the dedicated key. Configure narrowly scoped passwordless sudo for the exact recovery and diagnostic commands required by the code; avoid blanket NOPASSWD permissions in production.

### 4. Configure Nginx on TEST-1

On Amazon Linux 2023:

```bash
sudo dnf install -y nginx
sudo systemctl enable --now nginx
```

Copy `nginx/status.conf` from the repository to `/etc/nginx/conf.d/status.conf` on TEST-1. Validate with `sudo nginx -t` and reload Nginx. Install the Nginx Prometheus Exporter binary at `/usr/local/bin/nginx-prometheus-exporter` (lab tested v1.1.0, Linux amd64). Copy `systemd/nginx-exporter.service` to `/etc/systemd/system/` on TEST-1.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now nginx-exporter
curl -fsS http://127.0.0.1:9113/metrics | grep '^nginx_up '
```

### 5. Configure Prometheus and Alertmanager

On the monitoring server, copy the supplied YAML files into the corresponding `/etc/prometheus/` and `/etc/alertmanager/` directories after backing up existing configurations. Replace `TEST_1_PRIVATE_IP` in the Nginx scrape target before installation. Ensure service users can read the files and service arguments reference these paths.

```bash
promtool check config /etc/prometheus/prometheus.yml
promtool check rules /etc/prometheus/alert.rules.yml
amtool check-config /etc/alertmanager/alertmanager.yml
systemctl restart prometheus alertmanager
```

Alertmanager sends firing alerts to `http://localhost:5000/alert`. Verify targets and rules in Prometheus. The supplied alert design monitors target availability, CPU, memory, root disk and Nginx health. Resource thresholds in the lab are 80%.

### 6. Initialize RAG

```bash
cd /opt/aiops
source venv/bin/activate
set -a
source .env
set +a
python rag_store.py
```

The runbook is split into overlapping chunks, embedded using Gemini and stored in persistent ChromaDB. Retrieval supplies operational context to Gemini incident analysis. The tested Nginx runbook produced two chunks. The vector database is generated locally, not committed to Git.

### 7. Start the AIOps service

From the repository root on the monitoring server:

```bash
install -m 644 systemd/aiops.service /etc/systemd/system/aiops.service
systemctl daemon-reload
systemctl enable --now aiops
curl -fsS http://127.0.0.1:5000/health
journalctl -u aiops -f
```

## Remediation safety

| Alert | Implemented action |
|---|---|
| InstanceDown | Restart Node Exporter only when the target is confirmed down and service is inactive or failed |
| NginxDown | On TEST-1, verify exporter availability, confirm stopped service, validate Nginx configuration, then start Nginx |
| HighCPUUsage | Investigation and recommendations only |
| HighMemoryUsage | Investigation and recommendations only |
| HighDiskUsage | Investigation and recommendations only |

Recovery requires SSH service checks and a subsequent Prometheus metric recovery. A five-minute in-memory cooldown limits repeated attempts. AI-generated commands are not executed. RAG retrieval occurs after deterministic remediation. The application does not automatically delete logs, drop caches, kill processes or modify Kubernetes workloads.

## End-to-end lab validation

After confirming monitoring and SSH access, enable `AUTO_REMEDIATE=true` in the deployed `.env` and restart AIOps. Only test on a disposable lab target. Stop Nginx on TEST-1:

```bash
sudo systemctl stop nginx
```

Watch monitoring-server logs and verify recovery on TEST-1:

```bash
systemctl is-active nginx
curl -fsS http://127.0.0.1:9113/metrics | grep '^nginx_up '
curl -I --max-time 5 http://127.0.0.1:80
```

If recovery fails, inspect the logs and restore the service with `sudo nginx -t && sudo systemctl start nginx`.

### Observed incident results — 26 November 2026

| Measurement | Observed result |
|---|---|
| Alert | NginxDown, TEST-1, critical |
| Remediation | Start nginx.service |
| Metric before / after | 0 / 1 |
| Recovery verification stage | 21 seconds |
| Alert receipt to Slack delivery | 33 seconds |
| RAG retrieval | Successful |
| Gemini analysis | Successful |
| Slack delivery | Successful |
| Webhook response | HTTP 200 |
| SSH evidence | Partial |

These are timestamps from one lab incident, not an availability SLA or benchmark. The 33 seconds exclude alert detection time. Full website health is not established by nginx_up alone.

## Project screenshots

### Prometheus monitoring

![Prometheus monitoring](architucture/Prometheus.png)

### Slack incident notification

![Slack incident notification](architucture/slack_message.png)

## Troubleshooting and limitations

- Check `journalctl -u aiops -f` and Prometheus targets for failures.
- Verify exact inventory labels, SSH host keys, permissions and network access.
- If RAG retrieval fails, verify the ChromaDB client and collection initialization, embedding model and existing document count.
- ChromaDB telemetry and Gemini thought_signature warnings were non-blocking in the successful test. Python 3.9 is end-of-life.
- SSH evidence was partial in the final incident; individual failed commands require review.
- Processing is synchronous; persistent queues, deduplication, durable cooldowns, production WSGI deployment and least-privilege service identities are future improvements.

## Security

Never commit `.env`, private SSH keys, actual inventory, Slack webhook URLs, vector databases or backup files. Rotate any previously exposed credentials. Review logs and screenshots for secrets before publishing. Default remediation is disabled in the example environment.

## Author

**Abhishek Saste** — AWS Cloud & DevOps project portfolio.

- [LinkedIn](https://www.linkedin.com/in/abhisheksaste)
- [GitHub](https://github.com/abhisheksaste31-source)
- [Project repository](https://github.com/abhisheksaste31-source/AIOps-Intelligent-Incident-Management)

