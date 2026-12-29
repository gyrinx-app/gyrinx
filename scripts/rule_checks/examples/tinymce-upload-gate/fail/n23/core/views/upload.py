from django.views.decorators.http import require_POST


@require_POST
def tinymce_upload(request):
    return None
