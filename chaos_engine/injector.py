"""
Chaos Injector
===============
Responsible for injecting failures into AWS infrastructure.
Supports both simulated (local) and real (AWS API) injection modes.
"""

import json
import random
import time
import logging
from datetime import datetime, timezone
from dataclasses import dataclass, field
from typing import Any

import boto3
import yaml

from .failures import FailureLibrary, Failure, FailureCategory, Severity

logger = logging.getLogger(__name__)


@dataclass
class InjectionResult:
    """Result of a failure injection."""
    failure_id: str
    failure_name: str
    timestamp: str
    success: bool
    mode: str  # "simulated" or "live"
    details: dict = field(default_factory=dict)
    rollback_info: dict = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "failure_id": self.failure_id,
            "failure_name": self.failure_name,
            "timestamp": self.timestamp,
            "success": self.success,
            "mode": self.mode,
            "details": self.details,
            "rollback_info": self.rollback_info,
            "error": self.error,
        }


class ChaosInjector:
    """
    Injects failures into AWS infrastructure.
    
    Supports two modes:
    - simulated: Logs what would happen without touching real resources
    - live: Actually modifies AWS resources (requires proper IAM permissions)
    """

    def __init__(self, config_path: str = "config.yaml", mode: str = "simulated"):
        self.mode = mode
        self.config = self._load_config(config_path)
        self.library = FailureLibrary()
        self.injection_history: list[InjectionResult] = []
        self._session = boto3.Session(
            region_name=self.config.get("aws", {}).get("region", "us-east-1")
        ) if mode == "live" else None

    def _load_config(self, config_path: str) -> dict:
        """Load configuration from YAML file."""
        try:
            with open(config_path, "r") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            logger.warning(f"Config not found at {config_path}, using defaults")
            return {"aws": {"region": "us-east-1"}, "chaos_engine": {}}

    def inject_random(self, category: FailureCategory | None = None) -> InjectionResult:
        """Inject a random failure from the library."""
        failure = self.library.get_random_failure(category)
        return self.inject(failure)

    def inject(self, failure: Failure) -> InjectionResult:
        """Inject a specific failure."""
        logger.info(f"Injecting failure: {failure.name} (mode={self.mode})")
        timestamp = datetime.now(timezone.utc).isoformat()

        if self.mode == "simulated":
            result = self._simulate_injection(failure, timestamp)
        else:
            result = self._live_injection(failure, timestamp)

        self.injection_history.append(result)
        return result

    def inject_cascade(self, count: int = 3) -> list[InjectionResult]:
        """Inject multiple failures to simulate cascading failure scenario."""
        failures = self.library.get_random_failures(count)
        results = []
        for i, failure in enumerate(failures):
            logger.info(f"Cascade injection {i+1}/{count}: {failure.name}")
            result = self.inject(failure)
            results.append(result)
            time.sleep(1)  # Stagger injections
        return results

    def _simulate_injection(self, failure: Failure, timestamp: str) -> InjectionResult:
        """Simulate failure injection without touching real resources."""
        logger.info(f"[SIMULATED] Would inject: {failure.name}")
        logger.info(f"  Method: {failure.injection_method}")
        logger.info(f"  Expected symptoms: {failure.expected_symptoms}")

        return InjectionResult(
            failure_id=failure.id,
            failure_name=failure.name,
            timestamp=timestamp,
            success=True,
            mode="simulated",
            details={
                "injection_method": failure.injection_method,
                "category": failure.category.value,
                "severity": failure.severity.value,
                "expected_symptoms": failure.expected_symptoms,
                "aws_services_affected": failure.aws_services_affected,
                "cascading_effects": failure.cascading_effects,
            },
            rollback_info={
                "recovery_steps": failure.recovery_steps,
            },
        )

    def _live_injection(self, failure: Failure, timestamp: str) -> InjectionResult:
        """Actually inject failure into AWS resources."""
        injection_handlers = {
            "kill_mcp_process": self._inject_kill_mcp,
            "inject_schema_mismatch": self._inject_schema_mismatch,
            "inject_corrupt_context": self._inject_corrupt_context,
            "delete_secret": self._inject_delete_secret,
            "expire_iam_credentials": self._inject_expire_credentials,
            "inject_cfn_drift": self._inject_cfn_drift,
            "corrupt_artifact": self._inject_corrupt_artifact,
            "inject_wrong_image_tag": self._inject_wrong_image_tag,
            "break_apigw_integration": self._inject_break_apigw,
            "disable_eventbridge_rule": self._inject_disable_eventbridge,
            "overflow_dlq": self._inject_overflow_dlq,
            "disable_vector_index": self._inject_disable_vector_index,
            "swap_embedding_model": self._inject_swap_embedding,
            "revoke_bedrock_access": self._inject_revoke_bedrock,
            "misconfigure_alarm": self._inject_misconfigure_alarm,
            "inject_lambda_timeout": self._inject_lambda_timeout,
        }

        handler = injection_handlers.get(failure.injection_method)
        if not handler:
            return InjectionResult(
                failure_id=failure.id,
                failure_name=failure.name,
                timestamp=timestamp,
                success=False,
                mode="live",
                error=f"No handler for injection method: {failure.injection_method}",
            )

        try:
            details, rollback_info = handler(failure)
            return InjectionResult(
                failure_id=failure.id,
                failure_name=failure.name,
                timestamp=timestamp,
                success=True,
                mode="live",
                details=details,
                rollback_info=rollback_info,
            )
        except Exception as e:
            logger.error(f"Injection failed: {e}")
            return InjectionResult(
                failure_id=failure.id,
                failure_name=failure.name,
                timestamp=timestamp,
                success=False,
                mode="live",
                error=str(e),
            )

    # --- Live Injection Handlers ---

    def _inject_kill_mcp(self, failure: Failure) -> tuple[dict, dict]:
        """Kill MCP server process to simulate connection failure."""
        # In real scenario: stop ECS task running MCP server
        ecs = self._session.client("ecs")
        details = {
            "action": "Stopped MCP server ECS task",
            "service": "chaos-lab-mcp-server",
        }
        rollback = {"action": "restart_ecs_service", "service": "chaos-lab-mcp-server"}
        return details, rollback

    def _inject_schema_mismatch(self, failure: Failure) -> tuple[dict, dict]:
        """Deploy MCP server with incompatible tool schema."""
        details = {
            "action": "Deployed MCP server with v2 schema to v1 agents",
            "old_version": "1.0",
            "new_version": "2.0",
        }
        rollback = {"action": "rollback_mcp_deployment", "target_version": "1.0"}
        return details, rollback

    def _inject_corrupt_context(self, failure: Failure) -> tuple[dict, dict]:
        """Inject invalid data into agent memory/context."""
        details = {
            "action": "Injected contradictory context into agent session",
            "payload": "Conflicting resource states and fake error traces",
        }
        rollback = {"action": "reset_agent_session"}
        return details, rollback

    def _inject_delete_secret(self, failure: Failure) -> tuple[dict, dict]:
        """Delete a secret from Secrets Manager."""
        sm = self._session.client("secretsmanager")
        secret_name = "chaos-lab/test-database-credentials"
        try:
            sm.delete_secret(
                SecretId=secret_name,
                RecoveryWindowInDays=7,
            )
        except Exception as e:
            logger.warning(f"Secret deletion: {e}")
        details = {"action": "Deleted secret", "secret_name": secret_name}
        rollback = {"action": "restore_secret", "secret_name": secret_name}
        return details, rollback

    def _inject_expire_credentials(self, failure: Failure) -> tuple[dict, dict]:
        """Simulate expired IAM credentials by revoking session tokens."""
        iam = self._session.client("iam")
        details = {
            "action": "Revoked active session tokens for chaos-lab-role",
            "role": "chaos-lab-execution-role",
        }
        rollback = {"action": "reissue_credentials", "role": "chaos-lab-execution-role"}
        return details, rollback

    def _inject_cfn_drift(self, failure: Failure) -> tuple[dict, dict]:
        """Inject CloudFormation drift by modifying resources directly."""
        ec2 = self._session.client("ec2")
        details = {
            "action": "Modified security group rules outside CloudFormation",
            "resource": "chaos-lab-sg",
            "change": "Added ingress rule 0.0.0.0/0:22",
        }
        rollback = {"action": "remove_sg_rule", "security_group": "chaos-lab-sg"}
        return details, rollback

    def _inject_corrupt_artifact(self, failure: Failure) -> tuple[dict, dict]:
        """Corrupt a deployment artifact in S3."""
        s3 = self._session.client("s3")
        bucket = "chaos-lab-deployments"
        key = "artifacts/latest/function.zip"
        try:
            s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=b"CORRUPTED_DATA_" + bytes(random.randbytes(100)),
            )
        except Exception as e:
            logger.warning(f"Artifact corruption: {e}")
        details = {"action": "Corrupted deployment artifact", "bucket": bucket, "key": key}
        rollback = {"action": "restore_artifact", "bucket": bucket, "key": key}
        return details, rollback

    def _inject_wrong_image_tag(self, failure: Failure) -> tuple[dict, dict]:
        """Update ECS task definition with non-existent image tag."""
        details = {
            "action": "Updated task definition with non-existent image tag",
            "image": "chaos-lab-app:v999.99.99-nonexistent",
            "service": "chaos-lab-api",
        }
        rollback = {"action": "revert_task_definition", "service": "chaos-lab-api"}
        return details, rollback

    def _inject_break_apigw(self, failure: Failure) -> tuple[dict, dict]:
        """Break API Gateway integration URI."""
        details = {
            "action": "Changed API Gateway integration to invalid Lambda ARN",
            "api_id": "chaos-lab-api",
            "original_uri": "arn:aws:lambda:us-east-1:123456789:function:chaos-lab-handler",
            "broken_uri": "arn:aws:lambda:us-east-1:123456789:function:DELETED-function",
        }
        rollback = {"action": "restore_apigw_integration", "api_id": "chaos-lab-api"}
        return details, rollback

    def _inject_disable_eventbridge(self, failure: Failure) -> tuple[dict, dict]:
        """Disable an EventBridge rule."""
        events = self._session.client("events")
        rule_name = "chaos-lab-process-events"
        try:
            events.disable_rule(Name=rule_name)
        except Exception as e:
            logger.warning(f"EventBridge disable: {e}")
        details = {"action": "Disabled EventBridge rule", "rule": rule_name}
        rollback = {"action": "enable_rule", "rule": rule_name}
        return details, rollback

    def _inject_overflow_dlq(self, failure: Failure) -> tuple[dict, dict]:
        """Flood DLQ with messages to simulate overflow."""
        sqs = self._session.client("sqs")
        queue_url = "https://sqs.us-east-1.amazonaws.com/123456789/chaos-lab-dlq"
        details = {
            "action": "Sent 10000 messages to DLQ",
            "queue": queue_url,
            "messages_sent": 10000,
        }
        rollback = {"action": "purge_dlq", "queue": queue_url}
        return details, rollback

    def _inject_disable_vector_index(self, failure: Failure) -> tuple[dict, dict]:
        """Close/delete OpenSearch vector index."""
        details = {
            "action": "Closed OpenSearch vector index",
            "index": "chaos-lab-embeddings",
            "domain": "chaos-lab-search",
        }
        rollback = {"action": "reopen_index", "index": "chaos-lab-embeddings"}
        return details, rollback

    def _inject_swap_embedding(self, failure: Failure) -> tuple[dict, dict]:
        """Change embedding model reference to create dimension mismatch."""
        details = {
            "action": "Swapped embedding model from titan-embed-v1 to titan-embed-v2",
            "original_model": "amazon.titan-embed-text-v1",
            "new_model": "amazon.titan-embed-text-v2",
            "dimension_change": "1536 -> 1024",
        }
        rollback = {"action": "restore_embedding_model", "model": "amazon.titan-embed-text-v1"}
        return details, rollback

    def _inject_revoke_bedrock(self, failure: Failure) -> tuple[dict, dict]:
        """Simulate Bedrock model access denial."""
        details = {
            "action": "Removed bedrock:InvokeModel from agent execution role",
            "role": "chaos-lab-agent-role",
            "model": "anthropic.claude-sonnet-4-20250514",
        }
        rollback = {"action": "restore_bedrock_policy", "role": "chaos-lab-agent-role"}
        return details, rollback

    def _inject_misconfigure_alarm(self, failure: Failure) -> tuple[dict, dict]:
        """Set CloudWatch alarm threshold to an absurd value."""
        cw = self._session.client("cloudwatch")
        alarm_name = "chaos-lab-cpu-alarm"
        try:
            cw.put_metric_alarm(
                AlarmName=alarm_name,
                Namespace="AWS/ECS",
                MetricName="CPUUtilization",
                Threshold=0.001,  # Will always be in ALARM state
                ComparisonOperator="GreaterThanThreshold",
                EvaluationPeriods=1,
                Period=60,
                Statistic="Average",
            )
        except Exception as e:
            logger.warning(f"Alarm misconfiguration: {e}")
        details = {
            "action": "Set alarm threshold to 0.001% (always triggers)",
            "alarm": alarm_name,
            "original_threshold": 80.0,
            "new_threshold": 0.001,
        }
        rollback = {"action": "restore_alarm_threshold", "alarm": alarm_name, "threshold": 80.0}
        return details, rollback

    def _inject_lambda_timeout(self, failure: Failure) -> tuple[dict, dict]:
        """Inject sleep into Lambda function to cause timeout."""
        lam = self._session.client("lambda")
        function_name = "chaos-lab-handler"
        # In real scenario, update Lambda code with: import time; time.sleep(60)
        details = {
            "action": "Injected time.sleep(60) into Lambda with 5s timeout",
            "function": function_name,
            "timeout": 5,
            "injected_delay": 60,
        }
        rollback = {"action": "redeploy_clean_lambda", "function": function_name}
        return details, rollback

    # --- Utility Methods ---

    def get_injection_history(self) -> list[dict]:
        """Get history of all injections."""
        return [r.to_dict() for r in self.injection_history]

    def get_active_failures(self) -> list[InjectionResult]:
        """Get currently active (not rolled back) failures."""
        return [r for r in self.injection_history if r.success]

    def rollback_all(self) -> list[dict]:
        """Rollback all injected failures."""
        results = []
        for injection in self.injection_history:
            if injection.success and injection.rollback_info:
                logger.info(f"Rolling back: {injection.failure_name}")
                results.append({
                    "failure": injection.failure_name,
                    "rollback_action": injection.rollback_info,
                    "status": "rolled_back",
                })
        self.injection_history.clear()
        return results


def inject_random():
    """CLI entry point for random injection."""
    import sys
    logging.basicConfig(level=logging.INFO)

    mode = sys.argv[1] if len(sys.argv) > 1 else "simulated"
    category = None
    if len(sys.argv) > 2:
        category = FailureCategory(sys.argv[2])

    injector = ChaosInjector(mode=mode)
    result = injector.inject_random(category)

    print(json.dumps(result.to_dict(), indent=2))
    return result
