import {
    ElementApi,
    RangeApi,
    type Descendant,
    type SlateEditor,
} from "platejs";
import { highlightColour } from "./appearance";
import { features, hasParagraphs, list, prose, type Block } from "./blocks";

const formats = new Map([
    ["strong", "bold"],
    ["b", "bold"],
    ["i", "italic"],
    ["em", "italic"],
    ["u", "underline"],
    ["strike", "strikethrough"],
    ["s", "strikethrough"],
    ["del", "strikethrough"],
    ["code", "code"],
    ["sup", "superscript"],
    ["sub", "subscript"],
]);
type Marks = Record<string, true | string>;

function formatting(element: HTMLElement, inherited: Marks) {
    const marks = { ...inherited };
    const format = formats.get(element.localName);
    if (format) marks[format] = true;
    if (element.localName === "mark") {
        const tone = Array.from(element.classList).find((c) =>
            c.startsWith("highlight-"),
        );
        const colour = highlightColour(tone?.slice(10));
        marks.highlight = colour && colour !== "yellow" ? colour : true;
    }
    const { fontWeight, fontStyle, textDecoration, textDecorationLine } =
        element.style;
    if (fontWeight === "normal" || fontWeight === "400") delete marks.bold;
    if (fontWeight === "bold" || Number(fontWeight) >= 600) marks.bold = true;
    if (fontStyle === "italic") marks.italic = true;
    const decoration = textDecoration + " " + textDecorationLine;
    if (decoration.includes("underline")) marks.underline = true;
    if (decoration.includes("line-through")) marks.strikethrough = true;
    return marks;
}

function linkTarget(element: HTMLElement) {
    const href =
        element.localName === "a"
            ? element.getAttribute("href")
            : element.matches("span.fp-link[data-slate-node]")
              ? element.title
              : null;
    if (href && validLink(href)) return href;
}

export function validLink(href: string) {
    if (
        !href ||
        href.length > 4096 ||
        /[\s\u0000-\u001f\\]/.test(href) ||
        href.startsWith("//")
    )
        return false;
    try {
        const url = new URL(href, "https://gyrinx.app/");
        if (url.username || url.password) return false;
        if (["http:", "https:"].includes(url.protocol))
            return (
                !href.split("/")[0].includes(":") ||
                /^https?:\/\/[^/]/i.test(href)
            );
        return ["mailto:", "tel:"].includes(url.protocol) && !!url.pathname;
    } catch {
        return false;
    }
}

function paragraphs(nodes: Descendant[], type = "p", listRun = false): Block[] {
    const blocks: Block[] = [];
    let line: Descendant[] = [];
    function flush() {
        if (
            line.some(
                (n) =>
                    ElementApi.isElement(n) ||
                    n.text.trim() ||
                    n.text.includes("\n"),
            )
        ) {
            blocks.push({
                type,
                children: line,
                ...(listRun && { listRun: true }),
            });
        }
        line = [];
    }
    for (const node of nodes) {
        if (ElementApi.isElement(node) && node.type !== "a") {
            flush();
            blocks.push(node);
        } else line.push(node);
    }
    flush();
    return blocks;
}

function read(
    node: Node,
    inherited: Marks,
    depth: number,
    listDepth = 0,
    keepSpacing = false,
): Descendant[] {
    if (node.nodeType === Node.TEXT_NODE) {
        const value = node.textContent ?? "";
        return [
            {
                text: keepSpacing ? value : value.replace(/[\t\n\r ]+/g, " "),
                ...inherited,
            },
        ];
    }
    if (
        !(node instanceof HTMLElement) ||
        node.hidden ||
        node.matches(
            "style,script,template,iframe,object,embed,button,noscript,head,title,textarea,[data-slate-zero-width]",
        )
    )
        return [];
    if (depth >= 40)
        throw new RangeError("Pasted content is nested too deeply.");
    const tag = node.localName;
    if (tag === "br") return [{ text: "\n", ...inherited }];
    if (tag === "img")
        return [{ text: node.getAttribute("alt") || "", ...inherited }];
    const marks = formatting(node, inherited);
    const nested = listDepth + Number(list(tag));
    if (nested > 12)
        throw new RangeError("The page supports up to twelve levels of lists.");
    const preserve =
        keepSpacing ||
        tag === "pre" ||
        node.hasAttribute("data-slate-string") ||
        ["pre", "pre-wrap", "break-spaces"].includes(node.style.whiteSpace);
    const children = Array.from(node.childNodes).flatMap((child) =>
        read(child, marks, depth + 1, nested, preserve),
    );
    const href = linkTarget(node);
    if (
        href &&
        children.length &&
        children.every((child) => !ElementApi.isElement(child))
    )
        return [{ type: "a", href, children }];
    if (list(tag)) {
        const rows: Block[] = [];
        for (const child of children) {
            if (!ElementApi.isElement(child)) continue;
            if (child.type === "li") rows.push(child);
            else if (list(child.type) && rows.length)
                rows[rows.length - 1].children.push(child);
        }
        return rows.length ? [{ type: tag, children: rows }] : [];
    }
    if (tag === "li") {
        const content = paragraphs(children, "p", true).map((block) =>
            list(block.type) ? block : { ...block, type: "p" },
        );
        return content.length ? [{ type: "li", children: content }] : [];
    }
    if (Object.hasOwn(prose, tag)) return paragraphs(children, tag);
    if (["div", "section", "article", "td", "th", "tr", "pre"].includes(tag))
        return paragraphs(children);
    return children;
}

function clipboardBlocks(html: string) {
    if (!html || html.length > 2_000_000) return [];
    // A template keeps the clipboard inert. Only the supported text and structure leave it.
    const template = document.createElement("template");
    template.innerHTML = html;
    try {
        const blocks = paragraphs(
            Array.from(template.content.childNodes).flatMap((node) =>
                read(node, {}, 0),
            ),
        );
        return blocks.filter((block) => block.type !== "li");
    } catch (error) {
        if (error instanceof RangeError) return [];
        throw error;
    }
}

function lines(blocks: Block[]): Descendant[] {
    const result: Descendant[] = [];
    for (const block of blocks) {
        if (result.length) result.push({ text: "\n" });
        if (list(block.type)) {
            block.children.forEach((row, index) => {
                if (!ElementApi.isElement(row)) return;
                result.push({
                    text:
                        (index ? "\n" : "") +
                        (block.type === "ol" ? index + 1 + ". " : "• "),
                });
                result.push(...lines(row.children as Block[]));
            });
        } else result.push(...block.children);
    }
    return result;
}

export function insertClipboard(
    editor: SlateEditor,
    data: Pick<DataTransfer, "getData">,
    answer = false,
) {
    const { selection, tf, api } = editor;
    if (!selection) return;
    const blocks = clipboardBlocks(data.getData("text/html"));
    if (!blocks.length) {
        const text = data.getData("text/plain");
        if (text) tf.insertText(text);
        return;
    }
    tf.withNewBatch(() => {
        if (api.isExpanded()) {
            // Deletion can leave the caret inside a link at the far end of the
            // range. Insert at the original start if that point still exists.
            const start = api.pointRef(RangeApi.start(selection), {
                affinity: "backward",
            });
            tf.deleteFragment();
            const point = start.unref();
            if (point) tf.select(point);
        }
        if (!editor.selection) return;
        const current = editor.children[editor.selection.anchor.path[0]];
        const feature = Object.hasOwn(features, current.type);
        if (answer || feature) {
            for (const block of blocks) if (!list(block.type)) block.type = "p";
        }
        const inLink = api.above({
            match: (node) => ElementApi.isElement(node) && node.type === "a",
        });
        if (
            (feature && !hasParagraphs(current)) ||
            api.above({
                match: (node) => ElementApi.isElement(node) && list(node.type),
            }) ||
            inLink ||
            (blocks.length === 1 && blocks[0].type === "p")
        ) {
            const content = lines(blocks);
            tf.insertNodes(
                inLink
                    ? content.flatMap((child) =>
                          ElementApi.isElement(child)
                              ? child.children
                              : [child],
                      )
                    : content,
                { select: true },
            );
        } else {
            const options = {
                hanging: false,
                shouldPreserve: (block: Block) => list(block.type),
            };
            tf.insertFragment(blocks, options);
        }
    });
}
