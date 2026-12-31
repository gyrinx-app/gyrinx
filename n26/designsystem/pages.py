from dataclasses import dataclass


@dataclass(frozen=True)
class GalleryPage:
    label: str
    title: str
    intro: str


COMPARISON = GalleryPage(
    "Gallery",
    "Compare React and Cotton",
    "Try the same example in both implementations. Choose Code to see the source for either one.",
)


PAGES = {
    "index": GalleryPage(
        "Overview",
        "Design system",
        "Browse by task, from individual controls to whole Gyrinx screens.",
    ),
    "gallery": GalleryPage(
        "Gallery",
        "Gallery",
        "Compare live examples by level. Choose a component to see its documentation.",
    ),
    "theming": GalleryPage(
        "Theming",
        "Theming",
        "Apply a preset and inspect it on a sample screen.",
    ),
    "tokens": GalleryPage(
        "Tokens",
        "Tokens",
        "Inspect the current CSS values and the utilities they generate.",
    ),
    "react_ui": GalleryPage(
        "React components",
        "React components",
        "Look up an import, check its props or open the source on GitHub.",
    ),
    "react": GalleryPage(
        "React islands",
        "React islands",
        "Compare the same content rendered with Cotton and React.",
    ),
    "tactic_card_preview": GalleryPage(
        "Gang Tactics card",
        "Gang Tactics card",
        "Compare plain and textured cards. Change the gang colour or try a long name.",
    ),
    "reorder": GalleryPage(
        "Reordering",
        "Drag and drop",
        "Move groups and table rows with handles or the keyboard.",
    ),
    "card_lab": GalleryPage(
        "Card lab",
        "Card lab",
        "Compare the gang sheet, Louis’s prototype and the printed card. Sample actions stay on this page.",
    ),
    "texture_lab": GalleryPage(
        "Texture lab",
        "Texture lab",
        "Generate pixel art textures and edges. The same seed and settings always give the same result.",
    ),
    "print_lab": GalleryPage(
        "Print lab",
        "Print lab",
        "Adjust the sheet, then check the preview and printed output.",
    ),
    "refinement_lab": GalleryPage(
        "Refinement lab",
        "Refinement lab",
        "Compare layouts and source. Sample actions are for display.",
    ),
}
