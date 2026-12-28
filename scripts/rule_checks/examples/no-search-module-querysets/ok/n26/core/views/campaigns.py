"""Deferred campaign search import this rule does not own."""


def campaigns():
    from gyrinx.querysets import search_queryset as search

    return search
