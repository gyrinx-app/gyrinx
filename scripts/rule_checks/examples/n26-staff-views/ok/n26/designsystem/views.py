from django.contrib.admin.views.decorators import staff_member_required


@staff_member_required
def index(request):
    return None


@staff_member_required
def gallery(request):
    return None


def _demo_context(request):
    return None
