"""
Infrastructure Agent
=====================
Investigates infrastructure-level failures: compute, networking,
storage, and service health across AWS resources.
"""

import json
import logging
from datetime import datetime, timezone

from .base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

logger = logging.getLogger(__name__)


class InfrastructureAgent(BaseInvestigationAgent):
    """Specializes in AWS infrastructure investigation."""

    def __init__(self, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        super().__init__("Infrastructure Agent", model_id)

    @property
    def system_prompt(self) -> str:
        return """You are an Infrastructure Investigation Agent specializing in AWS.
Your expertise covers:
- EC2, ECS, EKS compute health
- VPC networking, security groups, NACLs
- Load balancers, API Gateway routing
- Lambda function performance and errors
- CloudWatch metrics interpretation
- Resource capacity and scaling

When investigating:
1. Check service health and recent changes
2. Analyze metrics for anomalies
3. Review network connectivity
4. Identify resource constraints
5. Correlate timing with deployment events
"""

    def get_tools(self) -> list:
        return ["aws_cloudwatch", "aws_ecs", "aws_lambda", "aws_ec2"]

    def investigate(self, incident_context: dict) -> AgentReport:
        """Investigate infrastructure aspects of the incident."""
        return self._simulate_investigation(incident_context)

    def _generate_simulated_findings(self, ctx: dict) -> list[AgentFinding]:
        """Generate realistic infrastructure findings."""
        findings = []
        signals = ctx.get("signals", [])

        # Check for ECS issues
        ecs_signals = [s for s in signals if s.get("source") == "ECS"]
        if ecs_signals:
            findings.append(AgentFinding(
                agent_name=self.agent_name,
                category="compute_health",
                severity="high",
                title="ECS Service Degraded - Zero Running Tasks",
                description="ECS service 'chaos-lab-mcp-server' has 0 running tasks "
                           "against desired count of 2. Tasks are failing to start.",
                evidence=[
                    {"type": "ecs_event", "data": ecs_signals[0]},
                    {"type": "metric", "data": {"running_count": 0, "desired_count": 2}},
                ],
                affected_resources=["arn:aws:ecs:us-east-1:123456789:service/chaos-lab/mcp-server"],
                recommendations=[
                    "Check ECS task definition for invalid image references",
                    "Review task execution role permissions",
                    "Monitor ECS service events for specific error messages",
                ],
                confidence=0.9,
            ))

        # Check for Lambda timeout signals
        lambda_signals = [s for s in signals if "lambda" in s.get("description", "").lower()
                         or "timeout" in s.get("description", "").lower()]
        if lambda_signals:
            findings.append(AgentFinding(
                agent_name=self.agent_name,
                category="compute_performance",
                severity="high",
                title="Lambda Function Timeout - Duration at Maximum",
                description="Lambda function chaos-lab-handler consistently hitting timeout "
                           "limit (5s). Duration metrics show 60s execution attempts.",
                evidence=[
                    {"type": "cloudwatch_metric", "data": {
                        "metric": "Duration", "value": 60000, "threshold": 5000
                    }},
                ],
                affected_resources=["arn:aws:lambda:us-east-1:123456789:function:chaos-lab-handler"],
                recommendations=[
                    "Review recent code changes for blocking operations",
                    "Check for injected delays (time.sleep patterns)",
                    "Increase timeout if workload is legitimately heavy",
                    "Add circuit breaker to prevent cascade to API Gateway",
                ],
                confidence=0.85,
            ))

        # Check for connectivity issues
        conn_signals = [s for s in signals if "connection" in s.get("description", "").lower()]
        if conn_signals:
            findings.append(AgentFinding(
                agent_name=self.agent_name,
                category="networking",
                severity="high",
                title="Network Connectivity Failure to MCP Server",
                description="234 ConnectionRefusedError events in 5 minutes. "
                           "The MCP server endpoint is unreachable from agent tasks.",
                evidence=[
                    {"type": "log_pattern", "data": {
                        "pattern": "ConnectionRefusedError",
                        "count": 234, "baseline": 0
                    }},
                ],
                affected_resources=["/aws/ecs/chaos-lab-agents"],
                recommendations=[
                    "Verify MCP server task is running",
                    "Check security group allows inbound on MCP port",
                    "Verify service discovery DNS is resolving correctly",
                    "Implement connection pooling with retry logic",
                ],
                confidence=0.92,
            ))

        # Always add a general health check finding
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="general_health",
            severity="medium",
            title="Infrastructure Health Assessment",
            description=f"Analyzed {len(signals)} signals. "
                       f"Found {len(findings)} infrastructure issues requiring attention.",
            evidence=[{"type": "summary", "data": {"total_signals": len(signals)}}],
            affected_resources=ctx.get("affected_services", []),
            recommendations=[
                "Automate infrastructure health checks on 30-second intervals",
                "Implement auto-scaling policies for ECS services",
                "Add automated failover for critical services",
            ],
            confidence=0.75,
        ))

        return findings
