"""The bogus-slug directory is not the catalog slug."""


class Component:
    def __init__(self, *, slug: str) -> None:
        self.slug = slug


GROUPS = [Component(slug="badge")]
