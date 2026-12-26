"""The editor can only change the parts of existing flat pages it understands."""

import json

import pytest
from django.core.exceptions import ValidationError

from gyrinx.pages.documents import import_body, render_body


def block(kind, **attrs):
    return {"type": kind, "id": "b", "children": [{"text": ""}], **attrs}


def test_import_round_trip():
    source = (
        "<h2>Gangs &amp; fighters</h2>\n"
        '<p><strong>Read</strong><br><a href="/help/?a=1&amp;b=2"><em>more</em></a>.</p>\n'
        "<ol><li>Buy<ul><li>Armour</li></ul></li></ol>\n"
        '<p><img src="/a.png" alt="Plan" width="100%" height=""></p>\n'
        '<img src="/b.png" class="link-preview">\n'
        "<hr>"
    )
    blocks, protected = import_body(source)
    assert not protected
    assert [b["type"] for b in blocks] == ["h2", "p", "ol", "img", "img", "hr"]
    assert blocks[1]["children"][0] == {"text": "Read", "bold": True}
    assert blocks[1]["children"][1] == {"text": "\n"}
    assert blocks[1]["children"][2]["href"] == "/help/?a=1&b=2"
    assert blocks[2]["children"][0]["children"][1]["type"] == "ul"
    assert blocks[3]["wrapped"]
    assert blocks[4]["className"] == "link-preview"
    assert render_body(blocks, protected) == source
    assert import_body(source) == (blocks, protected)


def test_blank_page_starts_with_empty_paragraph():
    assert render_body(*import_body("")) == "<p></p>"


def test_protected_source_never_sent_to_editor():
    fragment = """<div class='legacy'><p>private text</p></div>"""
    source = f"<p>A</p>{fragment}<p>B</p>{fragment}"
    blocks, protected = import_body(source)
    assert [b["type"] for b in blocks] == ["p", "protected", "p", "protected"]
    assert "private text" not in json.dumps(blocks)
    assert list(protected.values()) == [fragment, fragment]
    assert import_body(source) == (blocks, protected)
    blocks[0]["children"][0]["text"] = "Updated"
    assert (
        render_body(blocks[::-1], protected)
        == f"{fragment}\n<p>B</p>\n{fragment}\n<p>Updated</p>"
    )
    for changed in (
        blocks[:-1],
        blocks + [dict(blocks[1], id="new")],
        blocks[:-1] + [dict(blocks[3], ref="forged")],
        blocks[:-1] + [dict(blocks[3], html="<p>Tampered</p>")],
    ):
        with pytest.raises(ValidationError):
            render_body(changed, protected)


@pytest.mark.parametrize(
    "source",
    [
        "<p>unfinished",
        "<p onclick='x'>X</p>",
        "<script>x</script>",
        "<ul><ul></ul></ul>",
        "<p><a><a></a></a></p>",
    ],
)
def test_ambiguous_source_needs_legacy_editor(source):
    with pytest.raises(ValidationError):
        import_body(source)


@pytest.mark.parametrize(
    ("kind", "attrs", "html"),
    [
        ("note", {}, "<p>Body</p>"),
        (
            "expand",
            {"detail": "Answer"},
            "<details><summary>More information</summary><p>Answer</p></details>",
        ),
        (
            "example",
            {"detail": "1\n2"},
            "<details><summary>Show worked example</summary><p>1<br>2</p></details>",
        ),
        (
            "links",
            {"items": [["Read", "/help/"]]},
            '<ul><li><a href="/help/">Read</a></li></ul>',
        ),
        (
            "carousel",
            {"items": [["Q?", "A"]]},
            '<ol class="slides"><li><strong>Q?</strong><p>A</p></li></ol>',
        ),
        (
            "email",
            {"recipient": "a@example.com", "action": "Email"},
            '<a class="action" href="mailto:a@example.com">Email</a>',
        ),
        (
            "download",
            {"href": "https://example.com/file", "action": "Get"},
            '<a class="action" href="https://example.com/file">Get</a>',
        ),
    ],
)
def test_feature_semantics(kind, attrs, html):
    node = block(
        kind,
        label="<Title>",
        eyebrow="Help",
        icon="Book",
        colour="sky",
        stripe=True,
        glow=True,
        children=[{"text": "Body"}],
        **attrs,
    )
    result = render_body([node], {})
    assert result.startswith(
        '<aside class="feature hue-sky icon-Book striped glow"><header><small>Help</small> <strong>&lt;Title&gt;</strong></header>'
    )
    assert html in result


def test_escaping():
    node = block(
        "p",
        children=[
            {"text": "<script>&", "italic": True},
            {
                "type": "a",
                "href": "/",
                "title": '" onload="',
                "children": [{"text": "<b>"}],
            },
        ],
    )
    assert (
        render_body([node], {})
        == '<p><em>&lt;script&gt;&amp;</em><a href="/" title="&quot; onload=&quot;">&lt;b&gt;</a></p>'
    )


@pytest.mark.parametrize(
    "node",
    [
        block("p", children=[{"text": "x", "bold": "yes"}]),
        block(
            "p",
            children=[
                {
                    "type": "a",
                    "href": "java\nscript:alert(1)",
                    "children": [{"text": "click"}],
                }
            ],
        ),
        block("img", src="data:text/html,test"),
        block("img", src="/image", width='1" onload="'),
        block("img", src="//example.com/file"),
        block("img", src="/image", className="other"),
        block("ol", children=[{"children": [{"text": ""}]}]),
        block("download", label="File", action="Get", href="javascript:foo"),
        block("links", label="Links", items=[["A", "file:///tmp"]]),
        block("email", label="Email", recipient="bad", action="Contact"),
        block("note", label="X", icon=[]),
        block("note", label="X", colour='red" onload="x'),
        block("p", style="color:red"),
        block("script"),
        block("p", id=""),
        block("p", children=[{"text": "\x00"}]),
    ],
)
def test_invalid_blocks_rejected(node):
    with pytest.raises(ValidationError):
        render_body([node], {})


def test_duplicate_ids_rejected():
    with pytest.raises(ValidationError):
        render_body([block("p"), block("hr")], {})


def test_legacy_heading_metadata_round_trips():
    source = '<h3 dir="ltr" data-heading="Who &amp; what">Title</h3>'
    blocks, protected = import_body(source)
    assert not protected
    assert render_body(blocks, protected) == source
    blocks[0]["dataHeading"] = '" onclick="'
    assert 'data-heading="&quot; onclick=&quot;"' in render_body(blocks, {})


def test_other_unknown_attributes_are_protected():
    source = '<h3 dir="ltr"><strong custom="1">Title</strong></h3>'
    blocks, protected = import_body(source)
    assert blocks[0]["type"] == "protected"
    assert render_body(blocks, protected) == source


def test_tinymce_image_with_formatting_marks():
    src = "https://cdn.gyrinx.app/7ae3c476-aa5f-41d2-864c-3c39675df432.jpeg"
    source = f'<p><strong><img alt="" src="{src}"/></strong></p>'
    blocks, protected = import_body(source)
    assert not protected
    assert blocks[0]["type"] == "img"
    assert blocks[0]["src"] == src
    blocks[0]["alt"] = 'A "gang"'
    assert (
        render_body(blocks, protected)
        == f'<p><strong><img src="{src}" alt="A &quot;gang&quot;"></strong></p>'
    )


def test_image_marks_must_be_safe_and_wrap_only_one_image():
    source = '<p><em><strong><img src="/one" width="50%"></strong></em></p>'
    assert render_body(*import_body(source)) == source
    for inner in (
        '<strong>Text<img src="/one"></strong>',
        '<strong><img src="/one"><img src="/two"></strong>',
        '<strong class="custom"><img src="/one"></strong>',
        '<a href="/"><img src="/one"></a>',
    ):
        blocks, protected = import_body(f"<p>{inner}</p>")
        assert blocks[0]["type"] == "protected"
        assert render_body(blocks, protected) == f"<p>{inner}</p>"
    for marks in (["script"], ["a"], ["strong onclick=alert(1)"], "strong", [{}]):
        with pytest.raises(ValidationError):
            render_body([block("img", src="/one", imageMarks=marks)], {})


@pytest.mark.parametrize("separator", ["", "<br>"])
def test_overview_images_preserve_direction_marks_and_caption(separator):
    source = (
        '<p dir="ltr"><strong><img src="/first.jpeg" alt=""></strong></p>\n'
        f'<h6 dir="ltr"><img src="/card.png" alt="">{separator}^ A printed card.</h6>'
    )
    blocks, protected = import_body(source)
    assert not protected
    assert [node["type"] for node in blocks] == ["img", "img"]
    assert blocks[1]["caption"] == "^ A printed card."
    assert render_body(blocks, protected) == source
    blocks[1]["caption"] = "<script> & text"
    blocks[0]["alt"] = "Updated"
    assert render_body(blocks, protected) == source.replace(
        'alt=""', 'alt="Updated"', 1
    ).replace("^ A printed card.", "&lt;script&gt; &amp; text")
    for key, value in (
        ("heading", "script"),
        ("dir", 'ltr" onload="'),
        ("captionBreak", "true"),
    ):
        with pytest.raises(ValidationError):
            render_body([{**blocks[1], key: value}], {})


@pytest.mark.parametrize("tag", ["h2", "p", "h4"])
def test_formatting_spanning_a_link(tag):
    source = f'<{tag}><strong>Ready to get started? <a href="/n26/gangs/new/">BUILD A LIST</a>.</strong></{tag}>'
    blocks, protected = import_body(source)
    assert not protected
    link = blocks[0]["children"][1]
    assert link["children"] == [{"text": "BUILD A LIST", "bold": True}]
    link["children"][0]["text"] = "Go"
    assert render_body(blocks, protected) == source.replace("BUILD A LIST", "Go")


@pytest.mark.parametrize(
    "source",
    [
        '<p class="MsoNormal"><span lang="en-SE" style="mso-ansi-language: #2000;">Read <em>this</em></span></p>',
        '<ul><li dir="ltr" aria-level="2">\r\n<p dir="ltr" role="presentation">Text</p>\r\n<ul><li>More</li></ul></li></ul>',
        '<ul><li><strong><a href="/help/">Help</a>.</strong></li></ul>',
    ],
)
def test_pasted_prose_and_lists(source):
    blocks, protected = import_body(source)
    assert not protected
    assert render_body(blocks, protected)


def test_list_whitespace_and_balanced_sublist_after_a_closed_item():
    source = '<ul><li><strong>First</strong> <a href="/">second</a></li>\r\n<ul><li>Sub</li></ul></ul>'
    blocks, protected = import_body(source)
    assert not protected
    assert (
        render_body(blocks, protected)
        == '<ul><li><strong>First</strong> <a href="/">second</a><ul><li>Sub</li></ul></li></ul>'
    )


def test_mark_changes_inside_link_and_adjacent_image():
    source = '<p><strong>Try <a href="/">here</a>.</strong><br><img src="/a.gif"></p>'
    blocks, protected = import_body(source)
    assert not protected
    children = blocks[0]["children"]
    children[1]["children"].append({"text": " too"})
    assert children[-1]["type"] == "inlineImage"
    children[-1]["alt"] = "Diagram"
    assert (
        render_body(blocks, protected)
        == '<p><strong>Try </strong><a href="/"><strong>here</strong> too</a><strong>.</strong><br><img src="/a.gif" alt="Diagram"></p>'
    )


def test_markdown_groups_and_heading_styles_survive_text_edits():
    source = '<div class="markdown-heading" dir="auto"><h1><strong><span style="font-size: 24pt;">Title</span></strong></h1><p style="text-align: right;">Text</p></div>'
    blocks, protected = import_body(source)
    assert not protected
    blocks[0]["children"][0]["children"][0]["text"] = "New"
    assert render_body(blocks, protected) == source.replace("Title", "New")


@pytest.mark.parametrize(
    "node",
    [
        block("p", anchor='h_1" autofocus'),
        block("p", legacyClass="arbitrary"),
        block("p", format="color:red"),
        block("p", children=[{"text": "x", "size": "url()"}]),
        block("p", children=[block("inlineImage", src="javascript:alert(1)")]),
        block("p", children=[block("a", href="/", outerMarks=["script"])]),
        block("group", children=[block("protected", ref="test")]),
    ],
)
def test_reject_untrusted_paste_metadata(node):
    with pytest.raises(ValidationError):
        render_body([node], {})
