"""
Deployment Agent
=================
Investigates deployment-related failures: artifact integrity,
container images, CloudFormation drift, and rollback status.
"""

import json
import logging
from datetime import datetime, timezone

from .base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

logger = logging.getLogger(__name__)


class DeploymentAgent(BaseInvestigationAgent):
    """Specializes in deployment and release investigation."""

    def __init__(self, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        super().__init__("Deployment Agent", model_id)

    @property
    def system_prompt(self) -> str:
        return """You are a Deployment Investigation Agent specializing in CI/CD and releases.
Your expertise covers:
- CloudFormation stack status and drift
- ECS task definitions and deployments
- Lambda function versions and aliases
- CodeDeploy deployment history
- Container image integrity (ECR)
- Artifact validation (S3 checksums)

When investigating:
1. Check recent deployments for timing correlation
2. Verify artifact integrity (checksums, signatures)
3. Compare running vs desired configuration
4. Check for CloudFormation drift
5. Review deployment pipeline logs
"""

    def get_tools(self) -> list:
        return ["aws_cloudformation", "aws_codedeploy", "aws_ecr", "aws_s3"]

    def investigate(self, incident_context: dict) -> AgentReport:
        return self._simulate_investigation(incident_context)

    def _generate_simulated_findings(self, ctx: dict) -> list[AgentFinding]:
        findings = []
        signals = ctx.get("signals", [])

        # CloudFormation drift
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="cfn_drift",
            severity="medium",
            title="CloudFormation Stack Drift Detected",
            description="Stack 'chaos-lab-infra' has 3 drifted resources. "
                       "Security group rules and Lambda environment variables "
                       "don't match the template.",
            evidence=[
                {"type": "cfn_drift", "data": {
                    "stack_name": "chaos-lab-infra",
                    "drift_status": "DRIFTED",
                    "drifted_resources": [
                        {"resource": "ChaosLabSG", "type": "AWS::EC2::SecurityGroup"},
                        {"resource": "HandlerFunction", "type": "AWS::Lambda::Function"},
                        {"resource": "AgentTaskDef", "type": "AWS::ECS::TaskDefinition"},
                    ],
                }},
            ],
            affected_resources=["chaos-lab-infra"],
            recommendations=[
                "Run CloudFormation drift detection on all stacks",
                "Import or revert drifted resources",
                "Implement SCP to prevent manual resource modifications",
                "Enable CloudFormation drift detection as scheduled rule",
            ],
            confidence=0.88,
        ))

        # Container image check
        ecs_signals = [s for s in signals if "ecs" in s.get("source", "").lower()
                      or "image" in s.get("description", "").lower()]
        if ecs_signals:
            findings.append(AgentFinding(
                agent_name=self.agent_name,
                category="container_deployment",
                severity="high",
                title="ECS Task Using Non-Existent Image Tag",
                description="ECS service 'chaos-lab-mcp-server' task definition references "
                           "image tag 'v999.99.99-nonexistent' which does not exist in ECR. "
                           "This is why tasks fail to start.",
                evidence=[
                    {"type": "task_definition", "data": {
                        "image": "123456789.dkr.ecr.us-east-1.amazonaws.com/chaos-lab:v999.99.99-nonexistent",
                        "ecr_tags_available": ["v1.2.3", "v1.2.2", "latest"],
                        "last_successful": "v1.2.3",
                    }},
                ],
                affected_resources=["arn:aws:ecs:us-east-1:123456789:service/chaos-lab/mcp-server"],
                recommendations=[
                    "Update task definition to use tag 'v1.2.3' (last known good)",
                    "Force new deployment of ECS service",
                    "Add ECR image tag validation to CI/CD pipeline",
                    "Implement immutable image tags to prevent tag mutation",
                ],
                confidence=0.95,
            ))

        # Recent deployment correlation
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="deployment_timeline",
            severity="medium",
            title="Deployment Correlated with Incident Start",
            description="A deployment to chaos-lab-mcp-server occurred 3 minutes before "
                       "the first alarm fired. This deployment changed the image tag "
                       "and updated environment variables.",
            evidence=[
                {"type": "deployment_event", "data": {
                    "service": "chaos-lab-mcp-server",
                    "deployed_at": "2025-06-29T14:57:00Z",
                    "first_alarm": "2025-06-29T15:00:00Z",
                    "changes": ["image_tag", "environment_variables"],
                    "deployer": "github-actions-bot",
                }},
            ],
            affected_resources=["chaos-lab-mcp-server"],
            recommendations=[
                "Rollback to previous task definition revision",
                "Add deployment canary with automatic rollback",
                "Implement deployment freeze during incidents",
                "Add pre-deployment image existence validation",
            ],
            confidence=0.9,
        ))

        return findings
