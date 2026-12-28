"""Request parameters and uses this rule owns."""


def handle_positional(request, user):
    return user


def handle_keyword(*, request):
    return request


def handle_typed(request: object, user):
    return user


def handle_default(request=None):
    return request


class Handler:
    def handle(self, request):
        return request


def handle_body(*, user):
    request = user
    return request


def handle_self(self):
    return self.request
