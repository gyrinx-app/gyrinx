from django.urls import path


def index(request):
    return None


urlpatterns = [
    path("", index),
]
