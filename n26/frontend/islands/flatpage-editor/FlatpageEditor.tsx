import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Plate, PlateContent, usePlateEditor } from "platejs/react";
import { ElementApi, type Path, type TRange } from "platejs";
import {
    Alert,
    Button,
    ButtonLink,
    Dialog,
    Field,
    Icon,
    Input,
    NativeSelect,
    StatusText,
    TickList,
    TickListGroup,
    TickListOption,
    QuickSwitcher,
    type QuickSwitcherProps,
} from "../../ui";
import {
    type Block,
    blockLabels,
    crossesInline,
    emptyContent,
    hasPageContent,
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

type Revision = {
    number: number;
    created: string;
    author: string;
    title: string;
};
type Page = {
    title: string;
    blocks: Block[];
    version: string;
    history: Revision[];
};
export type EditorProps = Page & {
    creating?: boolean;
    groups?: { id: number; name: string; member: boolean }[];
    pages?: (QuickSwitcherProps["items"][number] & { access?: string })[];
    url: string;
    csrfToken: string;
    endpoints: Record<
        "edit" | "preview" | "save" | "restore" | "upload" | "list",
        string
    >;
};
type Preview = { html: string; body: string; revision?: Revision };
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
    // Restoring the current version still discards the local Plate state.
    const [{ page, generation }, setPage] = useState<{
        page: Page;
        generation: number;
    }>({ page: props, generation: 0 });
    const [outline, toggle] = useState(false);
    return (
        <Document
            outline={outline}
            toggle={toggle}
            key={generation}
            {...props}
            {...page}
            update={(next) =>
                setPage({ page: next, generation: generation + 1 })
            }
        />
    );
}

function suggestedPath(title: string, pages: QuickSwitcherProps["items"]) {
    const parent = new URLSearchParams(location.search).get("parent");
    const prefix =
        parent && pages.some((page) => page.description === parent)
            ? parent.replace(/\/?$/, "/")
            : "/";
    const slug = title
        .toLowerCase()
        .normalize("NFKD")
        .replace(/[\u0300-\u036f]/g, "")
        .replace(/['’]/g, "")
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "");
    return (
        prefix +
        (slug ? slug.slice(0, Math.max(0, 99 - prefix.length)) + "/" : "")
    );
}

function Document({
    outline,
    toggle,
    title: initialTitle,
    blocks: initialBlocks,
    history,
    version,
    creating = false,
    groups = [],
    pages = [],
    url,
    endpoints,
    csrfToken,
    update,
}: EditorProps & {
    outline: boolean;
    toggle: (value: boolean) => void;
    update: (page: Page) => void;
}) {
    const access = pages.find((item) => item.href === endpoints.edit)?.access;
    const [title, setTitle] = useState(initialTitle);
    const [publishing, publish] = useState(false);
    const [path, changePath] = useState<string>();
    const [audience, chooseAudience] = useState("");
    const [selectedGroups, setSelectedGroups] = useState<number[]>([]);
    const restricted = audience === "groups";
    const published = useRef(false);
    const address = publishing ? (path ?? suggestedPath(title, pages)) : "";
    const [value, setValue] = useState(() => translateLists(initialBlocks));
    const [baseline] = useState(value);
    const editor = usePlateEditor({
        plugins,
        nodeId: true,
        value: structuredClone(baseline),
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
    const [preview, show] = useState<Preview>();
    const [source, code] = useState(false);
    const [mobile, resize] = useState(false);
    const [revisions, browse] = useState(false);
    const [restore, confirm] = useState(false);
    const [pending, wait] = useState(false);
    const [error, fail] = useState("");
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
    const current = value[selected] || value[0];
    const dirty = title !== initialTitle || value !== baseline;
    const body = () =>
        value === baseline ? initialBlocks : translateLists(value, true);

    useEffect(() => {
        if (!dirty && !pending) return;
        function warn(event: BeforeUnloadEvent) {
            if (published.current) return;
            event.preventDefault();
            event.returnValue = true;
        }
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [dirty, pending]);

    async function send(
        action: "save" | "preview" | "restore",
        revision?: Revision,
        html = false,
    ) {
        if (pending) return;
        wait(true);
        fail("");
        browse(false);
        confirm(false);
        float(undefined);
        try {
            const response = await fetch(endpoints[action], {
                method: "POST",
                credentials: "same-origin",
                redirect: "error",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken,
                    Accept: "application/json",
                },
                body: JSON.stringify({
                    ...(creating && action === "save"
                        ? {
                              path: address,
                              audience,
                              ...(restricted ? { groups: selectedGroups } : {}),
                          }
                        : {}),
                    ...(action === "preview" &&
                    document.documentElement.classList.contains("dark")
                        ? { dark: true }
                        : {}),
                    ...(revision
                        ? { revision: revision.number, version }
                        : { title, blocks: body(), version }),
                }),
            });
            const data = await response.json();
            if (!response.ok) {
                fail(
                    response.status === 409
                        ? "This page has changed. Copy your edits, then reload and check who can read the page."
                        : data.error || "Check your changes and try again.",
                );
                return;
            }
            if (creating && action === "save") {
                if (
                    typeof data.edit !== "string" ||
                    !data.edit.startsWith(endpoints.list)
                )
                    throw new Error();
                published.current = true;
                window.location.replace(data.edit);
                return;
            }
            if (action === "preview") {
                if (
                    typeof data.html !== "string" ||
                    typeof data.body !== "string"
                )
                    throw new Error();
                code(html);
                show({ ...data, revision });
                window.scrollTo(0, 0);
            } else {
                if (
                    !Array.isArray(data.blocks) ||
                    !data.version ||
                    !Array.isArray(data.history)
                )
                    throw new Error();
                show(undefined);
                update(data);
            }
        } catch {
            fail(
                action === "preview"
                    ? "Preview unavailable. Try again."
                    : creating
                      ? "Could not confirm publication. Check Pages before trying again."
                      : "Could not confirm the save. Check the live page before trying again.",
            );
        } finally {
            wait(false);
        }
    }

    function closePublish() {
        if (!pending) {
            publish(false);
            fail("");
        }
    }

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
        focus(at);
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
            tf.focus();
        } else if (options.path) {
            tf.setNodes({ ...node, type: "inlineImage" }, { at: options.path });
        } else insert(node, options.at, options.replace);
    }
    function key(event: KeyboardEvent) {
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
                <div className="fp-row">
                    <QuickSwitcher
                        heading="Pages"
                        menuLabel="Switch page"
                        label="Pages"
                        href={endpoints.list}
                        placeholder="Search by title or path"
                        items={pages.map((item) =>
                            item.href === endpoints.edit
                                ? { ...item, label: initialTitle }
                                : item,
                        )}
                        current={endpoints.edit}
                        minWidth="21rem"
                        hotkey="p"
                        disabled={pending}
                        empty="No matching pages"
                    />
                    {access && (
                        <span
                            className="fp-meta whitespace-nowrap"
                            aria-label="Page audience"
                        >
                            {access}
                        </span>
                    )}
                    <span className="fp-meta fp-hint">
                        Type <kbd>/</kbd> to insert a block
                    </span>
                    <div className="fp-grow" />
                    <Button
                        variant={!preview ? "tint" : "ghost"}
                        size="sm"
                        disabled={pending}
                        onClick={() => show(undefined)}
                    >
                        Write
                    </Button>
                    <Button
                        variant={preview && !source ? "tint" : "ghost"}
                        size="sm"
                        disabled={pending}
                        onClick={() =>
                            preview ? code(false) : send("preview")
                        }
                    >
                        Preview
                    </Button>
                    <Button
                        variant={preview && source ? "tint" : "ghost"}
                        size="sm"
                        disabled={pending}
                        onClick={() =>
                            preview
                                ? code(true)
                                : send("preview", undefined, true)
                        }
                    >
                        HTML
                    </Button>
                    <div className="fp-grow" />
                    <span className="fp-status mr-3">
                        <StatusText as="span">
                            {pending
                                ? "Working…"
                                : dirty
                                  ? "Unsaved changes"
                                  : creating
                                    ? "New page"
                                    : "Saved"}
                        </StatusText>
                    </span>
                    {!creating && (
                        <Button
                            variant="ghost"
                            size="sm"
                            aria-label="Version history"
                            title="Version history"
                            disabled={pending}
                            onClick={() => browse(true)}
                        >
                            <Icon name="history" />
                        </Button>
                    )}
                    {preview?.revision ? (
                        <Button
                            variant="primary"
                            size="sm"
                            disabled={pending}
                            onClick={() => confirm(true)}
                        >
                            Restore
                        </Button>
                    ) : (
                        <Button
                            variant="primary"
                            size="sm"
                            disabled={
                                pending ||
                                !dirty ||
                                !title.trim() ||
                                (creating && !value.some(hasPageContent))
                            }
                            onClick={() => {
                                if (creating) {
                                    fail("");
                                    publish(true);
                                } else void send("save");
                            }}
                        >
                            {creating ? "Publish…" : "Save"}
                        </Button>
                    )}
                </div>
                {!preview && (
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
                        aria-pressed={mobile}
                        onClick={() => resize(!mobile)}
                    >
                        <Icon name="monitor" />
                        {mobile ? "Full width" : "Mobile preview"}
                    </Button>
                )}
                {preview?.revision && (
                    <div className="fp-meta">
                        Version {preview.revision.number} ·{" "}
                        {preview.revision.title} · {preview.revision.author}
                    </div>
                )}
                {error && !publishing && (
                    <Alert tone="error" dismissible={false}>
                        {error}{" "}
                        {!creating && (
                            <ButtonLink
                                href={url}
                                target="_blank"
                                rel="noopener"
                                size="sm"
                            >
                                Live page
                            </ButtonLink>
                        )}{" "}
                        <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => fail("")}
                        >
                            Dismiss
                        </Button>
                    </Alert>
                )}
            </div>
            <div className="fp-workspace" hidden={!!preview}>
                {outline && !preview && (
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
                <div className="fp-page" hidden={!!preview} inert={pending}>
                    <Input
                        className="fp-title"
                        aria-label="Page title"
                        required
                        value={title}
                        maxLength={200}
                        onChange={(event) => setTitle(event.target.value)}
                        placeholder="Page title"
                        autoFocus={creating}
                    />
                    {!title.trim() && !creating && (
                        <Alert tone="warning" dismissible={false}>
                            Enter a page title before saving.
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
                                    setValue(next);
                                    selection();
                                }}
                            >
                                <PlateContent
                                    className="fp-body flatpage-prose rich-text"
                                    aria-label="Page content"
                                    placeholder={
                                        creating
                                            ? "Start writing or type / to insert a block"
                                            : undefined
                                    }
                                    onKeyDown={key}
                                    onPaste={(event) => {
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
                        <Grips
                            root={root}
                            blocks={value}
                            move={move}
                            open={open}
                        />
                        {floating && (
                            <div
                                className="fp-floating fp-row"
                                style={floating}
                            >
                                {formatting(true)}
                            </div>
                        )}
                    </div>
                    <Button
                        variant="ghost"
                        size="sm"
                        onClick={(event) =>
                            openPicker(value.length - 1, event.currentTarget)
                        }
                    >
                        <Icon name="plus" />
                        Add block
                    </Button>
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
            {options && (
                <Settings
                    node={options.node}
                    close={() => configure(undefined)}
                    apply={apply}
                    csrfToken={csrfToken}
                    upload={endpoints.upload}
                />
            )}
            {picker !== undefined && (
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
            {actions !== undefined && (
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
            {publishing && (
                <Dialog
                    title="Publish page"
                    lead={title}
                    pending={pending}
                    closeLabel="Close"
                    onDismiss={closePublish}
                    onSubmit={(event) => {
                        event.preventDefault();
                        void send("save");
                    }}
                    footer={
                        <div className="flex justify-end gap-2">
                            <Button
                                variant="ghost"
                                disabled={pending}
                                onClick={closePublish}
                            >
                                Cancel
                            </Button>
                            <Button
                                type="submit"
                                variant="primary"
                                busy={pending}
                                disabled={
                                    pending ||
                                    (restricted && !selectedGroups.length)
                                }
                            >
                                Publish page
                            </Button>
                        </div>
                    }
                >
                    <div className="flex flex-col gap-4">
                        <Field
                            label="Page path"
                            htmlFor="new-path"
                            description="Use a path like /guides/first-game/."
                        >
                            <Input
                                id="new-path"
                                disabled={pending}
                                value={address}
                                required
                                maxLength={100}
                                onChange={(event) =>
                                    changePath(event.target.value)
                                }
                            />
                        </Field>
                        <Field
                            label="Who can read this page?"
                            htmlFor="new-audience"
                        >
                            <NativeSelect
                                id="new-audience"
                                disabled={pending}
                                value={audience}
                                required
                                onChange={(event) =>
                                    chooseAudience(event.target.value)
                                }
                            >
                                <option value="">Choose an audience</option>
                                <option value="public">Everyone</option>
                                <option value="signed-in">
                                    Signed-in users
                                </option>
                                {groups.length > 0 && (
                                    <option value="groups">
                                        Selected groups
                                    </option>
                                )}
                            </NativeSelect>
                        </Field>
                        {restricted && (
                            <>
                                <TickList>
                                    <TickListGroup name="Members of any selected group">
                                        {groups.map((group) => (
                                            <TickListOption
                                                key={group.id}
                                                name="groups"
                                                value={String(group.id)}
                                                label={group.name}
                                                checked={selectedGroups.includes(
                                                    group.id,
                                                )}
                                                disabled={pending}
                                                onChange={(checked) =>
                                                    setSelectedGroups((ids) =>
                                                        checked
                                                            ? [...ids, group.id]
                                                            : ids.filter(
                                                                  (id) =>
                                                                      id !==
                                                                      group.id,
                                                              ),
                                                    )
                                                }
                                            />
                                        ))}
                                    </TickListGroup>
                                </TickList>
                                {selectedGroups.length > 0 &&
                                    !groups.some(
                                        (group) =>
                                            group.member &&
                                            selectedGroups.includes(group.id),
                                    ) && (
                                        <Alert
                                            tone="warning"
                                            dismissible={false}
                                        >
                                            You don’t belong to any selected
                                            group. You won’t be able to open
                                            this page after publishing.
                                        </Alert>
                                    )}
                            </>
                        )}
                        {error && (
                            <Alert tone="error" dismissible={false}>
                                {error}
                            </Alert>
                        )}
                    </div>
                </Dialog>
            )}
            {revisions && (
                <Dialog
                    title="Version history"
                    closeLabel="Close"
                    onDismiss={() => browse(false)}
                    onSubmit={(event) => event.preventDefault()}
                >
                    {!history.length &&
                        "Versions will appear here after the first save."}
                    {history.map((item) => (
                        <div className="fp-row fp-revision" key={item.number}>
                            <div className="fp-grow">
                                <strong>
                                    {item.number}. {item.title}
                                </strong>
                                <div className="fp-meta">
                                    {item.author} ·{" "}
                                    {new Date(item.created).toLocaleString()}
                                </div>
                            </div>
                            <Button
                                size="sm"
                                onClick={() => send("preview", item)}
                            >
                                Preview version {item.number}
                            </Button>
                        </div>
                    ))}
                </Dialog>
            )}
            {restore && preview?.revision && (
                <Dialog
                    title={"Restore version " + preview.revision.number + "?"}
                    onDismiss={() => confirm(false)}
                    onSubmit={(event) => {
                        event.preventDefault();
                        void send("restore", preview.revision);
                    }}
                >
                    <p>
                        This publishes the version you previewed.
                        {dirty ? " Your unsaved changes will be lost." : ""}
                    </p>
                    <Button variant="ghost" onClick={() => confirm(false)}>
                        Cancel
                    </Button>{" "}
                    <Button variant="primary" type="submit">
                        Restore version
                    </Button>
                </Dialog>
            )}
        </div>
    );
}
