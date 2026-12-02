"""Opt-in OpenTelemetry tracing for kubeseal-webgui-api.

Nothing from OpenTelemetry is imported unless tracing is enabled
(``OTEL_ENABLED``, see ``AppSettings``), so a disabled installation pays
neither the import time nor any per-request overhead.
"""

import logging
from os import environ

import fastapi

from .logging_utils import LOGGER_NAME

LOGGER = logging.getLogger(LOGGER_NAME)

DEFAULT_SERVICE_NAME = "kubeseal-webgui-api"

# The kubelet probes ``GET /`` every few seconds. Like the access log (see
# HealthCheckAccessFilter), traces are kept free of these requests. Matched
# against the full URL (scheme://host:port/path) without query string.
HEALTH_PROBE_URL = r"^[a-z]+://[^/]+/$"


def _excluded_urls() -> str:
    """Return the URLs not to trace: the standard OTEL variables, if set."""
    configured = environ.get(
        "OTEL_PYTHON_FASTAPI_EXCLUDED_URLS", environ.get("OTEL_PYTHON_EXCLUDED_URLS")
    )
    return HEALTH_PROBE_URL if configured is None else configured


def setup_tracing(app: fastapi.FastAPI, enabled: bool) -> None:
    """Instrument ``app`` and export its spans over OTLP/HTTP if ``enabled``.

    Has to run before the application serves its first request (including
    the lifespan startup): FastAPIInstrumentor hooks into the middleware stack,
    which Starlette builds on first use. The instrumentation wraps the whole
    stack, so the order relative to ``add_middleware`` calls does not matter.

    The exporter, sampler and resource are configured with the standard OTEL
    environment variables, e.g. ``OTEL_EXPORTER_OTLP_ENDPOINT``,
    ``OTEL_EXPORTER_OTLP_HEADERS``, ``OTEL_SERVICE_NAME``,
    ``OTEL_RESOURCE_ATTRIBUTES`` and ``OTEL_TRACES_SAMPLER``.
    """
    if not enabled:
        LOGGER.debug("OpenTelemetry tracing is disabled.")
        return

    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter,
    )
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    service_name = environ.get("OTEL_SERVICE_NAME") or DEFAULT_SERVICE_NAME
    # Resource.create() also reads OTEL_RESOURCE_ATTRIBUTES (pod name,
    # environment, ...); only the service name gets a default of our own.
    resource = Resource.create({SERVICE_NAME: service_name})

    provider = TracerProvider(resource=resource)
    # The exporter reads OTEL_EXPORTER_OTLP_ENDPOINT and
    # OTEL_EXPORTER_OTLP_HEADERS from the environment. The provider flushes
    # the batch processor at interpreter exit.
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(
        app, tracer_provider=provider, excluded_urls=_excluded_urls()
    )

    LOGGER.info(
        "OpenTelemetry tracing enabled (service: '%s', endpoint: '%s').",
        service_name,
        environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
        or environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
        or "<exporter default>",
    )
