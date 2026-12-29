import { expect, it } from "vitest";
import { createPlateEditor } from "platejs/react";
import { plugins, translateLists, type Block } from "./blocks";
import { insertClipboard } from "./paste";

function page(block: Block = { type: "p", children: [{ text: "" }] }) {
    const editor = createPlateEditor({ plugins, nodeId: true, value: [block] });
    editor.tf.select(editor.api.end([0])!);
    return editor;
}

function paste(
    editor: ReturnType<typeof page>,
    html: string,
    text = "Fallback",
) {
    insertClipboard(editor, {
        getData: (format) => (format === "text/html" ? html : text),
    });
    return translateLists(editor.children, true);
}

it("keeps headings, styled runs, links and nested lists in a single undo step", () => {
    const editor = page();
    const blocks = paste(
        editor,
        '<h2>Trade post</h2><p>Buy <b>gear</b> or <a href="/help/"><i>read</i></a>.</p>' +
            "<ol><li>Tools<ul><li><u>Rope</u></li></ul></li><li>Supplies</li></ol>",
    );
    expect(blocks.map((node) => node.type)).toEqual(["h2", "p", "ol"]);
    expect(blocks.every((node) => !!node.id)).toBe(true);
    expect(blocks[1].children).toMatchObject([
        { text: "Buy " },
        { text: "gear", bold: true },
        { text: " or " },
        {
            type: "a",
            href: "/help/",
            children: [{ text: "read", italic: true }],
        },
        { text: "." },
    ]);
    expect(blocks[2].children).toMatchObject([
        {
            type: "li",
            children: [
                { text: "Tools" },
                {
                    type: "ul",
                    children: [
                        {
                            type: "li",
                            children: [{ text: "Rope", underline: true }],
                        },
                    ],
                },
            ],
        },
        { type: "li", children: [{ text: "Supplies" }] },
    ]);
    editor.tf.undo();
    expect(editor.children).toMatchObject([
        { type: "p", children: [{ text: "" }] },
    ]);
});

it("understands common document formatting without importing font, colour or layout styles", () => {
    const [block] = paste(
        page(),
        '<b style="font-weight:normal"><span style="font-weight:700; font-family:Papyrus; color:red">North</span>' +
            ' <span style="font-style: italic; text-decoration: underline line-through">road</span></b>',
    );
    expect(block.children).toEqual([
        { text: "North", bold: true },
        { text: " " },
        { text: "road", italic: true, underline: true, strikethrough: true },
    ]);
});

it("retains the text and strips unrecognised links, embedded content and clipboard metadata", () => {
    const [block] = paste(
        page(),
        '<p id="copy" data-slate-fragment="foreign"><script>hidden</script><style>h1{color:red}</style>' +
            '<a href="javascript:example()">East</a><iframe src="/no/">Hidden</iframe>' +
            '<a href="//example.org"> road</a><img src="/x" onload="no()" alt=" sign"></p>',
    );
    expect(block.children).toEqual([{ text: "East road sign" }]);
    expect(block.id).not.toBe("copy");
});

it("inserts into an empty Question without replacing it or its title", () => {
    const editor = page({
        type: "faq",
        label: "Where?",
        children: [{ text: "" }],
    });
    const [block] = paste(
        editor,
        '<p>Open <strong>today</strong></p><p><a href="https://example.org/">Times</a></p>',
    );
    expect(block).toMatchObject({ type: "faq", label: "Where?" });
    expect(block.children).toContainEqual({ text: "today", bold: true });
    expect(block.children).toContainEqual(
        expect.objectContaining({ type: "a", href: "https://example.org/" }),
    );
    expect(editor.api.string([])).toBe("Open today\nTimes");
});

it("preserves a list pasted inside a line, with the text on either side", () => {
    const editor = page({ type: "p", children: [{ text: "AB" }] });
    editor.tf.select({ path: [0, 0], offset: 1 });
    const blocks = paste(editor, "<ul><li>One</li><li>Two</li></ul>");
    expect(blocks.map((block) => block.type)).toEqual(["p", "ul", "p"]);
    expect(blocks[0].children).toEqual([{ text: "A" }]);
    expect(blocks[2].children).toEqual([{ text: "B" }]);
    expect(new Set(blocks.map((b) => b.id)).size).toBe(3);
});

it("uses plain text when there is no formatted clipboard data", () => {
    const [block] = paste(page(), "", "A < B\nC & D");
    expect(block.children).toEqual([{ text: "A < B\nC & D" }]);
});

it("keeps real paragraphs and numbered lists in a card and reopens its original inline body unchanged", () => {
    const card = {
        type: "note",
        id: "card",
        label: "Tip",
        children: [{ text: "Start" }],
    };
    const [row] = translateLists([card]);
    expect(translateLists([row], true)).toEqual([card]);
    const editor = page(row);
    const blocks = paste(
        editor,
        "<p> here</p><ol><li>One</li><li>Two</li></ol>",
    );
    expect(blocks).toHaveLength(1);
    expect(blocks[0]).toMatchObject({
        type: "note",
        label: "Tip",
        children: [
            { type: "p", children: [{ text: "Start here" }] },
            {
                type: "ol",
                children: [
                    { type: "li", children: [{ text: "One" }] },
                    { type: "li", children: [{ text: "Two" }] },
                ],
            },
        ],
    });
    expect(translateLists(translateLists(blocks), true)).toEqual(blocks);
});

it("keeps copied headings within the supported paragraphs of a formatted card", () => {
    const [card] = translateLists([
        { type: "faq", id: "card", label: "When?", children: [{ text: "" }] },
    ]);
    const blocks = paste(
        page(card),
        "<h2><strong>On arrival</strong></h2><p>Then deploy.</p>",
    );
    expect(blocks).toMatchObject([
        {
            type: "faq",
            label: "When?",
            children: [
                { type: "p", children: [{ text: "On arrival", bold: true }] },
                { type: "p", children: [{ text: "Then deploy." }] },
            ],
        },
    ]);
});

it("retains the chosen highlight, internal links and inline marks when pasting from the editor", () => {
    const [block] = paste(
        page(),
        '<p><span class="fp-link" data-slate-node="element" title="/help/"><mark class="slate-highlight highlight-blue"><span data-slate-string="true">Guide</span></mark></span> ' +
            '<strong class="slate-bold"><em>today</em></strong></p>',
    );
    expect(block.children).toContainEqual(
        expect.objectContaining({
            type: "a",
            href: "/help/",
            children: [{ text: "Guide", highlight: "blue" }],
        }),
    );
    expect(block.children).toContainEqual({
        text: "today",
        bold: true,
        italic: true,
    });
});

it("keeps list items from common document editors and discards excessive nesting safely", () => {
    const [block] = paste(
        page(),
        "<ul><li><p>Top</p></li><ul><li>Inner</li></ul><li>Next</li></ul>",
    );
    expect(block).toMatchObject({
        type: "ul",
        children: [
            {
                type: "li",
                children: [
                    { type: "p", children: [{ text: "Top" }] },
                    {
                        type: "ul",
                        children: [
                            { type: "li", children: [{ text: "Inner" }] },
                        ],
                    },
                ],
            },
            { type: "li", children: [{ text: "Next" }] },
        ],
    });
    const [nested] = paste(
        page(),
        "<ul><li>".repeat(13) + "Safe" + "</li></ul>".repeat(13),
        "Safe",
    );
    expect(nested).toMatchObject({ type: "p", children: [{ text: "Safe" }] });
});

it("pastes a link label into an existing link without nesting links", () => {
    const editor = page({
        type: "p",
        children: [
            { text: "" },
            { type: "a", href: "/one/", children: [{ text: "Go" }] },
            { text: "" },
        ],
    });
    editor.tf.select({ path: [0, 1, 0], offset: 2 });
    const [block] = paste(editor, '<a href="/two/"><b> back</b></a>');
    expect(block.children[1]).toMatchObject({
        type: "a",
        href: "/one/",
        children: [{ text: "Go" }, { text: " back", bold: true }],
    });
});

it("uses the stored default mark for an explicit yellow clipboard highlight", () => {
    const [block] = paste(
        page(),
        '<mark class="highlight-yellow">Guide</mark>',
    );
    expect(block.children).toEqual([{ text: "Guide", highlight: true }]);
});

it.each([false, true])(
    "splits pasted list items on Enter and leaves the list on an empty item (card %s)",
    (card) => {
        const editor = card
            ? page(
                  translateLists([
                      { type: "faq", label: "Who?", children: [{ text: "" }] },
                  ])[0],
              )
            : page();
        paste(editor, "<ul><li>One</li></ul>");
        editor.tf.select(editor.api.end([])!);
        editor.tf.insertBreak();
        editor.tf.insertText("Two");
        editor.tf.insertBreak();
        editor.tf.insertBreak();
        editor.tf.insertText("After");
        const blocks = translateLists(editor.children, true);
        expect(card ? blocks[0].children : blocks).toMatchObject([
            {
                type: "ul",
                children: [
                    { type: "li", children: [{ text: "One" }] },
                    { type: "li", children: [{ text: "Two" }] },
                ],
            },
            { type: "p", children: [{ text: "After" }] },
        ]);
    },
);

it("keeps hard line breaks from the editor while normalising layout whitespace from websites", () => {
    const blocks = paste(
        page(),
        '<p><span data-slate-string="true">One\nTwo</span></p><p>Three\n  Four</p><p style="white-space:pre-wrap">Five\nSix</p>',
    );
    expect(blocks.map((block) => block.children)).toEqual([
        [{ text: "One\nTwo" }],
        [{ text: "Three Four" }],
        [{ text: "Five\nSix" }],
    ]);
});

it("uses the start of a backward selection when fitting a paste to a card", () => {
    const editor = createPlateEditor({
        plugins,
        nodeId: true,
        value: translateLists([
            { type: "note", label: "Tip", children: [{ text: "Note" }] },
            { type: "p", children: [{ text: "Text" }] },
        ]),
    });
    editor.tf.select({
        anchor: { path: [1, 0], offset: 1 },
        focus: { path: [0, 0, 0], offset: 1 },
    });
    const blocks = paste(editor, "<p>First</p><h2>Middle</h2><p>Last</p>");
    expect(blocks[0].children).toMatchObject([
        { type: "p" },
        { type: "p" },
        { type: "p" },
    ]);
    expect(editor.api.string([])).toBe("NFirstMiddleLastext");
});

it("splits a list item after replacing a selection with a line break", () => {
    const editor = page();
    paste(editor, "<ul><li>One Two</li></ul>");
    editor.tf.select({
        anchor: { path: [0, 0, 0, 0], offset: 3 },
        focus: { path: [0, 0, 0, 0], offset: 4 },
    });
    editor.tf.insertBreak();
    expect(translateLists(editor.children, true)[0].children).toMatchObject([
        { type: "li", children: [{ text: "One" }] },
        { type: "li", children: [{ text: "Two" }] },
    ]);
    editor.tf.undo();
    expect(editor.api.string([])).toBe("One Two");
});

it("does not nest a pasted link inside a partly replaced link", () => {
    const editor = page({
        type: "p",
        children: [
            { text: "Before " },
            { type: "a", href: "/old/", children: [{ text: "old link" }] },
            { text: "" },
        ],
    });
    editor.tf.select({
        anchor: { path: [0, 0], offset: 3 },
        focus: { path: [0, 1, 0], offset: 3 },
    });
    const [block] = paste(editor, '<p>new <a href="/new/">link</a></p>');
    expect(editor.api.string([])).toBe("Befnew link link");
    expect(block.children).toMatchObject([
        { text: "Befnew " },
        { type: "a", href: "/new/", children: [{ text: "link" }] },
        { text: "" },
        { type: "a", href: "/old/", children: [{ text: " link" }] },
        { text: "" },
    ]);
    editor.tf.undo();
    expect(editor.api.string([])).toBe("Before old link");
});

it.each([false, true])(
    "replaces a selection spanning list items with a new item (backwards %s)",
    (backwards) => {
        const editor = page();
        paste(
            editor,
            "<ul><li>Keep this</li><li>Remove entirely</li><li>and that</li></ul>",
        );
        const start = { path: [0, 0, 0, 0], offset: 4 };
        const end = { path: [0, 2, 0, 0], offset: 4 };
        editor.tf.select(
            backwards
                ? { anchor: end, focus: start }
                : { anchor: start, focus: end },
        );
        editor.tf.insertBreak();
        const stored = translateLists(editor.children, true);
        expect(stored).toMatchObject([
            {
                type: "ul",
                children: [
                    { type: "li", children: [{ text: "Keep" }] },
                    { type: "li", children: [{ text: "that" }] },
                ],
            },
        ]);
        expect(editor.selection?.focus.path).toEqual([0, 1, 0, 0]);
        editor.tf.undo();
        expect(editor.api.string([])).toBe("Keep thisRemove entirelyand that");
    },
);
