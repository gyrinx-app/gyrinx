from django.contrib.admin.views.decorators import staff_member_required as staff_only


@staff_only
def index(request):
    return None


def recipes(request):
    return None


def _hire_options_context(request):
    return None
