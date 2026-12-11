"""full_clean() outside save(). scripts/lint_ast.sh requires no matches."""


class Row:
    name = ""

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        super().save(*args, **kwargs)

    def clean(self):
        self.full_clean()


def save_copy(row):
    row.full_clean()


async def save_async(row):
    await row.full_clean()


def persist(row):
    def save_inner():
        row.full_clean()

    save_inner()
