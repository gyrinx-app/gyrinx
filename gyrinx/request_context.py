"""Request correlation available to domain audit writers without HTTP coupling."""

from contextvars import ContextVar, Token
from dataclasses import dataclass


@dataclass(frozen=True)
class RequestCorrelation:
    request_id: str
    trace_id: str | None


_correlation: ContextVar[RequestCorrelation | None] = ContextVar(
    "request_correlation", default=None
)


def bind_request_correlation(request_id: str, trace_id: str | None) -> Token:
    """Bind correlation for the current synchronous or async request context."""
    return _correlation.set(
        RequestCorrelation(request_id=request_id, trace_id=trace_id)
    )


def current_request_correlation() -> RequestCorrelation | None:
    return _correlation.get()


def reset_request_correlation(token: Token) -> None:
    _correlation.reset(token)
