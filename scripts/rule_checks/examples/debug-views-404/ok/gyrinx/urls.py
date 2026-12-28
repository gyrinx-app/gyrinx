from django.urls import path

from gyrinx import views_debug
from gyrinx.views_debug import debug_design_system as design_system

urlpatterns = [
    path("_debug/login/", views_debug.debug_agent_login, name="debug_agent_login"),
    path("_debug/design-system/", design_system, name="debug_design_system"),
    path("feedback/", views_debug.feedback, name="feedback"),
]
