from django.contrib.admin.views.decorators import staff_member_required


@staff_member_required
def grant_action(request, pk):
    return None


def weapon_improvement_editor(request, outcome):
    return None
