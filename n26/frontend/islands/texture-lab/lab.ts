import {
    frames,
    inventFrame,
    plain,
    plainFrame,
    recipes,
    type FrameName,
    type FrameRecipe,
    type Recipe,
    type RecipeName,
} from "../../pixel-texture";
import {
    frameNames,
    packFrame,
    packTexture,
    recipeNames,
    surfaces,
    unpackFrame,
    unpackTexture,
    type Surface,
} from "./settings";

export const tabs = ["textures", "frames"] as const;
export type Tab = (typeof tabs)[number];
export const parts = ["header", "body", "button"] as const;
export type Part = (typeof parts)[number];

/** Names a texture: one supplied here, a saved preset, `none` or `unsaved`. */
export type TextureRef = string;
export const none = "none";
/** The texture or frame being made from scratch, before it has a name. */
export const unsaved = "";

export type TextureValue = { surface: Surface; recipe: Recipe };
export type FrameValue = { texture: TextureRef; recipe: FrameRecipe };
export type Preset<T> = { name: string; value: T };
/** What an editor shows: a preset's name and its value with any changes. */
export type Draft<T> = { from: string; value: T };

/** Everything the lab shows. A link holds all of it. */
export type Lab = {
    tab: Tab;
    seed: string;
    textures: Preset<TextureValue>[];
    frames: Preset<FrameValue>[];
    texture: Draft<TextureValue>;
    frame: Draft<FrameValue>;
    parts: Record<Part, TextureRef>;
};

const surfaceFor: Partial<Record<RecipeName, Surface>> = {
    "damaged-plate": "steel",
    rust: "steel",
    "hazard-stripes": "page",
    grime: "page",
};
const supplied = Object.fromEntries(
    recipeNames.map((name) => [
        name,
        { surface: surfaceFor[name] ?? "paper", recipe: recipes[name] },
    ]),
) as Record<string, TextureValue>;
const scratch: TextureValue = { surface: "page", recipe: plain };

export const newLab: Lab = {
    tab: "textures",
    seed: "Wren",
    textures: [],
    frames: [],
    texture: { from: "grime", value: supplied.grime },
    frame: {
        from: "hatch",
        value: { texture: "grime", recipe: frames.hatch },
    },
    parts: { header: "hazard-stripes", body: "grime", button: "grime" },
};

const find = <T>(list: Preset<T>[], name: string) =>
    list.find((preset) => preset.name === name)?.value;

/** The texture as last saved, without changes still being made to it. */
export const savedTexture = (lab: Lab, ref: TextureRef) =>
    ref === unsaved
        ? scratch
        : (find(lab.textures, ref) ??
          (Object.hasOwn(supplied, ref) ? supplied[ref] : undefined));

/** The texture to draw. Changes being made to it show wherever it is used. */
export const textureFor = (
    lab: Lab,
    ref: TextureRef,
): TextureValue | undefined =>
    lab.texture.from === ref
        ? lab.texture.value
        : ref === unsaved
          ? undefined
          : savedTexture(lab, ref);

/** A frame as last saved. Supplied and invented frames keep the texture in use. */
export function savedFrame(lab: Lab, from: string): FrameValue {
    const { texture } = lab.frame.value;
    if (from === unsaved) return { texture, recipe: plainFrame };
    return (
        find(lab.frames, from) ?? {
            texture,
            recipe: Object.hasOwn(frames, from)
                ? frames[from as FrameName]
                : invent(from),
        }
    );
}
/** An invented frame, with its amounts rounded the way a link holds them. */
export const invent = (text: string) =>
    unpackFrame(packFrame(inventFrame(text)));

const textureCode = ({ surface, recipe }: TextureValue) =>
    surfaces.indexOf(surface) + packTexture(recipe);
const frameCode = ({ recipe }: FrameValue) => `f${packFrame(recipe)}`;

export const textureChanged = (lab: Lab) => {
    const saved = savedTexture(lab, lab.texture.from);
    return !saved || textureCode(saved) !== textureCode(lab.texture.value);
};
export const frameChanged = (lab: Lab) => {
    const saved = savedFrame(lab, lab.frame.from);
    return (
        saved.texture !== lab.frame.value.texture ||
        frameCode(saved) !== frameCode(lab.frame.value)
    );
};

/** Point every use of one texture at another. */
function repoint(lab: Lab, from: TextureRef, to: TextureRef): Lab {
    const swap = (ref: TextureRef) => (ref === from ? to : ref);
    return {
        ...lab,
        parts: {
            header: swap(lab.parts.header),
            body: swap(lab.parts.body),
            button: swap(lab.parts.button),
        },
        frame: {
            ...lab.frame,
            value: {
                ...lab.frame.value,
                texture: swap(lab.frame.value.texture),
            },
        },
        frames: lab.frames.map(({ name, value }) => ({
            name,
            value: { ...value, texture: swap(value.texture) },
        })),
    };
}

export function openTexture(lab: Lab, from: string): Lab {
    const next =
        lab.texture.from === unsaved ? repoint(lab, unsaved, none) : lab;
    return {
        ...next,
        texture: { from, value: savedTexture(next, from) ?? scratch },
    };
}
export const openFrame = (lab: Lab, from: string): Lab => ({
    ...lab,
    frame: { from, value: savedFrame(lab, from) },
});

const put = <T>(list: Preset<T>[], name: string, value: T): Preset<T>[] =>
    list.some((preset) => preset.name === name)
        ? list.map((preset) =>
              preset.name === name ? { name, value } : preset,
          )
        : [...list, { name, value }];

/** Save the texture under a name. Whatever showed it goes on showing it. */
export function saveTexture(lab: Lab, name: string): Lab {
    const { from, value } = lab.texture;
    return {
        ...(textureChanged(lab) || from === unsaved
            ? repoint(lab, from, name)
            : lab),
        textures: put(lab.textures, name, value),
        texture: { from: name, value },
    };
}
export const saveFrame = (lab: Lab, name: string): Lab => ({
    ...lab,
    frames: put(lab.frames, name, lab.frame.value),
    frame: { from: name, value: lab.frame.value },
});
export function deleteTexture(lab: Lab, name: string): Lab {
    const next = repoint(lab, name, none);
    return openTexture(
        {
            ...next,
            textures: lab.textures.filter((preset) => preset.name !== name),
        },
        "grime",
    );
}
export const deleteFrame = (lab: Lab, name: string): Lab =>
    openFrame(
        { ...lab, frames: lab.frames.filter((preset) => preset.name !== name) },
        "hatch",
    );

export const longestName = 40;
const reserved = new Set<string>([none, ...recipeNames, ...frameNames]);

/** Say why a new preset cannot have this name, or return nothing. */
export function nameProblem(list: Preset<unknown>[], name: string) {
    const key = name.trim().toLowerCase();
    const taken =
        reserved.has(key.replaceAll(" ", "-")) ||
        list.some((preset) => preset.name.toLowerCase() === key);
    return taken ? "That name is taken. Choose another." : "";
}

function freeName(list: Preset<unknown>[], name: string): string {
    let number = 2;
    while (nameProblem(list, `${name} ${number}`)) number++;
    return `${name} ${number}`;
}

/**
 * Add the presets in `other` that `lab` lacks. Where both use a name for
 * different settings, `lab` keeps its own. The other is added under a new name,
 * or replaces it when `newest` is set.
 */
export function mergePresets(lab: Lab, other: Lab, newest = false): Lab {
    const renamed = new Map<string, string>();
    let { textures, frames: made } = lab;
    for (const { name, value } of other.textures) {
        const mine = find(textures, name);
        if (mine && textureCode(mine) === textureCode(value)) continue;
        const free = mine && !newest ? freeName(textures, name) : name;
        if (free !== name) renamed.set(name, free);
        textures = put(textures, free, value);
    }
    for (const { name, value: theirs } of other.frames) {
        const value = {
            ...theirs,
            texture: renamed.get(theirs.texture) ?? theirs.texture,
        };
        const mine = find(made, name);
        if (
            mine &&
            mine.texture === value.texture &&
            frameCode(mine) === frameCode(value)
        )
            continue;
        made = put(made, mine && !newest ? freeName(made, name) : name, value);
    }
    return textures === lab.textures && made === lab.frames
        ? lab
        : { ...lab, textures, frames: made };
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
const readText = (code: string) =>
    new TextDecoder().decode(
        Uint8Array.from(code.match(/z[0-9a-f]{2}|./g) ?? [], (part) =>
            part.length === 3
                ? parseInt(part.slice(1), 16)
                : part.charCodeAt(0),
        ),
    );

const marker = "lab1";

export function toLink(lab: Lab): string {
    return [
        marker,
        tabs.indexOf(lab.tab),
        text(lab.seed),
        ...parts.map((part) => text(lab.parts[part])),
        text(lab.texture.from),
        textureCode(lab.texture.value),
        text(lab.frame.from),
        frameCode(lab.frame.value),
        text(lab.frame.value.texture),
        lab.textures.length,
        ...lab.textures.flatMap(({ name, value }) => [
            text(name),
            textureCode(value),
        ]),
        ...lab.frames.flatMap(({ name, value }) => [
            text(name),
            frameCode(value),
            text(value.texture),
        ]),
    ].join("-");
}

/** Read the lab from a link or its code, or return nothing if it holds none. */
export function fromLink(link: string): Lab | undefined {
    const code = link.trim().replace(/^.*#/, "");
    const [first, tab, seed, header, body, button, ...rest] = code.split("-");
    if (first !== marker || rest.length < 6 || !/^[a-zA-Z0-9-]+$/.test(code))
        return undefined;
    const texture = (part: string): TextureValue => ({
        surface: surfaces[Number(part[0])] ?? "page",
        recipe: unpackTexture(part.slice(1)),
    });
    const frame = (part: string, fill: string): FrameValue => ({
        texture: readText(fill),
        recipe: unpackFrame(part.slice(1)),
    });
    const [textureFrom, textureNow, frameFrom, frameNow, fill, count] = rest;
    const saved = rest.slice(6);
    const split = Number(count) * 2;
    const textures: Lab["textures"] = [];
    const made: Lab["frames"] = [];
    const usable = (list: Preset<unknown>[], name: string) =>
        name.trim() && !nameProblem(list, name);
    for (let i = 0; i + 1 < Math.min(split, saved.length); i += 2) {
        const name = readText(saved[i]).slice(0, longestName);
        if (usable(textures, name))
            textures.push({ name, value: texture(saved[i + 1]) });
    }
    for (let i = split; i + 2 < saved.length; i += 3) {
        const name = readText(saved[i]).slice(0, longestName);
        if (usable(made, name))
            made.push({ name, value: frame(saved[i + 1], saved[i + 2]) });
    }
    return {
        tab: tabs[Number(tab)] ?? "textures",
        seed: readText(seed),
        parts: {
            header: readText(header),
            body: readText(body),
            button: readText(button),
        },
        texture: { from: readText(textureFrom), value: texture(textureNow) },
        frame: { from: readText(frameFrom), value: frame(frameNow, fill) },
        textures,
        frames: made,
    };
}
