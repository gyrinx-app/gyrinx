"""One catalog slug, plus the refinement lab directory beside it."""


class Component:
    def __init__(self, *, slug: str) -> None:
        self.slug = slug


GROUPS = [Component(slug="badge")]
