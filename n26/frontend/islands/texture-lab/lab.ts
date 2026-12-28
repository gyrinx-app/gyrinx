import {
    every,
    fighterRecipes,
    frames,
    inventFrame,
    plain,
    plainFrame,
    recipes,
    type FrameRecipe,
    type Recipe,
} from "../../pixel-texture";
import {
    adjustmentKeys,
    edgeOf,
    frameNames,
    isShaped,
    packAdjustments,
    packEdge,
    packFrame,
    packTexture,
    surfaces,
    unpackAdjustments,
    unpackEdge,
    unpackFrame,
    unpackTexture,
    withEdge,
    type Adjustments,
    type EdgeValue,
    type Surface,
} from "./settings";

export const tabs = ["textures", "edges", "frames", "library"] as const;
export type Tab = (typeof tabs)[number];

/** The three kinds of preset, in the order a link holds them. */
export const kinds = ["texture", "edge", "frame"] as const;
export type Kind = (typeof kinds)[number];

/** Names a supplied or saved preset, or is `none`. */
export type Ref = string;
export const none = "none";
/** Where a new preset starts when it starts from nothing. */
export const scratch = "";

export type TextureValue = { surface: Surface; recipe: Recipe };
export type SampleTexture = TextureValue & { adjustments?: Adjustments };
export type FrameValue = { texture: Ref; recipe: FrameRecipe };
export type Values = {
    texture: TextureValue;
    edge: EdgeValue;
    frame: FrameValue;
};
export type Preset<T> = { name: string; value: T };
/**
 * What an editor holds. `from` names the saved preset being edited. Otherwise
 * the draft is new, and `from` says which starting point it came from.
 */
export type Draft<T> = { from: string; value: T };
type Presets = { [K in Kind]: Preset<Values[K]>[] };
type Drafts = { [K in Kind]: Draft<Values[K]> };

/**
 * The elements in the UI library and the kinds of preset each can take. Links
 * hold them in this order, so add new ones at the end.
 */
export const elements = {
    page: ["texture"],
    primary: ["texture", "edge"],
    secondary: ["texture", "edge"],
    header: ["texture", "edge"],
    body: ["texture", "edge"],
    panel: ["texture", "edge", "frame"],
    figure: ["frame"],
    divider: ["frame"],
} as const satisfies Record<string, readonly Kind[]>;
export type Element = keyof typeof elements;
export type Library = Record<
    Element,
    Record<Kind, Ref> & { adjustments?: Adjustments }
>;
const places = (Object.keys(elements) as Element[]).flatMap((element) =>
    elements[element].map((kind) => ({ element, kind })),
);

const texturePlaces = places.filter(({ kind }) => kind === "texture");

/** Everything the lab holds. A link holds all of it. */
export type Lab = {
    tab: Tab;
    seed: string;
    presets: Presets;
    drafts: Drafts;
    library: Library;
    /** The texture that shows an edge while you edit it. */
    edgeOn: Ref;
};

const texture = (surface: Surface, recipe: Recipe): TextureValue => ({
    surface,
    recipe: withEdge(recipe),
});
const edge = (recipe: Partial<Recipe>): EdgeValue =>
    edgeOf({ ...plain, ...recipe });

export const appTextures = {
    "gyrinx-card-header": texture("header", fighterRecipes.header),
    "gyrinx-card-body-and-footer": texture("page", fighterRecipes.body),
    "gyrinx-card-menu": texture("page", fighterRecipes.menu),
};

/** Reset only the card slots, including any edges and local adjustments. */
export function applyAppCardTextures(lab: Lab): Lab {
    return {
        ...lab,
        library: {
            ...lab.library,
            header: { texture: "gyrinx-card-header", edge: none, frame: none },
            body: {
                texture: "gyrinx-card-body-and-footer",
                edge: none,
                frame: none,
            },
        },
    };
}

/**
 * Presets that come with the lab. Links hold their positions, so add new ones
 * at the end.
 */
export const supplied: { [K in Kind]: Record<string, Values[K]> } = {
    texture: {
        grime: texture("page", recipes.grime),
        "hazard-stripes": texture("page", recipes["hazard-stripes"]),
        "damaged-plate": texture("steel", recipes["damaged-plate"]),
        rust: texture("steel", recipes.rust),
        paper: texture("paper", recipes.paper),
        "old-paper": texture("paper", recipes["old-paper"]),
        "burnt-parchment": texture("paper", recipes["burnt-parchment"]),
        ...appTextures,
    },
    edge: {
        torn: edgeOf(recipes["torn-paper"]),
        "torn-bottom": edge({
            edges: { ...every("none"), bottom: "torn" },
            shadow: 2,
        }),
        burnt: edgeOf(recipes["burnt-parchment"]),
        chipped: edgeOf(recipes["damaged-plate"]),
        cut: edge({ edges: every("cut"), outline: true }),
        stamp: edge({ edges: every("stamp"), shadow: 2 }),
        dissolve: edge({ edges: every("dissolve") }),
    },
    frame: Object.fromEntries(
        frameNames.map((name) => [
            name,
            { texture: none, recipe: frames[name] },
        ]),
    ),
};
const blank: Values = {
    texture: texture("page", plain),
    edge: edge({}),
    frame: { texture: none, recipe: plainFrame },
};
const first = { texture: "grime", edge: "torn", frame: "hatch" };

export const emptyLibrary = Object.fromEntries(
    Object.keys(elements).map((element) => [
        element,
        { texture: none, edge: none, frame: none },
    ]),
) as Library;
function put(
    library: Library,
    element: Element,
    kind: Kind,
    ref: Ref,
): Library {
    const slot = { ...library[element], [kind]: ref };
    if (kind === "texture" && library[element].texture !== ref)
        delete slot.adjustments;
    return { ...library, [element]: slot };
}

/** A setting left at its preset value follows later edits to the preset. */
export function adjust(lab: Lab, element: Element, values: Adjustments): Lab {
    const slot = { ...lab.library[element] };
    const texture = presetFor(lab, "texture", slot.texture);
    if (!texture) return lab;
    const adjustments: Adjustments = {};
    for (const key of adjustmentKeys) {
        const value = values[key];
        if (value !== undefined && value !== texture.recipe[key])
            adjustments[key] = value;
    }
    if (Object.keys(adjustments).length) slot.adjustments = adjustments;
    else delete slot.adjustments;
    return { ...lab, library: { ...lab.library, [element]: slot } };
}

export const newLab: Lab = {
    tab: "textures",
    seed: "Wren",
    presets: { texture: [], edge: [], frame: [] },
    drafts: {
        texture: { from: first.texture, value: supplied.texture.grime },
        edge: { from: first.edge, value: supplied.edge.torn },
        frame: {
            from: first.frame,
            value: { ...supplied.frame.hatch, texture: "grime" },
        },
    },
    library: {
        ...emptyLibrary,
        primary: { texture: "grime", edge: none, frame: none },
        header: { texture: "hazard-stripes", edge: none, frame: none },
        body: { texture: "grime", edge: none, frame: none },
        figure: { texture: none, edge: none, frame: "hatch" },
    },
    edgeOn: "paper",
};

const find = <T>(list: Preset<T>[], name: string) =>
    list.find((preset) => preset.name === name)?.value;

/** A preset as saved, or a supplied one. Changes to a draft never show here. */
export function presetFor<K extends Kind>(
    lab: Lab,
    kind: K,
    ref: Ref,
): Values[K] | undefined {
    const own = supplied[kind] as Record<string, Values[K]>;
    return (
        find<Values[K]>(lab.presets[kind], ref) ??
        (Object.hasOwn(own, ref) ? own[ref] : undefined)
    );
}

/** An invented frame, with its amounts rounded the way a link holds them. */
export const invent = (text: string) =>
    unpackFrame(packFrame(inventFrame(text)));

/** Whether an editor holds a saved preset, and not a new one. */
export const isSaved = (lab: Lab, kind: Kind, from: string) =>
    lab.presets[kind].some((preset) => preset.name === from);

/** The value an editor starts from. A new frame keeps the texture in use. */
function startFrom<K extends Kind>(lab: Lab, kind: K, from: string): Values[K] {
    if (isSaved(lab, kind, from)) return presetFor(lab, kind, from)!;
    const value = from === scratch ? blank[kind] : presetFor(lab, kind, from);
    if (kind !== "frame") return (value ?? blank[kind]) as Values[K];
    const { recipe } = (value as FrameValue | undefined) ?? {
        recipe: invent(from),
    };
    return { recipe, texture: lab.drafts.frame.value.texture } as Values[K];
}

const same = <K extends Kind>(kind: K, one: Values[K], other: Values[K]) =>
    code(kind, one, String) === code(kind, other, String);

/** Whether an editor holds changes that opening something else would lose. */
export const isChanged = <K extends Kind>(lab: Lab, kind: K) =>
    !same<K>(
        kind,
        startFrom(lab, kind, lab.drafts[kind].from),
        lab.drafts[kind].value as Values[K],
    );

export function edit<K extends Kind>(
    lab: Lab,
    kind: K,
    changes: Partial<Values[K]>,
): Lab {
    const { from, value } = lab.drafts[kind];
    return {
        ...lab,
        drafts: {
            ...lab.drafts,
            [kind]: { from, value: { ...value, ...changes } },
        },
    };
}

export const open = (lab: Lab, kind: Kind, from: string): Lab => ({
    ...lab,
    drafts: {
        ...lab.drafts,
        [kind]: { from, value: startFrom(lab, kind, from) },
    },
});

const store = <T>(list: Preset<T>[], name: string, value: T): Preset<T>[] =>
    list.some((preset) => preset.name === name)
        ? list.map((preset) =>
              preset.name === name ? { name, value } : preset,
          )
        : [...list, { name, value }];

/** Save an editor's value under a name, and go on editing that preset. */
export function save(lab: Lab, kind: Kind, name: string): Lab {
    const { value } = lab.drafts[kind];
    return {
        ...lab,
        presets: {
            ...lab.presets,
            [kind]: store<unknown>(lab.presets[kind], name, value),
        },
        drafts: { ...lab.drafts, [kind]: { from: name, value } },
    };
}

/** Replace references that name nothing with `none`. */
function clean(lab: Lab): Lab {
    const known = (kind: Kind, ref: Ref) =>
        presetFor(lab, kind, ref) ? ref : none;
    const frame = (value: FrameValue): FrameValue => ({
        ...value,
        texture: known("texture", value.texture),
    });
    return {
        ...lab,
        edgeOn: known("texture", lab.edgeOn),
        library: places.reduce(
            (library, { element, kind }) =>
                put(
                    library,
                    element,
                    kind,
                    known(kind, lab.library[element][kind]),
                ),
            lab.library,
        ),
        presets: {
            ...lab.presets,
            frame: lab.presets.frame.map(({ name, value }) => ({
                name,
                value: frame(value),
            })),
        },
        drafts: {
            ...lab.drafts,
            frame: {
                from: lab.drafts.frame.from,
                value: frame(lab.drafts.frame.value),
            },
        },
    };
}

/** Delete a preset and take it out of every element and frame that uses it. */
export function remove(lab: Lab, kind: Kind, name: string): Lab {
    const list = lab.presets[kind] as Preset<unknown>[];
    const presets = {
        ...lab.presets,
        [kind]: list.filter((preset) => preset.name !== name),
    };
    return clean(open({ ...lab, presets }, kind, first[kind]));
}

export const assign = (
    lab: Lab,
    element: Element,
    kind: Kind,
    ref: Ref,
): Lab => ({ ...lab, library: put(lab.library, element, kind, ref) });

export const isUsed = (lab: Lab, kind: Kind, name: string) =>
    places.some(
        (place) =>
            place.kind === kind && lab.library[place.element][kind] === name,
    );

export const longestName = 40;

/** Say why a new preset cannot have this name, or return nothing. */
export function nameProblem(lab: Lab, kind: Kind, name: string) {
    const key = name.trim().toLowerCase();
    const taken =
        key === none ||
        Object.hasOwn(supplied[kind], key.replaceAll(" ", "-")) ||
        lab.presets[kind].some((preset) => preset.name.toLowerCase() === key);
    return taken ? "That name is taken. Choose another." : "";
}

function freeName(lab: Lab, kind: Kind, name: string): string {
    let number = 2;
    while (nameProblem(lab, kind, `${name} ${number}`)) number++;
    return `${name} ${number}`;
}

/**
 * Add the presets in `other` that `lab` lacks. Where both use a name for
 * different settings, `lab` keeps its own. The other is added under a new name,
 * or replaces it when `newest` is set.
 */
export function mergePresets(lab: Lab, other: Lab, newest = false): Lab {
    const renamed = new Map<string, string>();
    let result = lab;
    function merge<K extends Kind>(
        kind: K,
        { name, value }: Preset<Values[K]>,
    ) {
        const mine = find<Values[K]>(result.presets[kind], name);
        if (mine && same(kind, mine, value)) return;
        const free = mine && !newest ? freeName(result, kind, name) : name;
        if (kind === "texture") renamed.set(name, free);
        result = {
            ...result,
            presets: {
                ...result.presets,
                [kind]: store<unknown>(result.presets[kind], free, value),
            },
        };
    }
    other.presets.texture.forEach((preset) => merge("texture", preset));
    other.presets.edge.forEach((preset) => merge("edge", preset));
    other.presets.frame.forEach(({ name, value }) =>
        merge("frame", {
            name,
            value: {
                ...value,
                texture: renamed.get(value.texture) ?? value.texture,
            },
        }),
    );
    return result;
}

/*
 * A link holds the lab as letters, digits and hyphens, because a page published
 * on claude.ai passes nothing else through its address. Text writes any other
 * character as `z` and the two hexadecimal digits of each byte.
 */
const text = (value: string) =>
    Array.from(new TextEncoder().encode(value), (byte) => {
        const letter = String.fromCharCode(byte);
        return /[a-yA-Z0-9]/.test(letter)
            ? letter
            : `z${byte.toString(16).padStart(2, "0")}`;
    }).join("");
const readText = (part: string) =>
    new TextDecoder().decode(
        Uint8Array.from(part.match(/z[0-9a-f]{2}|./g) ?? [], (piece) =>
            piece.length === 3
                ? parseInt(piece.slice(1), 16)
                : piece.charCodeAt(0),
        ),
    );

/** A preset's settings as text. `write` turns a frame's texture into text. */
function code<K extends Kind>(
    kind: K,
    value: Values[K],
    write: (ref: Ref) => string,
): string {
    if (kind === "texture") {
        const { surface, recipe } = value as TextureValue;
        return surfaces.indexOf(surface) + packTexture(recipe);
    }
    if (kind === "edge") return `e${packEdge(value as EdgeValue)}`;
    const { texture, recipe } = value as FrameValue;
    return write(texture) + packFrame(recipe);
}
function decode(kind: Kind, part: string, read: (part: string) => Ref) {
    if (kind === "texture") {
        const recipe = unpackTexture(part.slice(1));
        return texture(surfaces[Number(part[0])] ?? "page", recipe);
    }
    if (kind === "edge") return unpackEdge(part.slice(1));
    return {
        texture: read(part.slice(0, 2)),
        recipe: unpackFrame(part.slice(2)),
    };
}

/*
 * A link writes each reference as two letters or digits: nothing, the position
 * of a supplied preset, or the position of a saved one counted from here.
 */
const firstSaved = 100;
const marker = "lab2";
const unchanged = "0";

export function toLink(lab: Lab): string {
    const ref = (kind: Kind) => (name: Ref) => {
        const mine = lab.presets[kind].findIndex(
            (preset) => preset.name === name,
        );
        const number =
            mine >= 0
                ? firstSaved + mine
                : Object.keys(supplied[kind]).indexOf(name) + 1;
        return number.toString(36).padStart(2, "0");
    };
    const inFrame = ref("texture");
    const draft = (kind: Kind) => {
        const { from, value } = lab.drafts[kind];
        return [
            from === scratch
                ? "n"
                : presetFor(lab, kind, from)
                  ? `r${ref(kind)(from)}`
                  : `i${text(from)}`,
            isChanged(lab, kind) || kind === "frame"
                ? code(kind, value, inFrame)
                : unchanged,
        ];
    };
    return [
        marker,
        tabs.indexOf(lab.tab),
        text(lab.seed),
        places
            .map(({ element, kind }) => ref(kind)(lab.library[element][kind]))
            .join(""),
        inFrame(lab.edgeOn),
        ...kinds.flatMap(draft),
        ...kinds.map((kind) => lab.presets[kind].length),
        ...kinds.flatMap((kind) =>
            lab.presets[kind].flatMap(({ name, value }) => [
                text(name),
                code(kind, value, inFrame),
            ]),
        ),
        // Optional trailing parts keep the preset positions in existing links.
        ...texturePlaces.flatMap(({ element }, i) => {
            const values = lab.library[element].adjustments;
            return values ? [i.toString(36) + packAdjustments(values)] : [];
        }),
    ].join("-");
}

/** Read the lab from a link or its code, or return nothing if it holds none. */
export function fromLink(link: string): Lab | undefined {
    const [mark, ...rest] = link.trim().replace(/^.*#/, "").split("-");
    if (!rest.every((part) => /^[a-zA-Z0-9]*$/.test(part))) return undefined;
    if (mark === "lab1") return fromFirstLink(rest);
    if (mark !== marker || rest.length < 13) return undefined;
    const [tab, seed, library, edgeOn] = rest;
    const drafts = rest.slice(4, 10);
    const counts = rest.slice(10, 13).map(Number);

    let at = 13;
    const pairs = counts.map((count) => {
        const found: { name: string; part: string }[] = [];
        for (let i = 0; i < count && at + 1 < rest.length; i++, at += 2)
            found.push({
                name: readText(rest[at]).slice(0, longestName),
                part: rest[at + 1],
            });
        return found;
    });
    // Older labs could save these names. Rename before resolving references
    // so the editor, library and frame fills all keep the user's texture.
    const textures = pairs[kinds.indexOf("texture")];
    for (const saved of textures) {
        const key = saved.name.trim().toLowerCase().replaceAll(" ", "-");
        if (!Object.hasOwn(appTextures, key)) continue;
        let suffix = 2;
        const taken = new Set(textures.map(({ name }) => name.toLowerCase()));
        while (taken.has(saved.name.toLowerCase() + " " + suffix)) suffix++;
        saved.name += " " + suffix;
    }
    const read = (kind: Kind) => (part: string) => {
        const number = parseInt(part, 36);
        return (
            (number >= firstSaved
                ? pairs[kinds.indexOf(kind)][number - firstSaved]?.name
                : Object.keys(supplied[kind])[number - 1]) ?? none
        );
    };
    const inFrame = read("texture");

    let lab: Lab = {
        ...newLab,
        tab: tabs[Number(tab)] ?? "textures",
        seed: readText(seed),
        edgeOn: inFrame(edgeOn),
        library: places.reduce(
            (all, { element, kind }, i) =>
                put(
                    all,
                    element,
                    kind,
                    read(kind)(library.slice(i * 2, i * 2 + 2)),
                ),
            emptyLibrary,
        ),
    };
    kinds.forEach((kind, i) => {
        for (const { name, part } of pairs[i])
            if (name.trim() && !nameProblem(lab, kind, name))
                lab = {
                    ...lab,
                    presets: {
                        ...lab.presets,
                        [kind]: store<unknown>(
                            lab.presets[kind],
                            name,
                            decode(kind, part, inFrame),
                        ),
                    },
                };
    });
    kinds.forEach((kind, i) => {
        const [origin, value] = drafts.slice(i * 2, i * 2 + 2);
        const from =
            origin[0] === "r"
                ? read(kind)(origin.slice(1))
                : origin[0] === "i"
                  ? readText(origin.slice(1))
                  : scratch;
        lab = open(lab, kind, from === none ? first[kind] : from);
        if (value !== unchanged)
            lab = edit(lab, kind, decode(kind, value, inFrame));
    });
    lab = clean(lab);
    for (const part of rest.slice(at)) {
        const place = texturePlaces[parseInt(part[0], 36)];
        if (place)
            lab = adjust(lab, place.element, unpackAdjustments(part.slice(1)));
    }
    return lab;
}

/**
 * Read a link from before edges had presets of their own. A texture that had
 * edges becomes a texture preset and an edge preset with the same name.
 */
function fromFirstLink(rest: string[]): Lab | undefined {
    if (rest.length < 11) return undefined;
    const [tab, seed, header, body, button, textureFrom, textureNow] = rest;
    const [frameFrom, frameNow, fill, count] = rest.slice(7);
    const saved = rest.slice(11);
    const split = Number(count) * 2;
    const edges = new Map<string, Ref>([
        ["torn-paper", "torn"],
        ["burnt-parchment", "burnt"],
        ["damaged-plate", "chipped"],
    ]);
    const textureName = (name: string) =>
        name === "torn-paper" ? "paper" : name;
    const add = <K extends Kind>(kind: K, name: string, value: Values[K]) => {
        const free = nameProblem(lab, kind, name)
            ? freeName(lab, kind, name)
            : name;
        lab = {
            ...lab,
            presets: {
                ...lab.presets,
                [kind]: store<unknown>(lab.presets[kind], free, value),
            },
        };
        return free;
    };
    const frame = (part: string, ref: string): FrameValue => ({
        texture: textureName(readText(ref)),
        recipe: unpackFrame(part.slice(1)),
    });
    const parse = (part: string) => ({
        surface: surfaces[Number(part[0])] ?? "page",
        recipe: unpackTexture(part.slice(1)),
    });

    let lab: Lab = { ...newLab, seed: readText(seed), edgeOn: "paper" };
    for (let i = 0; i + 1 < Math.min(split, saved.length); i += 2) {
        const name = readText(saved[i]).slice(0, longestName);
        const { surface, recipe } = parse(saved[i + 1]);
        add("texture", name, texture(surface, recipe));
        if (isShaped(recipe))
            edges.set(name, add("edge", name, edgeOf(recipe)));
    }
    for (let i = split; i + 2 < saved.length; i += 3)
        add(
            "frame",
            readText(saved[i]).slice(0, longestName),
            frame(saved[i + 1], saved[i + 2]),
        );
    let library = newLab.library;
    for (const [element, part] of [
        ["header", header],
        ["body", body],
        ["primary", button],
    ] as const) {
        const ref = readText(part);
        library = put(library, element, "texture", textureName(ref));
        library = put(library, element, "edge", edges.get(ref) ?? none);
    }
    lab = { ...lab, library, tab: tab === "1" ? "frames" : "textures" };

    const now = parse(textureNow);
    lab = open(lab, "texture", textureName(readText(textureFrom)));
    lab = edit(lab, "texture", texture(now.surface, now.recipe));
    if (isShaped(now.recipe)) {
        lab = open(lab, "edge", edges.get(readText(textureFrom)) ?? scratch);
        lab = edit(lab, "edge", edgeOf(now.recipe));
    }
    lab = open(lab, "frame", readText(frameFrom));
    lab = edit(lab, "frame", frame(frameNow, fill));
    return clean(lab);
}
