"""
Security Agent
===============
Investigates security-related failures: IAM, credentials,
access denials, secrets management, and compliance drift.
"""

import json
import logging
from datetime import datetime, timezone

from .base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

logger = logging.getLogger(__name__)


class SecurityAgent(BaseInvestigationAgent):
    """Specializes in security and IAM investigation."""

    def __init__(self, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        super().__init__("Security Agent", model_id)

    @property
    def system_prompt(self) -> str:
        return """You are a Security Investigation Agent specializing in AWS security.
Your expertise covers:
- IAM policies, roles, and permission boundaries
- Secrets Manager and credential rotation
- CloudTrail audit analysis
- Security group and NACL misconfigurations
- Compliance drift detection
- Bedrock model access policies

When investigating:
1. Check CloudTrail for AccessDenied/Unauthorized events
2. Review IAM policy changes in last 24 hours
3. Verify secrets are available and not expired
4. Check for privilege escalation attempts
5. Assess blast radius of credential compromise
"""

    def get_tools(self) -> list:
        return ["aws_cloudtrail", "aws_iam", "aws_secretsmanager", "aws_guardduty"]

    def investigate(self, incident_context: dict) -> AgentReport:
        return self._simulate_investigation(incident_context)

    def _generate_simulated_findings(self, ctx: dict) -> list[AgentFinding]:
        findings = []
        signals = ctx.get("signals", [])

        # Check for access denied patterns
        auth_signals = [s for s in signals if "access" in s.get("description", "").lower()
                       or "denied" in s.get("description", "").lower()]
        if auth_signals:
            findings.append(AgentFinding(
                agent_name=self.agent_name,
                category="iam_failure",
                severity="critical",
                title="Widespread AccessDenied - Bedrock InvokeModel",
                description="47 AccessDeniedException events from chaos-lab-execution-role "
                           "attempting bedrock:InvokeModel. This indicates the IAM policy "
                           "was modified or the model access was revoked.",
                evidence=[
                    {"type": "cloudtrail", "data": {
                        "event": "InvokeModel",
                        "error": "AccessDeniedException",
                        "count": 47,
                        "principal": "chaos-lab-execution-role",
                    }},
                    {"type": "iam_policy", "data": {
                        "finding": "bedrock:InvokeModel action missing from policy",
                    }},
                ],
                affected_resources=[
                    "arn:aws:iam::123456789:role/chaos-lab-execution-role",
                    "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-sonnet-4-20250514",
                ],
                recommendations=[
                    "Restore bedrock:InvokeModel permission to execution role",
                    "Verify model access is enabled in Bedrock console",
                    "Implement IAM policy change alerting via CloudTrail + EventBridge",
                    "Add policy versioning to prevent accidental revocation",
                ],
                confidence=0.95,
            ))

        # Check for secrets issues
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="secrets_management",
            severity="medium",
            title="Secrets Manager Audit - Rotation Status",
            description="Checked rotation status of chaos-lab secrets. "
                       "2 secrets have not been rotated in 90+ days.",
            evidence=[
                {"type": "secrets_audit", "data": {
                    "total_secrets": 5,
                    "rotation_overdue": 2,
                    "last_rotation": "2025-03-15",
                }},
            ],
            affected_resources=["chaos-lab/database-credentials", "chaos-lab/api-keys"],
            recommendations=[
                "Enable automatic rotation for all secrets",
                "Set rotation schedule to 30 days",
                "Implement secret rotation monitoring alarm",
            ],
            confidence=0.7,
        ))

        # Security group analysis
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="network_security",
            severity="medium",
            title="Security Group Drift Detected",
            description="Security group chaos-lab-sg has an ingress rule allowing "
                       "SSH (port 22) from 0.0.0.0/0 that is not in the CloudFormation template.",
            evidence=[
                {"type": "sg_rule", "data": {
                    "security_group": "chaos-lab-sg",
                    "rule": "ingress TCP 22 from 0.0.0.0/0",
                    "in_template": False,
                }},
            ],
            affected_resources=["sg-0abc123def456"],
            recommendations=[
                "Remove open SSH access immediately",
                "Enable CloudFormation drift detection on schedule",
                "Prevent manual security group modifications via SCP",
            ],
            confidence=0.88,
        ))

        return findings
