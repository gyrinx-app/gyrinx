import { createContext, useContext, type ComponentProps } from "react";
import {
    type TElement,
    type Descendant,
    type SlateEditor,
    ElementApi,
    PathApi,
    RangeApi,
} from "platejs";
import { createPlatePlugin, type PlateElementProps } from "platejs/react";
import {
    BasicMarksPlugin,
    HeadingPlugin,
    BlockquotePlugin,
} from "@platejs/basic-nodes/react";
import { type Answer, AnswerContent } from "./Answer";
import { Button, Icon } from "../../ui";
import { highlightColour, mobileClass } from "./appearance";

export function emptyContent(node: Descendant): boolean {
    return ElementApi.isElement(node)
        ? node.type !== "inlineImage" && node.children.every(emptyContent)
        : node.text === "";
}

export function hasPageContent(node: Descendant): boolean {
    if (!ElementApi.isElement(node)) return Boolean(node.text.trim());
    return (
        node.type === "img" ||
        node.type === "inlineImage" ||
        node.type in features ||
        node.children.some(hasPageContent)
    );
}

export function crossesInline(editor: SlateEditor) {
    return editor.api.some({
        match: (node) =>
            ElementApi.isElement(node) && editor.api.isInline(node),
    });
}

export type Block = TElement & {
    label?: string;
    eyebrow?: string;
    colour?: string;
    icon?: string;
    detail?: Answer;
    items?: [string, Answer][];
    recipient?: string;
    action?: string;
    href?: string;
    src?: string;
    alt?: string;
    caption?: string;
    heading?: "h1" | "h2" | "h3" | "h4" | "h5" | "h6";
    captionBreak?: boolean;
    dir?: string;
    width?: string;
    mobileWidth?: string;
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
export const aliases: Record<string, string[]> = {
    carousel: ["scroll"],
};

export const blockLabels: Record<string, string> = {
    ...choices,
    group: "Group",
};

const icons: Record<string, ComponentProps<typeof Icon>["name"]> = {
    note: "info",
    expand: "chevron-down",
    example: "book-open",
    carousel: "gallery-horizontal",
    links: "layers",
    download: "arrow-down",
    email: "external-link",
    faq: "circle-question-mark",
    dice: "dices",
    protected: "pin",
    group: "layers",
    img: "image",
    ul: "menu",
};
const glyphs: Record<string, string> = {
    p: "¶",
    blockquote: "❝",
    hr: "—",
    ol: "1.",
};

export function BlockIcon({ kind }: { kind: string }) {
    const icon = icons[kind];
    return icon ? <Icon name={icon} /> : (glyphs[kind] ?? kind.toUpperCase());
}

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
            } else if (ElementApi.isElement(child) && child.type === "p") {
                if (write && child.listRun) result.push(...child.children);
                else result.push(child);
                line = undefined;
            } else if (!write) {
                if (!line) {
                    line = { type: "p", listRun: true, children: [] };
                    result.push(line);
                }
                line.children.push(child);
            } else result.push(child);
        }
        return { ...row, children: result };
    });
}
export function hasParagraphs(node: Block) {
    const first = node.children[0];
    return (
        ElementApi.isElement(first) && (first.type === "p" || list(first.type))
    );
}

export function translateLists(blocks: Block[], write = false): Block[] {
    return blocks.map((node) => {
        if (list(node.type))
            return { ...node, children: listChildren(node.children, write) };
        if (node.type === "group")
            return {
                ...node,
                children: translateLists(node.children as Block[], write),
            };
        if (!Object.hasOwn(features, node.type)) return node;
        if (!hasParagraphs(node))
            return write
                ? node
                : {
                      ...node,
                      children: [{ type: "p", children: node.children }],
                  };
        const body = translateLists(node.children as Block[], write);
        return {
            ...node,
            children:
                write && body.length === 1 && body[0].type === "p"
                    ? body[0].children
                    : body,
        };
    });
}

export const EditBlock = createContext<(node: Block) => void>(() => {});

// Render the same semantic structure as the server. The body stays editable,
// while destinations are inert until the author opens the preview.
function Feature({ attributes, children, element }: PlateElementProps) {
    const edit = useContext(EditBlock);
    const node = element as Block;
    const body = hasParagraphs(node) ? children : <p>{children}</p>;
    const control = (
        <span className="fp-feature-edit">
            <Button
                variant="ghost"
                size="sm"
                aria-label={"Edit " + node.label}
                onMouseDown={(event) => event.preventDefault()}
                onClick={(event) => {
                    event.preventDefault();
                    edit(node);
                }}
            >
                <Icon name="pencil" />
            </Button>
        </span>
    );
    if (node.type === "faq") {
        return (
            <details {...attributes} open>
                <summary contentEditable={false}>
                    {node.label}
                    {control}
                </summary>
                {body}
            </details>
        );
    }
    if (node.type === "dice") {
        return (
            <aside {...attributes} className="dice-roll">
                <strong contentEditable={false}>
                    {node.label}
                    {control}
                </strong>
                {body}
            </aside>
        );
    }
    const tone = colours.includes(node.colour ?? "") ? node.colour : "ink";
    const icon =
        node.icon && Object.hasOwn(symbols, node.icon) ? node.icon : "Info";
    const classes = `feature hue-${tone} icon-${icon}`;
    return (
        <aside {...attributes} className={classes}>
            <header contentEditable={false}>
                {node.eyebrow && <small>{node.eyebrow}</small>}
                <strong>{node.label}</strong>
                {control}
            </header>
            {hasParagraphs(node) &&
            (node.children.length > 1 || node.children[0].type !== "p") ? (
                <div>{body}</div>
            ) : (
                body
            )}
            {(node.type === "expand" || node.type === "example") && (
                <details contentEditable={false}>
                    <summary>
                        {node.type === "expand"
                            ? "More information"
                            : "Show worked example"}
                    </summary>
                    <AnswerContent value={node.detail ?? ""} />
                </details>
            )}
            {node.type === "carousel" && (
                <ol className="slides" contentEditable={false}>
                    {node.items?.map(([title, value], i) => (
                        <li key={i}>
                            <strong>{title}</strong>
                            <AnswerContent value={value} />
                        </li>
                    ))}
                </ol>
            )}
            {node.type === "links" && (
                <ul contentEditable={false}>
                    {node.items?.map(([title, value], i) => (
                        <li key={i}>
                            <a
                                title={
                                    typeof value === "string"
                                        ? value
                                        : undefined
                                }
                            >
                                {title}
                            </a>
                        </li>
                    ))}
                </ul>
            )}
            {(node.type === "download" || node.type === "email") && (
                <a
                    className="action"
                    contentEditable={false}
                    title={node.href || node.recipient}
                >
                    {node.action}
                </a>
            )}
        </aside>
    );
}

function Fixed({ attributes, children, element }: PlateElementProps) {
    const edit = useContext(EditBlock);
    const node = element as Block;
    const Wrapper = node.heading ?? (node.wrapped ? "p" : "div");
    return (
        <div {...attributes}>
            <div contentEditable={false}>
                {node.type === "img" ? (
                    <div className="fp-media">
                        <Wrapper dir={node.dir}>
                            <img
                                src={node.src}
                                alt={node.alt || ""}
                                className={mobileClass(node.mobileWidth)}
                                width={node.width}
                                height={node.height}
                            />
                            {node.caption && node.captionBreak && <br />}
                            {node.caption}
                        </Wrapper>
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
                    <div className="fp-protected">
                        <strong>Protected section</strong> {node.reason} See
                        this section in preview.
                    </div>
                )}
            </div>
            {children}
        </div>
    );
}

export function currentListItem(editor: SlateEditor) {
    if (!editor.selection) return;
    // A range across items has the list as its common ancestor.
    return editor.api.above({
        at: RangeApi.start(editor.selection),
        match: (node) => ElementApi.isElement(node) && node.type === "li",
    });
}

// Slate merges the right block's text into its neighbour and discards the
// other fields. Guard the transform itself, including mobile deletion.
const blockBoundaries = createPlatePlugin({
    key: "flatpageBoundaries",
}).overrideEditor(
    ({ editor, tf: { deleteBackward, deleteForward, insertBreak } }) => {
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
                insertBreak() {
                    const entry = currentListItem(editor);
                    if (!entry) return insertBreak();
                    const [item, path] = entry;
                    if (
                        editor.api.isExpanded() ||
                        !item.children.every(emptyContent)
                    ) {
                        // splitNodes deletes the selection first. Split the whole
                        // item so its text runs stay separate after saving.
                        editor.tf.withNewBatch(() =>
                            editor.tf.splitNodes({
                                match: (node) =>
                                    ElementApi.isElement(node) &&
                                    node.type === "li",
                                always: true,
                            }),
                        );
                        return;
                    }
                    const listPath = PathApi.parent(path);
                    const parent = editor.api.node(listPath)?.[0];
                    if (!ElementApi.isElement(parent) || !list(parent.type))
                        return insertBreak();
                    const last = parent.children.length === 1;
                    editor.tf.withNewBatch(() =>
                        editor.tf.withoutNormalizing(() => {
                            editor.tf.removeNodes({
                                at: last ? listPath : path,
                            });
                            editor.tf.insertNodes(
                                { type: "p", children: [{ text: "" }] },
                                {
                                    at: last
                                        ? listPath
                                        : PathApi.next(listPath),
                                    select: true,
                                },
                            );
                        }),
                    );
                },
                deleteBackward(unit) {
                    if (!wouldMerge(-1)) deleteBackward(unit);
                },
                deleteForward(unit) {
                    if (!wouldMerge(1)) deleteForward(unit);
                },
            },
        };
    },
);

function InlineImage({ attributes, children, element }: PlateElementProps) {
    const edit = useContext(EditBlock);
    const node = element as Block;
    return (
        <span {...attributes}>
            <span contentEditable={false}>
                <img
                    src={node.src}
                    alt={node.alt || ""}
                    className={mobileClass(node.mobileWidth)}
                    width={node.width}
                    height={node.height}
                />
                <Button variant="subtle" size="sm" onClick={() => edit(node)}>
                    Edit image
                </Button>
            </span>
            {children}
        </span>
    );
}

export const plugins = [
    createPlatePlugin({
        key: "inlineImage",
        node: {
            isElement: true,
            isInline: true,
            isVoid: true,
            component: InlineImage,
        },
    }),
    createPlatePlugin({
        key: "group",
        node: {
            isElement: true,
            component: ({ attributes, children }) => (
                <div {...attributes}>{children}</div>
            ),
        },
    }),
    createPlatePlugin({
        key: "size",
        node: {
            isLeaf: true,
            component: ({ attributes, children, leaf }) => (
                <span {...attributes} data-import-size={String(leaf.size)}>
                    {children}
                </span>
            ),
        },
    }),
    blockBoundaries,
    BasicMarksPlugin,
    HeadingPlugin,
    BlockquotePlugin,
    createPlatePlugin({
        key: "highlight",
        node: {
            isLeaf: true,
            component: ({ attributes, children, leaf }) => {
                const colour = highlightColour(leaf.highlight);
                const tone =
                    colour && colour !== "yellow" ? "highlight-" + colour : "";
                return (
                    <mark
                        {...attributes}
                        className={[attributes.className, tone]
                            .filter(Boolean)
                            .join(" ")}
                    >
                        {children}
                    </mark>
                );
            },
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
                component: ({ attributes, children, element }) => (
                    <Tag
                        {...attributes}
                        data-import-format={
                            element.format ? String(element.format) : undefined
                        }
                    >
                        {children}
                    </Tag>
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
