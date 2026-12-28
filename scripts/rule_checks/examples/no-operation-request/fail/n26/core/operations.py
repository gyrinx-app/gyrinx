"""Request parameters and uses this rule owns."""


def hire_positional(request, gang):
    return gang


def hire_keyword(*, request):
    return request


def hire_typed(request: object, gang):
    return gang


def hire_default(request=None):
    return request


class Operation:
    def hire(self, request):
        return request


def hire_body(*, gang):
    request = gang
    return request


def hire_self(self):
    return self.request
