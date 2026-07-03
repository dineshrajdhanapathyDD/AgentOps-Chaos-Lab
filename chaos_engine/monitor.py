"""
Chaos Monitor
==============
Watches AWS CloudWatch for alarms and symptoms triggered by injected failures.
Correlates signals across services to detect cascading failure patterns.
"""

import json
import logging
import time
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, field
from typing import Any

import boto3
import yaml

logger = logging.getLogger(__name__)


@dataclass
class DetectedSignal:
    """A signal detected by the monitor."""
    source: str  # e.g., "CloudWatch", "CloudTrail", "ECS Events"
    signal_type: str  # e.g., "alarm", "error_log", "event"
    severity: str
    timestamp: str
    description: str
    raw_data: dict = field(default_factory=dict)
    related_resources: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "signal_type": self.signal_type,
            "severity": self.severity,
            "timestamp": self.timestamp,
            "description": self.description,
            "raw_data": self.raw_data,
            "related_resources": self.related_resources,
        }


@dataclass
class CorrelatedIncident:
    """Multiple signals correlated into a single incident."""
    incident_id: str
    detected_at: str
    signals: list[DetectedSignal]
    affected_services: list[str]
    likely_category: str
    confidence: float
    summary: str

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "detected_at": self.detected_at,
            "signals": [s.to_dict() for s in self.signals],
            "affected_services": self.affected_services,
            "likely_category": self.likely_category,
            "confidence": self.confidence,
            "summary": self.summary,
        }


class ChaosMonitor:
    """
    Monitors AWS infrastructure for symptoms of injected failures.
    
    Pulls data from:
    - CloudWatch Alarms (state changes)
    - CloudWatch Logs Insights (error patterns)
    - CloudTrail (API call failures)
    - ECS/Lambda events (service health)
    - Custom metrics (MCP server health)
    """

    def __init__(self, config_path: str = "config.yaml", mode: str = "simulated"):
        self.mode = mode
        self.config = self._load_config(config_path)
        self.detected_signals: list[DetectedSignal] = []
        self.incidents: list[CorrelatedIncident] = []
        self._incident_counter = 0

        if mode == "live":
            region = self.config.get("aws", {}).get("region", "us-east-1")
            self._cw = boto3.client("cloudwatch", region_name=region)
            self._logs = boto3.client("logs", region_name=region)
            self._ct = boto3.client("cloudtrail", region_name=region)
            self._ecs = boto3.client("ecs", region_name=region)
            self._lambda = boto3.client("lambda", region_name=region)

    def _load_config(self, config_path: str) -> dict:
        try:
            with open(config_path, "r") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            return {"aws": {"region": "us-east-1"}, "notifications": {}}

    def scan(self, lookback_minutes: int = 15) -> list[DetectedSignal]:
        """
        Perform a full scan across all signal sources.
        Returns newly detected signals since last scan.
        """
        logger.info(f"Scanning for signals (lookback={lookback_minutes}m, mode={self.mode})")
        new_signals = []

        if self.mode == "simulated":
            new_signals = self._simulated_scan()
        else:
            new_signals.extend(self._scan_cloudwatch_alarms(lookback_minutes))
            new_signals.extend(self._scan_cloudwatch_logs(lookback_minutes))
            new_signals.extend(self._scan_cloudtrail(lookback_minutes))
            new_signals.extend(self._scan_ecs_events(lookback_minutes))
            new_signals.extend(self._scan_lambda_errors(lookback_minutes))

        self.detected_signals.extend(new_signals)
        logger.info(f"Detected {len(new_signals)} new signals")
        return new_signals

    def correlate(self) -> list[CorrelatedIncident]:
        """
        Correlate detected signals into incidents.
        Groups signals by time proximity and affected resources.
        """
        if not self.detected_signals:
            return []

        # Group signals by time window (5-minute buckets)
        time_groups = self._group_by_time(self.detected_signals, window_minutes=5)
        
        new_incidents = []
        for group in time_groups:
            if len(group) >= 1:  # Even single signals can be incidents
                incident = self._create_incident(group)
                new_incidents.append(incident)

        self.incidents.extend(new_incidents)
        return new_incidents

    def _simulated_scan(self) -> list[DetectedSignal]:
        """Generate simulated signals for demo/testing."""
        now = datetime.now(timezone.utc).isoformat()
        
        # Simulate a realistic multi-signal incident
        return [
            DetectedSignal(
                source="CloudWatch",
                signal_type="alarm",
                severity="high",
                timestamp=now,
                description="Lambda function chaos-lab-handler duration exceeded threshold",
                raw_data={
                    "alarm_name": "ChaosLab-LambdaDuration",
                    "state": "ALARM",
                    "threshold": 5000,
                    "current_value": 60000,
                },
                related_resources=["arn:aws:lambda:us-east-1:123456789:function:chaos-lab-handler"],
            ),
            DetectedSignal(
                source="CloudWatch",
                signal_type="alarm",
                severity="high",
                timestamp=now,
                description="API Gateway 5XX error rate exceeded 10%",
                raw_data={
                    "alarm_name": "ChaosLab-API5XX",
                    "state": "ALARM",
                    "threshold": 10,
                    "current_value": 95.2,
                },
                related_resources=["arn:aws:apigateway:us-east-1::/restapis/abc123"],
            ),
            DetectedSignal(
                source="CloudTrail",
                signal_type="api_error",
                severity="critical",
                timestamp=now,
                description="Multiple AccessDenied errors from chaos-lab-execution-role",
                raw_data={
                    "event_name": "InvokeModel",
                    "error_code": "AccessDeniedException",
                    "source_ip": "10.0.1.50",
                    "user_agent": "strands-agents/1.0",
                    "count": 47,
                },
                related_resources=[
                    "arn:aws:iam::123456789:role/chaos-lab-execution-role",
                    "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-sonnet-4-20250514",
                ],
            ),
            DetectedSignal(
                source="ECS",
                signal_type="service_event",
                severity="medium",
                timestamp=now,
                description="ECS service chaos-lab-mcp-server has 0 running tasks",
                raw_data={
                    "service": "chaos-lab-mcp-server",
                    "desired_count": 2,
                    "running_count": 0,
                    "event": "service has reached a steady state with 0 running tasks",
                },
                related_resources=["arn:aws:ecs:us-east-1:123456789:service/chaos-lab/mcp-server"],
            ),
            DetectedSignal(
                source="CloudWatch Logs",
                signal_type="error_pattern",
                severity="high",
                timestamp=now,
                description="Spike in ConnectionRefusedError in agent logs",
                raw_data={
                    "log_group": "/aws/ecs/chaos-lab-agents",
                    "pattern": "ConnectionRefusedError",
                    "count_last_5min": 234,
                    "baseline": 0,
                },
                related_resources=["/aws/ecs/chaos-lab-agents"],
            ),
        ]

    def _scan_cloudwatch_alarms(self, lookback_minutes: int) -> list[DetectedSignal]:
        """Scan CloudWatch for alarms in ALARM state."""
        signals = []
        try:
            response = self._cw.describe_alarms(StateValue="ALARM")
            for alarm in response.get("MetricAlarms", []):
                signals.append(DetectedSignal(
                    source="CloudWatch",
                    signal_type="alarm",
                    severity=self._alarm_severity(alarm),
                    timestamp=alarm.get("StateUpdatedTimestamp", "").isoformat()
                        if hasattr(alarm.get("StateUpdatedTimestamp", ""), "isoformat")
                        else str(alarm.get("StateUpdatedTimestamp", "")),
                    description=f"Alarm {alarm['AlarmName']} in ALARM state: {alarm.get('StateReason', '')}",
                    raw_data={
                        "alarm_name": alarm["AlarmName"],
                        "namespace": alarm.get("Namespace"),
                        "metric": alarm.get("MetricName"),
                        "threshold": alarm.get("Threshold"),
                    },
                    related_resources=alarm.get("AlarmArn", "").split(","),
                ))
        except Exception as e:
            logger.error(f"Error scanning CloudWatch alarms: {e}")
        return signals

    def _scan_cloudwatch_logs(self, lookback_minutes: int) -> list[DetectedSignal]:
        """Scan CloudWatch Logs for error patterns."""
        signals = []
        error_patterns = [
            "ConnectionRefusedError",
            "AccessDeniedException",
            "TimeoutError",
            "ResourceNotFoundException",
            "Task timed out",
        ]
        start_time = int((datetime.now(timezone.utc) - timedelta(minutes=lookback_minutes)).timestamp() * 1000)
        end_time = int(datetime.now(timezone.utc).timestamp() * 1000)

        log_groups = ["/aws/ecs/chaos-lab-agents", "/aws/lambda/chaos-lab-handler"]
        
        for log_group in log_groups:
            for pattern in error_patterns:
                try:
                    response = self._logs.filter_log_events(
                        logGroupName=log_group,
                        startTime=start_time,
                        endTime=end_time,
                        filterPattern=pattern,
                        limit=5,
                    )
                    events = response.get("events", [])
                    if events:
                        signals.append(DetectedSignal(
                            source="CloudWatch Logs",
                            signal_type="error_pattern",
                            severity="high",
                            timestamp=datetime.now(timezone.utc).isoformat(),
                            description=f"Found {len(events)}+ occurrences of '{pattern}' in {log_group}",
                            raw_data={
                                "log_group": log_group,
                                "pattern": pattern,
                                "count": len(events),
                                "sample": events[0].get("message", "")[:200],
                            },
                            related_resources=[log_group],
                        ))
                except Exception as e:
                    logger.debug(f"Log scan error for {log_group}/{pattern}: {e}")
        return signals

    def _scan_cloudtrail(self, lookback_minutes: int) -> list[DetectedSignal]:
        """Scan CloudTrail for failed API calls."""
        signals = []
        start_time = datetime.now(timezone.utc) - timedelta(minutes=lookback_minutes)
        try:
            response = self._ct.lookup_events(
                LookupAttributes=[{
                    "AttributeKey": "ReadOnly",
                    "AttributeValue": "false",
                }],
                StartTime=start_time,
                MaxResults=50,
            )
            error_events = [
                e for e in response.get("Events", [])
                if "errorCode" in json.loads(e.get("CloudTrailEvent", "{}"))
            ]
            for event in error_events[:10]:
                ct_event = json.loads(event.get("CloudTrailEvent", "{}"))
                signals.append(DetectedSignal(
                    source="CloudTrail",
                    signal_type="api_error",
                    severity="high" if "Denied" in ct_event.get("errorCode", "") else "medium",
                    timestamp=event.get("EventTime", "").isoformat()
                        if hasattr(event.get("EventTime", ""), "isoformat")
                        else str(event.get("EventTime", "")),
                    description=f"{ct_event.get('eventName')}: {ct_event.get('errorCode')} - {ct_event.get('errorMessage', '')}",
                    raw_data={
                        "event_name": ct_event.get("eventName"),
                        "error_code": ct_event.get("errorCode"),
                        "error_message": ct_event.get("errorMessage"),
                        "source_ip": ct_event.get("sourceIPAddress"),
                        "user_identity": ct_event.get("userIdentity", {}).get("arn"),
                    },
                    related_resources=[r.get("ARN", "") for r in event.get("Resources", [])],
                ))
        except Exception as e:
            logger.error(f"CloudTrail scan error: {e}")
        return signals

    def _scan_ecs_events(self, lookback_minutes: int) -> list[DetectedSignal]:
        """Scan ECS for service health issues."""
        signals = []
        cluster = "chaos-lab"
        try:
            services_resp = self._ecs.list_services(cluster=cluster)
            for service_arn in services_resp.get("serviceArns", []):
                desc = self._ecs.describe_services(cluster=cluster, services=[service_arn])
                for svc in desc.get("services", []):
                    if svc.get("runningCount", 0) < svc.get("desiredCount", 0):
                        signals.append(DetectedSignal(
                            source="ECS",
                            signal_type="service_event",
                            severity="high",
                            timestamp=datetime.now(timezone.utc).isoformat(),
                            description=f"ECS service {svc['serviceName']} running {svc['runningCount']}/{svc['desiredCount']} tasks",
                            raw_data={
                                "service": svc["serviceName"],
                                "desired": svc["desiredCount"],
                                "running": svc["runningCount"],
                                "events": [e["message"] for e in svc.get("events", [])[:3]],
                            },
                            related_resources=[service_arn],
                        ))
        except Exception as e:
            logger.error(f"ECS scan error: {e}")
        return signals

    def _scan_lambda_errors(self, lookback_minutes: int) -> list[DetectedSignal]:
        """Scan Lambda for invocation errors."""
        signals = []
        functions = ["chaos-lab-handler", "chaos-lab-processor"]
        start_time = datetime.now(timezone.utc) - timedelta(minutes=lookback_minutes)
        
        for func_name in functions:
            try:
                response = self._cw.get_metric_statistics(
                    Namespace="AWS/Lambda",
                    MetricName="Errors",
                    Dimensions=[{"Name": "FunctionName", "Value": func_name}],
                    StartTime=start_time,
                    EndTime=datetime.now(timezone.utc),
                    Period=300,
                    Statistics=["Sum"],
                )
                for dp in response.get("Datapoints", []):
                    if dp.get("Sum", 0) > 0:
                        signals.append(DetectedSignal(
                            source="CloudWatch",
                            signal_type="metric",
                            severity="high",
                            timestamp=dp["Timestamp"].isoformat()
                                if hasattr(dp["Timestamp"], "isoformat")
                                else str(dp["Timestamp"]),
                            description=f"Lambda {func_name}: {int(dp['Sum'])} errors in 5min window",
                            raw_data={
                                "function": func_name,
                                "errors": dp["Sum"],
                                "period": "5min",
                            },
                            related_resources=[f"arn:aws:lambda:us-east-1:123456789:function:{func_name}"],
                        ))
            except Exception as e:
                logger.debug(f"Lambda error scan for {func_name}: {e}")
        return signals

    # --- Correlation Logic ---

    def _group_by_time(self, signals: list[DetectedSignal], window_minutes: int = 5) -> list[list[DetectedSignal]]:
        """Group signals into time-based buckets."""
        if not signals:
            return []
        # Simple grouping: all signals within the scan window are one group
        # In production, this would parse timestamps and bucket properly
        return [signals]

    def _create_incident(self, signals: list[DetectedSignal]) -> CorrelatedIncident:
        """Create a correlated incident from a group of signals."""
        self._incident_counter += 1
        
        all_resources = []
        for s in signals:
            all_resources.extend(s.related_resources)
        
        affected_services = list(set(
            self._resource_to_service(r) for r in all_resources if r
        ))

        # Determine likely failure category based on signal patterns
        category = self._infer_category(signals)
        confidence = min(0.95, 0.5 + (len(signals) * 0.1))

        return CorrelatedIncident(
            incident_id=f"INC-{self._incident_counter:04d}",
            detected_at=datetime.now(timezone.utc).isoformat(),
            signals=signals,
            affected_services=affected_services,
            likely_category=category,
            confidence=confidence,
            summary=self._generate_summary(signals, affected_services),
        )

    def _infer_category(self, signals: list[DetectedSignal]) -> str:
        """Infer failure category from signal patterns."""
        descriptions = " ".join(s.description.lower() for s in signals)
        
        if "mcp" in descriptions or "connection refused" in descriptions.lower():
            return "mcp_failures"
        elif "access denied" in descriptions or "credentials" in descriptions:
            return "iam_failures"
        elif "image" in descriptions or "deploy" in descriptions or "artifact" in descriptions:
            return "deployment_failures"
        elif "vector" in descriptions or "embedding" in descriptions or "bedrock" in descriptions:
            return "data_failures"
        elif "timeout" in descriptions or "5xx" in descriptions or "api gateway" in descriptions:
            return "networking_failures"
        elif "context" in descriptions or "memory" in descriptions:
            return "agent_failures"
        return "unknown"

    def _resource_to_service(self, resource_arn: str) -> str:
        """Extract AWS service name from a resource ARN."""
        if ":lambda:" in resource_arn:
            return "Lambda"
        elif ":ecs:" in resource_arn:
            return "ECS"
        elif ":apigateway:" in resource_arn:
            return "API Gateway"
        elif ":iam:" in resource_arn:
            return "IAM"
        elif ":bedrock:" in resource_arn:
            return "Bedrock"
        elif ":s3:" in resource_arn or "s3" in resource_arn:
            return "S3"
        elif "/aws/" in resource_arn:
            return "CloudWatch Logs"
        return "Unknown"

    def _generate_summary(self, signals: list[DetectedSignal], services: list[str]) -> str:
        """Generate a human-readable incident summary."""
        severity_counts = {}
        for s in signals:
            severity_counts[s.severity] = severity_counts.get(s.severity, 0) + 1
        
        parts = [
            f"Detected {len(signals)} signals across {len(services)} services.",
            f"Severity breakdown: {severity_counts}.",
            f"Affected: {', '.join(services)}.",
        ]
        return " ".join(parts)

    def _alarm_severity(self, alarm: dict) -> str:
        """Determine severity from alarm configuration."""
        name = alarm.get("AlarmName", "").lower()
        if "critical" in name or "security" in name:
            return "critical"
        elif "error" in name or "5xx" in name:
            return "high"
        elif "warning" in name or "latency" in name:
            return "medium"
        return "low"

    # --- Public Reporting ---

    def get_latest_incident(self) -> CorrelatedIncident | None:
        """Get the most recent correlated incident."""
        return self.incidents[-1] if self.incidents else None

    def get_all_incidents(self) -> list[dict]:
        """Get all detected incidents."""
        return [i.to_dict() for i in self.incidents]

    def get_signal_count(self) -> int:
        """Total signals detected."""
        return len(self.detected_signals)

    def reset(self):
        """Clear all detected signals and incidents."""
        self.detected_signals.clear()
        self.incidents.clear()
        self._incident_counter = 0
