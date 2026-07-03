"""
Slack Notifier
===============
Sends chaos lab alerts and investigation reports to Slack via webhooks.
Supports rich Block Kit formatting for incident notifications.
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

import requests

logger = logging.getLogger(__name__)


class SlackNotifier:
    """
    Sends notifications to Slack channels via incoming webhooks.
    Formats chaos lab events into rich Block Kit messages.
    """

    def __init__(self, webhook_url: str | None = None, channel: str = "#chaos-lab-alerts"):
        self.webhook_url = webhook_url or os.environ.get("SLACK_WEBHOOK_URL", "")
        self.channel = channel
        self.enabled = bool(self.webhook_url)

    def notify_injection(self, injection_result: dict) -> bool:
        """Send notification when a failure is injected."""
        if not self.enabled:
            logger.info("[Slack SIMULATED] Injection notification would be sent")
            return True

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "🔥 Chaos Injection Alert", "emoji": True},
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Failure:*\n{injection_result.get('failure_name', 'Unknown')}"},
                    {"type": "mrkdwn", "text": f"*ID:*\n{injection_result.get('failure_id', 'N/A')}"},
                    {"type": "mrkdwn", "text": f"*Mode:*\n{injection_result.get('mode', 'simulated')}"},
                    {"type": "mrkdwn", "text": f"*Time:*\n{injection_result.get('timestamp', 'N/A')}"},
                ],
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Expected Symptoms:*\n" + "\n".join(
                        f"• {s}" for s in injection_result.get("details", {}).get("expected_symptoms", [])
                    ),
                },
            },
            {
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": "🤖 AgentOps Chaos Lab | Investigation will begin shortly"},
                ],
            },
        ]

        return self._send(blocks, text=f"🔥 Chaos Injection: {injection_result.get('failure_name')}")

    def notify_incident(self, incident: dict) -> bool:
        """Send notification when an incident is correlated."""
        if not self.enabled:
            logger.info("[Slack SIMULATED] Incident notification would be sent")
            return True

        severity_emoji = {
            "critical": "🚨", "high": "🔴", "medium": "🟡", "low": "🟢"
        }
        signals = incident.get("signals", [])
        max_severity = "low"
        for s in signals:
            if s.get("severity") == "critical":
                max_severity = "critical"
                break
            elif s.get("severity") == "high":
                max_severity = "high"

        emoji = severity_emoji.get(max_severity, "⚠️")

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"{emoji} Incident Detected", "emoji": True},
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Incident:*\n{incident.get('incident_id', 'N/A')}"},
                    {"type": "mrkdwn", "text": f"*Category:*\n{incident.get('likely_category', 'unknown')}"},
                    {"type": "mrkdwn", "text": f"*Signals:*\n{len(signals)}"},
                    {"type": "mrkdwn", "text": f"*Confidence:*\n{incident.get('confidence', 0):.0%}"},
                ],
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Affected Services:*\n" + ", ".join(incident.get("affected_services", [])),
                },
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "🔍 Investigate"},
                        "style": "primary",
                        "value": incident.get("incident_id", ""),
                    },
                    {
                        "type": "button",
                        "text": {"type": "plain_text", "text": "🔇 Acknowledge"},
                        "value": "ack",
                    },
                ],
            },
        ]

        return self._send(blocks, text=f"{emoji} Incident: {incident.get('incident_id')}")

    def notify_investigation_complete(self, report: dict) -> bool:
        """Send notification when investigation is complete with summary."""
        if not self.enabled:
            logger.info("[Slack SIMULATED] Investigation report notification would be sent")
            return True

        recovery_steps = report.get("recovery_plan", [])[:5]
        recovery_text = "\n".join(
            f"{i+1}. [{s.get('priority', 'medium').upper()}] {s.get('action', '')}"
            for i, s in enumerate(recovery_steps)
        )

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "✅ Investigation Complete", "emoji": True},
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Root Cause:*\n{report.get('root_cause', 'Unknown')}",
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Confidence:*\n{report.get('root_cause_confidence', 0):.0%}"},
                    {"type": "mrkdwn", "text": f"*Duration:*\n{report.get('total_investigation_time', 0):.1f}s"},
                ],
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Recovery Plan (Top 5):*\n{recovery_text}",
                },
            },
            {
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": "🤖 Full report available via `chaos-lab investigate`"},
                ],
            },
        ]

        return self._send(blocks, text=f"✅ Investigation Complete: {report.get('root_cause', '')[:50]}")

    def notify_recovery(self, recovery_status: dict) -> bool:
        """Send notification about recovery actions."""
        if not self.enabled:
            logger.info("[Slack SIMULATED] Recovery notification would be sent")
            return True

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": "🔄 Recovery Actions Executed", "emoji": True},
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"Rolled back {len(recovery_status.get('rolled_back', []))} failures.\n"
                           f"System status: *{recovery_status.get('status', 'unknown')}*",
                },
            },
        ]

        return self._send(blocks, text="🔄 Recovery actions executed")

    def _send(self, blocks: list[dict], text: str = "") -> bool:
        """Send a Slack message via webhook."""
        payload = {
            "channel": self.channel,
            "text": text,
            "blocks": blocks,
        }

        try:
            response = requests.post(
                self.webhook_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            if response.status_code == 200:
                logger.info(f"Slack notification sent: {text[:50]}")
                return True
            else:
                logger.error(f"Slack webhook failed: {response.status_code} - {response.text}")
                return False
        except requests.RequestException as e:
            logger.error(f"Slack notification error: {e}")
            return False
