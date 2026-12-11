class Component:
    def __init__(
        self, *, slug: str, tag: str, template: str | None, summary: str
    ) -> None:
        self.slug = slug
        self.tag = tag
        self.template = template
        self.summary = summary


class Part:
    def __init__(self, tag: str, template: str, summary: str) -> None:
        self.tag = tag
        self.template = template
        self.summary = summary


GROUPS = [
    Component(
        slug="badge",
        tag="c-n26.badge",
        template="n26/missing.html",
        summary="Missing.",
    )
]
PARTS = [Part("c-n26.badge.mark", "n26/also-missing.html", "Missing.")]
