"""
Tests for the Chaos Engine components.
"""

import json
import pytest
from unittest.mock import patch, MagicMock

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chaos_engine.failures import FailureLibrary, FailureCategory, Severity
from chaos_engine.injector import ChaosInjector, InjectionResult
from chaos_engine.monitor import ChaosMonitor, DetectedSignal, CorrelatedIncident


class TestFailureLibrary:
    """Tests for the FailureLibrary."""

    def test_library_loads_all_failures(self):
        library = FailureLibrary()
        assert library.total_count >= 16

    def test_get_failure_by_id(self):
        library = FailureLibrary()
        failure = library.get_failure("mcp-001")
        assert failure is not None
        assert failure.name == "Broken MCP Server Connection"
        assert failure.category == FailureCategory.MCP_FAILURES

    def test_get_failure_unknown_id(self):
        library = FailureLibrary()
        assert library.get_failure("nonexistent") is None

    def test_get_by_category(self):
        library = FailureLibrary()
        mcp_failures = library.get_by_category(FailureCategory.MCP_FAILURES)
        assert len(mcp_failures) >= 2
        for f in mcp_failures:
            assert f.category == FailureCategory.MCP_FAILURES

    def test_get_by_severity(self):
        library = FailureLibrary()
        critical = library.get_by_severity(Severity.CRITICAL)
        assert len(critical) >= 2
        for f in critical:
            assert f.severity == Severity.CRITICAL

    def test_get_random_failure(self):
        library = FailureLibrary()
        failure = library.get_random_failure()
        assert failure is not None
        assert failure.id is not None

    def test_get_random_failure_with_category(self):
        library = FailureLibrary()
        failure = library.get_random_failure(FailureCategory.IAM_FAILURES)
        assert failure.category == FailureCategory.IAM_FAILURES

    def test_get_random_failures_multiple(self):
        library = FailureLibrary()
        failures = library.get_random_failures(count=3)
        assert len(failures) == 3
        # Should be unique
        ids = [f.id for f in failures]
        assert len(set(ids)) == 3

    def test_failure_to_dict(self):
        library = FailureLibrary()
        failure = library.get_failure("lambda-001")
        d = failure.to_dict()
        assert d["id"] == "lambda-001"
        assert "Lambda Timeout" in d["name"]
        assert d["severity"] == "high"
        assert isinstance(d["recovery_steps"], list)

    def test_library_summary(self):
        library = FailureLibrary()
        summary = library.summary()
        assert summary["total_failures"] >= 16
        assert "by_category" in summary
        assert "by_severity" in summary


class TestChaosInjector:
    """Tests for the ChaosInjector."""

    def test_simulated_injection(self):
        injector = ChaosInjector(mode="simulated")
        failure = injector.library.get_failure("mcp-001")
        result = injector.inject(failure)
        
        assert result.success is True
        assert result.mode == "simulated"
        assert result.failure_id == "mcp-001"
        assert result.timestamp is not None

    def test_random_injection(self):
        injector = ChaosInjector(mode="simulated")
        result = injector.inject_random()
        
        assert result.success is True
        assert result.failure_id is not None

    def test_cascade_injection(self):
        injector = ChaosInjector(mode="simulated")
        results = injector.inject_cascade(count=3)
        
        assert len(results) == 3
        for r in results:
            assert r.success is True

    def test_injection_history(self):
        injector = ChaosInjector(mode="simulated")
        injector.inject_random()
        injector.inject_random()
        
        history = injector.get_injection_history()
        assert len(history) == 2

    def test_rollback_all(self):
        injector = ChaosInjector(mode="simulated")
        injector.inject_random()
        injector.inject_random()
        
        results = injector.rollback_all()
        assert len(results) == 2
        assert injector.get_injection_history() == []

    def test_injection_result_to_dict(self):
        injector = ChaosInjector(mode="simulated")
        result = injector.inject_random()
        d = result.to_dict()
        
        assert "failure_id" in d
        assert "timestamp" in d
        assert "success" in d
        assert d["mode"] == "simulated"


class TestChaosMonitor:
    """Tests for the ChaosMonitor."""

    def test_simulated_scan(self):
        monitor = ChaosMonitor(mode="simulated")
        signals = monitor.scan()
        
        assert len(signals) > 0
        for s in signals:
            assert isinstance(s, DetectedSignal)
            assert s.source is not None
            assert s.severity in ("low", "medium", "high", "critical")

    def test_correlate_signals(self):
        monitor = ChaosMonitor(mode="simulated")
        monitor.scan()
        incidents = monitor.correlate()
        
        assert len(incidents) > 0
        incident = incidents[0]
        assert isinstance(incident, CorrelatedIncident)
        assert incident.incident_id.startswith("INC-")

    def test_get_latest_incident(self):
        monitor = ChaosMonitor(mode="simulated")
        monitor.scan()
        monitor.correlate()
        
        latest = monitor.get_latest_incident()
        assert latest is not None
        assert latest.confidence > 0

    def test_incident_to_dict(self):
        monitor = ChaosMonitor(mode="simulated")
        monitor.scan()
        incidents = monitor.correlate()
        
        d = incidents[0].to_dict()
        assert "incident_id" in d
        assert "signals" in d
        assert "affected_services" in d
        assert "likely_category" in d

    def test_monitor_reset(self):
        monitor = ChaosMonitor(mode="simulated")
        monitor.scan()
        monitor.correlate()
        
        monitor.reset()
        assert monitor.get_signal_count() == 0
        assert monitor.get_latest_incident() is None

    def test_signal_to_dict(self):
        monitor = ChaosMonitor(mode="simulated")
        signals = monitor.scan()
        
        d = signals[0].to_dict()
        assert "source" in d
        assert "signal_type" in d
        assert "severity" in d
        assert "description" in d
