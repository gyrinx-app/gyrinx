"""A view keeps the HTTP request. This rule does not scan views."""


def edit_fighter(request, fighter_id):
    return request, fighter_id
