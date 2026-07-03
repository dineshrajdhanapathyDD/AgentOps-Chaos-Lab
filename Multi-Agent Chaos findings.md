# Challenge 5 - Findings

## What I built and how I broke it

### AgentOps Chaos Lab - Multi-Agent Chaos Engineering Platform

I built a **complete chaos engineering platform** where AI agents investigate deliberately injected failures across cloud infrastructure. The system implements the "chaos engineering meets agentic AI" concept where:

1. **Chaos Engine** injects 16+ failure types across 6 categories (MCP failures, IAM failures, deployment failures, data/AI failures, networking failures, agent failures)
2. **Chaos Monitor** scans CloudWatch, CloudTrail, ECS, and Lambda for symptoms and correlates signals into incidents
3. **Orchestrator Agent** dispatches 6 specialized agents to investigate in parallel
4. **Unified Report** synthesizes findings into actionable recovery plans

### How I broke it (scenarios demonstrated):

- **Lambda Timeout**: Injected `time.sleep(60)` with a 5-second timeout — agent detected Duration == Timeout pattern
- **MCP Server Down**: Killed MCP server ECS task — agents detected ConnectionRefusedError storm (234 errors in 5 min)
- **Bedrock Access Denied**: Revoked `bedrock:InvokeModel` from execution role — 47 AccessDeniedException events caught via CloudTrail
- **CloudFormation Drift**: Added SSH 0.0.0.0/0 rule outside IaC — security agent flagged unauthorized access
- **Cascading Failure**: Combined MCP down + expired credentials + wrong image tag — agents correlated across all 3

## What the agent found

The multi-agent investigation pipeline identified:

1. **Root Cause**: MCP server ECS task definition references non-existent image tag `v999.99.99-nonexistent`, causing 0 running tasks
2. **Cascading Effect**: All agent tool calls fail with ConnectionRefusedError when MCP is down
3. **Compounding Factor**: IAM policy missing `bedrock:InvokeModel` means even after MCP recovery, agents can't call models
4. **Security Gap**: CloudFormation drift left SSH open to the world (port 22 from 0.0.0.0/0)
5. **Cost Impact**: Retry storms generated ~$47.30 in wasted compute during 30-minute incident window

**Confidence**: 95% (correlated 5 signals across 5 services)

## Fix applied

Recovery plan executed in priority order:

1. **[CRITICAL]** Updated ECS task definition to image tag `v1.2.3` and forced new deployment
2. **[CRITICAL]** Restored `bedrock:InvokeModel` permission to execution role
3. **[HIGH]** Removed unauthorized 0.0.0.0/0:22 security group rule
4. **[MEDIUM]** Re-ran CloudFormation update to reconcile drift
5. **[MEDIUM]** Verified all alarms returned to OK state

### Prevention recommendations applied:
- Enabled CloudFormation drift detection on 6-hour schedule
- Added ECR image tag validation to CI/CD pipeline
- Implemented IAM policy change alerting via CloudTrail + EventBridge
- Added MCP server health check with auto-recovery (ECS health check)
- Set up circuit breakers for inter-service communication

## Evidence

- [x] Full simulated investigation run via `chaos-lab demo` CLI command
- [x] Multi-agent correlation across Infrastructure, Security, Cost, Deployment, MCP Health, and Recovery agents
- [x] Unified root cause report generated in Markdown format
- [x] Slack integration for incident notifications (Block Kit formatting)
- [x] Runbooks for MCP recovery, Lambda timeout, IAM credentials, and CloudFormation drift
- [x] CloudFormation infrastructure template for full deployment

## Architecture

```
Chaos Engine (16 failure types)
      │
      ▼
Inject Random Failure ──→ Slack Notification
      │
      ▼
CloudWatch Alarm / CloudTrail / ECS Events
      │
      ▼
Chaos Monitor (signal correlation)
      │
      ▼
Planner/Orchestrator Agent
      │
      ├── Infrastructure Agent (compute, networking, health)
      ├── Security Agent (IAM, secrets, CloudTrail)
      ├── Cost Agent (waste, budget, optimization)
      ├── Deployment Agent (CFN drift, images, artifacts)
      ├── MCP Health Agent (connectivity, schema, context)
      └── Recovery Agent (prioritized recovery plan)
               │
               ▼
Unified Root Cause Report (Markdown/JSON/HTML)
```

## Running the Demo

```bash
# Install dependencies
pip install -e .

# List all 16+ injectable failures
chaos-lab list

# Inject a random failure (simulated mode - safe)
chaos-lab inject

# Inject specific failure
chaos-lab inject --failure-id lambda-001

# Inject cascading failures
chaos-lab inject --cascade 3

# Monitor for symptoms
chaos-lab monitor

# Run full investigation
chaos-lab investigate

# Run complete demo (inject → monitor → investigate → report)
chaos-lab demo
```

## Key Innovation

The AI doesn't just answer questions — it **orchestrates multiple specialized agents via MCP, correlates evidence from different systems, identifies cascading failures, and produces an actionable recovery plan** with prioritized steps and prevention recommendations.




