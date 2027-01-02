from dataclasses import dataclass


@dataclass(frozen=True)
class CheckboxCardItem:
    name: str
    value: str
    label: str
    checked: bool = False
    meta: str = ""
