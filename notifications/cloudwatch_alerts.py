"""
CloudWatch Alerts
==================
Manages CloudWatch alarms and custom metrics for the Chaos Lab.
Publishes investigation metrics and manages alarm lifecycle.
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import boto3

logger = logging.getLogger(__name__)


class CloudWatchAlerts:
    """
    Manages CloudWatch integration for chaos lab operations.
    - Publishes custom metrics for chaos events
    - Creates/manages alarms for failure detection
    - Tracks investigation metrics
    """

    NAMESPACE = "AgentOps/ChaosLab"
    ALARM_PREFIX = "ChaosLab-"

    def __init__(self, region: str = "us-east-1", mode: str = "simulated"):
        self.region = region
        self.mode = mode
        if mode == "live":
            self._client = boto3.client("cloudwatch", region_name=region)
        else:
            self._client = None

    def publish_injection_metric(self, failure_id: str, category: str, severity: str):
        """Publish a custom metric when a failure is injected."""
        dimensions = [
            {"Name": "FailureId", "Value": failure_id},
            {"Name": "Category", "Value": category},
            {"Name": "Severity", "Value": severity},
        ]
        self._put_metric("FailureInjected", 1.0, "Count", dimensions)

    def publish_signal_metric(self, signal_count: int, source: str):
        """Publish metric for detected signals."""
        dimensions = [{"Name": "Source", "Value": source}]
        self._put_metric("SignalsDetected", float(signal_count), "Count", dimensions)

    def publish_investigation_metric(self, duration_seconds: float, finding_count: int):
        """Publish metrics about investigation performance."""
        self._put_metric("InvestigationDuration", duration_seconds, "Seconds", [])
        self._put_metric("FindingsCount", float(finding_count), "Count", [])

    def publish_recovery_metric(self, success: bool, recovery_time: float):
        """Publish recovery metrics."""
        self._put_metric("RecoveryAttempts", 1.0, "Count", [
            {"Name": "Status", "Value": "success" if success else "failed"},
        ])
        if success:
            self._put_metric("RecoveryTime", recovery_time, "Seconds", [])

    def create_chaos_alarms(self):
        """Create standard CloudWatch alarms for chaos lab monitoring."""
        alarms = [
            {
                "name": f"{self.ALARM_PREFIX}HighFailureRate",
                "metric": "FailureInjected",
                "threshold": 5.0,
                "period": 300,
                "evaluation_periods": 1,
                "comparison": "GreaterThanThreshold",
                "description": "More than 5 failures injected in 5 minutes",
            },
            {
                "name": f"{self.ALARM_PREFIX}InvestigationSlow",
                "metric": "InvestigationDuration",
                "threshold": 120.0,
                "period": 60,
                "evaluation_periods": 1,
                "comparison": "GreaterThanThreshold",
                "description": "Investigation taking longer than 2 minutes",
            },
            {
                "name": f"{self.ALARM_PREFIX}SignalStorm",
                "metric": "SignalsDetected",
                "threshold": 50.0,
                "period": 300,
                "evaluation_periods": 1,
                "comparison": "GreaterThanThreshold",
                "description": "Signal storm - more than 50 signals in 5 minutes",
            },
            {
                "name": f"{self.ALARM_PREFIX}RecoveryFailure",
                "metric": "RecoveryAttempts",
                "threshold": 0.0,
                "period": 60,
                "evaluation_periods": 3,
                "comparison": "LessThanOrEqualToThreshold",
                "description": "Recovery attempts failing consistently",
            },
        ]

        for alarm_config in alarms:
            self._create_alarm(alarm_config)

        logger.info(f"Created {len(alarms)} CloudWatch alarms")
        return [a["name"] for a in alarms]

    def get_alarm_states(self) -> list[dict]:
        """Get current state of all chaos lab alarms."""
        if self.mode != "live":
            return [
                {"name": f"{self.ALARM_PREFIX}HighFailureRate", "state": "OK"},
                {"name": f"{self.ALARM_PREFIX}InvestigationSlow", "state": "OK"},
                {"name": f"{self.ALARM_PREFIX}SignalStorm", "state": "ALARM"},
                {"name": f"{self.ALARM_PREFIX}RecoveryFailure", "state": "OK"},
            ]

        try:
            response = self._client.describe_alarms(
                AlarmNamePrefix=self.ALARM_PREFIX,
            )
            return [
                {
                    "name": alarm["AlarmName"],
                    "state": alarm["StateValue"],
                    "reason": alarm.get("StateReason", ""),
                    "updated": str(alarm.get("StateUpdatedTimestamp", "")),
                }
                for alarm in response.get("MetricAlarms", [])
            ]
        except Exception as e:
            logger.error(f"Failed to get alarm states: {e}")
            return []

    def _put_metric(self, metric_name: str, value: float, unit: str, dimensions: list[dict]):
        """Put a custom metric to CloudWatch."""
        if self.mode != "live":
            logger.info(f"[CW SIMULATED] {self.NAMESPACE}/{metric_name} = {value} {unit}")
            return

        try:
            self._client.put_metric_data(
                Namespace=self.NAMESPACE,
                MetricData=[{
                    "MetricName": metric_name,
                    "Value": value,
                    "Unit": unit,
                    "Dimensions": dimensions,
                    "Timestamp": datetime.now(timezone.utc),
                }],
            )
        except Exception as e:
            logger.error(f"Failed to put metric {metric_name}: {e}")

    def _create_alarm(self, config: dict):
        """Create a CloudWatch alarm."""
        if self.mode != "live":
            logger.info(f"[CW SIMULATED] Would create alarm: {config['name']}")
            return

        try:
            self._client.put_metric_alarm(
                AlarmName=config["name"],
                Namespace=self.NAMESPACE,
                MetricName=config["metric"],
                Threshold=config["threshold"],
                Period=config["period"],
                EvaluationPeriods=config["evaluation_periods"],
                ComparisonOperator=config["comparison"],
                Statistic="Sum",
                AlarmDescription=config["description"],
                ActionsEnabled=True,
            )
        except Exception as e:
            logger.error(f"Failed to create alarm {config['name']}: {e}")
