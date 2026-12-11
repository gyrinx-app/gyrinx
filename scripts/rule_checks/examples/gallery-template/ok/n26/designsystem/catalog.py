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
        template="n26/badge.html",
        summary="A badge.",
    ),
    Component(
        slug="button",
        tag="c-ui.button",
        template="button.html",
        summary="A button.",
    ),
    Component(
        slug="island",
        tag="c-n26.island",
        template="",
        summary="No cotton file.",
    ),
    Component(
        slug="adapter",
        tag="c-n26.adapter",
        template=None,
        summary="React only.",
    ),
]
PARTS = [Part("c-n26.badge.mark", "n26/badge/mark.html", "A mark.")]
