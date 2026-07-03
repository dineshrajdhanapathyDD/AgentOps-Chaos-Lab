"""
MCP Health Agent
=================
Investigates MCP (Model Context Protocol) server health,
tool availability, schema compatibility, and agent connectivity.
"""

import json
import logging
from datetime import datetime, timezone

from .base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

logger = logging.getLogger(__name__)


class MCPHealthAgent(BaseInvestigationAgent):
    """Specializes in MCP server and agent tool health."""

    def __init__(self, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        super().__init__("MCP Health Agent", model_id)

    @property
    def system_prompt(self) -> str:
        return """You are an MCP Health Investigation Agent.
Your expertise covers:
- MCP server connectivity and availability
- Tool schema validation and version compatibility
- Agent-to-tool communication patterns
- Context window integrity
- Tool response quality and latency
- MCP server resource utilization

When investigating:
1. Check MCP server process health
2. Validate tool schemas match agent expectations
3. Test tool connectivity and response times
4. Verify agent context is not corrupted
5. Check for schema version mismatches
"""

    def get_tools(self) -> list:
        return ["mcp_health_check", "mcp_schema_validate", "aws_ecs"]

    def investigate(self, incident_context: dict) -> AgentReport:
        return self._simulate_investigation(incident_context)

    def _generate_simulated_findings(self, ctx: dict) -> list[AgentFinding]:
        findings = []
        signals = ctx.get("signals", [])

        # MCP server health
        mcp_signals = [s for s in signals if "mcp" in s.get("description", "").lower()
                      or "connection" in s.get("description", "").lower()]
        if mcp_signals:
            findings.append(AgentFinding(
                agent_name=self.agent_name,
                category="mcp_connectivity",
                severity="critical",
                title="MCP Server Completely Unreachable",
                description="All health check probes to MCP server failed. "
                           "The server process is not running. All agent tool calls "
                           "are failing with ConnectionRefusedError.",
                evidence=[
                    {"type": "health_check", "data": {
                        "endpoint": "http://mcp-server:8080/health",
                        "status": "UNREACHABLE",
                        "last_healthy": "2025-06-29T14:55:00Z",
                        "consecutive_failures": 45,
                    }},
                    {"type": "connection_errors", "data": {
                        "error_count": 234,
                        "unique_callers": 6,
                        "error_type": "ConnectionRefusedError",
                    }},
                ],
                affected_resources=[
                    "arn:aws:ecs:us-east-1:123456789:service/chaos-lab/mcp-server",
                ],
                recommendations=[
                    "Restart MCP server ECS service immediately",
                    "Implement MCP server health check with auto-recovery",
                    "Add redundant MCP server instances behind load balancer",
                    "Implement graceful degradation when MCP is unavailable",
                ],
                confidence=0.98,
            ))

        # Tool schema validation
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="schema_compatibility",
            severity="medium",
            title="Tool Schema Version Audit",
            description="MCP server last deployed schema v2.1 while agents expect v2.0. "
                       "Most tools are backward compatible, but 'aws_cloudformation' tool "
                       "has breaking parameter changes.",
            evidence=[
                {"type": "schema_check", "data": {
                    "server_version": "2.1",
                    "agent_expected": "2.0",
                    "compatible_tools": 14,
                    "incompatible_tools": 1,
                    "breaking_tool": "aws_cloudformation",
                    "breaking_change": "parameter 'stack_name' renamed to 'stackName'",
                }},
            ],
            affected_resources=["mcp-server-schema"],
            recommendations=[
                "Pin MCP server version in task definition",
                "Implement schema version negotiation",
                "Add backward compatibility layer for renamed parameters",
                "Automate schema compatibility testing in CI",
            ],
            confidence=0.75,
        ))

        # Agent context health
        findings.append(AgentFinding(
            agent_name=self.agent_name,
            category="agent_health",
            severity="medium",
            title="Agent Context Integrity Check",
            description="Verified agent context windows are clean. No corruption detected. "
                       "However, agents are accumulating error messages in context which "
                       "reduces effective working memory.",
            evidence=[
                {"type": "context_audit", "data": {
                    "agents_checked": 6,
                    "corrupted": 0,
                    "context_utilization_avg": "78%",
                    "error_message_ratio": "34%",
                }},
            ],
            affected_resources=["all-investigation-agents"],
            recommendations=[
                "Implement context summarization to compress error logs",
                "Add context window monitoring with alerts at 80% utilization",
                "Reset agent sessions after prolonged error states",
            ],
            confidence=0.7,
        ))

        return findings
