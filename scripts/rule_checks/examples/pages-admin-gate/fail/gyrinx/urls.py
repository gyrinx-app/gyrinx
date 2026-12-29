from django.contrib.admindocs import urls as admindocs_urls
from django.urls import include, path

urlpatterns = [
    path("admin/doc/", include(admindocs_urls.urlpatterns)),
    path("admin/", object()),
]
