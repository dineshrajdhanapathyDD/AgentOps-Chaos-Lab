"""
Tests for the Investigation Agents.
"""

import json
import pytest
from unittest.mock import patch, MagicMock

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.base_agent import AgentFinding, AgentReport
from agents.orchestrator import PlannerAgent, InvestigationPlan, UnifiedReport
from agents.infrastructure_agent import InfrastructureAgent
from agents.security_agent import SecurityAgent
from agents.cost_agent import CostAgent
from agents.deployment_agent import DeploymentAgent
from agents.mcp_health_agent import MCPHealthAgent
from agents.recovery_agent import RecoveryAgent


# Sample incident for testing
SAMPLE_INCIDENT = {
    "incident_id": "INC-0001",
    "detected_at": "2025-06-29T15:00:00Z",
    "likely_category": "mcp_failures",
    "confidence": 0.85,
    "affected_services": ["ECS", "Lambda", "API Gateway"],
    "signals": [
        {
            "source": "CloudWatch",
            "signal_type": "alarm",
            "severity": "high",
            "description": "Lambda function chaos-lab-handler duration exceeded threshold",
        },
        {
            "source": "ECS",
            "signal_type": "service_event",
            "severity": "high",
            "description": "ECS service chaos-lab-mcp-server has 0 running tasks",
        },
        {
            "source": "CloudTrail",
            "signal_type": "api_error",
            "severity": "critical",
            "description": "Multiple AccessDenied errors from chaos-lab-execution-role",
        },
        {
            "source": "CloudWatch Logs",
            "signal_type": "error_pattern",
            "severity": "high",
            "description": "Spike in ConnectionRefusedError in agent logs",
        },
    ],
}


class TestAgentFinding:
    def test_finding_creation(self):
        finding = AgentFinding(
            agent_name="Test Agent",
            category="test",
            severity="high",
            title="Test Finding",
            description="A test finding",
            confidence=0.9,
        )
        assert finding.agent_name == "Test Agent"
        assert finding.timestamp != ""

    def test_finding_to_dict(self):
        finding = AgentFinding(
            agent_name="Test Agent",
            category="test",
            severity="high",
            title="Test Finding",
            description="A test finding",
            confidence=0.9,
        )
        d = finding.to_dict()
        assert d["agent_name"] == "Test Agent"
        assert d["severity"] == "high"
        assert d["confidence"] == 0.9


class TestInfrastructureAgent:
    def test_investigate(self):
        agent = InfrastructureAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        assert isinstance(report, AgentReport)
        assert report.agent_name == "Infrastructure Agent"
        assert report.status == "completed"
        assert len(report.findings) > 0

    def test_findings_contain_ecs_issue(self):
        agent = InfrastructureAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        ecs_findings = [f for f in report.findings if "ECS" in f.title]
        assert len(ecs_findings) > 0

    def test_findings_contain_connectivity_issue(self):
        agent = InfrastructureAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        conn_findings = [f for f in report.findings if "Connectivity" in f.title or "Connection" in f.title]
        assert len(conn_findings) > 0


class TestSecurityAgent:
    def test_investigate(self):
        agent = SecurityAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        assert isinstance(report, AgentReport)
        assert report.agent_name == "Security Agent"
        assert len(report.findings) > 0

    def test_detects_access_denied(self):
        agent = SecurityAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        auth_findings = [f for f in report.findings if "AccessDenied" in f.title or "access" in f.title.lower()]
        assert len(auth_findings) > 0


class TestCostAgent:
    def test_investigate(self):
        agent = CostAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        assert isinstance(report, AgentReport)
        assert report.agent_name == "Cost Agent"
        assert len(report.findings) > 0

    def test_provides_cost_estimate(self):
        agent = CostAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        cost_findings = [f for f in report.findings if "cost" in f.category.lower()]
        assert len(cost_findings) > 0


class TestDeploymentAgent:
    def test_investigate(self):
        agent = DeploymentAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        assert isinstance(report, AgentReport)
        assert report.agent_name == "Deployment Agent"
        assert len(report.findings) > 0


class TestMCPHealthAgent:
    def test_investigate(self):
        agent = MCPHealthAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        assert isinstance(report, AgentReport)
        assert report.agent_name == "MCP Health Agent"
        assert len(report.findings) > 0

    def test_detects_mcp_down(self):
        agent = MCPHealthAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        mcp_findings = [f for f in report.findings if "Unreachable" in f.title or "mcp" in f.category]
        assert len(mcp_findings) > 0


class TestRecoveryAgent:
    def test_investigate(self):
        agent = RecoveryAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        assert isinstance(report, AgentReport)
        assert report.agent_name == "Recovery Agent"
        assert len(report.findings) > 0

    def test_provides_recovery_steps(self):
        agent = RecoveryAgent()
        report = agent.investigate(SAMPLE_INCIDENT)
        
        for finding in report.findings:
            assert len(finding.recommendations) > 0


class TestPlannerAgent:
    def test_plan_investigation(self):
        planner = PlannerAgent()
        plan = planner.plan_investigation(SAMPLE_INCIDENT)
        
        assert isinstance(plan, InvestigationPlan)
        assert "mcp_health" in plan.agents_to_dispatch
        assert "recovery" in plan.agents_to_dispatch
        # Recovery should be last
        assert plan.priority_order[-1] == "recovery"

    def test_full_investigation(self):
        planner = PlannerAgent()
        report = planner.investigate(SAMPLE_INCIDENT)
        
        assert isinstance(report, UnifiedReport)
        assert report.incident_id == "INC-0001"
        assert report.root_cause != ""
        assert report.root_cause_confidence > 0
        assert len(report.agent_reports) > 0
        assert len(report.recovery_plan) > 0
        assert len(report.timeline) > 0

    def test_report_to_markdown(self):
        planner = PlannerAgent()
        report = planner.investigate(SAMPLE_INCIDENT)
        
        md = report.to_markdown()
        assert "# Root Cause Analysis" in md
        assert "INC-0001" in md
        assert "## Recovery Plan" in md
        assert "## Prevention Recommendations" in md

    def test_category_agent_mapping(self):
        planner = PlannerAgent()
        
        # IAM failure should dispatch security agent
        iam_incident = dict(SAMPLE_INCIDENT)
        iam_incident["likely_category"] = "iam_failures"
        plan = planner.plan_investigation(iam_incident)
        assert "security" in plan.agents_to_dispatch

        # Deployment failure should dispatch deployment agent
        deploy_incident = dict(SAMPLE_INCIDENT)
        deploy_incident["likely_category"] = "deployment_failures"
        plan = planner.plan_investigation(deploy_incident)
        assert "deployment" in plan.agents_to_dispatch
