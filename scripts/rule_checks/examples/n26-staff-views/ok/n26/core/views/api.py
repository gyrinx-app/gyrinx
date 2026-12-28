from django.contrib.admin.views.decorators import staff_member_required


@staff_member_required
def preview_view(request):
    return None
