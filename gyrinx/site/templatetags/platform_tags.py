import random
import re
from urllib.parse import urlencode

import bleach
import bleach.css_sanitizer
import qrcode
import qrcode.image.svg
from django import template
from django.conf import settings
from django.template.context import RequestContext
from django.urls import resolve
from django.urls.exceptions import Resolver404
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import SafeData, mark_safe

register = template.Library()


def is_active(context: RequestContext, name):
    try:
        match = resolve(context.request.path)
        return name == match.view_name
    except Resolver404:
        return False


@register.simple_tag(takes_context=True)
def active_view(context: RequestContext, name):
    return "active" if is_active(context, name) else ""


@register.simple_tag(takes_context=True)
def active_path(context: RequestContext, *prefixes):
    try:
        path = context.request.path
        return "active" if any(path.startswith(p) for p in prefixes) else ""
    except AttributeError, Resolver404:
        return ""


@register.simple_tag(takes_context=True)
def active_aria(context: RequestContext, name):
    return 'aria-current="page"' if is_active(context, name) else ""


@register.simple_tag(takes_context=True)
def active_query(context: RequestContext, key, value):
    return "active" if context["request"].GET.get(key, "") == value else ""


@register.simple_tag(takes_context=True)
def active_query_aria(context: RequestContext, key, value):
    return 'aria-current="page"' if active_query(context, key, value) else ""


@register.simple_tag(takes_context=True)
def flash(context: RequestContext, id):
    request = context["request"]
    return "flash-warn" if request.GET.get("flash") == str(id) else ""


@register.filter
def lookup(dictionary, key):
    if dictionary is None:
        return None
    if isinstance(dictionary, list):
        item = next((item for item in dictionary if item.grouper == key), None)
        return item.list if item else None
    return dictionary.get(key)


@register.filter
def get_item(obj, key):
    if obj is None:
        return None
    try:
        return obj[key]
    except KeyError, TypeError, IndexError:
        return None


@register.filter
def join_names(items, attr="name"):
    return ", ".join(str(getattr(item, attr, item)) for item in items)


@register.simple_tag
def qt(request, **kwargs):
    updated = request.GET.copy()
    for k, v in kwargs.items():
        if v is not None:
            updated[k] = v
        else:
            updated.pop(k, 0)

    return updated.urlencode()


def _qt_drop(querydict, drop):
    if not drop:
        return
    for key in str(drop).split(","):
        querydict.pop(key, 0)


@register.simple_tag
def qt_nth(request, drop=None, **kwargs):
    nth = kwargs.pop("nth")
    updated = request.GET.copy()
    _qt_drop(updated, drop)
    for k, v in kwargs.items():
        current = updated.getlist(k)
        if nth < len(current):
            current[nth] = v
        else:
            current.append(v)
        updated.setlist(k, current)

    return updated.urlencode()


@register.simple_tag
def qt_rm_nth(request, drop=None, **kwargs):
    nth = kwargs.pop("nth")
    updated = request.GET.copy()
    _qt_drop(updated, drop)
    for k, v in kwargs.items():
        if str(v) != "1":
            continue
        current = updated.getlist(k)
        if nth < len(current):
            current.pop(nth)
            updated.setlist(k, current)

    return updated.urlencode()


@register.simple_tag
def qt_append(request, drop=None, **kwargs):
    updated = request.GET.copy()
    _qt_drop(updated, drop)
    for k, v in kwargs.items():
        current = updated.getlist(k)
        current.append(v)
        updated.setlist(k, current)

    return updated.urlencode()


@register.simple_tag
def qt_rm(request, *args):
    updated = request.GET.copy()
    for k in args:
        updated.pop(k, 0)

    return updated.urlencode()


@register.simple_tag
def qt_getlist(request, key):
    return request.GET.getlist(key)


@register.simple_tag
def qt_contains(request, key, value):
    value = str(value)
    return key in request.GET and value in request.GET.getlist(key, list)


@register.simple_tag
def qt_has_key(request, key):
    return key in request.GET


@register.filter(name="abs")
def fabs(value):
    return abs(int(value))


@register.filter(name="min")
def fmin(value, arg):
    return min(int(value), int(arg))


@register.filter(name="max")
def fmax(value, arg):
    return max(int(value), int(arg))


def identity(value):
    return value


@register.filter
def to_str(value):
    return str(value)


@register.simple_tag
def qr_svg(value):
    code = qrcode.make(
        value, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=0
    ).to_string(encoding="unicode")

    code = re.sub(r'width="\d+mm"', "", code)
    code = re.sub(r'height="\d+mm"', "", code)
    code = re.sub(r"<svg ", '<svg width="100%" height="100%" ', code)

    return mark_safe(code)


@register.simple_tag
def settings_value(name):
    return getattr(settings, name, "")


@register.filter
def subtract(value, arg):
    try:
        return int(value) - int(arg)
    except ValueError, TypeError:
        return 0


@register.simple_tag
def random_404_message():
    messages = [
        "…or maybe that's what the Delaque want you to believe.",
        "But none can escape Helmawr's justice forever.",
        "We blame the Caryatids.",
        "Please direct all queries to your local Archeotek.",
        "It might have wandered too far into Hive Secundus.",
        "You probably shouldn't have paid the Whisper Merchant in advance.",
        "[REDACTED BY ORDER OF LORD HELMAWR]",
        "Never trust directions from a Goliath.",
        "You're never going to make it as a Technomancer.",
        "My cyber-mastiff ate it.",
        "Check your dome runner map is the right way up.",
        "Someone might have been at it with a data-thief.",
        "Guess it wasn't master-crafted after all.",
        "The engiseer said it was 'working as intended'.",
        "Nobody knows what happened to it.",
        "Try adjusting your augmetics.",
        "Lost in the Ash Wastes without a rebreather.",
        "Your data-slate was confiscated by Palanite Enforcers.",
        "Corpse Grinders ate this page. And the server.",
        "The Redemptionists burned it for heresy.",
        "Sold to the Mercator Slavers for two credits.",
        "Currently being digested by a sump kroc.",
        "Kal Jericho shot first. The page didn't make it.",
        "Van Saar's tech failed. Again.",
        "I was trying out some chems and accidentally dissolved the data.",
        "It fell through a rusted gantry.",
        "The Genestealers doesn't want you to see this.",
        "Scragged by a juve on their first raid.",
        "Your access codes expired 10,000 years ago.",
        "Currently under quarantine.",
        "Hunted for sport.",
        "There was an unscheduled rapid disassembly of the data shaft.",
        "Lost in transit.",
        "Eaten by rats. Big ones. With extra eyes.",
        "The manufactorum quota doesn't include this page.",
        "Chaos corruption detected. Purge initiated.",
        "Traded for a rusty stub gun.",
        "House Cawdor recycled it into a holy flamer.",
        "The Guilders repo'd it for unpaid tolls.",
        "A rogue servitor deleted the cache.",
        "Caught in the crossfire?",
        "Your dome runner gave you the wrong coordinates.",
        "Our exovator is still digging for it.",
        "Currently fermenting in a Goliath still.",
        "The arbitrator ruled against your access request.",
        "Lost during the Fall of Hive Secundus.",
        "Venators claimed the bounty on this page.",
    ]
    return random.choice(messages)  # nosec


@register.simple_tag
def cachebuster():
    return hex(int(random.random() * 1e8))[2:]  # nosec


@register.simple_tag
def dot():
    return mark_safe("&nbsp;·&nbsp;")


NOWRAP_THRESHOLD = 40


@register.filter
def nowrap_class(value, threshold=NOWRAP_THRESHOLD):
    if value is None:
        return "text-nowrap"
    str_value = str(value)
    return "text-nowrap" if len(str_value) <= threshold else ""


@register.simple_tag
def property_nowrap_class(label, value, threshold=NOWRAP_THRESHOLD):
    combined = f"{label}: {value}"
    return "text-nowrap" if len(combined) <= threshold else ""


@register.simple_tag(takes_context=True)
def safe_referer(context: RequestContext, fallback_url="/"):
    request = context["request"]
    referer = request.META.get("HTTP_REFERER", "")

    if referer and url_has_allowed_host_and_scheme(
        url=referer,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return referer

    return fallback_url


@register.simple_tag(takes_context=True)
def return_url_param(context: RequestContext):
    request = context["request"]
    current_url = request.get_full_path()
    return urlencode({"return_url": current_url})


@register.simple_tag(takes_context=True)
def return_url_field(context: RequestContext):
    return_url = context.get("return_url", "")
    if return_url:
        return format_html(
            '<input type="hidden" name="return_url" value="{}">',
            return_url,
        )
    return ""


@register.filter
def plain_text_truncate(value, length=150):
    if not value:
        return ""

    text = bleach.clean(value, tags=[], strip=True)

    text = " ".join(text.split())

    length = int(length)
    if len(text) > length:
        truncated = text[:length]
        last_space = truncated.rfind(" ")
        if last_space > length // 2:
            truncated = truncated[:last_space]
        return truncated.rstrip() + "…"

    return text


@register.filter
def safe_rich_text(value, *, flatpage=False):
    if not value:
        return ""

    ALLOWED_TAGS = [
        "p",
        "br",
        "span",
        "div",
        "strong",
        "b",
        "em",
        "i",
        "u",
        "s",
        "strike",
        "sub",
        "sup",
        "mark",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "ul",
        "ol",
        "li",
        "blockquote",
        "pre",
        "code",
        "kbd",
        "samp",
        "var",
        "a",
        "img",
        "table",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "th",
        "td",
        "caption",
        "colgroup",
        "col",
        "article",
        "section",
        "nav",
        "aside",
        "header",
        "footer",
        "address",
        "time",
        "hr",
        "abbr",
        "acronym",
        "cite",
        "q",
        "del",
        "ins",
    ]
    if flatpage:
        ALLOWED_TAGS.extend(("details", "summary", "small"))

    ALLOWED_ATTRIBUTES = {
        "a": ["href", "title", "target", "rel"],
        "img": ["src", "alt", "title", "width", "height", "class"],
        "table": ["class", "border", "cellpadding", "cellspacing"],
        "td": ["class", "colspan", "rowspan", "align", "valign"],
        "th": ["class", "colspan", "rowspan", "align", "valign"],
        "*": ["class", "id", "style"],
    }

    ALLOWED_STYLES = [
        "color",
        "background-color",
        "font-size",
        "font-weight",
        "font-style",
        "text-decoration",
        "text-align",
        "vertical-align",
        "margin",
        "margin-top",
        "margin-bottom",
        "margin-left",
        "margin-right",
        "padding",
        "padding-top",
        "padding-bottom",
        "padding-left",
        "padding-right",
        "border",
        "border-width",
        "border-color",
        "border-style",
        "width",
        "height",
        "max-width",
        "max-height",
        "min-width",
        "min-height",
        "display",
        "float",
        "clear",
        "position",
        "top",
        "left",
        "right",
        "bottom",
        "line-height",
        "white-space",
        "list-style-type",
    ]

    ALLOWED_PROTOCOLS = ["http", "https", "mailto", "tel", "/", "#"]

    css_sanitizer = bleach.css_sanitizer.CSSSanitizer(
        allowed_css_properties=ALLOWED_STYLES
    )

    cleaned = bleach.clean(
        value,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        css_sanitizer=css_sanitizer,
        strip=True,
        strip_comments=True,
    )

    return mark_safe(cleaned)


@register.filter(name="strip")
def strip_filter(value):
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    stripped = text.strip()
    return mark_safe(stripped) if isinstance(value, SafeData) else stripped


@register.simple_tag
def feedback_url(request):
    from django.urls import reverse

    from gyrinx.site.feedback import source_page

    page = source_page(getattr(request, "path", ""))
    return reverse("feedback", query={"page": page} if page else None)
