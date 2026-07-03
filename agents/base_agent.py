"""
Base Agent
===========
Shared base class for all specialized investigation agents.
Provides common patterns for Strands agent initialization,
tool access, and structured output.
"""

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class AgentFinding:
    """A finding from a specialized agent's investigation."""
    agent_name: str
    category: str
    severity: str  # low, medium, high, critical
    title: str
    description: str
    evidence: list[dict] = field(default_factory=list)
    affected_resources: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    confidence: float = 0.0
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return {
            "agent_name": self.agent_name,
            "category": self.category,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "evidence": self.evidence,
            "affected_resources": self.affected_resources,
            "recommendations": self.recommendations,
            "confidence": self.confidence,
            "timestamp": self.timestamp,
        }


@dataclass
class AgentReport:
    """Complete report from a specialized agent."""
    agent_name: str
    investigation_id: str
    started_at: str
    completed_at: str = ""
    findings: list[AgentFinding] = field(default_factory=list)
    summary: str = ""
    raw_evidence: list[dict] = field(default_factory=list)
    status: str = "completed"  # completed, partial, failed

    def to_dict(self) -> dict:
        return {
            "agent_name": self.agent_name,
            "investigation_id": self.investigation_id,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "findings": [f.to_dict() for f in self.findings],
            "summary": self.summary,
            "raw_evidence": self.raw_evidence,
            "status": self.status,
        }


class BaseInvestigationAgent(ABC):
    """
    Base class for all investigation agents.
    
    Each specialized agent:
    1. Receives incident context from the orchestrator
    2. Uses its domain-specific tools to gather evidence
    3. Analyzes findings and produces a structured report
    """

    def __init__(self, agent_name: str, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        self.agent_name = agent_name
        self.model_id = model_id
        self._agent = None

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """The system prompt that defines this agent's expertise."""
        ...

    @abstractmethod
    def get_tools(self) -> list:
        """Return the tools available to this agent."""
        ...

    @abstractmethod
    def investigate(self, incident_context: dict) -> AgentReport:
        """
        Run investigation on the given incident.
        
        Args:
            incident_context: Dict containing signals, affected services,
                            and any prior findings from other agents.
        
        Returns:
            AgentReport with findings and recommendations.
        """
        ...

    def _create_agent(self):
        """Create the Strands agent instance with tools."""
        try:
            from strands import Agent
            self._agent = Agent(
                model=self.model_id,
                system_prompt=self.system_prompt,
                tools=self.get_tools(),
            )
        except ImportError:
            logger.warning("strands-agents not installed, using simulated mode")
            self._agent = None

    def _build_investigation_prompt(self, incident_context: dict) -> str:
        """Build the investigation prompt from incident context."""
        return f"""
Investigate this incident and provide your analysis:

## Incident Details
- Incident ID: {incident_context.get('incident_id', 'N/A')}
- Detected At: {incident_context.get('detected_at', 'N/A')}
- Likely Category: {incident_context.get('likely_category', 'unknown')}
- Confidence: {incident_context.get('confidence', 0):.0%}

## Affected Services
{json.dumps(incident_context.get('affected_services', []), indent=2)}

## Detected Signals
{json.dumps(incident_context.get('signals', []), indent=2)}

## Your Task
Use your specialized tools to:
1. Gather evidence related to your domain
2. Identify root causes within your area of expertise
3. Assess severity and blast radius
4. Recommend specific remediation steps

Provide your findings in a structured format.
"""

    def _simulate_investigation(self, incident_context: dict) -> AgentReport:
        """Simulate investigation when Strands is not available."""
        started = datetime.now(timezone.utc).isoformat()
        findings = self._generate_simulated_findings(incident_context)
        completed = datetime.now(timezone.utc).isoformat()

        return AgentReport(
            agent_name=self.agent_name,
            investigation_id=incident_context.get("incident_id", "SIM-0001"),
            started_at=started,
            completed_at=completed,
            findings=findings,
            summary=f"{self.agent_name} identified {len(findings)} findings.",
            status="completed",
        )

    @abstractmethod
    def _generate_simulated_findings(self, incident_context: dict) -> list[AgentFinding]:
        """Generate simulated findings for demo mode."""
        ...
