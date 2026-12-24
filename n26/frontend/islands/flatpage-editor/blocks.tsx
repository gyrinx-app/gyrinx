import { createContext, useContext, type ComponentProps } from "react";
import { type TElement, type Descendant, ElementApi } from "platejs";
import { createPlatePlugin, type PlateElementProps } from "platejs/react";
import {
    BasicMarksPlugin,
    HeadingPlugin,
    BlockquotePlugin,
} from "@platejs/basic-nodes/react";
import { Button, Icon } from "../../ui";

export type Block = TElement & {
    label?: string;
    eyebrow?: string;
    colour?: string;
    icon?: string;
    stripe?: boolean;
    glow?: boolean;
    detail?: string;
    items?: [string, string][];
    recipient?: string;
    action?: string;
    href?: string;
    src?: string;
    alt?: string;
    width?: string;
    height?: string;
    reason?: string;
};

export const features: Record<string, string> = {
    note: "Information",
    expand: "Expanding information",
    example: "Expandable example",
    carousel: "FAQ carousel",
    links: "Related links",
    download: "Download",
    email: "Email",
    dice: "Dice roll",
    faq: "Question",
};
export const prose: Record<string, string> = {
    p: "Paragraph",
    h1: "Heading 1",
    h2: "Heading 2",
    h3: "Heading 3",
    h4: "Heading 4",
    h5: "Heading 5",
    h6: "Heading 6",
    blockquote: "Quote",
};
export const choices: Record<string, string> = {
    ...features,
    img: "Image",
    hr: "Divider",
    ul: "Bullet list",
    ol: "Numbered list",
    ...prose,
};
export const colours =
    "ink red orange amber yellow lime green emerald teal cyan sky blue indigo violet purple fuchsia pink rose".split(
        " ",
    );
export const symbols: Record<string, ComponentProps<typeof Icon>["name"]> = {
    Info: "info",
    Lightbulb: "sun",
    Alert: "triangle-alert",
    Book: "book-open",
    Questions: "circle-question-mark",
    Links: "layers",
    Download: "arrow-down",
    Mail: "external-link",
    Dice: "dices",
    Expand: "chevron-down",
};
export const list = (type: string) => type === "ul" || type === "ol";
export const editable = (type: string) => type === "img" || type in features;

// Slate requires all children of a block to be either inline or block nodes.
// Wrap each run of inline content so nested lists don't get dropped on edit.
function listChildren(children: Descendant[], write: boolean): Descendant[] {
    return children.map((row) => {
        if (!ElementApi.isElement(row)) return row;
        const result: Descendant[] = [];
        let line: TElement | undefined;
        for (const child of row.children) {
            if (ElementApi.isElement(child) && list(child.type)) {
                result.push({
                    ...child,
                    children: listChildren(child.children, write),
                });
                line = undefined;
            } else if (
                write &&
                ElementApi.isElement(child) &&
                child.type === "p"
            ) {
                result.push(...child.children);
            } else if (!write) {
                if (!line) {
                    line = { type: "p", children: [] };
                    result.push(line);
                }
                line.children.push(child);
            } else result.push(child);
        }
        return { ...row, children: result };
    });
}
export function translateLists(blocks: Block[], write = false): Block[] {
    return blocks.map((node) =>
        list(node.type)
            ? { ...node, children: listChildren(node.children, write) }
            : node,
    );
}

export const EditBlock = createContext<(node: Block) => void>(() => {});

function Feature({ attributes, children, element }: PlateElementProps) {
    const edit = useContext(EditBlock);
    const node = element as Block;
    const tone = colours.includes(node.colour ?? "") ? node.colour : "ink";
    return (
        <div
            {...attributes}
            className="fp-feature"
            data-striped={node.stripe}
            data-glow={node.glow}
            style={{
                borderColor: "var(--color-" + tone + "-500)",
                backgroundColor:
                    "color-mix(in srgb, var(--color-" +
                    tone +
                    "-500) 8%, transparent)",
            }}
        >
            <div contentEditable={false} className="fp-row">
                <Icon name={symbols[node.icon || "Info"] || "info"} />
                <div className="fp-grow">
                    {node.eyebrow && (
                        <div className="fp-meta">{node.eyebrow}</div>
                    )}
                    <strong>{node.label}</strong>
                </div>
                <Button
                    variant="ghost"
                    size="sm"
                    aria-label={"Edit " + node.label}
                    onClick={() => edit(node)}
                >
                    <Icon name="pencil" />
                </Button>
            </div>
            <div>{children}</div>
            <div contentEditable={false}>
                {node.detail && <div className="fp-detail">{node.detail}</div>}
                {node.items?.map(([title, value], i) => (
                    <div key={i} className="fp-detail">
                        <strong>{title}</strong> {value}
                    </div>
                ))}
                {node.action && (
                    <strong className="fp-link">{node.action} ↗</strong>
                )}
            </div>
        </div>
    );
}

function Fixed({ attributes, children, element }: PlateElementProps) {
    const edit = useContext(EditBlock);
    const node = element as Block;
    return (
        <div {...attributes}>
            <div contentEditable={false}>
                {node.type === "img" ? (
                    <div className="fp-media">
                        <img
                            src={node.src}
                            alt={node.alt || ""}
                            width={node.width}
                            height={node.height}
                        />
                        <Button
                            variant="subtle"
                            size="sm"
                            onClick={() => edit(node)}
                        >
                            Edit image
                        </Button>
                    </div>
                ) : node.type === "hr" ? (
                    <hr />
                ) : (
                    <div className="fp-feature">
                        <strong>Protected section</strong> {node.reason} See
                        this section in preview.
                    </div>
                )}
            </div>
            {children}
        </div>
    );
}

// Slate merges the right block's text into its neighbour and discards the
// other fields. Guard the transform itself, including mobile deletion.
const blockBoundaries = createPlatePlugin({
    key: "flatpageBoundaries",
}).overrideEditor(({ editor, tf: { deleteBackward, deleteForward } }) => {
    function wouldMerge(direction: -1 | 1) {
        const point = editor.selection?.anchor;
        if (!point || editor.api.isExpanded()) return false;
        const i = point.path[0];
        const boundary =
            direction === -1
                ? editor.api.isStart(point, [i])
                : editor.api.isEnd(point, [i]);
        if (!boundary) return false;
        return [editor.children[i], editor.children[i + direction]].some(
            (node) =>
                node && (editable(node.type) || node.type === "protected"),
        );
    }
    return {
        transforms: {
            deleteBackward(unit) {
                if (!wouldMerge(-1)) deleteBackward(unit);
            },
            deleteForward(unit) {
                if (!wouldMerge(1)) deleteForward(unit);
            },
        },
    };
});

export const plugins = [
    blockBoundaries,
    BasicMarksPlugin,
    HeadingPlugin,
    BlockquotePlugin,
    createPlatePlugin({
        key: "highlight",
        node: {
            isLeaf: true,
            component: ({ attributes, children }) => (
                <mark {...attributes}>{children}</mark>
            ),
        },
    }),
    createPlatePlugin({
        key: "a",
        node: {
            isElement: true,
            isInline: true,
            component: ({ attributes, children, element }) => (
                <span
                    {...attributes}
                    title={String(element.href)}
                    className="fp-link"
                >
                    {children}
                </span>
            ),
        },
    }),
    ...(["ul", "ol", "li"] as const).map((Tag) =>
        createPlatePlugin({
            key: Tag,
            node: {
                isElement: true,
                component: ({ attributes, children }) => (
                    <Tag {...attributes}>{children}</Tag>
                ),
            },
        }),
    ),
    ...Object.keys(features).map((key) =>
        createPlatePlugin({
            key,
            node: { isElement: true, component: Feature },
        }),
    ),
    ...["hr", "img", "protected"].map((key) =>
        createPlatePlugin({
            key,
            node: { isElement: true, isVoid: true, component: Fixed },
        }),
    ),
];
