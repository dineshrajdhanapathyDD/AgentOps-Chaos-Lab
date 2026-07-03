"""
Chaos Lab MCP Server
=====================
Custom MCP server that exposes chaos lab tools to AI agents.
Provides tools for injection, monitoring, investigation, and recovery.
"""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


# MCP Tool Definitions - These are the tools exposed to agents via the MCP protocol

TOOL_DEFINITIONS = [
    {
        "name": "chaos_inject_failure",
        "description": "Inject a specific failure into the infrastructure. Use for chaos engineering testing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "failure_id": {
                    "type": "string",
                    "description": "The failure ID to inject (e.g., 'mcp-001', 'iam-002', 'lambda-001')",
                },
                "mode": {
                    "type": "string",
                    "enum": ["simulated", "live"],
                    "description": "Execution mode - simulated (safe) or live (modifies real resources)",
                    "default": "simulated",
                },
            },
            "required": ["failure_id"],
        },
    },
    {
        "name": "chaos_inject_random",
        "description": "Inject a random failure from the library, optionally filtered by category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "enum": ["mcp_failures", "iam_failures", "deployment_failures",
                             "data_failures", "networking_failures", "agent_failures"],
                    "description": "Optional category to filter random selection",
                },
                "cascade_count": {
                    "type": "integer",
                    "description": "If set, inject multiple cascading failures",
                    "minimum": 2,
                    "maximum": 5,
                },
            },
        },
    },
    {
        "name": "chaos_monitor_scan",
        "description": "Scan AWS infrastructure for active alarms, error patterns, and health signals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lookback_minutes": {
                    "type": "integer",
                    "description": "How many minutes back to look for signals",
                    "default": 15,
                },
            },
        },
    },
    {
        "name": "chaos_get_incidents",
        "description": "Get correlated incidents from detected signals.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "chaos_investigate",
        "description": "Trigger a full multi-agent investigation on the latest incident.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {
                    "type": "string",
                    "description": "Specific incident ID to investigate. If not provided, investigates latest.",
                },
            },
        },
    },
    {
        "name": "chaos_list_failures",
        "description": "List all available failures in the chaos library.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Filter by category",
                },
                "severity": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "Filter by severity",
                },
            },
        },
    },
    {
        "name": "chaos_rollback",
        "description": "Rollback all injected failures and restore system to clean state.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "chaos_get_report",
        "description": "Get the latest investigation report in markdown format.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {
                    "type": "string",
                    "enum": ["markdown", "json"],
                    "default": "markdown",
                },
            },
        },
    },
]


class ChaosLabMCPServer:
    """
    MCP Server implementation for the Chaos Lab.
    Handles tool calls from AI agents and routes to the appropriate chaos engine components.
    """

    def __init__(self, mode: str = "simulated"):
        self.mode = mode
        self._injector = None
        self._monitor = None
        self._last_report = None

    @property
    def injector(self):
        if self._injector is None:
            from chaos_engine.injector import ChaosInjector
            self._injector = ChaosInjector(mode=self.mode)
        return self._injector

    @property
    def monitor(self):
        if self._monitor is None:
            from chaos_engine.monitor import ChaosMonitor
            self._monitor = ChaosMonitor(mode=self.mode)
        return self._monitor

    def get_tools(self) -> list[dict]:
        """Return tool definitions for MCP protocol."""
        return TOOL_DEFINITIONS

    def handle_tool_call(self, tool_name: str, arguments: dict) -> dict:
        """
        Route a tool call to the appropriate handler.
        Returns structured result for the MCP protocol.
        """
        handlers = {
            "chaos_inject_failure": self._handle_inject_failure,
            "chaos_inject_random": self._handle_inject_random,
            "chaos_monitor_scan": self._handle_monitor_scan,
            "chaos_get_incidents": self._handle_get_incidents,
            "chaos_investigate": self._handle_investigate,
            "chaos_list_failures": self._handle_list_failures,
            "chaos_rollback": self._handle_rollback,
            "chaos_get_report": self._handle_get_report,
        }

        handler = handlers.get(tool_name)
        if not handler:
            return {"error": f"Unknown tool: {tool_name}", "available_tools": list(handlers.keys())}

        try:
            result = handler(arguments)
            return {"success": True, "result": result}
        except Exception as e:
            logger.error(f"Tool call failed: {tool_name} - {e}")
            return {"success": False, "error": str(e)}

    def _handle_inject_failure(self, args: dict) -> dict:
        """Inject a specific failure."""
        failure_id = args["failure_id"]
        failure = self.injector.library.get_failure(failure_id)
        if not failure:
            return {"error": f"Unknown failure ID: {failure_id}"}
        result = self.injector.inject(failure)
        return result.to_dict()

    def _handle_inject_random(self, args: dict) -> dict:
        """Inject random failure(s)."""
        from chaos_engine.failures import FailureCategory
        
        category = None
        if args.get("category"):
            category = FailureCategory(args["category"])

        cascade_count = args.get("cascade_count")
        if cascade_count:
            results = self.injector.inject_cascade(count=cascade_count)
            return {"injections": [r.to_dict() for r in results]}
        else:
            result = self.injector.inject_random(category)
            return result.to_dict()

    def _handle_monitor_scan(self, args: dict) -> dict:
        """Scan for signals."""
        lookback = args.get("lookback_minutes", 15)
        signals = self.monitor.scan(lookback_minutes=lookback)
        return {
            "signal_count": len(signals),
            "signals": [s.to_dict() for s in signals],
        }

    def _handle_get_incidents(self, args: dict) -> dict:
        """Get correlated incidents."""
        incidents = self.monitor.correlate()
        return {
            "incident_count": len(incidents),
            "incidents": [i.to_dict() for i in incidents],
        }

    def _handle_investigate(self, args: dict) -> dict:
        """Run full investigation."""
        from agents.orchestrator import PlannerAgent

        # Get incident to investigate
        if not self.monitor.incidents:
            self.monitor.scan()
            self.monitor.correlate()

        incidents = self.monitor.incidents
        if not incidents:
            return {"error": "No incidents to investigate"}

        incident_id = args.get("incident_id")
        if incident_id:
            incident = next((i for i in incidents if i.incident_id == incident_id), None)
            if not incident:
                return {"error": f"Incident {incident_id} not found"}
        else:
            incident = incidents[-1]

        planner = PlannerAgent()
        report = planner.investigate(incident.to_dict())
        self._last_report = report
        return report.to_dict()

    def _handle_list_failures(self, args: dict) -> dict:
        """List available failures."""
        from chaos_engine.failures import FailureCategory, Severity

        failures = self.injector.library.get_all_failures()
        
        if args.get("category"):
            cat = FailureCategory(args["category"])
            failures = [f for f in failures if f.category == cat]
        if args.get("severity"):
            sev = Severity(args["severity"])
            failures = [f for f in failures if f.severity == sev]

        return {
            "count": len(failures),
            "failures": [f.to_dict() for f in failures],
        }

    def _handle_rollback(self, args: dict) -> dict:
        """Rollback all injected failures."""
        results = self.injector.rollback_all()
        self.monitor.reset()
        return {"rolled_back": results, "status": "clean"}

    def _handle_get_report(self, args: dict) -> dict:
        """Get latest report."""
        if not self._last_report:
            return {"error": "No investigation report available. Run chaos_investigate first."}
        
        fmt = args.get("format", "markdown")
        if fmt == "markdown":
            return {"report": self._last_report.to_markdown()}
        return {"report": self._last_report.to_dict()}


# --- MCP Protocol Transport (stdio) ---

def run_stdio_server():
    """
    Run the MCP server using stdio transport.
    Reads JSON-RPC messages from stdin, writes responses to stdout.
    """
    import sys
    
    server = ChaosLabMCPServer(mode="simulated")
    logger.info("Chaos Lab MCP Server started (stdio transport)")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            request = json.loads(line)
            method = request.get("method", "")
            params = request.get("params", {})
            req_id = request.get("id")

            if method == "initialize":
                response = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {
                            "name": "chaos-lab-mcp-server",
                            "version": "1.0.0",
                        },
                    },
                }
            elif method == "tools/list":
                response = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"tools": server.get_tools()},
                }
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments", {})
                result = server.handle_tool_call(tool_name, tool_args)
                response = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result, indent=2)}],
                    },
                }
            else:
                response = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {},
                }

            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()

        except json.JSONDecodeError:
            logger.error(f"Invalid JSON: {line}")
        except Exception as e:
            error_response = {
                "jsonrpc": "2.0",
                "id": request.get("id") if "request" in dir() else None,
                "error": {"code": -32603, "message": str(e)},
            }
            sys.stdout.write(json.dumps(error_response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    run_stdio_server()
