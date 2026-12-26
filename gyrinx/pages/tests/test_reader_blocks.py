from bs4 import BeautifulSoup

from gyrinx.pages.documents import render_body
from gyrinx.pages.presentation import parse_content, sanitised_soup
from gyrinx.site.templatetags.platform_tags import safe_rich_text


def test_disclosure_markup_is_only_allowed_on_flat_pages():
    html = (
        '<details open ontoggle="bad()"><summary onclick="bad()">'
        "<small>Hint</small></summary><p>Read me.</p></details>"
    )
    reader = sanitised_soup(html)
    assert (
        str(reader)
        == "<details><summary><small>Hint</small></summary><p>Read me.</p></details>"
    )
    ordinary = BeautifulSoup(str(safe_rich_text(html)), "html.parser")
    assert not ordinary.select("details, summary, small")
    assert "Hint" in ordinary.get_text()


def test_published_blocks_keep_their_structure_and_heading_links():
    base = {
        "children": [{"text": "Advice", "bold": True}],
        "eyebrow": "Campaigns",
        "label": "Joining a campaign",
        "icon": "Questions",
        "colour": "sky",
        "stripe": True,
        "glow": True,
    }
    html = render_body(
        [
            {"id": "a", "type": "h2", "children": [{"text": "First battle"}]},
            dict(base, id="b", type="expand", detail="Ask for an invitation."),
            dict(
                base,
                id="c",
                type="carousel",
                items=[["When?", "Today."], ["Where?", "Here."]],
            ),
            dict(base, id="d", type="download", action="Get the sheet", href="/sheet/"),
        ],
        {},
    )
    page = parse_content(html)
    assert [h.slug for h in page.headings] == ["first-battle"]
    reader = BeautifulSoup(page.html, "html.parser")
    assert reader.select("h2 a")[0]["href"] == "#first-battle"
    assert not reader.select(".striped, .glow")
    assert len(reader.select("aside.feature.hue-sky.icon-Questions")) == 3
    assert reader.select("aside header small")[0].text == "Campaigns"
    assert reader.select("aside p strong")[0].text == "Advice"
    assert reader.select("details summary")[0].text == "More information"
    assert reader.select("details p")[0].text == "Ask for an invitation."
    assert [li.text for li in reader.select("ol.slides > li > strong")] == [
        "When?",
        "Where?",
    ]
    assert reader.select("aside > a.action")[0]["href"] == "/sheet/"
