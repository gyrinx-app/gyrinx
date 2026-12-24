# Generating pixel art textures

`n26/frontend/pixel-texture/` draws pixel art textures and cut edges from a
seed. The same seed, recipe and size give the same pixels in every browser.
Staff can try every setting in the Texture lab at `/n26/design/textures/`.

No player page uses it yet.

## Add a texture to an element

Give the element the `n26-texture-host` class and put `PixelTexture` inside it:

```tsx
import { PixelTexture, recipes } from "../../pixel-texture";

<div className="n26-texture-host bg-surface">
    <PixelTexture seed={fighter.id} recipe={recipes["old-paper"]} />
    {children}
</div>;
```

The texture sits behind the content and above the element's own background.
Its inks are translucent, so it takes on the colour underneath. Assistive
technology ignores it, and forced colours mode hides it.

To make a new recipe, adjust the lab and choose **Copy recipe**. Spread the
result over `plain`. Define recipes outside the component, because a new object
on each render generates the texture again.

## Cut the edges

Set a style for each side in `edges`: `cut`, `torn`, `burnt`, `chipped`,
`stamp` or `dissolve`. The texture then draws the element's shape, so:

- remove the element's own background and border
- set its colour with `--n26-texture-sheet`
- leave room around it, because cuts reach `overhang(recipe, side)` pixels
  outside the element, which keeps them clear of its content

To put a torn edge between two elements, cut one side of the first and give it
a higher `z-index`. It overlaps the second element.

Use `contained` to keep the cuts inside the element's box.

## How it works

1. `noise.ts` hashes the seed and each position into repeatable noise.
2. `engine.ts` turns the recipe into tones for paper, stains, wear and stripes.
3. `dither.ts` compares each tone with a threshold, which decides whether a
   pixel is inked. Blue noise looks organic. Bayer looks mechanical.
4. Fibres, creases, scratches and chips are drawn on top as pixel strokes.
5. Neighbouring pixels of one ink join into rectangles in one SVG path.

Patterns are positioned on an endless grid. A larger element reveals more of
the texture, without stretching or tiling it. Wear, fades and edges follow the
element's size. Stripes repeat by design.

Noise uses integer hashing and basic arithmetic only. Functions such as
`Math.sin` can differ between browsers, which would move pixels.

## Why it generates SVG in the browser

| Option | Result |
| --- | --- |
| SVG paths | Chosen. They stay sharp at any zoom, follow the theme and print. |
| [CSS Paint API](https://caniuse.com/css-paint-api) | Not available in Firefox, and off by default in Safari. |
| SVG `feTurbulence` filter | [Slow to scroll in WebKit](https://bugs.webkit.org/show_bug.cgi?id=287982), and it has no fixed pixel grid. |
| Canvas image | A bitmap, which needs redrawing for theme and size. Firefox can [add noise](https://bugzilla.mozilla.org/show_bug.cgi?id=1816189) to canvas data that a page reads back. |
| Django view | Python took about 30 ms to make one layer of one card in a rough test. A 40-card roster would hold a sync worker for over a second. |

The generator does not need a DOM. `renderToStaticMarkup` works in Node when you
pass `initialSize`, and `toSvg` or `toCssImage` make a static file for a Django
template. Gyrinx has no Node server, so islands generate textures as they mount.

## Limits

- Whole cards are heavy: about 90 KB of path data each for Old paper, held in
  memory and never downloaded. Prefer headers, or a larger `pixel`.
- At fractional zoom, some texture pixels are one device pixel wider than
  others. They stay sharp.
- Texture lowers the contrast of small muted text. Check it before using a
  strong recipe behind content.
- Changing the generator changes the texture of every existing fighter. The
  digest test in `engine.test.ts` fails when that happens.
