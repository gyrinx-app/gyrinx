"""Compare matching PNG screenshots in two directory trees.

Run .codex/run.sh python scripts/compare_n26_design.py BEFORE AFTER OUTPUT.
Open OUTPUT/index.html to review changes. Exit 0 for identical captures, 1 for
differences and 2 for invalid input.
"""

import argparse
from functools import reduce
from html import escape
from pathlib import Path

from PIL import Image, ImageChops, ImageOps

REPORT = """<!doctype html>
<html lang="en-GB">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>N26 screenshot comparison</title>
<style>
  :root { color-scheme: light dark; font: 1rem system-ui; }
  body { margin: 2vw; }
  table { width: 100%; table-layout: fixed; border-spacing: .5rem; }
  th { text-align: left; padding: .5rem; overflow-wrap: anywhere; }
  thead th { position: sticky; top: 0; background: Canvas; }
  tbody th { border-top: 1px solid; }
  td { vertical-align: top; }
  img { display: block; width: 100%; }
</style>
<h1>N26 screenshot comparison</h1>
"""


def captures(root):
    if not root.is_dir():
        raise ValueError(f"Expected a capture directory at {root}")
    return {
        path.relative_to(root).as_posix(): path
        for path in root.rglob("*.png", case_sensitive=False)
        if path.is_file()
    }


def load(path):
    if path is None:
        return None
    with Image.open(path, formats=["PNG"]) as image:
        return image.convert("RGBA")


def difference(before, after):
    if before is None:
        return "added", None
    if after is None:
        return "removed", None
    if before.size != after.size:
        return "resized", None
    # Combining all four channels catches colour changes even when alpha is equal.
    delta = ImageChops.difference(before, after)
    if not delta.getbbox(alpha_only=False):
        return "unchanged", None
    mask = reduce(ImageChops.lighter, delta.split()).point([0] + [255] * 255)
    return "changed", mask


def compare(before, after, output):
    left, right = captures(before), captures(after)
    names = sorted(left.keys() | right.keys())
    if not names:
        raise ValueError("Neither directory contains PNG captures")
    if any(output.is_relative_to(root) for root in (before, after)):
        raise ValueError("Choose an output directory outside both capture directories")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("Choose an empty output directory")

    counts = dict.fromkeys(("unchanged", "changed", "resized", "added", "removed"), 0)
    rows = []
    for number, name in enumerate(names, 1):
        first, second = load(left.get(name)), load(right.get(name))
        status, mask = difference(first, second)
        counts[status] += 1
        if status == "unchanged":
            continue
        detail = status
        diff = None
        if mask is not None:
            pixels = mask.histogram()[255]
            detail = "1 pixel changed" if pixels == 1 else f"{pixels:,} pixels changed"
            diff = ImageOps.colorize(mask, black="#202020", white="#ff69bb")
        rows.append(f'<tr><th colspan="3">{escape(name)} · {detail}</th></tr><tr>')
        for label, image in (
            ("Before", first),
            ("After", second),
            ("Difference", diff),
        ):
            if image is None:
                rows.append("<td>—</td>")
                continue
            file = f"{number}-{label.lower()}.png"
            image.save(output / file)
            rows.append(
                f'<td><a href="{file}"><img loading="lazy" alt="{label}" src="{file}">'
                f"{image.width} × {image.height}</a></td>"
            )
        rows.append("</tr>")

    summary = " · ".join(f"{count} {label}" for label, count in counts.items())
    report = REPORT + f"<p>{summary}</p>"
    if rows:
        report += (
            "<p>Pink marks changed pixels in equally sized captures. "
            "Open an image to inspect it at full size.</p>"
            "<table><thead><tr><th>Before</th><th>After</th><th>Difference</th></tr></thead>"
            "<tbody>" + "".join(rows) + "</tbody></table>"
        )
    index = output / "index.html"
    index.write_text(report + "</html>\n", encoding="utf-8")
    print(summary)
    print(index)
    return int(counts["unchanged"] != len(names))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    try:
        return compare(
            args.before.resolve(), args.after.resolve(), args.output.resolve()
        )
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        return parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
