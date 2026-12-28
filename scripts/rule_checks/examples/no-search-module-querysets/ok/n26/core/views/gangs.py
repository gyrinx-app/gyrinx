"""gyrinx.querysets imports this rule does not own."""

from django.shortcuts import render

# from gyrinx.querysets import search_queryset
NOTE = "from gyrinx.querysets import search_queryset"


def listed():
    from gyrinx.querysets import search_queryset

    return search_queryset


async def helper():
    import gyrinx.querysets as search_helpers

    return search_helpers


class Page:
    def search(self):
        from gyrinx import querysets

        return querysets, render
