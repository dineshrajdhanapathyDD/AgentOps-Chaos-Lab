# AgentOps Chaos Lab

> AI-driven chaos engineering platform where multiple specialized agents investigate deliberately injected failures across AWS infrastructure.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        CHAOS ENGINE                               │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────┐    │
│  │ Failure  │  │ Injector │  │ Monitor  │  │     CLI      │    │
│  │ Library  │  │ (16 types│  │(CW/CT/ECS│  │ (Rich output)│    │
│  │          │  │  6 cats) │  │  Lambda) │  │              │    │
│  └──────────┘  └──────────┘  └──────────┘  └──────────────┘    │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     PLANNER / ORCHESTRATOR                        │
│         Dispatches agents based on failure category               │
│         Correlates findings into unified report                   │
└──────┬──────┬──────┬──────┬──────┬──────┬───────────────────────┘
       │      │      │      │      │      │
       ▼      ▼      ▼      ▼      ▼      ▼
┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐┌────────┐
│Infra   ││Security││ Cost   ││Deploy  ││  MCP   ││Recovery│
│Agent   ││Agent   ││Agent   ││Agent   ││Health  ││Agent   │
│        ││        ││        ││        ││Agent   ││        │
└────────┘└────────┘└────────┘└────────┘└────────┘└────────┘
       │      │      │      │      │      │
       └──────┴──────┴──────┴──────┴──────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                   UNIFIED ROOT CAUSE REPORT                       │
│  (Markdown / JSON / HTML with timeline + recovery plan)          │
└─────────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### 1. Install Dependencies

```bash
cd chaos-lab
pip install boto3 pyyaml rich jinja2 requests
```

### 2. Run the Demo (No AWS Required — Simulated Mode)

```bash
python -m chaos_engine.cli demo
```

This runs the full pipeline in simulated mode:
- Injects a random failure
- Scans for symptoms
- Dispatches 6 specialized agents
- Produces a root cause report

### 3. List All Failures

```bash
python -m chaos_engine.cli list
```

### 4. Inject a Specific Failure

```bash
python -m chaos_engine.cli inject --failure-id lambda-001
```

### 5. Run Full Investigation

```bash
python -m chaos_engine.cli investigate
```

---

## Run Against Real AWS (Live Mode)

See [RUN-ME-FIRST findings.md](./RUN-ME-FIRST%20findings.md) for the complete deployment and execution guide.

```bash
# Deploy infrastructure
cd infra
aws cloudformation deploy \
  --template-file deploy-minimal.yaml \
  --stack-name chaos-lab-minimal \
  --capabilities CAPABILITY_NAMED_IAM \
  --region us-east-1

# Inject real failures
python inject-failure.py all

# Wait 2-3 minutes for alarms to fire
# Then ask the DevOps Agent to investigate (see devops-agent-questions.md)

# Rollback when done
python inject-failure.py rollback
```

---

## Project Structure

```
chaos-lab/
├── README.md                          ← You are here
├── RUN-ME-FIRST.md                    ← Full deployment + execution guide
├── devops-agent-questions.md          ← Questions for DevOps Agent chat
├── pyproject.toml                     ← Python project config
├── config.yaml                        ← Runtime configuration
│
├── chaos_engine/                      ← Core chaos engineering engine
│   ├── __init__.py
│   ├── failures.py                    ← 16 failure types across 6 categories
│   ├── injector.py                    ← Simulated + live injection
│   ├── monitor.py                     ← Multi-source signal scanning
│   └── cli.py                         ← Rich CLI interface
│
├── agents/                            ← AI investigation agents
│   ├── __init__.py
│   ├── base_agent.py                  ← Shared base class
│   ├── orchestrator.py                ← Planner + dispatcher
│   ├── infrastructure_agent.py        ← Compute, networking, health
│   ├── security_agent.py              ← IAM, secrets, CloudTrail
│   ├── cost_agent.py                  ← Waste, budget, optimization
│   ├── deployment_agent.py            ← CFN drift, images, artifacts
│   ├── mcp_health_agent.py            ← MCP connectivity, schemas
│   └── recovery_agent.py             ← Prioritized recovery plans
│
├── mcp_servers/                       ← MCP server (tool access for agents)
│   ├── __init__.py
│   └── chaos_lab_server.py            ← 8 tools via stdio JSON-RPC
│
├── notifications/                     ← Alerting integrations
│   ├── __init__.py
│   ├── slack_notifier.py              ← Slack Block Kit messages
│   └── cloudwatch_alerts.py           ← Custom metrics + alarms
│
├── reports/                           ← Report generation
│   ├── __init__.py
│   └── report_generator.py            ← Markdown/JSON/HTML reports
│
├── runbooks/                          ← Operational playbooks
│   ├── mcp_server_recovery.md
│   ├── lambda_timeout_recovery.md
│   ├── iam_credential_recovery.md
│   └── cloudformation_drift_remediation.md
│
├── infra/                             ← AWS infrastructure
│   ├── template.yaml                  ← Full CloudFormation (ECS + Lambda)
│   ├── deploy-minimal.yaml            ← Minimal stack (Lambda only, free tier)
│   └── inject-failure.py              ← Live failure injection script
│
└── tests/                             ← Test suite
    ├── __init__.py
    ├── test_chaos_engine.py           ← Engine tests
    └── test_agents.py                 ← Agent tests
```

---

## How the Agents Work

### Base Agent Pattern

Every agent follows the same pattern defined in `agents/base_agent.py`:

```python
from agents.base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

class MyAgent(BaseInvestigationAgent):
    def __init__(self):
        super().__init__("My Agent", model_id="us.anthropic.claude-sonnet-4-20250514")

    @property
    def system_prompt(self) -> str:
        return "You are a specialist in..."

    def get_tools(self) -> list:
        return ["aws_cloudwatch", "aws_ecs"]

    def investigate(self, incident_context: dict) -> AgentReport:
        # Use tools, analyze signals, return findings
        return self._simulate_investigation(incident_context)

    def _generate_simulated_findings(self, ctx: dict) -> list[AgentFinding]:
        return [AgentFinding(
            agent_name=self.agent_name,
            category="my_category",
            severity="high",
            title="Found Something",
            description="Detailed explanation",
            recommendations=["Fix step 1", "Fix step 2"],
            confidence=0.9,
        )]
```

### Orchestrator Flow

```python
from agents.orchestrator import PlannerAgent

# Create orchestrator
planner = PlannerAgent()

# Feed it an incident (from ChaosMonitor)
incident = {
    "incident_id": "INC-0001",
    "likely_category": "mcp_failures",
    "confidence": 0.85,
    "signals": [...],
    "affected_services": ["ECS", "Lambda"],
}

# Run full investigation (dispatches all relevant agents)
report = planner.investigate(incident)

# Get markdown output
print(report.to_markdown())
```

### Agent Dispatch Logic

The orchestrator decides which agents to dispatch based on failure category:

| Failure Category | Agents Dispatched |
|-----------------|-------------------|
| `mcp_failures` | MCP Health, Infrastructure, Recovery |
| `iam_failures` | Security, Infrastructure, Recovery |
| `deployment_failures` | Deployment, Infrastructure, Recovery |
| `data_failures` | Infrastructure, MCP Health, Recovery |
| `networking_failures` | Infrastructure, Deployment, Recovery |
| `agent_failures` | MCP Health, Security, Recovery |
| `unknown` | ALL agents |

---

## Failure Library (16 Types)

| ID | Name | Category | Severity |
|----|------|----------|----------|
| mcp-001 | Broken MCP Server Connection | MCP | High |
| mcp-002 | Incorrect Tool Schema / Version Mismatch | MCP | Medium |
| mcp-003 | Agent Memory Corruption | Agent | High |
| iam-001 | Missing Secrets Manager Secret | IAM | High |
| iam-002 | Expired IAM Credentials | IAM | Critical |
| deploy-001 | CloudFormation Drift | Deployment | Medium |
| deploy-002 | Corrupted Deployment Artifact | Deployment | High |
| deploy-003 | Wrong Container Image Tag | Deployment | High |
| net-001 | API Gateway Integration Failure | Networking | High |
| net-002 | EventBridge Rule Disabled | Networking | Medium |
| net-003 | Dead-Letter Queue Overflow | Networking | High |
| data-001 | Vector Database Index Unavailable | Data | High |
| data-002 | Embedding Model Mismatch | Data | Medium |
| data-003 | Bedrock Model Access Denied | Data | Critical |
| mon-001 | CloudWatch Alarm Misconfiguration | Networking | Medium |
| lambda-001 | Lambda Timeout (CPU Starvation) | Deployment | High |

---

## MCP Server

The chaos lab exposes tools via MCP protocol for AI agent consumption:

```bash
# Run MCP server (stdio transport)
python -m mcp_servers.chaos_lab_server
```

Available tools:
- `chaos_inject_failure` — Inject a specific failure
- `chaos_inject_random` — Random injection with optional category filter
- `chaos_monitor_scan` — Scan for active signals
- `chaos_get_incidents` — Get correlated incidents
- `chaos_investigate` — Trigger full multi-agent investigation
- `chaos_list_failures` — List available failure types
- `chaos_rollback` — Undo all injections
- `chaos_get_report` — Get latest investigation report

---

## Notifications

### Slack
Set `SLACK_WEBHOOK_URL` environment variable to receive:
- Injection alerts (when failures are injected)
- Incident notifications (when signals are correlated)
- Investigation reports (when analysis completes)
- Recovery confirmations (when rollback succeeds)

### CloudWatch Custom Metrics
Published to namespace `AgentOps/ChaosLab`:
- `FailureInjected` — Count of injections by category/severity
- `SignalsDetected` — Count of detected signals by source
- `InvestigationDuration` — Time to complete investigation
- `RecoveryAttempts` — Recovery success/failure count

---

## Running Tests

```bash
cd chaos-lab
python -m pytest tests/ -v
```

---

## DevOps Agent Integration

See [devops-agent-questions.md](./devops-agent-questions.md) for the complete guide on using the AWS DevOps Agent to investigate injected failures.

The key insight: after injecting failures with `inject-failure.py`, the DevOps Agent can query real CloudWatch alarms, CloudTrail events, and Lambda metrics to perform its own investigation — validating (or extending) the findings from our local agent pipeline.

---

## Cleanup

```bash
# Remove all AWS resources
aws cloudformation delete-stack --stack-name chaos-lab-minimal --region us-east-1
```
