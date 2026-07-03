"""
Recovery Agent
===============
Synthesizes findings from all other agents and produces
an actionable, prioritized recovery plan with runbook steps.
"""

import json
import logging
from datetime import datetime, timezone

from .base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

logger = logging.getLogger(__name__)


class RecoveryAgent(BaseInvestigationAgent):
    """Specializes in recovery planning and execution."""

    def __init__(self, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        super().__init__("Recovery Agent", model_id)

    @property
    def system_prompt(self) -> str:
        return """You are a Recovery Planning Agent.
Your expertise covers:
- Incident recovery orchestration
- Runbook creation and execution
- Rollback procedures
- Service restoration prioritization
- Post-incident verification
- Blast radius containment

When creating recovery plans:
1. Prioritize by business impact (critical services first)
2. Consider dependencies between recovery steps
3. Include verification after each step
4. Plan for rollback of recovery steps if they fail
5. Estimate time for each step
6. Reference relevant runbooks when available
"""

    def get_tools(self) -> list:
        return ["aws_ecs", "aws_lambda", "aws_cloudformation", "runbook_loader"]

    def investigate(self, incident_context: dict) -> AgentReport:
        return self._simulate_investigation(incident_context)

    def _generate_simulated_findings(self, ctx: dict) -> list[AgentFinding]:
        findings = []
        prior_findings = ctx.get("prior_findings", [])

        # Synthesize recovery plan from prior agent findings
        all_prior = []
        for report in prior_findings:
            all_prior.extend(report.get("findings", []))

        # Immediate recovery actions
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="immediate_recovery",
            severity="critical",
            title="Immediate Recovery: Restore MCP Server",
            description="Priority 1 - Restore MCP server connectivity. "
                       "This is blocking all agent operations. "
                       "ECS service needs correct image tag and force deployment.",
            evidence=[
                {"type": "dependency_analysis", "data": {
                    "blocked_by": "mcp-server-down",
                    "blocking": ["all-agent-tool-calls", "investigation-pipeline"],
                    "estimated_recovery_time": "5 minutes",
                }},
            ],
            affected_resources=["chaos-lab-mcp-server"],
            recommendations=[
                "Step 1: Update ECS task definition to image tag v1.2.3",
                "Step 2: Force new deployment: aws ecs update-service --force-new-deployment",
                "Step 3: Wait for task RUNNING status (timeout: 120s)",
                "Step 4: Verify health check: curl http://mcp-server:8080/health",
                "Step 5: Confirm agent tool calls succeed",
            ],
            confidence=0.95,
        ))

        # IAM recovery
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="credential_recovery",
            severity="high",
            title="Recovery: Restore Bedrock Model Access",
            description="Priority 2 - Restore bedrock:InvokeModel permission. "
                       "Without this, all AI agents cannot function.",
            evidence=[
                {"type": "recovery_plan", "data": {
                    "action": "restore_iam_policy",
                    "role": "chaos-lab-execution-role",
                    "permission": "bedrock:InvokeModel",
                    "estimated_time": "2 minutes",
                }},
            ],
            affected_resources=["chaos-lab-execution-role"],
            recommendations=[
                "Step 1: Attach policy allowing bedrock:InvokeModel",
                "Step 2: Verify with: aws bedrock invoke-model --dry-run",
                "Step 3: Confirm agent can call Bedrock successfully",
                "Step 4: Monitor CloudTrail for continued AccessDenied",
            ],
            confidence=0.92,
        ))

        # Drift remediation
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="drift_remediation",
            severity="medium",
            title="Recovery: Remediate CloudFormation Drift",
            description="Priority 3 - Fix infrastructure drift. "
                       "Remove unauthorized security group rule and "
                       "re-deploy stack to restore desired state.",
            evidence=[
                {"type": "recovery_plan", "data": {
                    "action": "remediate_drift",
                    "stack": "chaos-lab-infra",
                    "drifted_resources": 3,
                    "estimated_time": "10 minutes",
                }},
            ],
            affected_resources=["chaos-lab-infra"],
            recommendations=[
                "Step 1: Remove 0.0.0.0/0:22 rule from chaos-lab-sg",
                "Step 2: Run: aws cloudformation update-stack --use-previous-template",
                "Step 3: Wait for UPDATE_COMPLETE",
                "Step 4: Re-run drift detection to confirm clean state",
            ],
            confidence=0.85,
        ))

        # Verification and monitoring
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="verification",
            severity="medium",
            title="Post-Recovery Verification Plan",
            description="After recovery actions, verify full system health. "
                       "Run integration tests and monitor for 15 minutes.",
            evidence=[
                {"type": "verification_plan", "data": {
                    "steps": [
                        "Run chaos-lab health check suite",
                        "Verify all CloudWatch alarms return to OK",
                        "Confirm API Gateway 5XX rate drops to 0",
                        "Test end-to-end agent investigation pipeline",
                        "Monitor for 15 minutes for recurrence",
                    ],
                    "estimated_time": "20 minutes",
                }},
            ],
            affected_resources=["all-services"],
            recommendations=[
                "Run automated health check suite",
                "Monitor all alarms for 15 minutes",
                "Verify API Gateway returns 200 responses",
                "Test full investigation pipeline end-to-end",
                "Schedule post-incident review for team",
            ],
            confidence=0.9,
        ))

        return findings
