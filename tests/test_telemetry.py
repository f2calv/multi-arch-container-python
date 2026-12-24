"""Tests for logging and OpenTelemetry setup."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

from opentelemetry.sdk.logs.export import InMemoryLogRecordExporter
from opentelemetry.sdk.metrics.export import ConsoleMetricExporter
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

import multi_arch_container_python.telemetry as telemetry_module
from multi_arch_container_python.config import AppConfig, LogFormat, Settings
from multi_arch_container_python.telemetry import (
    configure_logging,
    event_fields,
    initialize_telemetry,
)

if TYPE_CHECKING:
    import pytest


def test_initialize_telemetry_is_disabled_without_endpoint() -> None:
    """Leave the OpenTelemetry providers unconfigured by default."""
    settings = Settings(app=AppConfig())

    telemetry = initialize_telemetry(settings, {})

    assert telemetry is None


def test_initialize_telemetry_exports_structured_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Export structured fields through the logging bridge without a network service."""
    exporter = InMemoryLogRecordExporter()
    monkeypatch.setattr(telemetry_module, "OTLPLogExporter", lambda: exporter)
    monkeypatch.setattr(telemetry_module, "OTLPMetricExporter", ConsoleMetricExporter)
    monkeypatch.setattr(telemetry_module, "OTLPSpanExporter", InMemorySpanExporter)
    configure_logging(AppConfig(), {})
    telemetry = initialize_telemetry(
        Settings(app=AppConfig()),
        {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://localhost:4318"},
    )
    assert telemetry is not None

    try:
        logging.getLogger(__name__).info("worker event", extra=event_fields(iteration=1))
        telemetry.logger_provider.force_flush()

        records = exporter.get_finished_logs()
        assert len(records) == 1
        attributes = records[0].log_record.attributes
        assert attributes is not None
        assert attributes["iteration"] == 1
        assert "_event_fields" not in attributes
    finally:
        telemetry.shutdown()


def test_json_logging_renders_structured_fields_flat(capsys: pytest.CaptureFixture[str]) -> None:
    """Keep structured fields flat in console output for the OTLP log bridge."""
    configure_logging(AppConfig(log_format=LogFormat.JSON), {})

    logging.getLogger(__name__).info("worker event", extra=event_fields(iteration=1))

    output = capsys.readouterr().out
    event = json.loads(output)
    assert event["message"] == "worker event"
    assert event["iteration"] == 1
    assert "_event_fields" not in event
