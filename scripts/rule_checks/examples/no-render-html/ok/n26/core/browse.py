"""A collection row as a dataclass."""

from dataclasses import dataclass


@dataclass
class Listing:
    name: str
