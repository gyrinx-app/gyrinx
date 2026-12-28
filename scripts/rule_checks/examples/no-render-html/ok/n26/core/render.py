"""Plain display data."""

from dataclasses import dataclass


@dataclass
class ModelCard:
    name: str
    rank: int


def label(card):
    if card.rank < 3:
        return card.name
    return f"{card.name} ({card.rank})"
