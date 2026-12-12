import os
import random
import threading
import time
from dataclasses import dataclass


@dataclass
class FaultConfig:
    duplicate_rate: float = 0.0
    failure_rate: float = 0.0
    drop_rate: float = 0.0
    latency_seconds: float = 0.0
    latency_jitter: float = 0.0
    seed: int | None = None

    def __post_init__(self):
        self._rng = random.Random(self.seed)  # nosec B311
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return any(
            (
                self.duplicate_rate,
                self.failure_rate,
                self.drop_rate,
                self.latency_seconds,
                self.latency_jitter,
            )
        )

    def _roll(self) -> float:
        with self._lock:
            return self._rng.random()

    def should_duplicate(self) -> bool:
        return self.duplicate_rate > 0 and self._roll() < self.duplicate_rate

    def should_fail(self) -> bool:
        return self.failure_rate > 0 and self._roll() < self.failure_rate

    def should_drop(self) -> bool:
        return self.drop_rate > 0 and self._roll() < self.drop_rate

    def sleep(self) -> None:
        if self.latency_seconds <= 0 and self.latency_jitter <= 0:
            return
        delay = self.latency_seconds
        if self.latency_jitter > 0:
            delay += self._roll() * self.latency_jitter
        if delay > 0:
            time.sleep(delay)

    @classmethod
    def disabled(cls) -> FaultConfig:
        return cls()

    @classmethod
    def from_options(cls, options: dict | None) -> FaultConfig:
        if not options:
            return cls.disabled()
        allowed = {
            "duplicate_rate",
            "failure_rate",
            "drop_rate",
            "latency_seconds",
            "latency_jitter",
            "seed",
        }
        return cls(**{k: v for k, v in options.items() if k in allowed})

    @classmethod
    def from_env(cls, prefix: str = "TASKS_FAULT_") -> FaultConfig:

        def _f(name: str, default: float = 0.0) -> float:
            raw = os.getenv(prefix + name)
            if raw is None or raw == "":
                return default
            try:
                return float(raw)
            except ValueError:
                return default

        seed_raw = os.getenv(prefix + "SEED")
        seed = int(seed_raw) if seed_raw not in (None, "") else None

        return cls(
            duplicate_rate=_f("DUPLICATE_RATE"),
            failure_rate=_f("FAILURE_RATE"),
            drop_rate=_f("DROP_RATE"),
            latency_seconds=_f("LATENCY_SECONDS"),
            latency_jitter=_f("LATENCY_JITTER"),
            seed=seed,
        )
