import json
from io import StringIO

import pytest
from django.contrib.flatpages.models import FlatPage
from django.core.management import call_command

from gyrinx.pages.compatibility import Result, assess


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Plain text &amp; punctuation",
        "<h1>A</h1><h2>A</h2><h2>A</h2><hr/><h6>End</h6>",
        '<p>A <strong>bold <em>word</em></strong><br>and <a href="/help/?a=1&amp;b=2#x">a link</a>.</p>',
        "<ul><li>One<ol><li>Subitem</li></ol></li><li>Two</li></ul>",
        '<p><img src="/media/test.png" alt="One &amp; two" width="123"></p>',
    ],
)
def test_editable_bodies(body):
    assert assess(body) == Result("editable")


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ('<iframe src="/local/"></iframe>', "embed"),
        ('<p id="source">Anchor</p>', "anchor"),
        ('<p style="color:red">Colour</p>', "style"),
        ("<div><p>Inside</p></div>", "wrapper"),
        ("<ul><li>One<!-- note --></li></ul>", "comment"),
        ('<a href="javascript:alert(1)">Link</a>', "url"),
        (
            '<p><img src="data:image/png;base64,' + "A" * 600000 + '"></p>',
            "inline-data",
        ),
        ("<table><tr><td>Cell</td></tr></table>", "unsupported-element"),
    ],
)
def test_protects_whole_balanced_unit(body, reason):
    assert assess("<h2>Before</h2>\n" + body + "\n<p>After</p>") == Result(
        "protected", 1, (reason,)
    )


def test_protection_counts_top_level_blocks_once():
    result = assess(
        '<ul><li class="custom">First</li><li style="color:red">Second</li></ul><hr class="custom">'
    )
    assert result == Result("protected", 2, ("class", "style"))


@pytest.mark.parametrize(
    "body",
    [
        "<ul><ul><li>Orphan</li></ul></ul>",
        "<p>Missing end",
        "<p><strong>Wrong order</p></strong>",
        "<script>bad()</script>",
        '<img src="unsafe" onerror="alert(1)">',
        "<p><p>Implicit close</p></p>",
        "<div>" * 100 + "</div>" * 100,
    ],
)
def test_falls_back_on_ambiguous_or_active_markup(body):
    assert assess(body) == Result("legacy", reasons=("ambiguous-markup",))


def test_changed_reader_output_blocks_conversion(monkeypatch):
    monkeypatch.setattr(
        "gyrinx.pages.compatibility.Element.render", lambda self: "<p>Lost</p>"
    )
    assert assess("<p>Keep me</p>") == Result(
        "legacy", reasons=("presentation-changed",)
    )


@pytest.mark.django_db
def test_report_reads_all_bodies_in_one_query_without_disclosing_content(
    django_assert_num_queries,
):
    for i, body in enumerate(
        ["<p>Private</p>", '<p class="Private">Content</p>', "<b>Private</b>"]
    ):
        FlatPage.objects.create(
            title="Private",
            url=f"/private/{i}/",
            content=body,
            registration_required=True,
            template_name="special.html" if i == 2 else "",
        )
    before = list(FlatPage.objects.order_by("pk").values())
    stream = StringIO()
    with django_assert_num_queries(1):
        call_command("audit_flatpages", stdout=stream)
    assert list(FlatPage.objects.order_by("pk").values()) == before
    assert "private" not in stream.getvalue().lower()
    data = json.loads(stream.getvalue())
    assert data["counts"] == {"editable": 1, "protected": 1, "legacy": 1}
    assert [p["id"] for p in data["pages"]] == [p["id"] for p in before]
    assert data["pages"][-1]["reasons"] == ["custom-template"]


@pytest.mark.django_db
def test_report_uses_editor_import_for_tinymce_metadata():
    from gyrinx.pages.compatibility import report

    FlatPage.objects.create(
        title="Test",
        url="/editor-audit/",
        content='<h2 data-heading="a">Heading</h2><p dir="ltr">Text</p>',
    )
    assert report()["counts"] == {"editable": 1, "protected": 0, "legacy": 0}
