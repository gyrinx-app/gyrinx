from django.urls import path

import n23.core.views

patterns = [
    path(
        "tinymce/upload/",
        n23.core.views.tinymce_upload,
        name="tinymce-upload",
    ),
]
