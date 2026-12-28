"""Plain display data."""

from dataclasses import dataclass


@dataclass
class ModelCard:
    name: str
    rank: int


PLACEHOLDER = "rank < 3"
WIDTH = "<4"


def label(card):
    if card.rank < 3:
        return card.name
    return f"{card.name} ({card.rank})"


def padded(card):
    return f"{card.name:<8}"
