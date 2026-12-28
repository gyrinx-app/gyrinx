"""A view keeps the HTTP request. This rule does not scan views."""


def hire_fighter(request, gang_id):
    return request, gang_id
