from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from PIL import Image

from scripts.compare_n26_design import main


@pytest.fixture
def paths(tmp_path):
    before, after, output = (tmp_path / name for name in ("before", "after", "report"))
    before.mkdir()
    after.mkdir()
    return before, after, output


def run(*paths):
    return main([str(path) for path in paths])


def test_different_png_encodings_of_the_same_pixels_match(paths):
    before, after, output = paths
    Image.new("RGB", (2, 2), "red").save(before / "button.png")
    Image.new("RGBA", (2, 2), "red").save(after / "button.png")
    assert run(*paths) == 0
    assert "1 unchanged" in (output / "index.html").read_text()


def test_the_report_finds_exact_colour_and_alpha_changes_and_escapes_paths(paths):
    before, after, output = paths
    name = Path("dark") / "button <active>.png"
    for root in (before, after):
        (root / name.parent).mkdir()
    image = Image.new("RGBA", (3, 1), (10, 10, 10, 255))
    image.save(before / name)
    image.putpixel((0, 0), (11, 10, 10, 255))
    image.putpixel((1, 0), (10, 10, 10, 254))
    image.save(after / name)
    assert run(*paths) == 1
    page = BeautifulSoup((output / "index.html").read_text(), "html.parser")
    assert f"{name} · 2 pixels changed" in page.get_text()
    for link in page.select("a"):
        assert (output / link["href"]).is_file()
    mask = page.select_one('img[alt="Difference"]')
    assert mask is not None
    with Image.open(output / str(mask["src"])) as diff:
        assert diff.getpixel((0, 0)) == diff.getpixel((1, 0)) != diff.getpixel((2, 0))


def test_new_missing_and_resized_captures_fail_the_comparison(paths):
    before, after, output = paths
    for root, width, name in ((before, 1, "old"), (after, 2, "new")):
        image = Image.new("RGB", (width, 3))
        image.save(root / "panel.png")
        image.save(root / f"{name}.png")
    assert run(*paths) == 1
    report = (output / "index.html").read_text()
    assert "1 resized · 1 added · 1 removed" in report
    assert "1 × 3" in report and "2 × 3" in report


def test_empty_capture_sets_cannot_pass(paths):
    with pytest.raises(SystemExit) as error:
        run(*paths)
    assert error.value.code == 2


def test_output_cannot_overwrite_or_pollute_input_sets(paths):
    before, after, output = paths
    capture = before / "button.png"
    Image.new("RGB", (1, 1)).save(capture)
    original = capture.read_bytes()
    output.mkdir()
    (output / "index.html").write_text("previous report")
    for target in (before, after / "nested", output):
        with pytest.raises(SystemExit) as error:
            run(before, after, target)
        assert error.value.code == 2
    assert capture.read_bytes() == original
    assert not (after / "nested").exists()
    assert (output / "index.html").read_text() == "previous report"


def test_an_opaque_pixel_changing_by_one_step_fails(paths):
    before, after, output = paths
    for root, value in ((before, 10), (after, 11)):
        Image.new("RGB", (1, 1), (value, 0, 0)).save(root / "badge.png")
    assert run(*paths) == 1
    assert "1 pixel changed" in (output / "index.html").read_text()


def test_an_unreadable_capture_cannot_pass(paths):
    before, after, output = paths
    (after / "broken.png").write_bytes(b"wrong format")
    with pytest.raises(SystemExit) as error:
        run(before, after, output)
    assert error.value.code == 2
