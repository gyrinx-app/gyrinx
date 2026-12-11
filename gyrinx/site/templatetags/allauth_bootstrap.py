from django import template
from django.forms import widgets
from django_recaptcha.widgets import ReCaptchaBase

register = template.Library()


@register.filter
def add_bootstrap_class(field):
    widget = field.field.widget
    css_classes = widget.attrs.get("class", "")

    if isinstance(
        widget,
        (
            widgets.TextInput,
            widgets.EmailInput,
            widgets.PasswordInput,
            widgets.NumberInput,
            widgets.URLInput,
            widgets.DateInput,
            widgets.DateTimeInput,
            widgets.TimeInput,
            widgets.Textarea,
        ),
    ):
        css_classes = f"{css_classes} form-control".strip()
    elif isinstance(widget, (widgets.Select, widgets.SelectMultiple)):
        css_classes = f"{css_classes} form-select".strip()
    elif isinstance(widget, (widgets.CheckboxInput, widgets.RadioSelect)):
        css_classes = f"{css_classes} form-check-input".strip()

    if field.errors:
        css_classes = f"{css_classes} is-invalid".strip()

    widget.attrs["class"] = css_classes
    return field


@register.filter
def is_checkbox(field):
    return isinstance(field.field.widget, widgets.CheckboxInput)


@register.filter
def is_recaptcha(field):
    return isinstance(field.field.widget, ReCaptchaBase)
