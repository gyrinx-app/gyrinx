"""One result from a rule check."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    """A rule failure or warning at one place in the tree."""

    rule: str
    path: str
    line: int | None
    message: str
    severity: str

    def format(self) -> str:
        where = self.path
        if self.line:
            where = f"{self.path}:{self.line}"
        if where:
            return f"{self.rule}: {self.severity}: {where}: {self.message}"
        return f"{self.rule}: {self.severity}: {self.message}"
