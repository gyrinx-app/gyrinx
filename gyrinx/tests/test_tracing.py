"""span() and traced() stay transparent when tracing is off, and record real spans when it is on."""

import asyncio

import pytest
from django.conf import settings
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import StatusCode

from gyrinx import tracing


def _restore_tracing(mode, enabled, tracer, initialized):
    settings.TRACING_MODE = mode
    tracing._tracing_enabled = enabled
    tracing._tracer = tracer
    tracing._initialized = initialized


@pytest.fixture
def tracing_disabled():
    saved = (
        settings.TRACING_MODE,
        tracing._tracing_enabled,
        tracing._tracer,
        tracing._initialized,
    )
    settings.TRACING_MODE = "off"
    tracing._reset_tracing()
    tracing._init_tracing()
    yield
    _restore_tracing(*saved)


@pytest.fixture
def recorded_spans():
    """Finished spans from a real tracer, not a stand-in."""
    saved = (
        settings.TRACING_MODE,
        tracing._tracing_enabled,
        tracing._tracer,
        tracing._initialized,
    )
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracing._reset_tracing()
    tracing._tracing_enabled = True
    tracing._initialized = True
    tracing._tracer = provider.get_tracer("gyrinx.tracing")
    yield exporter
    _restore_tracing(*saved)


def test_disabled_span_yields_nothing_and_reraises(tracing_disabled):
    with tracing.span("outer", key="value") as outer:
        with tracing.span("inner") as inner:
            assert outer is None
            assert inner is None

    with pytest.raises(ValueError, match="Test error"):
        with tracing.span("failing_operation"):
            raise ValueError("Test error")

    assert tracing.is_tracing_enabled() is False


def test_disabled_traced_returns_keeps_metadata_and_reraises(tracing_disabled):
    @tracing.traced(cache_type="list_cost")
    def documented(x, y):
        """This is a docstring."""
        return x + y

    assert documented(2, 3) == 5
    assert documented.__name__ == "documented"
    assert documented.__doc__ == "This is a docstring."

    @tracing.traced()
    def my_custom_function():
        return "ok"

    assert my_custom_function() == "ok"

    @tracing.traced("failing_function")
    def failing_function():
        raise RuntimeError("Function failed")

    with pytest.raises(RuntimeError, match="Function failed"):
        failing_function()


def test_console_mode_marks_tracing_enabled():
    saved = (
        settings.TRACING_MODE,
        tracing._tracing_enabled,
        tracing._tracer,
        tracing._initialized,
    )
    settings.TRACING_MODE = "console"
    tracing._reset_tracing()
    try:
        tracing._init_tracing()
        assert tracing.is_tracing_enabled() is True
    finally:
        _restore_tracing(*saved)


def test_span_records_name_attributes_and_the_error(recorded_spans):
    with tracing.span("test_operation", test_key="test_value", count=3) as span_obj:
        assert span_obj is not None

    recorded = recorded_spans.get_finished_spans()[-1]
    assert recorded.name == "test_operation"
    assert recorded.attributes["test_key"] == "test_value"
    assert recorded.attributes["count"] == "3"

    with pytest.raises(ValueError, match="Test error"):
        with tracing.span("failing_operation"):
            raise ValueError("Test error")

    failed = recorded_spans.get_finished_spans()[-1]
    assert failed.name == "failing_operation"
    assert failed.status.status_code == StatusCode.ERROR
    assert any(event.name == "exception" for event in failed.events)


def test_bare_traced_keeps_the_call_and_the_function_name(tracing_disabled):
    @tracing.traced
    def add(x, y):
        """Sum two numbers."""
        return x + y

    assert add(2, 3) == 5
    assert add.__name__ == "add"
    assert add.__doc__ == "Sum two numbers."

    class Box:
        @tracing.traced
        def value(self, n):
            return n + 1

        @tracing.traced("box_label")
        def label(self, text):
            return text

    box = Box()
    assert box.value(4) == 5
    assert box.label("ok") == "ok"


def test_traced_async_returns_the_coroutine(recorded_spans):
    @tracing.traced("async_named")
    async def named(n):
        return n + 1

    @tracing.traced
    async def bare(n):
        return n + 1

    assert asyncio.run(named(2)) == 3
    assert asyncio.run(bare(2)) == 3
    finished = recorded_spans.get_finished_spans()
    assert [span.name for span in finished] == ["async_named", "bare"]


def test_traced_uses_the_given_name_or_the_function_name(recorded_spans):
    @tracing.traced("test_function")
    def sample_function(x, y):
        return x + y

    assert sample_function(2, 3) == 5

    @tracing.traced(cache_type="list_cost")
    def cache_operation():
        return "ok"

    assert cache_operation() == "ok"

    finished = recorded_spans.get_finished_spans()
    assert [span.name for span in finished] == ["test_function", "cache_operation"]
    assert finished[1].attributes["cache_type"] == "list_cost"


def test_nested_spans_parent_the_inner_span(recorded_spans):
    with tracing.span("outer"):
        with tracing.span("inner"):
            pass

    inner, outer = recorded_spans.get_finished_spans()
    assert inner.name == "inner"
    assert outer.name == "outer"
    assert inner.parent.span_id == outer.context.span_id


def test_traced_records_the_error_and_reraises(recorded_spans):
    @tracing.traced("failing_function")
    def failing_function():
        raise RuntimeError("Function failed")

    with pytest.raises(RuntimeError, match="Function failed"):
        failing_function()

    failed = recorded_spans.get_finished_spans()[-1]
    assert failed.name == "failing_function"
    assert failed.status.status_code == StatusCode.ERROR
    assert any(event.name == "exception" for event in failed.events)
