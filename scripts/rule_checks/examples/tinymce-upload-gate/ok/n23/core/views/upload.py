from django.contrib.auth.decorators import login_required as signed_in
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST as post_only


@post_only
@signed_in
@csrf_protect
def tinymce_upload(request):
    return None
