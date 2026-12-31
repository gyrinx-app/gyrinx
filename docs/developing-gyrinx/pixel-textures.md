# Generating pixel art textures

`n26/frontend/pixel-texture/` draws pixel art textures and cut edges from a
seed. The same seed, recipe and size give the same pixels in every browser.
Staff can try every setting in the Texture lab at `/n26/design/textures/`.

- **Textures**, **Edges** and **Frames and motifs** each make one kind of
  preset. A frame preset keeps the texture in its opening.
- **Textures** → **Used in Gyrinx** opens a copy of the current card header,
  card body and footer, or card menu recipe. Save your changes under a new name.
  In **UI library**, **Use app card textures** loads the current header and
  body, clears their edges and adjustments, and leaves other samples alone.
- **UI library** chooses a saved preset for buttons, card headers, card bodies
  and other parts of the app, and shows them together. Open **Adjust texture**
  below a texture to change its strength, contrast or fade length in that
  spot. Fade length appears on textures with a directional fade. **Reset to
  preset** removes those adjustments. Choosing a different texture clears
  them too. The saved preset stays the same.
- **Copy link** shares the adjustments and the presets. Opening a link adds
  its presets to yours.

The lab opens with the presets in
`n26/frontend/islands/texture-lab/starter.ts`. A link, or anything already saved
in your browser, opens instead. **Copy link** and paste to move presets between
browsers.

Presets live in the browser and in links, not in the database. To use one in the
app, choose **Copy recipe** and add it to the code. In code, a recipe holds both
the texture and its edges, so join the two copied recipes.

Fighter cards, gang tactics cards and the site footer use the recipes in
`n26/frontend/pixel-texture/FighterTexture.tsx`. The fighter or tactic ID
seeds the pattern. Hire previews use the profile name or, when empty, the preview name.
The app uses Louis 2 without chips or grain. The card body and footer use
strength 0.7 and contrast 0.6. The action menu keeps the heavier finish.
The tab strip is plain.
The footer has a fixed seed. Cotton mounts the `surface-texture` island behind
its content. React cards draw the same layers directly. Both omit textures in
print. The gallery compares plain and textured fighter cards at
`/n26/design/c/model-card/#demo-textures`, gang tactics cards at
`/n26/design/react/tactic-card/` and footers at
`/n26/design/c/site-footer/#demo-textures`.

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

## Adjust a texture for one surface

Pass `contrast`, `strength` or `fadeLength` to `PixelTexture`. Each value replaces
the corresponding recipe setting for this element only. Omit a prop to use the
recipe's value again.

```tsx
<PixelTexture
    seed={fighter.id}
    recipe={recipes["hazard-stripes"]}
    contrast={2}
    strength={1}
    fadeLength={0.75}
/>
```

- Adjust `contrast` first when a pattern looks faint. It scales the opacity of
  the inks without regenerating the pattern. The same ink can have different
  base opacities on light and dark surfaces.
- `strength` changes which pixels get ink and which tone they use. Higher
  values can produce more black pixels on a black surface.
- `fadeLength` sets how far the texture reaches from the recipe's strongest
  side. For a top fade, `0.75` leaves the bottom quarter clear of the pattern.
  It has no effect when `fade` is `"none"`.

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

## Draw a frame

`PixelFrame` draws a metal ring, hexagon, box, cut-corner box or bar, with
optional blocks, rivets, plate seams and printed inner rings:

```tsx
import { frameInset, frames, PixelFrame, recipes } from "../../pixel-texture";

<div
    className="n26-texture-host"
    style={{ padding: frameInset(frames.bulkhead) + 12 }}
>
    <PixelFrame
        seed={fighter.id}
        recipe={frames.bulkhead}
        fill={recipes["old-paper"]}
    />
    {children}
</div>;
```

- `frameInset` gives the space the frame takes from each side. A ring or
  hexagon is centred in its element, so keep its content near the middle.
- Set `lugWidth` and `lugGap` to the same value for crenellations.
- `fill` textures the opening. `--n26-texture-backing` sets its colour.
- `inventFrame(seed)` makes up a whole recipe, so each gang could have its own.

Metal looks the same in both themes. The opening follows the theme.

## How it works

1. `noise.ts` hashes the seed and each position into repeatable noise.
2. `engine.ts` turns the recipe into tones for paper, stains, wear and stripes.
3. `dither.ts` compares each tone with a threshold, which decides whether a
   pixel is inked. Blue noise looks organic. Bayer looks mechanical.
4. Fibres, creases, scratches and chips are drawn on top as pixel strokes.
5. Neighbouring pixels of one ink join into rectangles in one SVG path.

Frames start from the distance to an outline, which gives the band and the
rings inside it. Blocks and rivets sit at even points along that outline, moved
or dropped by the seed. The height of the metal decides how light from the top
left falls on it, and dithering turns that light into pixels.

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
  digest tests fail when that happens.
