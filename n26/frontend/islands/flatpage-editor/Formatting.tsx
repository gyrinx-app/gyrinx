import { Fragment, useState } from "react";
import { ElementApi, type Path, type TRange } from "platejs";
import type { PlateEditor } from "platejs/react";
import {
    Button,
    ColorSwatch,
    Icon,
    MenuAction,
    MenuButton,
    MenuSeparator,
} from "../../ui";
import { highlightColour, highlightColours } from "./appearance";
import { type Block, crossesInline } from "./blocks";

const marks: Record<string, [string, string]> = {
    bold: ["Bold", "B"],
    italic: ["Italic", "I"],
    underline: ["Underline", "U"],
    strikethrough: ["Strikethrough", "S"],
    code: ["Code", "<>"],
    highlight: ["Highlight", "H"],
    subscript: ["Subscript", "x₂"],
    superscript: ["Superscript", "x²"],
};

export type LinkSelection = { link: TRange; path?: Path; node: Block };

export function selectedLink(editor: PlateEditor): LinkSelection | string {
    const link = editor.selection;
    if (
        !link ||
        link.anchor.path.slice(0, -1).join() !==
            link.focus.path.slice(0, -1).join()
    ) {
        return "Select text within a single paragraph to create a link.";
    }
    const entry = editor.api.above({
        match: (node) => ElementApi.isElement(node) && node.type === "a",
    });
    if (!entry && crossesInline(editor))
        return "Select text without links or images to create a link.";
    return {
        link,
        path: entry?.[1],
        node: (entry?.[0] as Block | undefined) ?? { type: "a", children: [] },
    };
}

export function applyLink(
    editor: PlateEditor,
    { link, path }: LinkSelection,
    href: string,
) {
    const { tf, api } = editor;
    tf.select(link);
    if (path) tf.setNodes({ href }, { at: path });
    else if (api.isExpanded())
        tf.wrapNodes({ type: "a", href, children: [] }, { split: true });
    else tf.insertNodes({ type: "a", href, children: [{ text: href }] });
    tf.collapse({ edge: "end" });
}

export function Formatting({
    editor,
    active,
    refresh,
    link,
    compact = false,
}: {
    editor: PlateEditor;
    active: Record<string, unknown>;
    refresh: () => void;
    link: () => void;
    compact?: boolean;
}) {
    const { tf } = editor;
    const [lastColour, remember] = useState("yellow");
    const current = highlightColour(active.highlight);
    const swatch = current ?? lastColour;
    function highlight(colour?: string) {
        if (colour) {
            remember(colour);
            tf.addMark("highlight", colour === "yellow" ? true : colour);
        } else tf.removeMark("highlight");
        refresh();
        tf.focus();
    }

    return (
        <>
            {Object.entries(marks).map(([name, [label, glyph]]) => {
                if (
                    compact &&
                    [
                        "code",
                        "subscript",
                        "superscript",
                        "strikethrough",
                    ].includes(name)
                )
                    return null;
                return (
                    <Fragment key={name}>
                        <Button
                            variant={active[name] ? "tint" : "ghost"}
                            size="sm"
                            compact
                            aria-label={label}
                            title={label}
                            aria-pressed={!!active[name]}
                            data-mark={name}
                            onMouseDown={(event) => event.preventDefault()}
                            onClick={() => {
                                if (name === "highlight")
                                    return highlight(
                                        current ? undefined : swatch,
                                    );
                                tf.toggleMark(name);
                                refresh();
                                tf.focus();
                            }}
                        >
                            {name === "highlight" ? (
                                <span
                                    className="fp-highlight"
                                    style={{
                                        textDecorationColor:
                                            "var(--color-" + swatch + "-400)",
                                    }}
                                >
                                    H
                                </span>
                            ) : (
                                glyph
                            )}
                        </Button>
                        {name === "highlight" && (
                            <MenuButton
                                label="Highlight colour"
                                title="Highlight colour"
                                size="sm"
                                variant="ghost"
                                align="end"
                                minWidth="11rem"
                                compactItems
                                trigger={<Icon name="chevron-down" />}
                            >
                                {highlightColours.map((colour) => (
                                    <MenuAction
                                        key={colour}
                                        checked={current === colour}
                                        onClick={() => highlight(colour)}
                                    >
                                        <ColorSwatch
                                            color={
                                                "var(--color-" +
                                                colour +
                                                "-200)"
                                            }
                                        />
                                        {colour[0].toUpperCase() +
                                            colour.slice(1)}
                                    </MenuAction>
                                ))}
                                <MenuSeparator />
                                <MenuAction
                                    disabled={!current}
                                    onClick={() => highlight()}
                                >
                                    Remove highlight
                                </MenuAction>
                            </MenuButton>
                        )}
                    </Fragment>
                );
            })}
            <Button
                variant="ghost"
                size="sm"
                onMouseDown={(event) => event.preventDefault()}
                onClick={link}
            >
                Link
            </Button>
            <Button
                variant="ghost"
                size="sm"
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => {
                    tf.unwrapNodes({
                        match: (node) =>
                            ElementApi.isElement(node) && node.type === "a",
                    });
                    tf.focus();
                }}
            >
                Unlink
            </Button>
        </>
    );
}
