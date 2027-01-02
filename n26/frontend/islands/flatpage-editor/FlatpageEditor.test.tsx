import {
    act,
    cleanup,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createPlateEditor } from "platejs/react";
import { FlatpageEditor, type EditorProps } from "./FlatpageEditor";
import {
    crossesInline,
    emptyContent,
    features,
    plugins,
    translateLists,
    type Block,
} from "./blocks";

const page: EditorProps = {
    title: "Rules",
    version: "v1",
    draftVersion: 0,
    savedAt: null,
    savedBy: null,
    canPublish: true,
    creating: false,
    discarded: false,
    needsReview: false,
    liveTitle: "Rules",
    csrfToken: "token",
    recoveryKey: "page-draft:1:1:28",
    url: "/rules/",
    endpoints: {
        edit: "/28/edit/",
        list: "/pages/",
        upload: "/upload/",
        save: "/save/",
        history: "/history/",
        discard: "/discard/",
        review: "/review/",
        publish: "/publish/",
        restore: "/restore/",
        preview: "/preview/",
    },
    blocks: [
        {
            type: "p",
            id: "first",
            children: [{ text: "Read this", bold: true }],
        },
        {
            type: "protected",
            id: "second",
            reason: "Table",
            ref: "1",
            children: [{ text: "" }],
        },
    ],
};
const versions = () =>
    Response.json({
        checkpoints: [],
        published: [
            {
                number: 1,
                created: "2026-04-01T12:00:00Z",
                author: "L",
                title: "Original",
            },
        ],
    });
const receipt = (draftVersion = 1) =>
    Response.json({
        draftVersion,
        savedAt: "2026-04-01T12:00:00Z",
        savedBy: "Editor",
    });
const navigate = vi.fn();
function mockNavigation() {
    vi.stubGlobal("location", {
        href: location.href,
        origin: location.origin,
        search: location.search,
        replace: navigate,
    });
}
const button = (name: string) => screen.getByRole("button", { name });
const post = vi.fn();
beforeEach(() => {
    vi.stubGlobal("fetch", post);
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    );
    vi.stubGlobal("scrollTo", vi.fn());
    Element.prototype.scrollIntoView = vi.fn();
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = vi.fn();
});
afterEach(() => {
    cleanup();
    vi.useRealTimers();
    sessionStorage.clear();
    vi.unstubAllGlobals();
    post.mockReset();
    navigate.mockReset();
    history.replaceState(null, "", "/");
});

it("preserves existing lists and marks when another paragraph changes", () => {
    const list: Block = {
        type: "ol",
        id: "list",
        children: [
            {
                type: "li",
                children: [
                    { text: "One", italic: true },
                    {
                        type: "ul",
                        children: [{ type: "li", children: [{ text: "Two" }] }],
                    },
                ],
            },
        ],
    };
    const editor = createPlateEditor({
        plugins,
        value: translateLists([...page.blocks, list]),
    });
    editor.tf.insertText("!", { at: { path: [0, 0], offset: 9 } });
    expect(translateLists(editor.children, true)).toEqual([
        { ...page.blocks[0], children: [{ text: "Read this!", bold: true }] },
        page.blocks[1],
        list,
    ]);
});

it("sends the original body on a title edit and keeps it on conflict", async () => {
    post.mockResolvedValue(
        Response.json({ error: "Conflict" }, { status: 409 }),
    );
    render(<FlatpageEditor {...page} />);
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "New rules" },
    });
    fireEvent.click(button("Save draft"));
    await screen.findByText(/This page has changed/);
    expect(post.mock.calls[0][0]).toBe("/save/");
    expect(post.mock.calls[0][1].headers["X-CSRFToken"]).toBe("token");
    expect(JSON.parse(post.mock.calls[0][1].body)).toEqual({
        version: "v1",
        draftVersion: 0,
        blocks: page.blocks,
        title: "New rules",
    });
    expect(screen.getByDisplayValue("New rules")).toBeTruthy();
});

it("previews the requested revision in a sandbox before confirming restoration", async () => {
    mockNavigation();
    post.mockResolvedValueOnce(versions())
        .mockResolvedValueOnce(
            Response.json({ html: "<p>Old</p>", body: "Old" }),
        )
        .mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Version history"));
    fireEvent.click(
        await screen.findByRole("button", { name: "Preview version 1" }),
    );
    const frame = await screen.findByTitle("Page preview");
    expect(frame.getAttribute("sandbox")).toBe("");
    expect(frame.getAttribute("srcdoc")).toBe("<p>Old</p>");
    fireEvent.click(button("Restore"));
    expect(post).toHaveBeenCalledTimes(2);
    fireEvent.click(button("Restore draft"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith(page.endpoints.edit),
    );
    expect(post.mock.calls[2][0]).toBe("/restore/");
    expect(JSON.parse(post.mock.calls[2][1].body)).toEqual({
        version: "v1",
        draftVersion: 0,
        revision: 1,
    });
});

it("inserts a configured block and saves a structured document", async () => {
    post.mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Insert"));
    Object.values(features).forEach((label) =>
        expect(screen.getByRole("option", { name: label })).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole("option", { name: "Information" }));
    expect(screen.queryByLabelText("Side stripe")).toBeNull();
    expect(screen.queryByLabelText("Glow")).toBeNull();
    fireEvent.change(screen.getByLabelText("Heading"), {
        target: { value: "Caution" },
    });
    fireEvent.click(button("Apply"));
    await screen.findByText("Caution");
    fireEvent.click(button("Save draft"));
    await screen.findByText("Draft saved");
    expect(post).toHaveBeenCalledTimes(1);
    expect(JSON.parse(post.mock.calls[0][1].body).blocks).toEqual([
        page.blocks[0],
        {
            type: "note",
            label: "Caution",
            children: [{ text: "" }],
            id: expect.any(String),
        },
        page.blocks[1],
    ]);
});

it("never offers duplicate or delete for protected content", () => {
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Move or edit block 2"));
    expect(screen.queryByText("Duplicate")).toBeNull();
    expect(screen.queryByText("Delete block")).toBeNull();
    expect(button("Move up")).toBeTruthy();
});

it("moves protected content without changing it or its reference", async () => {
    post.mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Move or edit block 2"));
    fireEvent.click(button("Move up"));
    await screen.findByText("Save draft");
    fireEvent.click(button("Save draft"));
    await screen.findByText("Draft saved");
    expect(post).toHaveBeenCalledTimes(1);
    expect(JSON.parse(post.mock.calls[0][1].body).blocks).toEqual(
        [...page.blocks].reverse(),
    );
});
it("uses unique IDs on duplicates and supports undo and redo", async () => {
    post.mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Move or edit block 1"));
    fireEvent.click(button("Duplicate"));
    await waitFor(() =>
        expect(screen.getAllByText("Read this")).toHaveLength(2),
    );
    fireEvent.click(button("Undo"));
    await waitFor(() =>
        expect(screen.getAllByText("Read this")).toHaveLength(1),
    );
    fireEvent.click(button("Redo"));
    await waitFor(() =>
        expect(screen.getAllByText("Read this")).toHaveLength(2),
    );
    fireEvent.click(button("Save draft"));
    await screen.findByText("Draft saved");
    expect(post).toHaveBeenCalledTimes(1);
    const blocks = JSON.parse(post.mock.calls[0][1].body).blocks;
    expect(blocks[1].id).toEqual(expect.any(String));
    expect(blocks[1].id).not.toBe(blocks[0].id);
});
it("reorders blocks by dragging a grip", async () => {
    post.mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    const grip = button("Move or edit block 1");
    grip.setPointerCapture = vi.fn();
    grip.hasPointerCapture = () => true;
    fireEvent.pointerDown(grip, { pointerId: 1, clientY: 0 });
    fireEvent.pointerMove(grip, { pointerId: 1, clientY: 120 });
    fireEvent.pointerUp(grip, { pointerId: 1, clientY: 120 });
    await screen.findByText("Save draft");
    fireEvent.click(button("Save draft"));
    await screen.findByText("Draft saved");
    expect(JSON.parse(post.mock.calls[0][1].body).blocks).toEqual(
        [...page.blocks].reverse(),
    );
});

it.each(["backward", "forward"])(
    "keeps FAQ metadata when deleting %s across its boundary",
    (direction) => {
        const faq: Block = {
            type: "carousel",
            id: "faq",
            label: "FAQs",
            items: [["What?", "Answer"]],
            children: [{ text: "Questions" }],
        };
        const editor = createPlateEditor({
            plugins,
            value: structuredClone([page.blocks[0], faq]),
        });
        if (direction === "backward") {
            editor.tf.select({ path: [1, 0], offset: 0 });
            editor.tf.deleteBackward("character");
        } else {
            editor.tf.select({ path: [0, 0], offset: 9 });
            editor.tf.deleteForward("character");
        }
        expect(editor.children).toEqual([page.blocks[0], faq]);
    },
);

it("saves the current work before replacing it with a previous version", async () => {
    mockNavigation();
    post.mockResolvedValueOnce(versions())
        .mockResolvedValueOnce(
            Response.json({ html: "<p>Read this</p>", body: "Read this" }),
        )
        .mockResolvedValueOnce(receipt())
        .mockResolvedValueOnce(receipt(2));
    render(<FlatpageEditor {...page} />);
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "Recover me" },
    });
    fireEvent.click(button("Version history"));
    fireEvent.click(
        await screen.findByRole("button", { name: "Preview version 1" }),
    );
    await screen.findByTitle("Page preview");
    fireEvent.click(button("Restore"));
    fireEvent.click(button("Restore draft"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith(page.endpoints.edit),
    );
    expect(post.mock.calls.map(([url]) => url)).toEqual([
        "/history/",
        "/preview/",
        "/save/",
        "/restore/",
    ]);
    expect(JSON.parse(post.mock.calls[2][1].body).title).toBe("Recover me");
    expect(JSON.parse(post.mock.calls[3][1].body)).toEqual({
        version: "v1",
        draftVersion: 1,
        revision: 1,
    });
});

it("finds a page by its path in the editor switcher", async () => {
    render(
        <FlatpageEditor
            {...page}
            pages={[
                {
                    href: "/1/edit/",
                    label: "Starting out",
                    description: "/guide/first/",
                },
                {
                    href: "/2/edit/",
                    label: "Later",
                    description: "/guide/second/",
                },
            ]}
        />,
    );
    fireEvent.click(button("Switch page"));
    fireEvent.change(
        await screen.findByPlaceholderText("Search by title or path"),
        { target: { value: "/first/" } },
    );
    expect(screen.getByText("Starting out")).toBeTruthy();
    expect(screen.queryByText("Later")).toBeNull();
});

it("focuses the block popover and returns focus on Escape", () => {
    render(<FlatpageEditor {...page} />);
    const trigger = button("Insert");
    fireEvent.click(trigger);
    const search = screen.getByRole("combobox", { name: "Find a block" });
    expect(document.activeElement).toBe(search);
    fireEvent.keyDown(search, { key: "Escape" });
    expect(screen.queryByLabelText("Find a block")).toBeNull();
    expect(document.activeElement).toBe(trigger);
    fireEvent.click(trigger);
    const input = screen.getByLabelText("Find a block");
    fireEvent.change(input, { target: { value: "ques" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.getByRole("textbox", { name: "Question" })).toBeTruthy();
});

it("identifies the current page by its edit URL even with identical public paths", async () => {
    render(
        <FlatpageEditor
            {...page}
            pages={[
                { href: "/29/edit/", label: "Other", description: page.url },
                {
                    href: "/28/edit/",
                    label: page.title,
                    description: page.url,
                    access: "Signed in",
                },
            ]}
        />,
    );
    expect(screen.getByLabelText("Page audience").textContent).toBe(
        "Signed in",
    );
    fireEvent.click(button("Switch page"));
    const current = await screen.findByRole("menuitem", { current: "page" });
    expect(current.getAttribute("href")).toBe("/28/edit/");
    expect(screen.getByText("Other").closest("a")?.getAttribute("href")).toBe(
        "/29/edit/",
    );
});

it("keeps real list paragraphs in pasted groups", () => {
    const group: Block = {
        type: "group",
        id: "group",
        children: [
            {
                type: "ul",
                children: [
                    {
                        type: "li",
                        children: [
                            {
                                type: "p",
                                dir: "ltr",
                                presentation: true,
                                children: [{ text: "Text" }],
                            },
                            {
                                type: "ul",
                                children: [
                                    {
                                        type: "li",
                                        children: [{ text: "More" }],
                                    },
                                ],
                            },
                        ],
                    },
                ],
            },
        ],
    };
    const editor = createPlateEditor({
        plugins,
        value: translateLists([group]),
    });
    editor.tf.insertText("!", { at: { path: [0, 0, 0, 0, 0], offset: 4 } });
    const [written] = translateLists(editor.children, true);
    expect(written).toMatchObject({
        children: [
            {
                children: [
                    {
                        children: [
                            {
                                type: "p",
                                dir: "ltr",
                                presentation: true,
                                children: [{ text: "Text!" }],
                            },
                            {
                                type: "ul",
                                children: [
                                    {
                                        type: "li",
                                        children: [{ text: "More" }],
                                    },
                                ],
                            },
                        ],
                    },
                ],
            },
        ],
    });
});

it("finds the FAQ carousel by alias and keeps its usual label", () => {
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Insert"));
    const search = screen.getByRole("combobox", { name: "Find a block" });
    fireEvent.change(search, { target: { value: " Scroll " } });
    expect(screen.getByRole("option", { name: "FAQ carousel" })).toBeTruthy();
    fireEvent.keyDown(search, { key: "Enter" });
    expect(screen.getByText("FAQ carousel")).toBeTruthy();
});

it("uploads a download without overwriting the author's link text", async () => {
    post.mockResolvedValueOnce(Response.json({ location: "/media/guide.pdf" }));
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Insert"));
    fireEvent.click(screen.getByRole("option", { name: "Download" }));
    fireEvent.change(screen.getByLabelText("Link text"), {
        target: { value: "Read the rules" },
    });
    const file = new File(["%PDF-1.4"], "Campaign rules.pdf", {
        type: "application/pdf",
    });
    fireEvent.change(screen.getByLabelText("Upload file"), {
        target: { files: [file] },
    });
    await screen.findByDisplayValue("Campaign rules");
    expect(screen.queryByLabelText("File URL")).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "Use a URL" }));
    expect(screen.getByLabelText<HTMLInputElement>("File URL").value).toBe("");
    fireEvent.change(screen.getByLabelText("File URL"), {
        target: { value: "/ignored.pdf" },
    });
    fireEvent.click(screen.getByRole("radio", { name: "Upload a file" }));
    const [url, request] = post.mock.calls[0];
    expect(url).toBe(page.endpoints.upload);
    expect(request.body.get("kind")).toBe("download");
    expect(request.body.get("file").name).toBe(file.name);
    fireEvent.click(button("Apply"));
    expect((await screen.findByText("Read the rules")).title).toBe(
        "/media/guide.pdf",
    );
    expect(post).toHaveBeenCalledTimes(1);
});

it("can apply a download URL without selecting or uploading a file", async () => {
    render(<FlatpageEditor {...page} />);
    fireEvent.click(button("Insert"));
    fireEvent.click(screen.getByRole("option", { name: "Download" }));
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Apply" })
            .disabled,
    ).toBe(true);
    fireEvent.click(screen.getByRole("radio", { name: "Use a URL" }));
    fireEvent.change(screen.getByLabelText("File URL"), {
        target: { value: "/existing.pdf" },
    });
    fireEvent.change(screen.getByLabelText("Heading"), {
        target: { value: "Rules" },
    });
    fireEvent.change(screen.getByLabelText("Link text"), {
        target: { value: "Read rules" },
    });
    fireEvent.click(button("Apply"));
    expect((await screen.findByText("Read rules")).title).toBe("/existing.pdf");
    expect(post).not.toHaveBeenCalled();
});

it("keeps an image-only paragraph when inserting a divider", async () => {
    const image = {
        type: "inlineImage",
        src: "/diagram.gif",
        alt: "Diagram",
        children: [{ text: "" }],
    };
    render(
        <FlatpageEditor
            {...page}
            blocks={[
                { type: "p", children: [{ text: "" }, image, { text: "" }] },
            ]}
        />,
    );
    fireEvent.click(button("Insert"));
    fireEvent.click(screen.getByRole("option", { name: "Divider" }));
    await screen.findByText("Save draft");
    expect(screen.getByAltText("Diagram")).toBeTruthy();
});

it("counts an inline image as content in a list item", () => {
    const item = {
        type: "li",
        children: [
            {
                type: "p",
                children: [
                    { text: "" },
                    {
                        type: "inlineImage",
                        src: "/diagram.gif",
                        children: [{ text: "" }],
                    },
                    { text: "" },
                ],
            },
        ],
    };
    expect(emptyContent(item)).toBe(false);
    expect(
        emptyContent({
            type: "li",
            children: [{ type: "p", children: [{ text: "" }] }],
        }),
    ).toBe(true);
});

it("detects an existing link between plain text selection endpoints", () => {
    const editor = createPlateEditor({
        plugins,
        value: [
            {
                type: "p",
                children: [
                    { text: "Before " },
                    {
                        type: "a",
                        href: "/guide/",
                        children: [{ text: "guide" }],
                    },
                    { text: " after" },
                ],
            },
        ],
    });
    const anchor = { path: [0, 0], offset: 1 };
    editor.tf.select({ anchor, focus: { path: [0, 2], offset: 3 } });
    expect(crossesInline(editor)).toBe(true);
    editor.tf.select({ anchor, focus: { path: [0, 0], offset: 4 } });
    expect(crossesInline(editor)).toBe(false);
});

it("suggests a nested path and keeps a failed publish editable", async () => {
    history.replaceState(null, "", "/new/?parent=%2Fguide%2F");
    post.mockResolvedValueOnce(receipt()).mockResolvedValueOnce(
        Response.json({ error: "Path taken" }, { status: 400 }),
    );
    render(
        <FlatpageEditor
            {...page}
            creating
            title=""
            pages={[
                { href: "/1/edit/", label: "Guide", description: "/guide/" },
            ]}
        />,
    );
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "First battle!" },
    });
    fireEvent.click(button("Publish…"));
    expect(screen.getByDisplayValue("/guide/first-battle/")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Who can read this page?"), {
        target: { value: "signed-in" },
    });
    fireEvent.click(button("Publish page"));
    await screen.findByText("Path taken");
    expect(JSON.parse(post.mock.calls[0][1].body).proposal).toMatchObject({
        path: "/guide/first-battle/",
        audience: "signed-in",
    });
    fireEvent.click(button("Cancel"));
    expect(screen.getByDisplayValue("First battle!")).toBeTruthy();
    history.replaceState(null, "", "/");
});

it("retries the same publication after a lost response without resaving the proposal", async () => {
    mockNavigation();
    post.mockResolvedValueOnce(receipt())
        .mockRejectedValueOnce(new TypeError("Lost response"))
        .mockResolvedValueOnce(Response.json({ edit: "/pages/1/edit/" }));
    render(<FlatpageEditor {...page} creating />);
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "Market guide" },
    });
    fireEvent.click(button("Publish…"));
    fireEvent.change(screen.getByLabelText("Who can read this page?"), {
        target: { value: "public" },
    });
    fireEvent.click(button("Publish page"));
    await screen.findByText(/Could not confirm publication/);
    fireEvent.click(button("Publish page"));
    await waitFor(() => expect(post).toHaveBeenCalledTimes(3));
    expect(post.mock.calls.map(([path]) => path)).toEqual([
        "/save/",
        "/publish/",
        "/publish/",
    ]);
    expect(post.mock.calls[1][1].body).toBe(post.mock.calls[2][1].body);
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/pages/1/edit/"),
    );
});

it("requires a group and warns when publishing outside the author's groups", async () => {
    post.mockResolvedValueOnce(receipt()).mockResolvedValueOnce(
        Response.json({ error: "Path taken" }, { status: 400 }),
    );
    render(
        <FlatpageEditor
            {...page}
            creating
            groups={[
                { id: 1, name: "Readers", member: false },
                { id: 2, name: "Editors", member: true },
            ]}
        />,
    );
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "Groups" },
    });
    fireEvent.click(button("Publish…"));
    const audience = screen.getByLabelText("Who can read this page?");
    fireEvent.change(audience, { target: { value: "groups" } });
    expect(button("Publish page").hasAttribute("disabled")).toBe(true);
    fireEvent.click(screen.getByRole("checkbox", { name: "Readers" }));
    expect(screen.getByText(/You do not belong/)).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: "Editors" }));
    expect(screen.queryByText(/You do not belong/)).toBeNull();
    fireEvent.click(button("Publish page"));
    await screen.findByText("Path taken");
    expect(JSON.parse(post.mock.calls[0][1].body).proposal).toMatchObject({
        audience: "groups",
        groups: [1, 2],
    });
    fireEvent.change(audience, { target: { value: "public" } });
    expect(screen.queryByRole("checkbox")).toBeNull();
});

it.each([
    ["p", "\n"],
    ["h2", ""],
])("keeps Publish disabled for blank %s content", (type, text) => {
    render(
        <FlatpageEditor
            {...page}
            creating
            title=""
            blocks={[{ type, id: "empty", children: [{ text }] }]}
        />,
    );
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "Empty" },
    });
    expect(button("Publish…").hasAttribute("disabled")).toBe(true);
});

it("offers the standard Page actions menu to writers without publication access", async () => {
    render(<FlatpageEditor {...page} canPublish={false} />);
    const actions = button("Page actions");
    expect(actions.querySelectorAll("svg")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Publish…" })).toBeNull();

    actions.focus();
    fireEvent.keyDown(actions, { key: "ArrowDown" });
    const live = await screen.findByRole("menuitem", {
        name: "View live page",
    });
    expect(document.activeElement).toBe(live);
    fireEvent.keyDown(live, { key: "Escape" });
    expect(document.activeElement).toBe(actions);
});

it("opens the live comparison separately to preserve draft edits", async () => {
    render(<FlatpageEditor {...page} />);
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "New title" },
    });
    fireEvent.click(button("Page actions"));
    const live = await screen.findByRole("menuitem", {
        name: "View live page",
    });
    expect(live.getAttribute("href")).toBe(page.url);
    expect(live.getAttribute("target")).toBe("_blank");
    expect(live.getAttribute("rel")).toBe("noopener");
});

it("lets a writer save an incomplete page without offering publication", async () => {
    post.mockResolvedValueOnce(receipt());
    render(
        <FlatpageEditor
            {...page}
            creating
            canPublish={false}
            blocks={[{ type: "p", children: [{ text: "" }] }]}
        />,
    );
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "" },
    });
    fireEvent.keyDown(window, { key: "s", metaKey: true });
    await screen.findByText("Draft saved");
    expect(location.pathname).toBe(page.endpoints.edit);
    expect(screen.queryByRole("button", { name: "Publish…" })).toBeNull();
    expect(post.mock.calls.map(([url]) => url)).toEqual(["/save/"]);
    expect(JSON.parse(post.mock.calls[0][1].body).title).toBe("");
});

it("publishes only the version confirmed by the save after explicit consent", async () => {
    mockNavigation();
    post.mockResolvedValueOnce(receipt(6)).mockResolvedValueOnce(
        Response.json({ edit: "/pages/28/edit/" }),
    );
    render(
        <FlatpageEditor
            {...page}
            draftVersion={5}
            pages={[
                {
                    label: page.title,
                    href: page.endpoints.edit,
                    access: "Signed in",
                },
            ]}
        />,
    );
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value: "Battle rules" },
    });
    fireEvent.click(button("Publish…"));
    expect(
        screen.getByText("Only signed-in users can read this page."),
    ).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
    fireEvent.click(button("Publish changes"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/pages/28/edit/"),
    );
    expect(post.mock.calls.map(([url]) => url)).toEqual([
        "/save/",
        "/publish/",
    ]);
    expect(JSON.parse(post.mock.calls[1][1].body)).toEqual({
        version: "v1",
        draftVersion: 6,
    });
});

it("requires a publisher to acknowledge a change to the live copy before writing", async () => {
    mockNavigation();
    post.mockResolvedValueOnce(Response.json({ edit: "/pages/28/edit/" }));
    render(
        <FlatpageEditor
            {...page}
            needsReview
            draftVersion={2}
            savedAt="2026-04-01T12:00:00Z"
            pages={[
                {
                    label: page.title,
                    href: page.endpoints.edit,
                    access: "Public",
                },
            ]}
        />,
    );
    expect(screen.queryByRole("button", { name: "Publish…" })).toBeNull();
    fireEvent.click(button("Review changes"));
    expect(screen.getByText("Anyone can read this page.")).toBeTruthy();
    fireEvent.click(button("Keep draft"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/pages/28/edit/"),
    );
    expect(post.mock.calls.map(([url]) => url)).toEqual(["/review/"]);
    expect(JSON.parse(post.mock.calls[0][1].body)).toEqual({
        version: "v1",
        draftVersion: 2,
    });
});

function changeTitle(value: string) {
    fireEvent.change(screen.getByLabelText("Page title"), {
        target: { value },
    });
}
async function advance(ms: number) {
    await act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
    });
}

it("autosaves only after a pause and never publishes on its own", async () => {
    vi.useFakeTimers();
    post.mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    await advance(30_000);
    expect(post).not.toHaveBeenCalled();
    changeTitle("Start");
    await advance(1500);
    changeTitle("Complete");
    await advance(1999);
    expect(post).not.toHaveBeenCalled();
    await advance(1);
    expect(screen.getByText("Draft saved")).toBeTruthy();
    expect(post.mock.calls.map(([url]) => url)).toEqual(["/save/"]);
    expect(JSON.parse(post.mock.calls[0][1].body).title).toBe("Complete");
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
    await advance(60_000);
    expect(post).toHaveBeenCalledTimes(1);
});

it("keeps accepting edits while a save is in flight and advances the counter once", async () => {
    vi.useFakeTimers();
    let resolve!: (response: Response) => void;
    const slow = new Promise<Response>((done) => {
        resolve = done;
    });
    post.mockReturnValueOnce(slow).mockResolvedValueOnce(receipt(2));
    render(<FlatpageEditor {...page} />);
    const title = screen.getByLabelText("Page title");
    title.focus();
    changeTitle("First edit");
    await advance(2000);
    expect(screen.getByText("Saving…")).toBeTruthy();
    expect(title.closest("[inert]")).toBeNull();
    expect(document.activeElement).toBe(title);
    changeTitle("Second edit");
    await advance(7500);
    expect(post).toHaveBeenCalledTimes(1);
    await act(async () => resolve(receipt()));
    expect(screen.getByDisplayValue("Second edit")).toBeTruthy();
    expect(screen.queryByText("Draft saved")).toBeNull();
    await advance(2000);
    expect(JSON.parse(post.mock.calls[1][1].body)).toMatchObject({
        draftVersion: 1,
        title: "Second edit",
    });
    expect(screen.getByText("Draft saved")).toBeTruthy();
    expect(document.activeElement).toBe(title);
});

it("bounds the time between saves during continuous typing", async () => {
    vi.useFakeTimers();
    post.mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    for (let i = 0; i < 30; i++) {
        changeTitle("Edit " + i);
        await advance(1000);
    }
    expect(post).toHaveBeenCalledTimes(1);
    expect(JSON.parse(post.mock.calls[0][1].body).title).toBe("Edit 29");
});

function leaveWarning() {
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    return event.defaultPrevented;
}

it("resolves an interrupted first save with fresh credentials and the original version", async () => {
    post.mockRejectedValueOnce(new TypeError("Network")).mockResolvedValueOnce(
        receipt(),
    );
    history.replaceState(null, "", "/new/?parent=%2Fguide%2F");
    const first = render(
        <FlatpageEditor
            {...page}
            creating
            csrfToken="old-token"
            resume="/new/?resume=original"
        />,
    );
    expect(leaveWarning()).toBe(false);
    changeTitle("First notes");
    fireEvent.click(button("Save draft"));
    await screen.findByText("Save interrupted");
    expect(leaveWarning()).toBe(true);
    expect(screen.getByLabelText("Page title").hasAttribute("readonly")).toBe(
        true,
    );
    expect(sessionStorage.getItem(page.recoveryKey)).not.toContain("old-token");
    expect(window.location.search).toBe("?resume=original&parent=%2Fguide%2F");
    first.unmount();
    mockNavigation();
    render(
        <FlatpageEditor
            {...page}
            creating
            csrfToken="fresh-token"
            draftVersion={1}
        />,
    );
    expect(screen.getByText("Save interrupted")).toBeTruthy();
    expect(post).toHaveBeenCalledTimes(1);
    expect(button("Hide text")).toBeTruthy();
    const text = (screen.getByLabelText("Unsaved text") as HTMLTextAreaElement)
        .value;
    expect(text).toContain("First notes");
    expect(text).toContain("Read this");
    expect(text).not.toContain("draftVersion");
    fireEvent.click(button("Retry save"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith(
            page.endpoints.edit + "?parent=%2Fguide%2F",
        ),
    );
    expect(post.mock.calls[0][1].body).toBe(post.mock.calls[1][1].body);
    expect(post.mock.calls[1][1].headers["X-CSRFToken"]).toBe("fresh-token");
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
    expect(leaveWarning()).toBe(false);
});

it("resolves the original request before retrying text typed during an outage", async () => {
    mockNavigation();
    let reject!: (reason: Error) => void;
    const slow = new Promise<Response>((_, fail) => {
        reject = fail;
    });
    post.mockReturnValueOnce(slow)
        .mockResolvedValueOnce(receipt())
        .mockResolvedValueOnce(receipt(2));
    render(<FlatpageEditor {...page} />);
    changeTitle("First pass");
    fireEvent.click(button("Save draft"));
    expect(leaveWarning()).toBe(true);
    changeTitle("Second pass");
    window.dispatchEvent(new Event("pagehide"));
    expect(
        JSON.parse(sessionStorage.getItem(page.recoveryKey)!).later.title,
    ).toBe("Second pass");
    await act(async () => reject(new Error("Network")));
    fireEvent.click(button("Retry save"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith(page.endpoints.edit),
    );
    expect(
        post.mock.calls.map(([url, options]) => {
            const { title, draftVersion } = JSON.parse(options.body);
            return [url, title, draftVersion];
        }),
    ).toEqual([
        ["/save/", "First pass", 0],
        ["/save/", "First pass", 0],
        ["/save/", "Second pass", 1],
    ]);
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
});

it("keeps uncertain work after a rejected retry and requires consent to remove it", async () => {
    mockNavigation();
    post.mockResolvedValueOnce(new Response("Server error", { status: 502 }))
        .mockResolvedValueOnce(new Response(null, { status: 403 }))
        .mockResolvedValueOnce(new Response(null, { status: 409 }));
    render(<FlatpageEditor {...page} />);
    changeTitle("Mine");
    fireEvent.click(button("Publish…"));
    fireEvent.click(button("Publish changes"));
    await screen.findByText("Save interrupted");
    const initial = sessionStorage.getItem(page.recoveryKey);
    expect(initial).toContain("Mine");
    fireEvent.click(button("Retry save"));
    await screen.findByRole("button", { name: "Reload to sign in" });
    expect(sessionStorage.getItem(page.recoveryKey)).toBe(initial);
    fireEvent.click(button("Retry save"));
    await screen.findByText(/This page has changed/);
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "Open latest copy" })
            .getAttribute("target"),
    ).toBe("_blank");
    const afterConflict = sessionStorage.getItem(page.recoveryKey);
    expect(JSON.parse(afterConflict!)).toMatchObject({
        request: JSON.parse(initial!).request,
        compareOnly: true,
    });
    fireEvent.click(button("Remove local copy…"));
    fireEvent.click(button("Cancel"));
    expect(sessionStorage.getItem(page.recoveryKey)).toBe(afterConflict);
    fireEvent.click(button("Remove local copy…"));
    fireEvent.click(button("Remove recovery copy"));
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
    expect(leaveWarning()).toBe(false);
    expect(post.mock.calls.map(([url]) => url)).toEqual([
        "/save/",
        "/save/",
        "/save/",
    ]);
});

it("keeps editing available after a validation error without repeating it on a timer", async () => {
    vi.useFakeTimers();
    post.mockResolvedValueOnce(
        Response.json({ error: "Invalid link" }, { status: 400 }),
    ).mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    changeTitle("Not ready");
    await advance(2000);
    expect(screen.getByText("Invalid link")).toBeTruthy();
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
    expect(screen.getByLabelText("Page title").hasAttribute("readonly")).toBe(
        false,
    );
    await advance(60_000);
    expect(post).toHaveBeenCalledTimes(1);
    changeTitle("Corrected");
    await advance(2000);
    expect(screen.getByText("Draft saved")).toBeTruthy();
    expect(leaveWarning()).toBe(false);
});

it("keeps an interrupted save in memory when this browser cannot store it", async () => {
    mockNavigation();
    const blocked = vi
        .spyOn(Storage.prototype, "setItem")
        .mockImplementation(() => {
            throw new DOMException("Storage unavailable", "QuotaExceededError");
        });
    try {
        post.mockRejectedValueOnce(
            new TypeError("Network"),
        ).mockResolvedValueOnce(receipt());
        render(<FlatpageEditor {...page} />);
        changeTitle("Still here");
        fireEvent.click(button("Save draft"));
        await screen.findByText(/Keep this tab open/);
        expect(leaveWarning()).toBe(true);
        fireEvent.click(button("Review text"));
        expect(screen.queryByRole("button", { name: "Reload" })).toBeNull();
        fireEvent.click(button("Retry save"));
        await waitFor(() =>
            expect(navigate).toHaveBeenCalledWith(page.endpoints.edit),
        );
        expect(post.mock.calls[0][1].body).toBe(post.mock.calls[1][1].body);
    } finally {
        blocked.mockRestore();
    }
});

it("reloads a clean cached page but leaves unsaved work alone on Back", () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    render(<FlatpageEditor {...page} />);
    const show = () =>
        window.dispatchEvent(
            new PageTransitionEvent("pageshow", { persisted: true }),
        );
    show();
    expect(reload).toHaveBeenCalledTimes(1);
    changeTitle("Still writing");
    show();
    expect(reload).toHaveBeenCalledTimes(1);
    expect(screen.getByDisplayValue("Still writing")).toBeTruthy();
});

it("does not leave a scheduled autosave behind after publishing", async () => {
    mockNavigation();
    vi.useFakeTimers();
    post.mockResolvedValueOnce(receipt()).mockResolvedValueOnce(
        Response.json({ edit: "/pages/1/edit/" }),
    );
    render(<FlatpageEditor {...page} />);
    changeTitle("Done");
    await advance(1900);
    fireEvent.click(button("Publish…"));
    await advance(2200);
    expect(post).not.toHaveBeenCalled();
    fireEvent.click(button("Publish changes"));
    await advance(60_000);
    expect(navigate).toHaveBeenCalledWith("/pages/1/edit/");
    expect(post.mock.calls.map(([path]) => path)).toEqual([
        "/save/",
        "/publish/",
    ]);
    expect(leaveWarning()).toBe(false);
});

it("keeps autosaving after an unrelated preview error", async () => {
    vi.useFakeTimers();
    post.mockRejectedValueOnce(
        new Error("Preview failed"),
    ).mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...page} />);
    changeTitle("Working");
    fireEvent.click(button("Preview"));
    await advance(1);
    expect(screen.getByText(/Preview unavailable/)).toBeTruthy();
    changeTitle("After preview");
    await advance(2000);
    expect(post.mock.calls.map(([path]) => path)).toEqual([
        "/preview/",
        "/save/",
    ]);
    expect(screen.getByText("Draft saved")).toBeTruthy();
});

async function startSlowSave() {
    vi.useFakeTimers();
    let resolve!: (response: Response) => void;
    let reject!: (reason: Error) => void;
    post.mockReturnValueOnce(
        new Promise<Response>((done, fail) => {
            resolve = done;
            reject = fail;
        }),
    );
    render(
        <FlatpageEditor
            {...page}
            blocks={[
                {
                    type: "faq",
                    label: "Where?",
                    id: "question",
                    children: [{ text: "At the gate" }],
                },
            ]}
        />,
    );
    changeTitle("While saving");
    await advance(2000);
    expect(screen.getByText("Saving…")).toBeTruthy();
    return { resolve, reject };
}

it("opens settings immediately during autosave and keeps the same form on success", async () => {
    const { resolve } = await startSlowSave();
    post.mockResolvedValueOnce(receipt(2));
    fireEvent.click(button("Edit Where?"));
    const question = screen.getByRole("textbox", { name: "Question" });
    fireEvent.change(question, { target: { value: "Where do we meet?" } });
    await act(async () => resolve(receipt()));
    expect(screen.getByRole("textbox", { name: "Question" })).toBe(question);
    fireEvent.click(button("Apply"));
    await advance(1);
    await advance(2000);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(JSON.parse(post.mock.calls[1][1].body).blocks[0].label).toBe(
        "Where do we meet?",
    );
});

it("opens the block picker without waiting for autosave and respects dismissal on refusal", async () => {
    const { resolve } = await startSlowSave();
    fireEvent.click(button("Insert"));
    const search = screen.getByLabelText("Find a block");
    expect(document.activeElement).toBe(search);
    fireEvent.keyDown(search, { key: "Escape" });
    changeTitle("Carried on typing");
    await act(async () =>
        resolve(
            Response.json({ error: "Review this block." }, { status: 400 }),
        ),
    );
    expect(screen.queryByLabelText("Find a block")).toBeNull();
    expect(screen.getByDisplayValue("Carried on typing")).toBeTruthy();
});

it("retains a form applied after the background save was interrupted", async () => {
    mockNavigation();
    const { reject } = await startSlowSave();
    post.mockResolvedValueOnce(receipt()).mockResolvedValueOnce(receipt(2));
    fireEvent.click(button("Edit Where?"));
    const question = screen.getByRole("textbox", { name: "Question" });
    fireEvent.change(question, { target: { value: "Where is the gate?" } });
    await act(async () => reject(new TypeError("Offline")));
    expect(screen.getByRole("textbox", { name: "Question" })).toBe(question);
    fireEvent.click(button("Apply"));
    await advance(1);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("Save interrupted")).toBeTruthy();
    const work = JSON.parse(sessionStorage.getItem(page.recoveryKey)!);
    expect(work.request.blocks[0].label).toBe("Where?");
    expect(work.later.blocks[0].label).toBe("Where is the gate?");
    fireEvent.click(button("Retry save"));
    await advance(1);
    expect(JSON.parse(post.mock.calls[2][1].body)).toMatchObject({
        draftVersion: 1,
        blocks: [{ label: "Where is the gate?" }],
    });
    expect(navigate).toHaveBeenCalledWith(page.endpoints.edit);
});

it("offers the local text for correction when a previously uncertain save is invalid", async () => {
    post.mockRejectedValueOnce(new TypeError("Lost")).mockResolvedValueOnce(
        Response.json({ error: "Check the URL." }, { status: 400 }),
    );
    render(<FlatpageEditor {...page} />);
    changeTitle("Still needed");
    fireEvent.click(button("Save draft"));
    await screen.findByText("Save interrupted");
    fireEvent.click(button("Retry save"));
    await screen.findByText(/Check the URL/);
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    expect(
        (screen.getByLabelText("Unsaved text") as HTMLTextAreaElement).value,
    ).toContain("Still needed");
    expect(sessionStorage.getItem(page.recoveryKey)).toContain("Still needed");
});

function leaveRecoveryCopy(key: string) {
    sessionStorage.setItem(
        key,
        JSON.stringify({
            time: Date.now(),
            request: {
                version: "v1",
                draftVersion: 1,
                title: "Original save",
                blocks: [],
            },
            later: { title: "Later notes", blocks: [] },
        }),
    );
}

it("keeps page details and download URLs on the first rejected save", async () => {
    post.mockResolvedValueOnce(new Response(null, { status: 409 }));
    const props = {
        ...page,
        creating: true,
        draftVersion: 1,
        savedAt: "2026-04-01T12:00:00Z",
        blocks: [
            {
                type: "download",
                id: "map",
                label: "Map",
                href: "/media/map.pdf",
                children: [{ text: "" }],
            },
        ],
    };
    const open = render(<FlatpageEditor {...props} />);
    fireEvent.click(button("Page actions"));
    fireEvent.click(
        await screen.findByRole("menuitem", { name: "Page details" }),
    );
    fireEvent.change(screen.getByLabelText("Page path"), {
        target: { value: "/guides/lost/" },
    });
    fireEvent.change(screen.getByLabelText("Who can read this page?"), {
        target: { value: "signed-in" },
    });
    fireEvent.click(button("Save draft"));
    await screen.findByText(/This page has changed/);
    const local = () =>
        (screen.getByLabelText("Unsaved text") as HTMLTextAreaElement).value;
    expect(local()).toContain("/guides/lost/");
    expect(local()).toContain("Signed-in users");
    expect(local()).toContain("/media/map.pdf");
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    open.unmount();
    render(<FlatpageEditor {...props} />);
    expect(local()).toContain("/media/map.pdf");
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    expect(post).toHaveBeenCalledTimes(1);
});

it("shows a pre-publication recovery copy for comparison only", () => {
    mockNavigation();
    const previousRecoveryKey = "page-draft:1:1:new-uuid";
    leaveRecoveryCopy(previousRecoveryKey);
    sessionStorage.setItem("another-page", "untouched");
    render(
        <FlatpageEditor {...page} previousRecoveryKey={previousRecoveryKey} />,
    );
    expect(
        (screen.getByLabelText("Unsaved text") as HTMLTextAreaElement).value,
    ).toContain("Later notes");
    expect(screen.getByDisplayValue("Rules")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    fireEvent.click(button("Remove local copy…"));
    fireEvent.click(button("Remove recovery copy"));
    expect(post).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(previousRecoveryKey)).toBeNull();
    expect(sessionStorage.getItem("another-page")).toBe("untouched");
    expect(navigate).toHaveBeenCalledWith(page.endpoints.edit);
});

it("protects a later interrupted save when Back restores a dirty editor", async () => {
    vi.useFakeTimers();
    render(<FlatpageEditor {...page} />);
    changeTitle("Earlier work");
    leaveRecoveryCopy(page.recoveryKey);
    const latest = sessionStorage.getItem(page.recoveryKey);
    act(() => {
        window.dispatchEvent(
            new PageTransitionEvent("pageshow", { persisted: true }),
        );
    });
    await advance(30_000);
    expect(post).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(page.recoveryKey)).toBe(latest);
    expect(screen.getByDisplayValue("Earlier work")).toBeTruthy();
    expect(
        (screen.getByLabelText("Unsaved text") as HTMLTextAreaElement).value,
    ).toContain("Later notes");
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    fireEvent.click(button("Remove local copy…"));
    fireEvent.click(button("Remove recovery copy"));
    expect(screen.getByDisplayValue("Earlier work")).toBeTruthy();
    expect(screen.getByLabelText("Page title").hasAttribute("readonly")).toBe(
        false,
    );
});

async function openCover() {
    fireEvent.click(button("Page actions"));
    fireEvent.click(
        await screen.findByRole("menuitem", { name: "Social cover" }),
    );
}

it("lets writers upload, describe and save a cover without inserting an article image", async () => {
    post.mockResolvedValueOnce(Response.json({ location: "/media/map.webp" }))
        .mockResolvedValueOnce(receipt())
        .mockResolvedValueOnce(receipt(2));
    render(<FlatpageEditor {...page} canPublish={false} cover={null} />);
    await openCover();
    const file = screen.getByLabelText("Upload cover");
    fireEvent.change(file, {
        target: {
            files: [new File(["data"], "map.webp", { type: "image/webp" })],
        },
    });
    const alt = await screen.findByLabelText("Alternative text");
    expect(post.mock.calls[0][1].body.get("kind")).toBe("cover");
    fireEvent.change(alt, { target: { value: "  A map of the outpost  " } });
    fireEvent.click(button("Apply"));
    fireEvent.click(button("Save draft"));
    await screen.findByText("Draft saved");
    const body = JSON.parse(post.mock.calls[1][1].body);
    expect(body.cover).toEqual({
        src: "/media/map.webp",
        alt: "A map of the outpost",
    });
    expect(body.blocks).toEqual(page.blocks);
    expect(screen.queryByRole("button", { name: "Publish…" })).toBeNull();
    await openCover();
    fireEvent.click(button("Remove cover"));
    fireEvent.click(button("Cancel"));
    expect(screen.queryByRole("button", { name: "Save draft" })).toBeNull();
    await openCover();
    expect(screen.getByAltText("A map of the outpost")).toBeTruthy();
    fireEvent.click(button("Remove cover"));
    fireEvent.click(button("Apply"));
    fireEvent.click(button("Save draft"));
    await screen.findByText("Draft saved");
    expect(JSON.parse(post.mock.calls[2][1].body).cover).toBeNull();
});

it("previews the historical cover without changing the working draft", async () => {
    const cover = { src: "/media/map.webp", alt: "A map" };
    post.mockResolvedValueOnce(versions()).mockResolvedValueOnce(
        Response.json({
            html: "<p>Old</p>",
            body: "<p>Old</p>",
            cover: { src: "/media/old.webp", alt: "Earlier map" },
        }),
    );
    render(<FlatpageEditor {...page} cover={cover} />);
    fireEvent.click(button("Version history"));
    fireEvent.click(
        await screen.findByRole("button", { name: "Preview version 1" }),
    );
    await screen.findByTitle("Page preview");
    await openCover();
    expect(screen.getByAltText("Earlier map")).toBeTruthy();
    expect(screen.queryByText("Remove cover")).toBeNull();
    fireEvent.click(button("Close"));
    fireEvent.click(button("Write"));
    await openCover();
    expect(screen.getByAltText("A map")).toBeTruthy();
    fireEvent.click(button("Cancel"));
    expect(post.mock.calls.map(([path]) => path)).toEqual([
        "/history/",
        "/preview/",
    ]);
});

it("keeps the original cover if a replacement fails to upload", async () => {
    post.mockResolvedValueOnce(
        Response.json({ error: "Choose a wider picture." }, { status: 400 }),
    );
    render(
        <FlatpageEditor
            {...page}
            cover={{ src: "/media/before.webp", alt: "A map" }}
        />,
    );
    await openCover();
    const file = screen.getByLabelText("Replace cover");
    fireEvent.change(file, {
        target: {
            files: [new File(["img"], "portrait.png", { type: "image/png" })],
        },
    });
    await screen.findByText("Choose a wider picture.");
    expect(screen.getByAltText("A map")).toBeTruthy();
    fireEvent.click(button("Cancel"));
    expect(screen.queryByRole("button", { name: "Save draft" })).toBeNull();
});

it("keeps the rich answer with the right question after a reorder or deletion", async () => {
    post.mockResolvedValueOnce(receipt());
    const answer = [{ type: "p", children: [{ text: "First", bold: true }] }];
    const blocks: Block[] = [
        {
            id: "slide",
            type: "carousel",
            label: "Trade",
            items: [
                ["When?", answer],
                ["Where?", "Market"],
            ],
            children: [{ text: "Go" }],
        },
    ];
    render(<FlatpageEditor {...page} blocks={blocks} />);
    fireEvent.click(button("Edit Trade"));
    const active = () => document.querySelectorAll(".fp-answer-body");
    expect(active()).toHaveLength(1);
    expect(active()[0].textContent).toBe("First");
    fireEvent.click(button("Move item 2 up"));
    expect(active()).toHaveLength(1);
    expect(active()[0].textContent).toBe("Market");
    fireEvent.click(screen.getAllByRole("button", { name: "Remove item" })[0]);
    expect(active()[0].textContent).toBe("First");
    fireEvent.click(button("Apply"));
    fireEvent.click(await screen.findByRole("button", { name: "Save draft" }));
    await screen.findByText("Draft saved");
    const block = JSON.parse(post.mock.calls[0][1].body).blocks[0];
    expect(block.items).toEqual([["When?", answer]]);
});

const plainFlair = { text: "", colour: "default", pulse: false, active: false };
const entry: EditorProps = {
    ...page,
    recoveryKey: "changelog:1:1:28",
    details: { date: "2026-04-17", tags: [], flairs: [plainFlair, plainFlair] },
    changelog: {
        tags: [{ id: "tag-1", name: "N26" }],
        colours: [
            { value: "default", label: "Default" },
            { value: "green", label: "Green" },
        ],
    },
};

it("applies release details to preview and saves them before publishing a new entry", async () => {
    mockNavigation();
    post.mockResolvedValueOnce(
        Response.json({ html: "<p>Preview</p>", body: "<p>Article</p>" }),
    )
        .mockResolvedValueOnce(receipt())
        .mockResolvedValueOnce(Response.json({ edit: "/pages/latest/edit/" }));
    render(<FlatpageEditor {...entry} creating />);
    expect(screen.getByLabelText("Entry title").getAttribute("maxlength")).toBe(
        "255",
    );
    fireEvent.click(button("Edit details"));
    fireEvent.change(screen.getByLabelText("Release date"), {
        target: { value: "2026-05-02" },
    });
    fireEvent.click(screen.getByText("N26"));
    fireEvent.click(screen.getByText("Show flair 1"));
    fireEvent.change(screen.getByLabelText("Flair 1 text"), {
        target: { value: "New" },
    });
    fireEvent.change(screen.getByLabelText("Flair 1 colour"), {
        target: { value: "green" },
    });
    fireEvent.click(screen.getByText("Pulse flair 1"));
    fireEvent.click(button("Apply"));
    expect(screen.getByText("2 May 2026")).toBeTruthy();
    expect(screen.getByText("New")).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
    fireEvent.click(button("Preview"));
    await screen.findByTitle("Entry preview");
    const details = {
        date: "2026-05-02",
        tags: ["tag-1"],
        flairs: [
            { active: true, text: "New", colour: "green", pulse: true },
            plainFlair,
        ],
    };
    expect(JSON.parse(post.mock.calls[0][1].body).details).toEqual(details);
    fireEvent.click(button("Publish…"));
    expect(screen.getByText(/N26 dashboard/)).toBeTruthy();
    expect(screen.queryByLabelText("Page path")).toBeNull();
    fireEvent.click(button("Publish entry"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/pages/latest/edit/"),
    );
    expect(post.mock.calls.map(([url]) => url)).toEqual([
        "/preview/",
        "/save/",
        "/publish/",
    ]);
    expect(JSON.parse(post.mock.calls[1][1].body)).toEqual({
        version: "v1",
        draftVersion: 0,
        title: page.title,
        blocks: page.blocks,
        details,
    });
    expect(JSON.parse(post.mock.calls[2][1].body)).toEqual({
        version: "v1",
        draftVersion: 1,
    });
});
it("autosaves tag-only changes to an existing entry and keeps writer access separate", async () => {
    vi.useFakeTimers();
    post.mockResolvedValueOnce(receipt());
    render(<FlatpageEditor {...entry} canPublish={false} />);
    expect(screen.queryByText("Publish…")).toBeNull();
    fireEvent.click(button("Edit details"));
    fireEvent.click(screen.getByText("N26"));
    fireEvent.click(button("Cancel"));
    await advance(2500);
    expect(post).not.toHaveBeenCalled();
    fireEvent.click(button("Edit details"));
    fireEvent.click(screen.getByText("N26"));
    fireEvent.click(button("Apply"));
    await advance(2000);
    expect(post).toHaveBeenCalledTimes(1);
    expect(JSON.parse(post.mock.calls[0][1].body).details).toEqual({
        ...entry.details,
        tags: ["tag-1"],
    });
    expect(screen.getByText("Draft saved")).toBeTruthy();
});
it("prevents publication until a ship date is set", () => {
    render(
        <FlatpageEditor
            {...entry}
            draftVersion={1}
            savedAt="2026-05-02T10:00:00Z"
        />,
    );
    fireEvent.click(button("Edit details"));
    fireEvent.click(button("Clear date"));
    fireEvent.click(button("Apply"));
    expect(button("Publish…").hasAttribute("disabled")).toBe(true);
    expect(screen.getByText("Add a date before publishing.")).toBeTruthy();
});

it("requires explicit removal of a missing tag before publishing", async () => {
    render(
        <FlatpageEditor
            {...entry}
            draftVersion={1}
            savedAt="2026-05-02T10:00:00Z"
            details={{
                date: "2026-04-17",
                tags: ["gone", "tag-1"],
                flairs: [plainFlair, plainFlair],
            }}
        />,
    );
    expect(button("Publish…").hasAttribute("disabled")).toBe(true);
    fireEvent.click(button("Edit details"));
    expect(button("Apply").hasAttribute("disabled")).toBe(true);
    fireEvent.click(button("Remove unavailable tags"));
    fireEvent.click(button("Apply"));
    expect(button("Publish…").hasAttribute("disabled")).toBe(false);
    expect(screen.getByText("N26")).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
});

it("saves date and tags from a recovered entry before later text without publishing", async () => {
    const details = {
        date: "2026-04-17",
        tags: ["tag-1"],
        flairs: [plainFlair, plainFlair],
    };
    const request = {
        version: "live",
        draftVersion: 2,
        title: entry.title,
        blocks: entry.blocks,
        details,
    };
    const later = {
        title: "Later",
        blocks: entry.blocks,
        details: { ...details, date: "2026-04-18" },
    };
    sessionStorage.setItem(
        entry.recoveryKey,
        JSON.stringify({ time: Date.now(), request, later }),
    );
    mockNavigation();
    post.mockResolvedValueOnce(receipt(3)).mockResolvedValueOnce(receipt(4));
    render(<FlatpageEditor {...entry} />);
    expect(
        (screen.getByLabelText("Unsaved text") as HTMLTextAreaElement).value,
    ).toContain("N26");
    fireEvent.click(button("Retry save"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith(page.endpoints.edit),
    );
    expect(post.mock.calls.map(([url]) => url)).toEqual(["/save/", "/save/"]);
    expect(JSON.parse(post.mock.calls[0][1].body)).toEqual(request);
    expect(JSON.parse(post.mock.calls[1][1].body)).toEqual({
        ...later,
        version: "live",
        draftVersion: 3,
    });
});
