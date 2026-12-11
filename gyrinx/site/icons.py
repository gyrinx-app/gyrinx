from dataclasses import dataclass


@dataclass(frozen=True)
class BannerIcon:
    key: str
    label: str
    bootstrap: str
    n26: str


BANNER_ICONS: tuple[BannerIcon, ...] = (
    BannerIcon("info", "Information", "bi-info-circle", "info"),
    BannerIcon("success", "Success", "bi-check-circle", "circle-check"),
    BannerIcon("warning", "Warning", "bi-exclamation-triangle", "triangle-alert"),
    BannerIcon("news", "News", "bi-bell", "bell"),
    BannerIcon("highlight", "Highlight", "bi-star", "star"),
    BannerIcon("thanks", "Thanks", "bi-heart", "heart"),
    BannerIcon("maintenance", "Maintenance", "bi-gear", "settings"),
)

_BY_KEY: dict[str, BannerIcon] = {icon.key: icon for icon in BANNER_ICONS}

CHOICES: list[tuple[str, str]] = [(icon.key, icon.label) for icon in BANNER_ICONS]


def bootstrap_class(key: str) -> str:
    icon = _BY_KEY.get(key or "")
    return icon.bootstrap if icon else ""


def n26_name(key: str) -> str:
    icon = _BY_KEY.get(key or "")
    return icon.n26 if icon else ""
