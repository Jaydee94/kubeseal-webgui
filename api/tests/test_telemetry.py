from unittest.mock import MagicMock

import fastapi
import pytest
from fastapi.testclient import TestClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from pydantic import ValidationError

from kubeseal_webgui_api import telemetry
from kubeseal_webgui_api.app_config import AppSettings

OTEL_VARIABLES = (
    "OTEL_ENABLED",
    "OTEL_SERVICE_NAME",
    "OTEL_RESOURCE_ATTRIBUTES",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    "OTEL_PYTHON_FASTAPI_EXCLUDED_URLS",
    "OTEL_PYTHON_EXCLUDED_URLS",
)


def _build_app() -> fastapi.FastAPI:
    app = fastapi.FastAPI()

    @app.get("/")
    def root() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/namespaces")
    def namespaces() -> list[str]:
        return ["default"]

    return app


@pytest.fixture(autouse=True)
def _clean_otel_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in OTEL_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:1")


@pytest.fixture
def instrument(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock()
    monkeypatch.setattr(FastAPIInstrumentor, "instrument_app", mock)
    return mock


@pytest.fixture
def providers(monkeypatch: pytest.MonkeyPatch) -> list[TracerProvider]:
    """Catch the global tracer provider, which can only be set once."""
    caught: list[TracerProvider] = []
    monkeypatch.setattr("opentelemetry.trace.set_tracer_provider", caught.append)
    yield caught
    for provider in caught:
        provider.shutdown()


def _tracing_enabled() -> bool:
    return AppSettings().otel_enabled


def test_tracing_is_disabled_by_default():
    assert _tracing_enabled() is False


@pytest.mark.parametrize(
    ("value", "expected"),
    [("true", True), ("TRUE", True), ("1", True), ("false", False), ("0", False)],
)
def test_otel_enabled_is_parsed_like_the_other_booleans(monkeypatch, value, expected):
    monkeypatch.setenv("OTEL_ENABLED", value)
    assert _tracing_enabled() is expected


def test_invalid_otel_enabled_stops_the_api(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "maybe")
    with pytest.raises(ValidationError):
        AppSettings()


def test_disabled_tracing_instruments_nothing(instrument, providers):
    telemetry.setup_tracing(_build_app(), enabled=False)

    instrument.assert_not_called()
    assert providers == []


def test_enabled_tracing_instruments_the_app(instrument, providers):
    app = _build_app()

    telemetry.setup_tracing(app, enabled=True)

    instrument.assert_called_once_with(
        app,
        tracer_provider=providers[0],
        excluded_urls=telemetry.HEALTH_PROBE_URL,
    )


def test_default_service_name(instrument, providers):
    telemetry.setup_tracing(_build_app(), enabled=True)

    assert providers[0].resource.attributes["service.name"] == "kubeseal-webgui-api"


def test_service_name_and_resource_attributes_from_environment(
    monkeypatch, instrument, providers
):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "custom-service")
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "deployment.environment=prod")

    telemetry.setup_tracing(_build_app(), enabled=True)

    attributes = providers[0].resource.attributes
    assert attributes["service.name"] == "custom-service"
    assert attributes["deployment.environment"] == "prod"


@pytest.mark.parametrize(
    "variable", ["OTEL_PYTHON_FASTAPI_EXCLUDED_URLS", "OTEL_PYTHON_EXCLUDED_URLS"]
)
def test_excluded_urls_from_environment_replace_the_default(
    monkeypatch, instrument, providers, variable
):
    monkeypatch.setenv(variable, "/docs")

    telemetry.setup_tracing(_build_app(), enabled=True)

    assert instrument.call_args.kwargs["excluded_urls"] == "/docs"


def _finished_spans(app: fastapi.FastAPI, *paths: str) -> list:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    FastAPIInstrumentor.instrument_app(
        app, tracer_provider=provider, excluded_urls=telemetry.HEALTH_PROBE_URL
    )
    try:
        client = TestClient(app)
        for path in paths:
            assert client.get(path).status_code == 200
    finally:
        FastAPIInstrumentor.uninstrument_app(app)
    return exporter.get_finished_spans()


def test_request_emits_a_server_span():
    spans = _finished_spans(_build_app(), "/namespaces")

    assert any(span.attributes.get("http.route") == "/namespaces" for span in spans)


def test_health_probe_is_not_traced():
    spans = _finished_spans(_build_app(), "/", "/?probe=1")

    assert spans == ()
