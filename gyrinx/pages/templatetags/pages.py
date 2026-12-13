import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup
from django import template
from django.conf import settings
from django.contrib.sites.models import Site
from django.contrib.sites.shortcuts import get_current_site
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.models import FlatPageOptions

register = template.Library()


class FlatpageNode(template.Node):
    depth = 0
    children_only = False

    def __init__(self, context_name, starts_with=None, user=None):
        self.context_name = context_name
        if starts_with:
            self.starts_with = template.Variable(starts_with)
        else:
            self.starts_with = None
        if user:
            self.user = template.Variable(user)
        else:
            self.user = None

    def render(self, context):
        if "request" in context:
            site = get_current_site(context["request"])
            site_pk = site.pk if isinstance(site, Site) else settings.SITE_ID
        else:
            site_pk = settings.SITE_ID

        user = self.user.resolve(context) if self.user else None
        flatpages = accessible_flatpages(
            site_id=site_pk,
            user=user,
            include_registration_required=bool(user and user.is_authenticated),
        )

        starts_with = None
        if self.starts_with:
            starts_with = self.starts_with.resolve(context)
            flatpages = flatpages.filter(url__startswith=starts_with)
            if self.children_only:
                prefix = re.escape(_normalize_path(starts_with))
                flatpages = flatpages.filter(url__regex=rf"^{prefix}[^/]+/?$")

        if self.depth:
            if self.depth == 1:
                flatpages = flatpages.filter(url__regex=r"^/[^/]+/?$")
            else:
                flatpages = flatpages.filter(
                    url__regex=r"^/[^/]+(?:/[^/]+){0,%d}/?$" % (self.depth - 1)  # noqa: UP031
                )

        context[self.context_name] = flatpages
        return ""


@register.tag
def get_pages(parser, token):
    bits = token.split_contents()
    syntax_message = (
        "{tag_name} expects a syntax of {tag_name} "
        "['url_starts_with'] [for user] as context_name"
    ).format(tag_name=bits[0])
    if 3 <= len(bits) <= 6:
        if len(bits) % 2 == 0:
            prefix = bits[1]
        else:
            prefix = None

        if bits[-2] != "as":
            raise template.TemplateSyntaxError(syntax_message)
        context_name = bits[-1]

        if len(bits) >= 5:
            if bits[-4] != "for":
                raise template.TemplateSyntaxError(syntax_message)
            user = bits[-3]
        else:
            user = None

        return FlatpageNode(context_name, starts_with=prefix, user=user)
    else:
        raise template.TemplateSyntaxError(syntax_message)


@register.tag
def get_root_pages(parser, token):
    node = get_pages(parser, token)
    node.depth = 1
    return node


@register.tag
def get_child_pages(parser, token):
    node = get_pages(parser, token)
    if node.starts_with is None:
        raise template.TemplateSyntaxError(
            "get_child_pages expects a syntax of get_child_pages "
            "parent_url [for user] as context_name"
        )
    node.children_only = True
    return node


@register.simple_tag
def pages_path_segment(path, segment):
    if not path:
        return "/"
    if path.endswith("/"):
        path = path[:-1]
    if segment <= 0:
        return "/"
    return "/".join(path.split("/")[: segment + 1]) + "/"


@register.simple_tag
def pages_path_parent(path):
    if not path:
        return "/"
    if path.endswith("/"):
        path = path[:-1]
    return "/".join(path.split("/")[:-1]) + "/"


@register.simple_tag(takes_context=True)
def pages_parent(context, page):
    parent_url = pages_path_parent(page.url)
    request = context.get("request")
    current = get_current_site(request) if request else None
    site_id = current.pk if isinstance(current, Site) else settings.SITE_ID
    user = request.user if request else None
    return (
        accessible_flatpages(
            site_id=site_id,
            user=user,
            include_registration_required=bool(user and user.is_authenticated),
        )
        .filter(url=parent_url)
        .first()
    )


@register.simple_tag
def page_depth(page):
    return max(page.url.count("/") - 2, 0)


@register.simple_tag(takes_context=True)
def get_page_by_url(context, url):
    request = context.get("request")
    current = get_current_site(request) if request else None
    site_id = current.pk if isinstance(current, Site) else settings.SITE_ID
    user = request.user if request else None
    return (
        accessible_flatpages(
            site_id=site_id,
            user=user,
            include_registration_required=bool(user and user.is_authenticated),
        )
        .filter(url=url)
        .first()
    )


def slugify(text):
    text = text.lower()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[-\s]+", "-", text)
    return text.strip("-")


def _normalize_path(path):
    if not path.endswith("/"):
        return path + "/"
    return path


def _is_flatpage_active(context, url):
    request = context.get("request")
    if not request:
        return False

    normalized_url = _normalize_path(url)
    normalized_path = _normalize_path(request.path)

    return normalized_path == normalized_url


@register.simple_tag(takes_context=True)
def active_flatpage(context, url):
    return "active" if _is_flatpage_active(context, url) else ""


@register.simple_tag(takes_context=True)
def active_flatpage_aria(context, url):
    return 'aria-current="page"' if _is_flatpage_active(context, url) else ""


@dataclass
class Heading:
    level: int
    text: str
    slug: str
    children: list[Heading] = field(default_factory=list)


@dataclass
class ParsedContent:
    html: str
    headings: list[Heading]


def parse_headings(html):
    soup = BeautifulSoup(html or "", "html.parser")
    headings = []
    seen = {tag["id"] for tag in soup.find_all(id=True)}

    for heading in soup.find_all(re.compile(r"^h[1-6]$")):
        text = heading.get_text().strip()
        base = slugify(text) or "section"
        slug = base
        n = 1
        while slug in seen:
            n += 1
            slug = f"{base}-{n}"
        seen.add(slug)

        heading["id"] = slug
        anchor = soup.new_tag(
            "a",
            href=f"#{slug}",
            attrs={"class": "link-underline link-underline-opacity-0 text-reset"},
        )
        icon = soup.new_tag(
            "i",
            attrs={
                "class": "bi-link-45deg ms-2 text-body-secondary",
                "aria-hidden": "true",
            },
        )
        heading.wrap(anchor)
        heading.append(icon)
        if text:
            headings.append(Heading(level=int(heading.name[1]), text=text, slug=slug))

    return ParsedContent(html=mark_safe(str(soup)), headings=headings)


def nest_headings(headings):
    roots = []
    stack = []
    for heading in headings:
        heading = Heading(heading.level, heading.text, heading.slug)
        while stack and stack[-1].level >= heading.level:
            stack.pop()
        if stack:
            stack[-1].children.append(heading)
        else:
            roots.append(heading)
        stack.append(heading)
    return roots


@register.filter
def add_heading_links(html):
    return parse_headings(html).html


@register.simple_tag
def page_contents(page):
    if not FlatPageOptions.objects.filter(page=page, show_contents=True).exists():
        return ""
    headings = nest_headings(parse_headings(page.content).headings)
    if not headings:
        return ""
    return render_to_string("flatpages/includes/contents.html", {"headings": headings})


@register.simple_tag
def page_introduction(page):
    introduction = (
        FlatPageOptions.objects.filter(page=page)
        .values_list("introduction", flat=True)
        .first()
    )
    if not isinstance(introduction, str) or not introduction.strip():
        return ""
    return render_to_string(
        "flatpages/includes/introduction.html",
        {"introduction": mark_safe(introduction)},
    )
