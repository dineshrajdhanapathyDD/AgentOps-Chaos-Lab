# DevOps Agent — Investigation Questions Guide

> Use these questions in your DevOps Agent chat session to run a full Chaos Lab investigation.
> Copy-paste each question in sequence into the agent chat.

---

## How the Base Agent System Works (Local)

Before using the DevOps Agent, understand how our local multi-agent system works:

### Running the Local Agent Pipeline

```bash
cd "d:\github work\Challenge 5\chaos-lab"

# 1. The CLI injects a failure and monitors for symptoms
python -m chaos_engine.cli demo

# 2. Under the hood, this is what happens:
#    a) FailureLibrary selects a failure (16 types, 6 categories)
#    b) ChaosInjector injects it (simulated or live mode)
#    c) ChaosMonitor scans CloudWatch/CloudTrail/ECS/Lambda for signals
#    d) Monitor correlates signals into an Incident
#    e) PlannerAgent receives the incident
#    f) PlannerAgent dispatches specialized agents based on category:
#       - mcp_failures    → MCP Health + Infrastructure + Recovery
#       - iam_failures    → Security + Infrastructure + Recovery
#       - deployment_failures → Deployment + Infrastructure + Recovery
#       - etc.
#    g) Each agent investigates and returns AgentFindings
#    h) PlannerAgent correlates all findings into UnifiedReport
#    i) Report is rendered as Markdown with recovery plan
```

### Agent Execution Order

```
PlannerAgent.investigate(incident)
    │
    ├─→ InfrastructureAgent.investigate(context)
    │     └─→ Returns: ECS health, Lambda metrics, connectivity findings
    │
    ├─→ SecurityAgent.investigate(context)
    │     └─→ Returns: IAM failures, secrets issues, CloudTrail events
    │
    ├─→ CostAgent.investigate(context)
    │     └─→ Returns: Waste estimation, budget alerts, optimization
    │
    ├─→ DeploymentAgent.investigate(context)
    │     └─→ Returns: CFN drift, image tag issues, deployment timeline
    │
    ├─→ MCPHealthAgent.investigate(context)
    │     └─→ Returns: MCP connectivity, schema compatibility, context health
    │
    └─→ RecoveryAgent.investigate(context + all prior findings)
          └─→ Returns: Prioritized recovery plan with CLI commands
```

### Key Data Structures

```python
# Each agent produces findings like this:
AgentFinding(
    agent_name="Security Agent",
    category="iam_failure",
    severity="critical",          # low, medium, high, critical
    title="AccessDenied on bedrock:InvokeModel",
    description="47 errors from chaos-lab-execution-role...",
    evidence=[{"type": "cloudtrail", "data": {...}}],
    affected_resources=["arn:aws:iam::466742534146:role/chaos-lab-execution-role"],
    recommendations=["Restore bedrock:InvokeModel permission", ...],
    confidence=0.95,
)

# The orchestrator produces a unified report:
UnifiedReport(
    incident_id="INC-0001",
    root_cause="Wrong container image tag caused ECS task failures",
    root_cause_confidence=0.95,
    cascading_effects=["MCP server down", "All agent tools unavailable"],
    recovery_plan=[
        {"priority": "critical", "action": "Fix ECS image tag", "source_agent": "Deployment Agent"},
        {"priority": "high", "action": "Restore IAM policy", "source_agent": "Security Agent"},
    ],
    prevention_recommendations=[...],
)
```

---

## How This Connects to the DevOps Agent

The **local agents** work in simulated mode - they generate findings based on signal patterns.

The **DevOps Agent** queries **real AWS telemetry** - actual CloudWatch metrics, real CloudTrail events, live resource state.

By deploying infrastructure and injecting real failures, you can:
1. Run the local agent pipeline (shows the multi-agent orchestration)
2. Ask the DevOps Agent the same questions (shows real-time cloud investigation)
3. Compare findings (validates the agent architecture)

---

## Deployed Infrastructure (Account, us-east-1)

| Resource | ARN / Name | Current State |
|----------|-----------|---------------|
| Lambda | `chaos-lab-handler` | BROKEN (timeout — sleep 60s, limit 5s) |
| Lambda | `chaos-lab-cpu-spike` | Active (CPU stress test) |
| IAM Role | `chaos-lab-execution-role` | BROKEN (Bedrock access denied) |
| Secret | `chaos-lab/database-credentials` | DELETED (7-day recovery window) |
| Alarm | `ChaosLab-LambdaDuration` | ALARM (threshold 0.001ms) |
| Alarm | `ChaosLab-LambdaErrors` | ALARM (errors firing) |
| Dashboard | `ChaosLab-Overview` | Active |
| Stack | `chaos-lab-minimal` | CREATE_COMPLETE |

---

## Project Flow Diagram

```
YOU (locally)                          DevOps Agent (AWS cloud)
─────────────                          ─────────────────────────
1. Run chaos-lab inject                
   (simulates failure)                 
         │                             
         ▼                             
2. Describe the failure ──────────────→ 3. Agent queries CloudWatch,
   to DevOps Agent                        CloudTrail, ECS, Lambda
         │                                        │
         ▼                                        ▼
4. Agent responds with              ←── 5. Correlates signals,
   root cause + recovery                   maps topology
         │
         ▼
6. You apply the fix locally
   (update code, redeploy)
         │
         ▼
7. Ask agent to verify ──────────────→ 8. Agent confirms recovery
```

---

## Phase 1: Discovery & Setup

### Question 1 - Visibility Check

```
What AWS services do you have visibility into for my account in us-east-1? 
List the ECS clusters, Lambda functions, CloudWatch alarms, and any recent CloudTrail events 
you can access.
```

### Question 2 - Health Baseline

```
Give me a health check of my infrastructure in us-east-1. 
Are there any active CloudWatch alarms, ECS service issues, 
or Lambda function errors right now?
```

---

## Phase 2: Inject Failure & Report to Agent

**Run this locally first:**
```bash
cd "d:\github work\Challenge 5\chaos-lab"
python -m chaos_engine.cli inject --failure-id lambda-001
```

### Question 3 - Report the Incident

```
I'm seeing a critical incident in my Chaos Lab infrastructure:

- Lambda function "chaos-lab-handler" is timing out consistently 
  (configured timeout: 5 seconds, actual execution: 60 seconds)
- API Gateway is returning 504 Gateway Timeout errors
- The function has "import time; time.sleep(60)" injected into it
- CloudWatch alarm "ChaosLab-LambdaDuration" is in ALARM state

Can you investigate the root cause? Check the Lambda function metrics, 
invocation errors, and any downstream impact.
```

### Question 4 - Cascading Effects

```
What is the blast radius of this Lambda timeout? 
Which other services depend on this function? 
Is there an API Gateway integration that's affected? 
What about any Step Functions or EventBridge rules that invoke it?
```

---

## Phase 3: Multi-Failure Scenario

**Run this locally first:**
```bash
python -m chaos_engine.cli inject --cascade 3
```

### Question 5 - Report Cascading Failure

```
The situation has escalated. I now have multiple simultaneous failures:

1. ECS service "chaos-lab-mcp-server" has 0 running tasks 
   (image tag "v999.99.99-nonexistent" doesn't exist in ECR)
2. IAM role "chaos-lab-execution-role" is getting AccessDeniedException 
   when calling bedrock:InvokeModel (47 errors in CloudTrail)
3. Security group "chaos-lab-sg" has unauthorized SSH access 
   (port 22 open to 0.0.0.0/0) - this was NOT in our CloudFormation template

Can you correlate these failures? Are they related or independent? 
What's the order of recovery priority?
```

### Question 6 - Topology Mapping

```
Map the dependency topology for my chaos-lab services. 
Show me which services depend on the MCP server, 
which depend on Bedrock model access, and what the 
critical path is for the agent investigation pipeline.
```

---

## Phase 4: Root Cause Analysis

### Question 7 - Deep Root Cause

```
Based on the signals:
- ConnectionRefusedError (234 events in 5 minutes) in /aws/ecs/chaos-lab-agents logs
- ECS service event: "unable to pull image" for tag v999.99.99-nonexistent
- CloudTrail: AccessDeniedException on bedrock:InvokeModel from chaos-lab-execution-role
- CloudFormation drift detected on stack "chaos-lab-infra"

What is the single root cause that triggered this cascade? 
Was it a bad deployment, a credential issue, or something else?
```

### Question 8 - Timeline Reconstruction

```
Can you reconstruct the timeline of this incident?
When did the first failure occur, what was the sequence of cascading effects,
and what was the total time from first failure to full service degradation?
```

---

## Phase 5: Recovery Plan

### Question 9 - Prioritized Recovery

```
Give me a prioritized recovery plan for this incident. 
I need:
1. What to fix FIRST (most critical)
2. What to fix SECOND
3. What to fix THIRD
4. Verification steps after each fix
5. Estimated time for full recovery

Consider that some fixes may unblock others (dependency order matters).
```

### Question 10 - Exact CLI Commands

```
For each recovery step, give me the exact AWS CLI commands to execute:
1. Fix the ECS service (update to correct image tag v1.2.3)
2. Restore Bedrock InvokeModel permission to the execution role
3. Remove the unauthorized SSH security group rule
4. Verify CloudFormation drift is resolved

Include the verification command after each fix.
```

---

## Phase 6: Cost & Prevention

### Question 11 - Cost Impact

```
What is the estimated cost impact of this 30-minute outage?
Consider:
- Lambda retry costs (failed invocations still charged)
- ECS tasks cycling (failed starts)
- API Gateway 5XX responses
- CloudWatch log ingestion from error storms
- Any idle resources during the outage
```

### Question 12 - Prevention Recommendations

```
What preventive measures should I implement to avoid this type of 
cascading failure in the future? Consider:
- CI/CD pipeline checks (image tag validation)
- IAM policy monitoring and alerts
- CloudFormation drift detection automation
- Circuit breakers for service-to-service calls
- Automated runbook execution
```

---

## Phase 7: Architecture Review

### Question 13 - Resilience Gaps

```
Review my chaos lab architecture for resilience gaps:

Architecture:
- ECS Fargate cluster with 2 services (MCP server + agent orchestrator)
- Lambda function for event handling (5s timeout)
- API Gateway REST API fronting the Lambda
- Bedrock Claude model for AI agent reasoning
- CloudWatch for monitoring + EventBridge for async events
- Service Discovery via Cloud Map for MCP server DNS

What are the single points of failure? 
Where should I add redundancy?
```

### Question 14 - Runbook Gaps

```
What runbooks should I create for this system? 
I already have:
- MCP Server Recovery (ECS image fix + force deploy)
- Lambda Timeout Recovery (code removal + revert)
- IAM Credential Recovery (policy restore)
- CloudFormation Drift Remediation

What am I missing? What about automated remediation via EventBridge + Lambda?
```

---

## Phase 8: Verification & Closure

### Question 15 - Post-Recovery Health Check

```
After applying all recovery steps, what should I check to confirm 
the system is fully healthy?
Give me a comprehensive verification checklist covering:
- All CloudWatch alarms back to OK
- ECS services at desired count
- Lambda invocations succeeding
- API Gateway returning 200s
- No new errors in CloudTrail
- Bedrock model calls working
```

---

## Quick Reference Table

| Phase | Question # | Purpose | Time |
|-------|-----------|---------|------|
| Discovery | 1-2 | Establish baseline, what agent can see | 2 min |
| Single Failure | 3-4 | Lambda timeout investigation | 3 min |
| Cascade | 5-6 | Multi-failure correlation + topology | 5 min |
| Root Cause | 7-8 | Deep analysis + timeline | 5 min |
| Recovery | 9-10 | Prioritized plan + CLI commands | 5 min |
| Cost | 11-12 | Impact estimation + prevention | 3 min |
| Architecture | 13-14 | Resilience review + runbooks | 5 min |
| Verification | 15 | Post-recovery health check | 2 min |

**Total estimated session time: ~30 minutes**

---

## What This Demonstrates (for Challenge 5)

1. **Chaos Engineering** - Deliberately injecting failures across 16+ failure types
2. **AI-Driven Investigation** - DevOps Agent correlates signals from CloudWatch, CloudTrail, ECS, Lambda
3. **Cascading Failure Detection** - Agent identifies how one failure triggers others
4. **Multi-Agent Orchestration** - 6 specialized agents (Infrastructure, Security, Cost, Deployment, MCP Health, Recovery)
5. **Actionable Recovery Plans** - Prioritized steps with exact CLI commands
6. **Cost Awareness** - Quantifies financial impact of incidents
7. **Prevention & Architecture** - Recommendations to avoid future failures
8. **Runbook Integration** - Operational playbooks the agent can follow

---

## Bonus: Slack Integration Question

If you have Slack connected, ask:

```
If I connect this system to Slack via webhook, what would the ideal 
alert flow look like? I want:
- Immediate injection notification to #chaos-lab-alerts
- Incident correlation summary with affected services
- Recovery plan posted when investigation completes
- Post-recovery verification confirmation

What Slack Block Kit message format would you recommend?
```

---

## Bonus: Create an Investigation Task (Deep Analysis)

If you want the agent to do a deep 5-8 minute investigation instead of chat:

```
Create an investigation for:
Title: "Cascading failure: Lambda timeout + MCP server down + Bedrock access denied"
Priority: HIGH
Description: "ECS service chaos-lab-mcp-server has 0 running tasks (image tag v999.99.99-nonexistent). 
Lambda chaos-lab-handler timing out at 60s with 5s configured timeout. 
47 AccessDeniedException for bedrock:InvokeModel from chaos-lab-execution-role. 
CloudFormation drift detected on security group (SSH 0.0.0.0/0 added outside IaC).
Account: 466742534146, Region: us-east-1"
```

---

## Phase 9: Ask About the Agent Architecture Itself

These questions help the DevOps Agent understand and evaluate YOUR chaos lab's multi-agent design:

### Question 16 - Evaluate Agent Architecture

```
I've built a multi-agent chaos engineering system with this architecture:

- Orchestrator/Planner Agent: receives incidents, dispatches 6 specialized agents
- Infrastructure Agent: checks ECS, Lambda, networking health
- Security Agent: checks IAM, secrets, CloudTrail for auth failures
- Cost Agent: estimates incident financial impact
- Deployment Agent: checks CloudFormation drift, image tags, artifacts
- MCP Health Agent: checks MCP server connectivity and tool schemas
- Recovery Agent: synthesizes all findings into prioritized recovery plan

Each agent returns structured AgentFindings with severity, confidence, evidence, 
and recommendations. The orchestrator correlates findings by confidence score.

What improvements would you suggest for this architecture?
Are there any AWS Well-Architected concerns?
```

### Question 17 - Evaluate Observability

```
My chaos lab monitoring stack includes:
- CloudWatch Alarms: LambdaDuration, LambdaErrors, LambdaThrottles
- CloudWatch Custom Metrics: namespace "AgentOps/ChaosLab"
- CloudTrail: tracking all API mutations
- CloudWatch Dashboard: ChaosLab-Overview

What observability gaps exist? What additional signals should I monitor?
Should I add X-Ray tracing, CloudWatch Logs Insights queries, 
or Contributor Insights?
```

### Question 18 - Evaluate Security Posture

```
Security review for my chaos lab:
- IAM Role: chaos-lab-execution-role with policies for Bedrock, CloudWatch, Logs
- Secret: chaos-lab/database-credentials in Secrets Manager
- Lambda functions with basic execution role
- No VPC (public Lambda)
- CloudFormation for IaC

What security improvements would you recommend?
Should I add:
- VPC + private subnets?
- WAF on API Gateway?
- SCPs to prevent chaos injection in prod?
- Guardrails on the Bedrock model access?
```

### Question 19 - Evaluate Cost Optimization

```
My chaos lab resources in us-east-1:
- 2 Lambda functions (256MB and 512MB)
- 3 CloudWatch Alarms
- 1 CloudWatch Dashboard
- 1 Secrets Manager secret
- 1 IAM Role with inline policies

Is this cost-optimized? What would change if I scaled this to:
- 10 Lambda functions
- ECS Fargate cluster (2 services, 2 tasks each)
- API Gateway + custom domain
- OpenSearch for vector storage
- Full Bedrock access for 6 agents

Estimate monthly cost for the full architecture.
```

### Question 20 - Ask for a Runbook

```
Generate a complete runbook for this scenario:

Scenario: Multiple chaos lab failures detected simultaneously
Signals: Lambda timeout + IAM AccessDenied + Secret deleted + Alarm misconfigured
Root Cause: Unauthorized or accidental chaos injection during business hours

The runbook should include:
1. Detection criteria (what triggers it)
2. Severity assessment  
3. Notification steps (who to page)
4. Investigation steps (what to check first)
5. Recovery steps (priority order with commands)
6. Verification steps (confirm fix worked)
7. Post-incident review checklist
8. Prevention measures

Format it as a markdown operational runbook.
```

---

## Full Execution Summary

### Complete Flow (Start to Finish)

```
┌─────────────────────────────────────────────────────────────┐
│  Step 1: Deploy Stack (one-time)                             │
│  aws cloudformation deploy --template-file deploy-minimal.yaml │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 2: Run Local Demo (shows multi-agent pipeline)         │
│  python -m chaos_engine.cli demo                              │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 3: Inject REAL Failures (breaks AWS resources)         │
│  python infra/inject-failure.py all                           │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 4: Wait 2-3 min (alarms fire, CloudTrail records)      │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 5: Ask DevOps Agent (Questions 1-15)                   │
│  Agent queries REAL CloudWatch, CloudTrail, IAM, Lambda      │
│  Finds actual broken resources and recommends recovery       │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 6: Ask Architecture Questions (Questions 16-20)        │
│  Agent reviews your design and suggests improvements         │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 7: Rollback + Verify                                   │
│  python infra/inject-failure.py rollback                     │
│  Verify alarms return to OK                                  │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 8: Cleanup (delete stack when challenge is done)        │
│  aws cloudformation delete-stack --stack-name chaos-lab-minimal │
└─────────────────────────────────────────────────────────────┘
```

