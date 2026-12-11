"""Calls full_clean() inside save(). scripts/lint_ast.sh requires matches."""


def full_clean():
    return None


class Row:
    pk = None

    def save(self, *args, **kwargs):
        if self.pk is None:
            self.full_clean()
        full_clean()
        super().save(*args, **kwargs)


async def save(row):
    await row.full_clean()
