"""
Chaos Lab CLI
==============
Command-line interface for the AgentOps Chaos Lab.
Supports injecting failures, monitoring, and triggering investigations.
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.markdown import Markdown
from rich import print as rprint

from .failures import FailureLibrary, FailureCategory, Severity
from .injector import ChaosInjector
from .monitor import ChaosMonitor

console = Console()
logger = logging.getLogger(__name__)


def cmd_list_failures(args):
    """List all available failures in the library."""
    library = FailureLibrary()
    
    table = Table(title="Failure Library", show_lines=True)
    table.add_column("ID", style="cyan", width=10)
    table.add_column("Name", style="bold")
    table.add_column("Category", style="green")
    table.add_column("Severity", style="red")
    table.add_column("Services Affected")

    failures = library.get_all_failures()
    if args.category:
        cat = FailureCategory(args.category)
        failures = library.get_by_category(cat)
    if args.severity:
        sev = Severity(args.severity)
        failures = [f for f in failures if f.severity == sev]

    for f in failures:
        sev_style = {
            "low": "[green]",
            "medium": "[yellow]",
            "high": "[red]",
            "critical": "[bold red]",
        }.get(f.severity.value, "")
        table.add_row(
            f.id,
            f.name,
            f.category.value,
            f"{sev_style}{f.severity.value}[/]",
            ", ".join(f.aws_services_affected),
        )

    console.print(table)
    console.print(f"\nTotal: {len(failures)} failures")


def cmd_inject(args):
    """Inject a failure."""
    injector = ChaosInjector(config_path=args.config, mode=args.mode)

    if args.failure_id:
        failure = injector.library.get_failure(args.failure_id)
        if not failure:
            console.print(f"[red]Error: Unknown failure ID '{args.failure_id}'[/]")
            sys.exit(1)
        result = injector.inject(failure)
    elif args.cascade:
        results = injector.inject_cascade(count=args.cascade)
        for r in results:
            _print_injection_result(r)
        return
    else:
        category = FailureCategory(args.category) if args.category else None
        result = injector.inject_random(category)

    _print_injection_result(result)


def cmd_monitor(args):
    """Monitor for symptoms and correlate signals."""
    monitor = ChaosMonitor(config_path=args.config, mode=args.mode)

    console.print("[bold cyan]Scanning for signals...[/]")
    signals = monitor.scan(lookback_minutes=args.lookback)

    if not signals:
        console.print("[green]No signals detected. Infrastructure looks healthy.[/]")
        return

    # Display signals
    table = Table(title="Detected Signals")
    table.add_column("Source", style="cyan")
    table.add_column("Type")
    table.add_column("Severity", style="red")
    table.add_column("Description")

    for signal in signals:
        table.add_row(signal.source, signal.signal_type, signal.severity, signal.description)

    console.print(table)

    # Correlate into incidents
    incidents = monitor.correlate()
    if incidents:
        for incident in incidents:
            console.print(Panel(
                f"[bold]{incident.summary}[/]\n\n"
                f"Category: {incident.likely_category}\n"
                f"Confidence: {incident.confidence:.0%}\n"
                f"Services: {', '.join(incident.affected_services)}",
                title=f"Incident {incident.incident_id}",
                border_style="red",
            ))

    # Output JSON for agent consumption
    if args.json:
        output = {
            "signals": [s.to_dict() for s in signals],
            "incidents": [i.to_dict() for i in incidents],
        }
        print(json.dumps(output, indent=2))


def cmd_investigate(args):
    """Trigger a full agent investigation."""
    from agents.orchestrator import run_investigation

    monitor = ChaosMonitor(config_path=args.config, mode=args.mode)
    signals = monitor.scan()
    incidents = monitor.correlate()

    if not incidents:
        console.print("[yellow]No incidents to investigate.[/]")
        return

    latest = incidents[-1]
    console.print(f"[bold]Investigating incident: {latest.incident_id}[/]")
    
    report = run_investigation(latest.to_dict())
    console.print(Panel(Markdown(report), title="Investigation Report", border_style="green"))


def cmd_demo(args):
    """Run a full demo: inject -> monitor -> investigate."""
    console.print(Panel(
        "[bold cyan]AgentOps Chaos Lab - Full Demo[/]\n\n"
        "This will:\n"
        "1. Inject a random failure (simulated)\n"
        "2. Monitor for symptoms\n"
        "3. Trigger AI agent investigation\n"
        "4. Produce a unified root cause report",
        title="Chaos Lab Demo",
    ))

    # Step 1: Inject
    console.print("\n[bold red]Step 1: Injecting Failure...[/]")
    injector = ChaosInjector(mode="simulated")
    result = injector.inject_random()
    _print_injection_result(result)
    time.sleep(2)

    # Step 2: Monitor
    console.print("\n[bold yellow]Step 2: Monitoring for Symptoms...[/]")
    monitor = ChaosMonitor(mode="simulated")
    signals = monitor.scan()
    console.print(f"  Detected {len(signals)} signals")
    incidents = monitor.correlate()
    time.sleep(1)

    # Step 3: Investigate
    if incidents:
        console.print("\n[bold green]Step 3: AI Agent Investigation...[/]")
        latest = incidents[-1]
        console.print(f"  Incident: {latest.incident_id}")
        console.print(f"  Category: {latest.likely_category}")
        console.print(f"  Confidence: {latest.confidence:.0%}")
        console.print(f"  Services: {', '.join(latest.affected_services)}")

        # In full mode, this would call the orchestrator agent
        console.print("\n[bold blue]Step 4: Generating Root Cause Report...[/]")
        console.print("  [dim](In production, this dispatches to specialized agents)[/]")

        _print_demo_report(result, latest)


def _print_injection_result(result):
    """Pretty-print an injection result."""
    status = "[green]SUCCESS[/]" if result.success else "[red]FAILED[/]"
    console.print(Panel(
        f"Failure: [bold]{result.failure_name}[/]\n"
        f"ID: {result.failure_id}\n"
        f"Mode: {result.mode}\n"
        f"Status: {status}\n"
        f"Time: {result.timestamp}",
        title="Injection Result",
        border_style="yellow",
    ))
    if result.details:
        console.print(f"  Details: {json.dumps(result.details, indent=4)}")


def _print_demo_report(injection_result, incident):
    """Print a demo investigation report."""
    report = f"""
## Root Cause Analysis Report

**Incident:** {incident.incident_id}
**Detected:** {incident.detected_at}
**Injected Failure:** {injection_result.failure_name}

### Signal Correlation
- {len(incident.signals)} signals detected across {len(incident.affected_services)} services
- Category: {incident.likely_category}
- Confidence: {incident.confidence:.0%}

### Affected Services
{chr(10).join(f'- {svc}' for svc in incident.affected_services)}

### Root Cause
The failure was identified as **{injection_result.failure_name}** ({injection_result.failure_id}).

### Recovery Plan
{chr(10).join(f'{i+1}. {step}' for i, step in enumerate(injection_result.details.get('recovery_steps', injection_result.rollback_info.get('recovery_steps', ['Check system logs']))))}

### Prevention Recommendations
1. Implement circuit breakers for inter-service communication
2. Add redundancy for critical MCP server connections
3. Set up automated credential rotation
4. Enable CloudFormation drift detection on schedule
5. Add canary deployments for artifact validation
"""
    console.print(Panel(Markdown(report), title="Investigation Report", border_style="green"))


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="chaos-lab",
        description="AgentOps Chaos Lab - AI-driven chaos engineering",
    )
    parser.add_argument("--config", default="config.yaml", help="Path to config file")
    parser.add_argument("--mode", choices=["simulated", "live"], default="simulated",
                       help="Execution mode (simulated or live)")

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # list command
    list_parser = subparsers.add_parser("list", help="List available failures")
    list_parser.add_argument("--category", help="Filter by category")
    list_parser.add_argument("--severity", help="Filter by severity")
    list_parser.set_defaults(func=cmd_list_failures)

    # inject command
    inject_parser = subparsers.add_parser("inject", help="Inject a failure")
    inject_parser.add_argument("--failure-id", help="Specific failure ID to inject")
    inject_parser.add_argument("--category", help="Random failure from category")
    inject_parser.add_argument("--cascade", type=int, help="Inject N cascading failures")
    inject_parser.set_defaults(func=cmd_inject)

    # monitor command
    monitor_parser = subparsers.add_parser("monitor", help="Monitor for symptoms")
    monitor_parser.add_argument("--lookback", type=int, default=15, help="Lookback window in minutes")
    monitor_parser.add_argument("--json", action="store_true", help="Output as JSON")
    monitor_parser.set_defaults(func=cmd_monitor)

    # investigate command
    inv_parser = subparsers.add_parser("investigate", help="Trigger AI investigation")
    inv_parser.set_defaults(func=cmd_investigate)

    # demo command
    demo_parser = subparsers.add_parser("demo", help="Run full demo")
    demo_parser.set_defaults(func=cmd_demo)

    args = parser.parse_args()
    
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if not args.command:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
