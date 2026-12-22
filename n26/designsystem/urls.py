from django.urls import path

from . import views

app_name = "designsystem"

urlpatterns = [
    path("", views.index, name="index"),
    path("gallery/", views.gallery, name="gallery"),
    path("example/<slug:slug>/<slug:variant>/", views.example, name="example"),
    path("refinement/", views.refinement_lab, name="refinement_lab"),
    path("refinement/preview/", views.refinement_preview, name="refinement_preview"),
    path("theming/", views.theming, name="theming"),
    path("react/ui/", views.react_ui, name="react_ui"),
    path("react/", views.react_demo, name="react"),
    path("react/reorder/", views.reorder_demo, name="reorder"),
    path("react/tactic-card/", views.tactic_card_preview, name="tactic_card_preview"),
    path("react/model-preview/", views.react_model_preview, name="react_model_preview"),
    path("tokens/", views.token_reference, name="tokens"),
    path("wrapped/", views.wrapped, name="wrapped"),
    path("wrapped/<slug:case>/", views.wrapped_preview, name="wrapped_preview"),
    path("print/", views.print_lab, name="print_lab"),
    path("print/sheet/", views.print_sheet, name="print_sheet"),
    path("shell/", views.shell_home, name="shell_home"),
    path("shell/new-gang/", views.shell_new_gang, name="shell_new_gang"),
    path("shell/gang/", views.shell_gang, name="shell_gang"),
    path("shell/campaign/", views.shell_campaign, name="shell_campaign"),
    path("shell/hire/", views.shell_hire, name="shell_hire"),
    path("shell/shop/", views.shell_shop, name="shell_shop"),
    path("shell/print/", views.shell_print, name="shell_print"),
    path("shell/next/", views.shell_next, name="shell_next"),
    path("view/<slug:slug>/", views.view_preview, name="view_preview"),
    path("fragment/", views.sample_fragment, name="sample_fragment"),
    path("c/<slug:slug>/", views.component, name="component"),
]
