"""
Failure Library
================
Defines all injectable failure types for the Chaos Lab.
Each failure has a category, severity, injection method, and expected symptoms.
"""

import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable


class FailureCategory(Enum):
    """Categories of injectable failures."""
    MCP_FAILURES = "mcp_failures"
    IAM_FAILURES = "iam_failures"
    DEPLOYMENT_FAILURES = "deployment_failures"
    DATA_FAILURES = "data_failures"
    NETWORKING_FAILURES = "networking_failures"
    AGENT_FAILURES = "agent_failures"


class Severity(Enum):
    """Impact severity of a failure."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Failure:
    """Represents a single injectable failure."""
    id: str
    name: str
    category: FailureCategory
    severity: Severity
    description: str
    injection_method: str
    expected_symptoms: list[str]
    recovery_steps: list[str]
    aws_services_affected: list[str] = field(default_factory=list)
    cascading_effects: list[str] = field(default_factory=list)
    detection_signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category.value,
            "severity": self.severity.value,
            "description": self.description,
            "injection_method": self.injection_method,
            "expected_symptoms": self.expected_symptoms,
            "recovery_steps": self.recovery_steps,
            "aws_services_affected": self.aws_services_affected,
            "cascading_effects": self.cascading_effects,
            "detection_signals": self.detection_signals,
        }


class FailureLibrary:
    """
    The complete library of injectable failures.
    Supports 16+ failure types across 6 categories.
    """

    def __init__(self):
        self._failures: dict[str, Failure] = {}
        self._register_all_failures()

    def _register_all_failures(self):
        """Register all known failure types."""

        # --- MCP Failures ---
        self._register(Failure(
            id="mcp-001",
            name="Broken MCP Server Connection",
            category=FailureCategory.MCP_FAILURES,
            severity=Severity.HIGH,
            description="MCP server becomes unreachable, breaking tool access for all agents",
            injection_method="kill_mcp_process",
            expected_symptoms=[
                "Tool calls return connection refused errors",
                "Agent retries exhaust timeout",
                "Downstream tasks queue up and fail",
            ],
            recovery_steps=[
                "Restart MCP server process",
                "Verify health check endpoint responds",
                "Flush any stale connection pools",
            ],
            aws_services_affected=["ECS", "Lambda"],
            cascading_effects=["All agent tool calls fail", "Investigation pipelines stall"],
            detection_signals=["MCP health check failures", "Connection timeout metrics spike"],
        ))

        self._register(Failure(
            id="mcp-002",
            name="Incorrect Tool Schema / Version Mismatch",
            category=FailureCategory.MCP_FAILURES,
            severity=Severity.MEDIUM,
            description="MCP server returns tools with incompatible schema version",
            injection_method="inject_schema_mismatch",
            expected_symptoms=[
                "Tool validation errors on agent side",
                "Partial results with missing fields",
                "Agent confusion about available capabilities",
            ],
            recovery_steps=[
                "Rollback MCP server to compatible version",
                "Update agent tool definitions",
                "Clear cached tool schemas",
            ],
            aws_services_affected=["ECS"],
            cascading_effects=["Agent produces incorrect analysis", "Recovery plans may be invalid"],
            detection_signals=["Schema validation error logs", "Tool call failure rate increase"],
        ))

        self._register(Failure(
            id="mcp-003",
            name="Agent Memory Corruption (Invalid Context)",
            category=FailureCategory.AGENT_FAILURES,
            severity=Severity.HIGH,
            description="Agent context window is polluted with invalid/contradictory information",
            injection_method="inject_corrupt_context",
            expected_symptoms=[
                "Agent provides contradictory recommendations",
                "Investigation loops without converging",
                "References to non-existent resources",
            ],
            recovery_steps=[
                "Reset agent session context",
                "Reinitialize from clean system state",
                "Validate context integrity before resuming",
            ],
            aws_services_affected=["Bedrock"],
            cascading_effects=["Incorrect root cause identification", "Wrong recovery actions executed"],
            detection_signals=["Circular reasoning in agent output", "Hallucinated resource references"],
        ))

        # --- IAM / Secrets Failures ---
        self._register(Failure(
            id="iam-001",
            name="Missing Secrets Manager Secret",
            category=FailureCategory.IAM_FAILURES,
            severity=Severity.HIGH,
            description="A required secret is deleted from AWS Secrets Manager",
            injection_method="delete_secret",
            expected_symptoms=[
                "Application throws ResourceNotFoundException",
                "Database connections fail",
                "API integrations return 401/403",
            ],
            recovery_steps=[
                "Restore secret from backup/version history",
                "Rotate and re-deploy affected credentials",
                "Verify all dependent services reconnect",
            ],
            aws_services_affected=["SecretsManager", "RDS", "Lambda"],
            cascading_effects=["Database connections pool exhaustion", "Service degradation"],
            detection_signals=["SecretsManager GetSecretValue errors", "Application auth failures"],
        ))

        self._register(Failure(
            id="iam-002",
            name="Expired IAM Credentials",
            category=FailureCategory.IAM_FAILURES,
            severity=Severity.CRITICAL,
            description="IAM role temporary credentials expire and cannot be refreshed",
            injection_method="expire_iam_credentials",
            expected_symptoms=[
                "All AWS API calls return ExpiredTokenException",
                "Service-to-service communication breaks",
                "CloudWatch metrics stop publishing",
            ],
            recovery_steps=[
                "Verify IAM role trust policy",
                "Check STS endpoint availability",
                "Force credential refresh on affected services",
            ],
            aws_services_affected=["IAM", "STS", "All AWS Services"],
            cascading_effects=["Complete service outage", "Monitoring blind spot"],
            detection_signals=["STS AssumeRole failures", "Widespread 403 responses"],
        ))

        # --- Deployment Failures ---
        self._register(Failure(
            id="deploy-001",
            name="CloudFormation Drift",
            category=FailureCategory.DEPLOYMENT_FAILURES,
            severity=Severity.MEDIUM,
            description="Manual changes create drift between CloudFormation state and actual resources",
            injection_method="inject_cfn_drift",
            expected_symptoms=[
                "Stack updates fail with resource conflicts",
                "Security groups have unexpected rules",
                "Resource properties don't match template",
            ],
            recovery_steps=[
                "Run drift detection on affected stacks",
                "Import drifted resources or revert manual changes",
                "Re-deploy from source of truth",
            ],
            aws_services_affected=["CloudFormation", "EC2", "RDS"],
            cascading_effects=["Future deployments blocked", "Security posture degraded"],
            detection_signals=["CloudFormation drift detection alerts", "Unexpected resource configs"],
        ))

        self._register(Failure(
            id="deploy-002",
            name="Corrupted Deployment Artifact",
            category=FailureCategory.DEPLOYMENT_FAILURES,
            severity=Severity.HIGH,
            description="Deployment artifact (ZIP/JAR/container layer) is corrupted in S3",
            injection_method="corrupt_artifact",
            expected_symptoms=[
                "Lambda function fails to initialize",
                "Container fails health checks after deploy",
                "Application throws ClassNotFoundException or ImportError",
            ],
            recovery_steps=[
                "Identify last known good artifact version",
                "Rollback to previous deployment",
                "Rebuild and redeploy from source",
            ],
            aws_services_affected=["S3", "Lambda", "CodeDeploy"],
            cascading_effects=["Service unavailability", "Rollback cascades to dependent services"],
            detection_signals=["Lambda init errors", "ECS task failures", "Checksum mismatch logs"],
        ))

        self._register(Failure(
            id="deploy-003",
            name="Wrong Container Image Tag",
            category=FailureCategory.DEPLOYMENT_FAILURES,
            severity=Severity.HIGH,
            description="ECS task definition references a non-existent or wrong container image tag",
            injection_method="inject_wrong_image_tag",
            expected_symptoms=[
                "ECS tasks fail to start with CannotPullContainerError",
                "Service stuck in deployment with 0 running tasks",
                "ALB health checks fail",
            ],
            recovery_steps=[
                "Identify correct image tag from ECR",
                "Update task definition with correct tag",
                "Force new deployment of ECS service",
            ],
            aws_services_affected=["ECS", "ECR", "ELB"],
            cascading_effects=["Service completely unavailable", "Load balancer drains connections"],
            detection_signals=["ECS service event: unable to pull image", "ECR image not found errors"],
        ))

        # --- Networking / API Failures ---
        self._register(Failure(
            id="net-001",
            name="API Gateway Integration Failure",
            category=FailureCategory.NETWORKING_FAILURES,
            severity=Severity.HIGH,
            description="API Gateway integration with backend Lambda/HTTP is misconfigured",
            injection_method="break_apigw_integration",
            expected_symptoms=[
                "API returns 502 Bad Gateway",
                "Integration timeout errors in CloudWatch",
                "Client applications receive error responses",
            ],
            recovery_steps=[
                "Verify integration URI and permissions",
                "Check Lambda function exists and is invocable",
                "Redeploy API stage",
            ],
            aws_services_affected=["APIGateway", "Lambda"],
            cascading_effects=["Frontend applications broken", "Mobile apps show errors"],
            detection_signals=["5XX error rate spike on API", "Integration latency timeout"],
        ))

        self._register(Failure(
            id="net-002",
            name="EventBridge Rule Disabled",
            category=FailureCategory.NETWORKING_FAILURES,
            severity=Severity.MEDIUM,
            description="Critical EventBridge rule is disabled, breaking async event processing",
            injection_method="disable_eventbridge_rule",
            expected_symptoms=[
                "Events are not being processed",
                "Downstream workflows never trigger",
                "Queue depth grows without consumption",
            ],
            recovery_steps=[
                "Re-enable the EventBridge rule",
                "Replay missed events from DLQ if available",
                "Verify downstream targets are healthy",
            ],
            aws_services_affected=["EventBridge", "SQS", "Lambda"],
            cascading_effects=["Async workflows stall", "Data processing delays accumulate"],
            detection_signals=["EventBridge invocation count drops to zero", "Queue depth increase"],
        ))

        self._register(Failure(
            id="net-003",
            name="Dead-Letter Queue Overflow",
            category=FailureCategory.NETWORKING_FAILURES,
            severity=Severity.HIGH,
            description="DLQ reaches max message count, new failed messages are lost",
            injection_method="overflow_dlq",
            expected_symptoms=[
                "Messages being dropped silently",
                "DLQ message count at limit",
                "No visibility into recent failures",
            ],
            recovery_steps=[
                "Process or archive existing DLQ messages",
                "Increase DLQ retention/size limits",
                "Fix root cause of messages going to DLQ",
            ],
            aws_services_affected=["SQS", "Lambda", "SNS"],
            cascading_effects=["Data loss", "Unable to replay failed operations"],
            detection_signals=["SQS ApproximateNumberOfMessages alarm", "Message age exceeds threshold"],
        ))

        # --- Data / AI Failures ---
        self._register(Failure(
            id="data-001",
            name="Vector Database Index Unavailable",
            category=FailureCategory.DATA_FAILURES,
            severity=Severity.HIGH,
            description="OpenSearch/Pinecone vector index becomes unavailable for RAG queries",
            injection_method="disable_vector_index",
            expected_symptoms=[
                "RAG queries return empty results",
                "Agent knowledge retrieval fails",
                "Semantic search returns timeout errors",
            ],
            recovery_steps=[
                "Check OpenSearch cluster health",
                "Verify index exists and has shards allocated",
                "Rebuild index from source if corrupted",
            ],
            aws_services_affected=["OpenSearch", "Bedrock"],
            cascading_effects=["Agents lose knowledge access", "Investigations miss context"],
            detection_signals=["OpenSearch cluster red status", "Search latency spike"],
        ))

        self._register(Failure(
            id="data-002",
            name="Embedding Model Mismatch",
            category=FailureCategory.DATA_FAILURES,
            severity=Severity.MEDIUM,
            description="Embedding model version changed, making existing vector store incompatible",
            injection_method="swap_embedding_model",
            expected_symptoms=[
                "Semantic search returns irrelevant results",
                "Similarity scores are unexpectedly low",
                "Agent provides unrelated context in answers",
            ],
            recovery_steps=[
                "Identify correct embedding model version",
                "Re-embed documents with correct model",
                "Update model reference in configuration",
            ],
            aws_services_affected=["Bedrock", "OpenSearch"],
            cascading_effects=["RAG quality degrades silently", "Agent accuracy drops"],
            detection_signals=["Relevance score distribution shift", "User feedback negative spike"],
        ))

        self._register(Failure(
            id="data-003",
            name="Bedrock Model Access Denied",
            category=FailureCategory.DATA_FAILURES,
            severity=Severity.CRITICAL,
            description="Bedrock model access is revoked or model ID is invalid",
            injection_method="revoke_bedrock_access",
            expected_symptoms=[
                "All agent invocations fail with AccessDeniedException",
                "Model inference returns 403",
                "Fallback models also unavailable",
            ],
            recovery_steps=[
                "Verify Bedrock model access in console",
                "Check IAM policy allows bedrock:InvokeModel",
                "Re-enable model access if accidentally disabled",
            ],
            aws_services_affected=["Bedrock", "IAM"],
            cascading_effects=["All AI agents non-functional", "Investigation pipeline halted"],
            detection_signals=["Bedrock InvokeModel AccessDenied errors", "Agent failure rate 100%"],
        ))

        # --- Monitoring Failures ---
        self._register(Failure(
            id="mon-001",
            name="CloudWatch Alarm Misconfiguration",
            category=FailureCategory.NETWORKING_FAILURES,
            severity=Severity.MEDIUM,
            description="CloudWatch alarm thresholds are set incorrectly, either too sensitive or too lax",
            injection_method="misconfigure_alarm",
            expected_symptoms=[
                "Alarms firing constantly (alarm fatigue)",
                "Or: alarms never fire even under failure",
                "On-call team ignores real incidents",
            ],
            recovery_steps=[
                "Review alarm threshold against baseline metrics",
                "Reset to documented threshold values",
                "Validate alarm fires correctly with test metric",
            ],
            aws_services_affected=["CloudWatch"],
            cascading_effects=["Missed real incidents", "Alert fatigue"],
            detection_signals=["Alarm state change frequency anomaly", "Metric vs alarm threshold gap"],
        ))

        # --- Lambda Specific ---
        self._register(Failure(
            id="lambda-001",
            name="Lambda Timeout (CPU Starvation)",
            category=FailureCategory.DEPLOYMENT_FAILURES,
            severity=Severity.HIGH,
            description="Lambda function times out due to injected sleep/CPU spike",
            injection_method="inject_lambda_timeout",
            expected_symptoms=[
                "Lambda invocations return Task timed out",
                "Duration metrics at max timeout value",
                "Downstream services see timeouts",
            ],
            recovery_steps=[
                "Remove injected delay/CPU load code",
                "Increase Lambda timeout if legitimate load",
                "Add circuit breaker for downstream callers",
            ],
            aws_services_affected=["Lambda", "APIGateway", "StepFunctions"],
            cascading_effects=["API Gateway 504 responses", "Step Function execution fails"],
            detection_signals=["Lambda Duration == Timeout", "Invocation errors spike"],
        ))

    def _register(self, failure: Failure):
        """Register a failure in the library."""
        self._failures[failure.id] = failure

    def get_failure(self, failure_id: str) -> Failure | None:
        """Get a specific failure by ID."""
        return self._failures.get(failure_id)

    def get_all_failures(self) -> list[Failure]:
        """Get all registered failures."""
        return list(self._failures.values())

    def get_by_category(self, category: FailureCategory) -> list[Failure]:
        """Get failures filtered by category."""
        return [f for f in self._failures.values() if f.category == category]

    def get_by_severity(self, severity: Severity) -> list[Failure]:
        """Get failures filtered by severity."""
        return [f for f in self._failures.values() if f.severity == severity]

    def get_random_failure(self, category: FailureCategory | None = None) -> Failure:
        """Select a random failure, optionally filtered by category."""
        pool = self.get_by_category(category) if category else self.get_all_failures()
        if not pool:
            raise ValueError(f"No failures available for category: {category}")
        return random.choice(pool)

    def get_random_failures(self, count: int = 3) -> list[Failure]:
        """Select multiple random failures (for cascading scenario simulation)."""
        all_failures = self.get_all_failures()
        count = min(count, len(all_failures))
        return random.sample(all_failures, count)

    @property
    def total_count(self) -> int:
        return len(self._failures)

    def summary(self) -> dict:
        """Return a summary of the failure library."""
        return {
            "total_failures": self.total_count,
            "by_category": {
                cat.value: len(self.get_by_category(cat))
                for cat in FailureCategory
            },
            "by_severity": {
                sev.value: len(self.get_by_severity(sev))
                for sev in Severity
            },
        }
