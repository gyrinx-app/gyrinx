from django.contrib.admindocs import urls as admindocs_urls
from django.urls import include, path

from gyrinx.admin_site import admin_gated_patterns as gated

urlpatterns = [
    path("admin/doc/", include(gated(admindocs_urls.urlpatterns))),
    path("admin/", object()),
]
