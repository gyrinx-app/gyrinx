"""Form widgets shared across the project."""

from django.templatetags.static import static
from django.urls import reverse
from tinymce.widgets import TinyMCE

from n26.uploads import TINYMCE_UPLOAD_CONFIG


class RichText(TinyMCE):
    """A rich text widget using settings.TINYMCE_DEFAULT_CONFIG.

    Campaign summaries opt into the shared image-upload handler through the
    edition seam. Other fields use URL-based image controls.

    Render form.media so the textarea is enhanced into an editor.
    ``height`` sets both height and max_height to bound TinyMCE autoresize.
    """

    def __init__(self, attrs=None, mce_attrs=None, height=None, **kwargs):
        attrs = {"rows": 10, **(attrs or {})}
        mce_attrs = dict(mce_attrs or {})
        if height is not None:
            mce_attrs = {"height": height, "max_height": height, **mce_attrs}
        super().__init__(attrs=attrs, mce_attrs=mce_attrs, **kwargs)


def rich_text_field_props(field, *, label=None, description=None):
    """Project a bound TinyMCE widget for a React form."""
    widget = field.field.widget
    field_id = field.auto_id
    config = widget.get_mce_config({"id": field_id})
    config.pop("selector", None)
    if config.pop("images_upload_handler", None):
        config["images_upload_url"] = reverse("core:tinymce-upload")
    value = field.value()
    return {
        "name": field.html_name,
        "id": field_id,
        "initialValue": "" if value is None else str(value),
        "label": field.label if label is None else label,
        "description": field.help_text if description is None else description,
        "errors": list(field.errors),
        "config": config,
        "rows": widget.attrs["rows"],
        "previewStylesHref": static("designsystem/app.css"),
    }


# A campaign summary needs links, tables and uploaded images without changing the
# controls offered by gang notes or library descriptions.
CAMPAIGN_SUMMARY_CONFIG = {
    **TINYMCE_UPLOAD_CONFIG,
    "plugins": "autoresize autolink image link lists table",
    "toolbar": (
        "undo redo | blocks | bold italic underline | bullist numlist | "
        "link image table | removeformat"
    ),
    "menubar": False,
    "image_dimensions": False,
    "object_resizing": False,
    "content_style": "img { max-width: 100%; height: auto; }",
    "paste_data_images": True,
    "paste_block_drop": False,
    "setup": "n26CampaignImages",
}
