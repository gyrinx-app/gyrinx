from dataclasses import dataclass
from enum import StrEnum


class Resource(StrEnum):
    CREDITS = "credits"
    COUNTER = "counter"


@dataclass(frozen=True)
class Balance:
    resource: Resource
    gang_id: str
    assignment_id: str | None = None

    def __post_init__(self):
        if self.resource == Resource.CREDITS and self.assignment_id is not None:
            raise ValueError("A credits balance belongs to the gang.")
        if self.resource == Resource.COUNTER and self.assignment_id is None:
            raise ValueError("A counter balance needs an assignment.")

    def snapshot(self):
        return {
            "resource": self.resource.value,
            "gang_id": self.gang_id,
            "assignment_id": self.assignment_id,
        }


@dataclass(frozen=True)
class QuotedLine:
    balance: Balance
    amount: int
    available: int | None
    position: int = 0
    name: str = ""
    minimum: int = 0

    def __post_init__(self):
        if self.amount <= 0:
            raise ValueError("A price component amount must be positive.")
        if self.available is None and self.balance.resource != Resource.CREDITS:
            raise ValueError("Only a credits balance may be unlimited.")
        if self.available is not None and self.available < 0:
            raise ValueError("An available balance cannot be negative.")
        if self.position < 0:
            raise ValueError("A price component position cannot be negative.")

    @property
    def after_payment(self):
        return None if self.available is None else self.available - self.amount

    def snapshot(self):
        return {
            **self.balance.snapshot(),
            "amount": self.amount,
            "available": self.available,
            "after_payment": self.after_payment,
            "position": self.position,
            "name": self.name,
            **({"minimum": self.minimum} if self.minimum else {}),
        }


@dataclass(frozen=True)
class Quote:
    lines: tuple[QuotedLine, ...] = ()

    @classmethod
    def coalesce(cls, lines):
        combined = {}
        for line in lines:
            previous = combined.get(line.balance)
            if previous is None:
                combined[line.balance] = line
                continue
            if previous.available != line.available or previous.minimum != line.minimum:
                raise ValueError("Repeated price components disagree on the balance.")
            combined[line.balance] = QuotedLine(
                balance=line.balance,
                amount=previous.amount + line.amount,
                available=line.available,
                position=min(previous.position, line.position),
                name=previous.name or line.name,
                minimum=previous.minimum,
            )
        return cls(tuple(sorted(combined.values(), key=lambda line: line.position)))

    @property
    def affordable(self):
        return all(
            line.after_payment is None or line.after_payment >= line.minimum
            for line in self.lines
        )

    def snapshot(self):
        return [line.snapshot() for line in self.lines]

    def matches(self, snapshot):
        return self.snapshot() == snapshot
