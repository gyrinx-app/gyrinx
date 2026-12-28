import {
    useEffect,
    useLayoutEffect,
    useRef,
    useState,
    type KeyboardEvent,
} from "react";
import { Plate, PlateContent, usePlateEditor } from "platejs/react";
import { ElementApi, type Path, type TRange } from "platejs";
import {
    Alert,
    Button,
    ButtonLink,
    Dialog,
    Icon,
    Input,
    NativeSelect,
} from "../../ui";
import {
    type Block,
    blockLabels,
    crossesInline,
    emptyContent,
    EditBlock,
    editable,
    features,
    list,
    plugins,
    prose,
    translateLists,
} from "./blocks";
import { Picker, Settings } from "./Settings";
import { Outline } from "./Outline";
import { Grips } from "./Grips";
import type { EditorProps } from "./draftClient";
import { DraftHeader, DraftNotice } from "./DraftHeader";
import { DraftDialogs } from "./DraftDialogs";
import { usePageDraft } from "./usePageDraft";

export type { EditorProps } from "./draftClient";

type Options = {
    node: Block;
    at: number;
    replace: boolean;
    link?: TRange;
    path?: Path;
};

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
const blank = (): Block => ({ type: "p", children: [{ text: "" }] });
const noLink = (node: Block) =>
    node.type === "protected" || node.type === "hr" || node.type === "img";

export function FlatpageEditor(props: EditorProps) {
    const {
        title: initialTitle,
        blocks: initialBlocks,
        creating,
        url,
        csrfToken,
        endpoints,
    } = props;
    const [outline, toggle] = useState(false);
    const [title, setTitle] = useState(initialTitle);
    const [value, setValue] = useState(() => translateLists(initialBlocks));
    const [baseline] = useState(value);
    // Plate assigns node IDs. Keep the original block structure for title-only saves.
    const [initialValue] = useState(() => structuredClone(baseline));
    const editor = usePlateEditor({
        plugins,
        nodeId: true,
        value: initialValue,
    });
    const { tf, api } = editor;
    const [selected, select] = useState(0);
    const [active, highlight] = useState<Record<string, unknown>>({});

    const [picker, pick] = useState<{
        index: number;
        anchor: HTMLElement;
        fromEditor: boolean;
    }>();
    const [actions, open] = useState<number>();
    const [options, configure] = useState<Options>();
    const [mobile, resize] = useState(false);
    const draft = usePageDraft(
        props,
        { title, value },
        baseline,
        !!options || !!picker || actions !== undefined,
    );
    const { preview, source, pending, fail, locked } = draft;
    // A native dialog restores focus when it closes. Reveal the warning
    // afterwards so returning to a block far down the page cannot hide it.
    const showWarning =
        !options && (!!draft.interrupted || (!!draft.error && !draft.dialog));
    useEffect(() => {
        if (showWarning) window.scrollTo(0, 0);
    }, [showWarning]);
    const [floating, float] = useState<{ top: number; left: number }>();
    const root = useRef<HTMLDivElement>(null);
    const outlineButton = useRef<HTMLButtonElement>(null);
    const sidebar = useRef<HTMLElement>(null);
    useEffect(() => {
        if (!outline || preview) return;
        const panel = sidebar.current;
        const trigger = outlineButton.current;
        if (!panel || !trigger || !window.matchMedia) return;
        const mobile = window.matchMedia("(max-width: 60rem)");
        function size() {
            if (mobile.matches)
                panel?.querySelector("button")?.focus({ preventScroll: true });
        }
        size();
        mobile.addEventListener("change", size);
        return () => {
            mobile.removeEventListener("change", size);
            if (mobile.matches && panel.contains(document.activeElement))
                trigger.focus({ preventScroll: true });
        };
    }, [outline, preview]);
    const writeFocus = useRef<HTMLElement | null>(null);
    useLayoutEffect(() => {
        if (!preview && writeFocus.current?.isConnected)
            writeFocus.current.focus({ preventScroll: true });
    }, [preview]);
    const current = value[selected] || value[0];
    function blockElement(index: number) {
        return root.current?.querySelectorAll<HTMLElement>(
            ".fp-body > [data-slate-node='element']",
        )[index];
    }
    function focus(index: number) {
        select(index);
        tf.select(api.end([index])!);
        tf.focus();
        blockElement(index)?.scrollIntoView({ block: "nearest" });
    }
    function move(from: number, to: number) {
        if (to === from || to < 0 || to >= value.length) return;
        tf.moveNodes({ at: [from], to: [to] });
        focus(to);
    }
    function insert(node: Block, at: number, replace = false) {
        tf.withNewBatch(() =>
            tf.withoutNormalizing(() => {
                if (replace) tf.removeNodes({ at: [at] });
                tf.insertNodes(node, { at: [at] });
            }),
        );
        if (!locked) focus(at);
    }
    function openPicker(index: number, trigger?: HTMLElement) {
        const anchor = trigger ?? blockElement(index);
        if (anchor) pick({ index, anchor, fromEditor: !trigger });
    }
    function choose(type: string) {
        const index = picker?.index ?? selected;
        pick(undefined);
        const replace =
            value[index]?.type === "p" && emptyContent(value[index]);
        const at = replace ? index : index + 1;
        const node: Block = {
            type,
            children: list(type)
                ? [{ type: "li", children: [blank()] }]
                : [{ text: "" }],
        };
        if (["links", "carousel"].includes(type)) node.items = [["", ""]];
        if (editable(type)) configure({ node, at, replace });
        else insert(node, at, replace);
    }
    function edit(node: Block) {
        if (locked) return;
        if (node.type === "inlineImage") {
            const path = api.findPath(node);
            if (path)
                configure({
                    node: { ...node, type: "img" },
                    at: path[0],
                    path,
                    replace: true,
                });
            return;
        }
        const at = value.findIndex((item) => item.id === node.id);
        if (at !== -1) configure({ node, at, replace: true });
    }
    function link() {
        const link = editor.selection;
        if (
            !link ||
            noLink(current) ||
            link.anchor.path.slice(0, -1).join() !==
                link.focus.path.slice(0, -1).join()
        ) {
            fail("Select text within a single paragraph to create a link.");
            return;
        }
        const entry = api.above({
            match: (node) => ElementApi.isElement(node) && node.type === "a",
        });
        if (!entry && crossesInline(editor)) {
            fail("Select text without links or images to create a link.");
            return;
        }
        const node = entry?.[0] as Block | undefined;
        configure({
            node: node ?? { type: "a", children: [] },
            at: selected,
            replace: false,
            link,
            path: entry?.[1],
        });
    }
    function apply(node: Block) {
        if (!options) return;
        configure(undefined);
        if (options.link) {
            tf.select(options.link);
            if (options.path)
                tf.setNodes({ href: node.href }, { at: options.path });
            else if (api.isExpanded()) tf.wrapNodes(node, { split: true });
            else
                tf.insertNodes({
                    ...node,
                    children: [{ text: node.href || "" }],
                });
            tf.collapse({ edge: "end" });
            if (!locked) tf.focus();
        } else if (options.path) {
            tf.setNodes({ ...node, type: "inlineImage" }, { at: options.path });
        } else insert(node, options.at, options.replace);
    }
    function key(event: KeyboardEvent) {
        if (locked) return;
        const point = editor.selection?.anchor;
        if (!point || event.nativeEvent.isComposing) return;
        const i = point.path[0];
        const row = value[i];
        if (!row) return;
        if (event.key === "Backspace" || event.key === "Delete") {
            const end = editor.selection?.focus.path[0] ?? i;
            const containsLocked = value
                .slice(Math.min(i, end), Math.max(i, end) + 1)
                .some((node) => node.type === "protected");
            const touchesLocked =
                !api.isExpanded() &&
                (event.key === "Backspace"
                    ? api.isStart(point, [i]) &&
                      value[i - 1]?.type === "protected"
                    : api.isEnd(point, [i]) &&
                      value[i + 1]?.type === "protected");
            if (containsLocked || touchesLocked) {
                event.preventDefault();
                fail("Protected sections can only be moved.");
                return true;
            }
        }
        if (event.key === "/" && row.type === "p" && emptyContent(row)) {
            event.preventDefault();
            openPicker(i);
            return true;
        }
        if (event.key !== "Enter" || api.isExpanded()) return;
        if (
            event.shiftKey ||
            (row.type in features && !api.isEnd(point, [i]))
        ) {
            event.preventDefault();
            tf.insertText("\n");
            return true;
        }
        if (list(row.type)) {
            event.preventDefault();
            const path = point.path.slice(0, -2);
            if (
                emptyContent(row.children[point.path[1]]) &&
                point.path.length === 4
            ) {
                tf.withNewBatch(() => {
                    if (row.children.length > 1) tf.removeNodes({ at: path });
                    insert(
                        blank(),
                        row.children.length === 1 ? i : i + 1,
                        row.children.length === 1,
                    );
                });
            } else
                tf.splitNodes({
                    match: (node) =>
                        ElementApi.isElement(node) && node.type === "li",
                    always: true,
                });
            return true;
        }
        if (
            row.type in features ||
            noLink(row) ||
            (row.type !== "p" && api.isEnd(point, [i]))
        ) {
            event.preventDefault();
            insert(blank(), i + 1);
            return true;
        }
    }

    function selection() {
        select(editor.selection?.anchor.path[0] ?? 0);
        highlight(api.marks() || {});
        const range = window.getSelection();
        if (
            api.isExpanded() &&
            range?.rangeCount &&
            !range.isCollapsed &&
            root.current?.contains(range.anchorNode)
        ) {
            const rect = range.getRangeAt(0).getBoundingClientRect();
            const bounds = root.current.getBoundingClientRect();
            float({
                top: rect.top - bounds.top - 44,
                left: Math.max(
                    0,
                    Math.min(rect.left - bounds.left, bounds.width - 220),
                ),
            });
        } else float(undefined);
    }
    function formatting(short = false) {
        return (
            <>
                {Object.entries(marks)
                    .slice(0, short ? 5 : 8)
                    .map(([name, [label, glyph]]) => (
                        <Button
                            key={name}
                            variant={active[name] ? "tint" : "ghost"}
                            size="sm"
                            compact
                            aria-label={label}
                            title={label}
                            aria-pressed={!!active[name]}
                            data-mark={name}
                            onMouseDown={(event) => event.preventDefault()}
                            onClick={() => {
                                tf.toggleMark(name);
                                highlight(api.marks() || {});
                                tf.focus();
                            }}
                        >
                            {glyph}
                        </Button>
                    ))}
                <Button
                    variant="ghost"
                    size="sm"
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={link}
                >
                    Link
                </Button>
                {!short && (
                    <Button
                        variant="ghost"
                        size="sm"
                        onMouseDown={(event) => event.preventDefault()}
                        onClick={() => {
                            tf.unwrapNodes({
                                match: (node) =>
                                    ElementApi.isElement(node) &&
                                    node.type === "a",
                            });
                            tf.focus();
                        }}
                    >
                        Unlink
                    </Button>
                )}
            </>
        );
    }

    return (
        <div className="fp-editor" data-busy="off" aria-busy={pending}>
            <div className="fp-header">
                <DraftHeader draft={draft} />
                {!preview && !locked && (
                    <div className="fp-row fp-toolbar" inert={pending}>
                        <Button
                            variant={outline ? "tint" : "ghost"}
                            size="sm"
                            aria-label="Page outline"
                            ref={outlineButton}
                            aria-expanded={outline}
                            title="Page outline"
                            aria-controls={outline ? "page-outline" : undefined}
                            disabled={pending}
                            onClick={() => toggle(!outline)}
                        >
                            <Icon name="panel-left" />
                        </Button>
                        <Button
                            variant="ghost"
                            size="sm"
                            aria-label="Undo"
                            title="Undo"
                            disabled={!editor.history.undos.length}
                            onClick={() => {
                                tf.undo();
                                tf.focus();
                            }}
                        >
                            <Icon name="undo-2" className="size-5" />
                        </Button>
                        <Button
                            variant="ghost"
                            size="sm"
                            aria-label="Redo"
                            title="Redo"
                            disabled={!editor.history.redos.length}
                            onClick={() => {
                                tf.redo();
                                tf.focus();
                            }}
                        >
                            <Icon name="redo-2" className="size-5" />
                        </Button>
                        <div className="fp-type">
                            <NativeSelect
                                aria-label="Block type"
                                controlSize="sm"
                                value={current.type}
                                disabled={
                                    !(current.type in prose) &&
                                    !list(current.type)
                                }
                                onChange={(e) => {
                                    tf.setNodes(
                                        { type: e.target.value },
                                        { at: [selected] },
                                    );
                                    tf.focus();
                                }}
                            >
                                {Object.entries(
                                    current.type in prose
                                        ? prose
                                        : list(current.type)
                                          ? {
                                                ul: blockLabels.ul,
                                                ol: blockLabels.ol,
                                            }
                                          : {
                                                [current.type]:
                                                    blockLabels[current.type] ||
                                                    "Protected",
                                            },
                                ).map(([key, label]) => (
                                    <option key={key} value={key}>
                                        {label}
                                    </option>
                                ))}
                            </NativeSelect>
                        </div>
                        {formatting()}
                        <Button
                            variant="ghost"
                            size="sm"
                            onClick={(event) =>
                                openPicker(selected, event.currentTarget)
                            }
                        >
                            <Icon name="plus" />
                            Insert
                        </Button>
                    </div>
                )}
                {preview && !source && (
                    <Button
                        variant={mobile ? "tint" : "ghost"}
                        size="sm"
                        className="fp-width"
                        aria-pressed={mobile}
                        onClick={() => resize(!mobile)}
                    >
                        <Icon name="monitor" />
                        {mobile ? "Full width" : "Mobile preview"}
                    </Button>
                )}
                {preview?.revision && (
                    <div className="fp-meta">
                        {preview.revision.kind === "revision"
                            ? "Version"
                            : "Draft checkpoint"}{" "}
                        {preview.revision.number} · {preview.revision.title} ·{" "}
                        {preview.revision.author}
                    </div>
                )}
            </div>
            <DraftNotice draft={draft} />
            {props.discarded && !preview && (
                <div className="fp-page">
                    <Alert tone="warning" dismissible={false}>
                        This draft was discarded. Choose a checkpoint to recover
                        it.{" "}
                        <Button size="sm" onClick={() => draft.open("history")}>
                            Choose checkpoint
                        </Button>
                    </Alert>
                </div>
            )}
            <div className="fp-workspace" hidden={!!preview || props.discarded}>
                {outline && !preview && !locked && (
                    <>
                        <div
                            className="fp-shade"
                            aria-hidden="true"
                            onClick={() => toggle(false)}
                        />
                        <aside
                            ref={sidebar}
                            className="fp-sidebar"
                            aria-label="Page outline"
                            id="page-outline"
                            inert={pending}
                            onKeyDown={(event) => {
                                if (
                                    event.key === "Escape" &&
                                    !event.defaultPrevented
                                )
                                    toggle(false);
                            }}
                        >
                            <Outline
                                blocks={value}
                                selected={selected}
                                close={() => toggle(false)}
                                focus={(i) => {
                                    if (
                                        window.matchMedia("(max-width: 60rem)")
                                            .matches
                                    )
                                        toggle(false);
                                    focus(i);
                                }}
                                actions={open}
                                move={move}
                            />
                            <div className="fp-side-links">
                                <ButtonLink
                                    size="sm"
                                    variant="ghost"
                                    href={endpoints.list}
                                >
                                    <Icon name="file-text" /> All pages
                                </ButtonLink>
                                {!creating && (
                                    <ButtonLink
                                        size="sm"
                                        variant="ghost"
                                        href={url}
                                        target="_blank"
                                        rel="noopener"
                                    >
                                        Live page <Icon name="external-link" />
                                    </ButtonLink>
                                )}
                            </div>
                        </aside>
                    </>
                )}
                <div
                    className="fp-page"
                    hidden={!!preview}
                    inert={pending}
                    onFocusCapture={(event) => {
                        if (event.target.matches(".fp-title,.fp-body"))
                            writeFocus.current = event.target;
                    }}
                >
                    <Input
                        className="fp-title"
                        aria-label="Page title"
                        readOnly={locked}
                        value={title}
                        maxLength={200}
                        onChange={(event) => setTitle(event.target.value)}
                        placeholder="Page title"
                        autoFocus={creating && !draft.active && !locked}
                    />
                    {!title.trim() && !creating && (
                        <Alert tone="warning" dismissible={false}>
                            Add a page title before publishing.
                        </Alert>
                    )}
                    <div ref={root} className="fp-canvas">
                        <EditBlock.Provider value={edit}>
                            <Plate
                                editor={editor}
                                onSelectionChange={selection}
                                onValueChange={({ value: next }) => {
                                    const refs = (nodes: Block[]) =>
                                        nodes
                                            .filter(
                                                (node) =>
                                                    node.type === "protected",
                                            )
                                            .map((node) => node.ref)
                                            .sort();
                                    if (
                                        JSON.stringify(refs(next)) !==
                                        JSON.stringify(refs(initialBlocks))
                                    ) {
                                        tf.undo();
                                        fail(
                                            "Protected sections can only be moved.",
                                        );
                                        return;
                                    }
                                    draft.keepInterruptedEdit(next);
                                    setValue(next);
                                    selection();
                                }}
                            >
                                <PlateContent
                                    className="fp-body flatpage-prose rich-text"
                                    aria-label="Page content"
                                    readOnly={locked}
                                    placeholder={
                                        creating &&
                                        value.length === 1 &&
                                        value[0].type === "p"
                                            ? "Start writing or type / to insert a block"
                                            : undefined
                                    }
                                    onKeyDown={key}
                                    onPaste={(event) => {
                                        if (locked) return;
                                        event.preventDefault();
                                        tf.insertText(
                                            event.clipboardData.getData(
                                                "text/plain",
                                            ),
                                        );
                                        return true;
                                    }}
                                    onDrop={(event) => {
                                        event.preventDefault();
                                        return true;
                                    }}
                                />
                            </Plate>
                        </EditBlock.Provider>
                        {!locked && (
                            <Grips
                                root={root}
                                blocks={value}
                                move={move}
                                open={open}
                            />
                        )}
                        {floating && !locked && (
                            <div
                                className="fp-floating fp-row"
                                style={floating}
                            >
                                {formatting(true)}
                            </div>
                        )}
                    </div>
                    {!locked && (
                        <Button
                            variant="ghost"
                            size="sm"
                            onClick={(event) =>
                                openPicker(
                                    value.length - 1,
                                    event.currentTarget,
                                )
                            }
                        >
                            <Icon name="plus" />
                            Add block
                        </Button>
                    )}
                </div>
            </div>
            {preview &&
                (source ? (
                    <pre className="fp-source">{preview.body}</pre>
                ) : (
                    <iframe
                        title="Page preview"
                        sandbox=""
                        srcDoc={preview.html}
                        className="fp-preview"
                        data-mobile={mobile}
                    />
                ))}
            {/* Let an open form finish even if a background save fails. Its
                applied changes join the recovery copy before the next retry. */}
            {options && (
                <Settings
                    node={options.node}
                    close={() => configure(undefined)}
                    apply={apply}
                    csrfToken={csrfToken}
                    upload={endpoints.upload}
                />
            )}
            {picker !== undefined && !locked && (
                <Picker
                    anchor={picker.anchor}
                    choose={choose}
                    close={() => pick(undefined)}
                    restoreFocus={() =>
                        picker.fromEditor
                            ? focus(picker.index)
                            : picker.anchor.focus()
                    }
                />
            )}
            {actions !== undefined && !locked && (
                <Dialog
                    title={
                        blockLabels[value[actions].type] || "Protected section"
                    }
                    closeLabel="Close"
                    onDismiss={() => open(undefined)}
                    onSubmit={(event) => event.preventDefault()}
                >
                    <div className="grid gap-2" onClick={() => open(undefined)}>
                        <Button
                            disabled={actions === 0}
                            onClick={() => move(actions, actions - 1)}
                        >
                            Move up
                        </Button>
                        <Button
                            disabled={actions === value.length - 1}
                            onClick={() => move(actions, actions + 1)}
                        >
                            Move down
                        </Button>
                        {editable(value[actions].type) && (
                            <Button onClick={() => edit(value[actions])}>
                                Edit block
                            </Button>
                        )}
                        <Button onClick={() => openPicker(actions)}>
                            Insert block below
                        </Button>
                        {value[actions].type !== "protected" && (
                            <>
                                <Button
                                    onClick={() => {
                                        const copy = structuredClone(
                                            value[actions],
                                        );
                                        delete copy.id;
                                        insert(copy, actions + 1);
                                    }}
                                >
                                    Duplicate
                                </Button>
                                <Button
                                    variant="danger-outlined"
                                    onClick={() =>
                                        value.length === 1
                                            ? insert(blank(), 0, true)
                                            : tf.removeNodes({ at: [actions] })
                                    }
                                >
                                    Delete block
                                </Button>
                            </>
                        )}
                    </div>
                </Dialog>
            )}
            {!draft.interrupted && <DraftDialogs draft={draft} />}
        </div>
    );
}
