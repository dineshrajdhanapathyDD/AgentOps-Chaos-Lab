"""
Cost Agent
===========
Investigates cost implications of failures: resource waste,
over-provisioning, and financial impact of incidents.
"""

import json
import logging
from datetime import datetime, timezone

from .base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

logger = logging.getLogger(__name__)


class CostAgent(BaseInvestigationAgent):
    """Specializes in cost analysis during incidents."""

    def __init__(self, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        super().__init__("Cost Agent", model_id)

    @property
    def system_prompt(self) -> str:
        return """You are a Cost Investigation Agent specializing in AWS cost analysis.
Your expertise covers:
- Cost Explorer data analysis
- Resource utilization vs spend
- Incident financial impact estimation
- Waste identification (idle resources, over-provisioning)
- Cost anomaly detection
- Budget alert correlation

When investigating:
1. Check Cost Explorer for anomalies in affected services
2. Calculate hourly burn rate during incident
3. Identify wasted resources (retry storms, idle compute)
4. Estimate total incident cost
5. Recommend cost-optimized recovery strategies
"""

    def get_tools(self) -> list:
        return ["aws_cost_explorer", "aws_budgets", "aws_cloudwatch"]

    def investigate(self, incident_context: dict) -> AgentReport:
        return self._simulate_investigation(incident_context)

    def _generate_simulated_findings(self, ctx: dict) -> list[AgentFinding]:
        findings = []
        signals = ctx.get("signals", [])
        affected_services = ctx.get("affected_services", [])

        # Cost impact of the incident
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="incident_cost",
            severity="medium",
            title="Estimated Incident Cost Impact",
            description="During the failure window, retry storms and failed invocations "
                       "generated approximately $47.30 in wasted compute costs. "
                       "Lambda retries alone account for $23.50.",
            evidence=[
                {"type": "cost_breakdown", "data": {
                    "lambda_retries": "$23.50",
                    "ecs_idle_tasks": "$12.80",
                    "api_gateway_5xx": "$6.20",
                    "cloudwatch_logs": "$4.80",
                    "total_waste": "$47.30",
                    "duration_hours": 0.5,
                }},
            ],
            affected_resources=affected_services,
            recommendations=[
                "Implement exponential backoff to reduce retry costs",
                "Add DLQ to prevent infinite Lambda retry loops",
                "Set up Cost Anomaly Detection for early warning",
                "Automate resource scale-down during known failures",
            ],
            confidence=0.8,
        ))

        # Over-provisioning finding
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="optimization",
            severity="low",
            title="Over-Provisioned Resources Identified",
            description="ECS tasks for chaos-lab-agents are provisioned at 2 vCPU / 4GB "
                       "but average utilization is 15% CPU / 30% memory. "
                       "Right-sizing could save ~$180/month.",
            evidence=[
                {"type": "utilization", "data": {
                    "service": "chaos-lab-agents",
                    "cpu_avg": "15%",
                    "memory_avg": "30%",
                    "current_cost": "$312/month",
                    "optimized_cost": "$132/month",
                    "savings": "$180/month",
                }},
            ],
            affected_resources=["arn:aws:ecs:us-east-1:123456789:service/chaos-lab/agents"],
            recommendations=[
                "Reduce ECS task size to 1 vCPU / 2GB",
                "Enable ECS Service Auto Scaling",
                "Consider Fargate Spot for non-critical workloads",
                "Monitor utilization after right-sizing",
            ],
            confidence=0.85,
        ))

        # Budget alert correlation
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="budget_alert",
            severity="medium",
            title="Monthly Budget 73% Consumed (Day 15 of 30)",
            description="The chaos-lab AWS budget is tracking 23% over expected spend. "
                       "At current rate, month-end will exceed budget by ~$420.",
            evidence=[
                {"type": "budget", "data": {
                    "budget_name": "ChaosLab-Monthly",
                    "budget_limit": "$2,000",
                    "actual_spend": "$1,460",
                    "forecasted": "$2,420",
                    "day_of_month": 15,
                }},
            ],
            affected_resources=["AWS Budget: ChaosLab-Monthly"],
            recommendations=[
                "Review and remediate waste from retry storms",
                "Set up automated budget action to stop non-essential resources",
                "Implement cost allocation tags for better attribution",
            ],
            confidence=0.9,
        ))

        return findings
