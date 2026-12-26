import { useEffect, useRef, useState } from "react";
import {
    Button,
    Field,
    InlineGroup,
    Input,
    Stack,
    StatusText,
    Tabs,
    type Member,
} from "../../ui";
import { useCopy } from "./controls";
import { EdgeTab } from "./EdgeTab";
import { FrameTab } from "./FrameTab";
import { fromLink, mergePresets, toLink, type Lab, type Tab } from "./lab";
import { LibraryTab } from "./LibraryTab";
import { starterLab } from "./starter";
import { TextureTab } from "./TextureTab";

export type TextureLabProps = {
    fighters: Member[];
    /** The address to share, where the page cannot read its own. */
    address?: string;
};

/** Change the lab. With `undo`, say what was lost and offer it back. */
export type ChangeLab = (change: (lab: Lab) => Lab, undo?: string) => void;

const store = "n26-texture-lab";
function remembered(): Lab | undefined {
    try {
        return fromLink(localStorage.getItem(store) ?? "");
    } catch {
        return undefined;
    }
}
function remember(code: string) {
    try {
        localStorage.setItem(store, code);
    } catch {
        // The link still holds everything when the browser blocks storage.
    }
}

/** Start from the link, if there is one, and keep this browser's presets. */
function openLab(link = window.location.hash): Lab {
    const mine = remembered();
    const linked = fromLink(link);
    return linked && mine
        ? mergePresets(linked, mine)
        : (linked ?? mine ?? starterLab);
}

export function TextureLab({ fighters, address }: TextureLabProps) {
    const [lab, setLab] = useState(() => openLab());
    const [undo, setUndo] = useState<{ lost: string; lab: Lab }>();
    const { copy, message } = useCopy();
    const code = toLink(lab);
    const link = `${address ?? window.location.href.replace(/[?#].*$/, "")}#${code}`;
    const written = useRef("");

    const change: ChangeLab = (next, lost) => {
        setUndo(lost ? { lost, lab } : undefined);
        setLab(next);
    };

    useEffect(() => {
        // Browsers limit how often a page may rewrite its address.
        const timer = setTimeout(() => {
            remember(code);
            written.current = code;
            if (window.location.hash !== `#${code}`)
                window.location.replace(`#${code}`);
        }, 300);
        return () => clearTimeout(timer);
    }, [code]);

    useEffect(() => {
        const follow = () => {
            const { hash } = window.location;
            if (hash !== `#${written.current}` && fromLink(hash))
                setLab(openLab(hash));
        };
        // Another open tab may save a preset. Keep it, so neither loses work.
        const join = (event: StorageEvent) => {
            const other = event.key === store && fromLink(event.newValue ?? "");
            if (other) setLab((mine) => mergePresets(mine, other, true));
        };
        window.addEventListener("hashchange", follow);
        window.addEventListener("storage", join);
        return () => {
            window.removeEventListener("hashchange", follow);
            window.removeEventListener("storage", join);
        };
    }, []);

    const setSeed = (seed: string) => change((old) => ({ ...old, seed }));

    return (
        <Stack spacing="page">
            <div className="grid gap-6 lg:grid-cols-2">
                <Field
                    label="Seed"
                    htmlFor="texture-seed"
                    description="Every tab uses this seed. Enter any text, such as a fighter ID."
                >
                    <InlineGroup>
                        <Input
                            id="texture-seed"
                            className="w-64!"
                            value={lab.seed}
                            onChange={(event) => setSeed(event.target.value)}
                        />
                        <Button
                            onClick={() =>
                                setSeed(Math.random().toString(36).slice(2, 10))
                            }
                        >
                            New seed
                        </Button>
                    </InlineGroup>
                </Field>
                <Field
                    label="Shareable link"
                    htmlFor="texture-link"
                    description="Holds everything here, including your presets. To open a link, paste it over this one."
                >
                    <InlineGroup>
                        <Input
                            id="texture-link"
                            className="w-64!"
                            spellCheck={false}
                            value={link}
                            onFocus={(event) => event.target.select()}
                            onChange={(event) => {
                                const pasted = event.target.value;
                                if (fromLink(pasted))
                                    change(
                                        () => openLab(pasted),
                                        "You opened a link.",
                                    );
                            }}
                        />
                        <Button
                            variant="primary"
                            onClick={() => copy(link, "Link copied.")}
                        >
                            Copy link
                        </Button>
                    </InlineGroup>
                    {message}
                </Field>
            </div>
            {undo && (
                <InlineGroup>
                    <StatusText>{undo.lost}</StatusText>
                    <Button
                        size="xs"
                        onClick={() => {
                            setLab(undo.lab);
                            setUndo(undefined);
                        }}
                    >
                        Undo
                    </Button>
                </InlineGroup>
            )}
            <div>
                <Tabs
                    label="Texture lab sections"
                    value={lab.tab}
                    onChange={(id) =>
                        setLab((old) => ({ ...old, tab: id as Tab }))
                    }
                    tabs={[
                        {
                            id: "textures",
                            label: "Textures",
                            content: (
                                <div className="pt-4">
                                    <TextureTab
                                        {...{ lab, change, fighters }}
                                    />
                                </div>
                            ),
                        },
                        {
                            id: "edges",
                            label: "Edges",
                            content: (
                                <div className="pt-4">
                                    <EdgeTab {...{ lab, change, fighters }} />
                                </div>
                            ),
                        },
                        {
                            id: "frames",
                            label: "Frames and motifs",
                            content: (
                                <div className="pt-4">
                                    <FrameTab {...{ lab, change }} />
                                </div>
                            ),
                        },
                        {
                            id: "library",
                            label: "UI library",
                            content: (
                                <div className="pt-4">
                                    <LibraryTab
                                        {...{ lab, change, fighters }}
                                    />
                                </div>
                            ),
                        },
                    ]}
                />
            </div>
        </Stack>
    );
}
