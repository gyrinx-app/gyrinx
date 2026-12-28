from django.urls import path

from gyrinx import views_debug

urlpatterns = [
    path("_debug/login/", views_debug.debug_agent_login, name="debug_agent_login"),
    path("feedback/", views_debug.feedback, name="feedback"),
]
