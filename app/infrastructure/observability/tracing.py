
import logging

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
    OTLPMetricExporter,
)
from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.instrumentation.genai.langchain import LangChainInstrumentor

logger = logging.getLogger(__name__)

_tracer_provider = None
_meter_provider = None


def configure_tracing(
    service_name: str = "ofac-agent-service",
    otlp_endpoint: str = "http://localhost:4318/v1/traces",
):
    """Configure OpenTelemetry tracing and export spans through OTLP HTTP."""

    global _tracer_provider

    if _tracer_provider is not None:
        logger.info("OpenTelemetry tracing is already configured")
        return

    resource = Resource.create({
        "service.name": service_name
    })

    provider = TracerProvider(resource=resource)

    exporter = OTLPSpanExporter(endpoint=otlp_endpoint)

    provider.add_span_processor(
        BatchSpanProcessor(exporter)
    )

    trace.set_tracer_provider(provider)

    _tracer_provider = provider

    LangChainInstrumentor().instrument()

    logger.info("OpenTelemetry LangChain instrumentation enabled")
    logger.info(
        "OpenTelemetry tracing configured for %s",
        service_name,
    )

def configure_metrics(
    service_name: str = "ofac-agent-service",
    otlp_endpoint: str = "http://localhost:4318/v1/metrics",
):
    """Configure OpenTelemetry metrics and export through OTLP HTTP."""

    global _meter_provider

    if _meter_provider is not None:
        logger.info("OpenTelemetry metrics are already configured")
        return

    resource = Resource.create({
        "service.name": service_name
    })

    exporter = OTLPMetricExporter(
        endpoint=otlp_endpoint
    )

    metric_reader = PeriodicExportingMetricReader(
        exporter,
        export_interval_millis=60000,
    )

    provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )

    metrics.set_meter_provider(provider)

    _meter_provider = provider

    logger.info(
        "OpenTelemetry metrics configured for %s",
        service_name,
    )


def get_tracer(name: str):
    """Return a tracer for the given module or component."""

    return trace.get_tracer(name)


def get_meter(name: str):
    """Return a meter for the given module or component."""

    return metrics.get_meter(name)
