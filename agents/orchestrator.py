"""
Planner/Orchestrator Agent
============================
The central coordinator that receives incidents and dispatches
specialized agents to investigate different aspects of the failure.
Correlates findings and produces a unified root cause report.
"""

import json
import logging
import time
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Any

from .base_agent import BaseInvestigationAgent, AgentReport, AgentFinding

logger = logging.getLogger(__name__)


@dataclass
class InvestigationPlan:
    """Plan created by the orchestrator for parallel agent dispatch."""
    incident_id: str
    agents_to_dispatch: list[str]
    priority_order: list[str]
    context_for_agents: dict
    estimated_duration: int  # seconds

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "agents_to_dispatch": self.agents_to_dispatch,
            "priority_order": self.priority_order,
            "estimated_duration": self.estimated_duration,
        }


@dataclass
class UnifiedReport:
    """The final unified root cause report from all agents."""
    incident_id: str
    timestamp: str
    root_cause: str
    root_cause_confidence: float
    cascading_effects: list[str]
    agent_reports: list[dict]
    timeline: list[dict]
    recovery_plan: list[dict]
    prevention_recommendations: list[str]
    total_investigation_time: float

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "timestamp": self.timestamp,
            "root_cause": self.root_cause,
            "root_cause_confidence": self.root_cause_confidence,
            "cascading_effects": self.cascading_effects,
            "agent_reports": self.agent_reports,
            "timeline": self.timeline,
            "recovery_plan": self.recovery_plan,
            "prevention_recommendations": self.prevention_recommendations,
            "total_investigation_time": self.total_investigation_time,
        }

    def to_markdown(self) -> str:
        """Render as markdown report."""
        sections = [
            f"# Root Cause Analysis: {self.incident_id}",
            f"**Generated:** {self.timestamp}",
            f"**Investigation Time:** {self.total_investigation_time:.1f}s",
            "",
            "## Root Cause",
            f"**{self.root_cause}**",
            f"Confidence: {self.root_cause_confidence:.0%}",
            "",
            "## Cascading Effects",
        ]
        for effect in self.cascading_effects:
            sections.append(f"- {effect}")

        sections.extend(["", "## Investigation Timeline"])
        for event in self.timeline:
            sections.append(f"- **{event.get('time', '')}**: {event.get('event', '')}")

        sections.extend(["", "## Recovery Plan"])
        for i, step in enumerate(self.recovery_plan, 1):
            priority = step.get("priority", "medium")
            sections.append(f"{i}. [{priority.upper()}] {step.get('action', '')}")
            if step.get("details"):
                sections.append(f"   - {step['details']}")

        sections.extend(["", "## Agent Findings Summary"])
        for report in self.agent_reports:
            sections.append(f"\n### {report.get('agent_name', 'Unknown Agent')}")
            sections.append(f"Status: {report.get('status', 'N/A')}")
            for finding in report.get("findings", []):
                sections.append(f"- [{finding.get('severity', '')}] {finding.get('title', '')}")

        sections.extend(["", "## Prevention Recommendations"])
        for i, rec in enumerate(self.prevention_recommendations, 1):
            sections.append(f"{i}. {rec}")

        return "\n".join(sections)


class PlannerAgent:
    """
    The orchestrator that coordinates the multi-agent investigation.
    
    Workflow:
    1. Receive incident from ChaosMonitor
    2. Analyze signals to determine which agents to dispatch
    3. Dispatch specialized agents in priority order
    4. Collect and correlate findings
    5. Produce unified root cause report
    """

    AGENT_REGISTRY = {
        "infrastructure": "InfrastructureAgent",
        "security": "SecurityAgent",
        "cost": "CostAgent",
        "deployment": "DeploymentAgent",
        "mcp_health": "MCPHealthAgent",
        "recovery": "RecoveryAgent",
    }

    # Mapping of failure categories to relevant agents
    CATEGORY_AGENT_MAP = {
        "mcp_failures": ["mcp_health", "infrastructure", "recovery"],
        "iam_failures": ["security", "infrastructure", "recovery"],
        "deployment_failures": ["deployment", "infrastructure", "recovery"],
        "data_failures": ["infrastructure", "mcp_health", "recovery"],
        "networking_failures": ["infrastructure", "deployment", "recovery"],
        "agent_failures": ["mcp_health", "security", "recovery"],
        "unknown": ["infrastructure", "security", "deployment", "mcp_health", "recovery"],
    }

    def __init__(self, model_id: str = "us.anthropic.claude-sonnet-4-20250514"):
        self.model_id = model_id
        self._agents: dict[str, BaseInvestigationAgent] = {}
        self._initialize_agents()

    def _initialize_agents(self):
        """Lazy-load specialized agents."""
        from .infrastructure_agent import InfrastructureAgent
        from .security_agent import SecurityAgent
        from .cost_agent import CostAgent
        from .deployment_agent import DeploymentAgent
        from .mcp_health_agent import MCPHealthAgent
        from .recovery_agent import RecoveryAgent

        self._agents = {
            "infrastructure": InfrastructureAgent(),
            "security": SecurityAgent(),
            "cost": CostAgent(),
            "deployment": DeploymentAgent(),
            "mcp_health": MCPHealthAgent(),
            "recovery": RecoveryAgent(),
        }

    def plan_investigation(self, incident: dict) -> InvestigationPlan:
        """
        Analyze the incident and create a dispatch plan.
        Determines which agents are needed based on the failure category and signals.
        """
        category = incident.get("likely_category", "unknown")
        agents_needed = self.CATEGORY_AGENT_MAP.get(category, self.CATEGORY_AGENT_MAP["unknown"])

        # Always add cost agent for high/critical severity
        signals = incident.get("signals", [])
        has_critical = any(s.get("severity") == "critical" for s in signals)
        if has_critical and "cost" not in agents_needed:
            agents_needed.insert(-1, "cost")  # Before recovery

        # Priority: recovery agent always last (needs other findings first)
        priority = [a for a in agents_needed if a != "recovery"] + ["recovery"]

        plan = InvestigationPlan(
            incident_id=incident.get("incident_id", "UNKNOWN"),
            agents_to_dispatch=agents_needed,
            priority_order=priority,
            context_for_agents=incident,
            estimated_duration=len(agents_needed) * 30,
        )

        logger.info(f"Investigation plan: dispatching {agents_needed} for {category} incident")
        return plan

    def investigate(self, incident: dict) -> UnifiedReport:
        """
        Run the full investigation pipeline.
        Dispatches agents, collects findings, correlates, and produces report.
        """
        start_time = time.time()
        timestamp = datetime.now(timezone.utc).isoformat()

        # Step 1: Plan
        plan = self.plan_investigation(incident)
        logger.info(f"Starting investigation for {plan.incident_id}")

        # Step 2: Dispatch agents in priority order
        agent_reports: list[AgentReport] = []
        timeline = [{"time": timestamp, "event": "Investigation started"}]

        for agent_name in plan.priority_order:
            agent = self._agents.get(agent_name)
            if not agent:
                logger.warning(f"Agent '{agent_name}' not found, skipping")
                continue

            agent_start = datetime.now(timezone.utc).isoformat()
            timeline.append({"time": agent_start, "event": f"Dispatched {agent_name} agent"})

            try:
                # Pass accumulated findings to later agents
                context = dict(incident)
                context["prior_findings"] = [r.to_dict() for r in agent_reports]
                
                report = agent.investigate(context)
                agent_reports.append(report)
                
                timeline.append({
                    "time": datetime.now(timezone.utc).isoformat(),
                    "event": f"{agent_name} completed: {len(report.findings)} findings",
                })
            except Exception as e:
                logger.error(f"Agent {agent_name} failed: {e}")
                timeline.append({
                    "time": datetime.now(timezone.utc).isoformat(),
                    "event": f"{agent_name} FAILED: {str(e)}",
                })

        # Step 3: Correlate and produce unified report
        unified = self._produce_unified_report(
            incident=incident,
            agent_reports=agent_reports,
            timeline=timeline,
            start_time=start_time,
        )

        return unified

    def _produce_unified_report(
        self,
        incident: dict,
        agent_reports: list[AgentReport],
        timeline: list[dict],
        start_time: float,
    ) -> UnifiedReport:
        """Correlate all agent findings into a unified report."""
        
        # Collect all findings across agents
        all_findings = []
        for report in agent_reports:
            all_findings.extend(report.findings)

        # Determine root cause (highest confidence critical finding)
        root_cause = "Unknown - insufficient evidence"
        root_cause_confidence = 0.0
        if all_findings:
            sorted_findings = sorted(
                all_findings,
                key=lambda f: (
                    {"critical": 4, "high": 3, "medium": 2, "low": 1}.get(f.severity, 0),
                    f.confidence,
                ),
                reverse=True,
            )
            top_finding = sorted_findings[0]
            root_cause = top_finding.description
            root_cause_confidence = top_finding.confidence

        # Aggregate cascading effects
        cascading = []
        for f in all_findings:
            if f.category == "cascading_effect":
                cascading.append(f.title)
        if not cascading:
            cascading = [f.title for f in all_findings if f.severity in ("high", "critical")]

        # Build recovery plan from recovery agent + other recommendations
        recovery_plan = self._build_recovery_plan(agent_reports)

        # Prevention recommendations
        prevention = self._build_prevention_recs(all_findings)

        elapsed = time.time() - start_time
        timeline.append({
            "time": datetime.now(timezone.utc).isoformat(),
            "event": f"Investigation complete ({elapsed:.1f}s)",
        })

        return UnifiedReport(
            incident_id=incident.get("incident_id", "UNKNOWN"),
            timestamp=datetime.now(timezone.utc).isoformat(),
            root_cause=root_cause,
            root_cause_confidence=root_cause_confidence,
            cascading_effects=cascading,
            agent_reports=[r.to_dict() for r in agent_reports],
            timeline=timeline,
            recovery_plan=recovery_plan,
            prevention_recommendations=prevention,
            total_investigation_time=elapsed,
        )

    def _build_recovery_plan(self, agent_reports: list[AgentReport]) -> list[dict]:
        """Build prioritized recovery plan from agent recommendations."""
        plan = []
        priority_map = {"critical": 1, "high": 2, "medium": 3, "low": 4}

        for report in agent_reports:
            for finding in report.findings:
                for rec in finding.recommendations:
                    plan.append({
                        "action": rec,
                        "priority": finding.severity,
                        "source_agent": report.agent_name,
                        "details": f"Based on: {finding.title}",
                    })

        # Sort by priority
        plan.sort(key=lambda x: priority_map.get(x["priority"], 5))
        return plan

    def _build_prevention_recs(self, findings: list[AgentFinding]) -> list[str]:
        """Aggregate prevention recommendations."""
        recs = set()
        for f in findings:
            for r in f.recommendations:
                if "prevent" in r.lower() or "monitor" in r.lower() or "automate" in r.lower():
                    recs.add(r)
        
        # Add standard recommendations
        recs.update([
            "Implement automated drift detection for CloudFormation stacks",
            "Set up circuit breakers for inter-service communication",
            "Enable credential rotation with AWS Secrets Manager",
            "Deploy canary releases with automated rollback",
            "Add comprehensive observability with distributed tracing",
        ])
        return sorted(list(recs))[:10]


def run_investigation(incident: dict) -> str:
    """
    Entry point for CLI and external callers.
    Returns markdown report string.
    """
    planner = PlannerAgent()
    report = planner.investigate(incident)
    return report.to_markdown()


def investigate():
    """CLI entry point."""
    import sys
    from chaos_engine.monitor import ChaosMonitor

    monitor = ChaosMonitor(mode="simulated")
    signals = monitor.scan()
    incidents = monitor.correlate()

    if not incidents:
        print("No incidents detected.")
        sys.exit(0)

    latest = incidents[-1]
    markdown = run_investigation(latest.to_dict())
    print(markdown)
