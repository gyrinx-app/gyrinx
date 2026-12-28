import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { createPlateEditor, Plate, PlateContent } from "platejs/react";
import { EditBlock, plugins, type Block } from "./blocks";

afterEach(cleanup);

function show(blocks: Block[]) {
    const editor = createPlateEditor({ plugins, value: blocks });
    const edit = vi.fn();
    const { container } = render(
        <EditBlock.Provider value={edit}>
            <Plate editor={editor}>
                <PlateContent className="fp-body flatpage-prose rich-text" />
            </Plate>
        </EditBlock.Provider>,
    );
    return { container, edit };
}

it("opens a Question with its answer editable and keeps it open when editing the title", () => {
    const question = {
        id: "q",
        type: "faq",
        label: "Who can play?",
        children: [{ text: "Everyone." }],
    };
    const { edit, container } = show([question]);
    const disclosure =
        container.querySelector<HTMLDetailsElement>(".fp-body > details");
    expect(disclosure?.open).toBe(true);
    expect(
        disclosure?.querySelector("summary")?.getAttribute("contenteditable"),
    ).toBe("false");
    expect(disclosure?.querySelector("p")?.textContent).toBe("Everyone.");
    fireEvent.click(screen.getByRole("button", { name: "Edit Who can play?" }));
    expect(edit).toHaveBeenCalledWith(question);
    expect(disclosure?.open).toBe(true);
});

it("renders the reader's headers, disclosures, slide cards and inert actions inside Plate", () => {
    const block = (type: string, attrs: Partial<Block> = {}): Block => ({
        id: type,
        type,
        label: type,
        children: [{ text: "Body" }],
        ...attrs,
    });
    const { container } = show([
        block("note", {
            colour: "sky",
            icon: "Book",
            eyebrow: "Gangs",
            stripe: true,
            glow: true,
        }),
        block("dice"),
        block("expand", { detail: "Extra information" }),
        block("example", { detail: "A worked example" }),
        block("carousel", { items: [["Where?", "Here."]] }),
        block("links", { items: [["Read more", "/rules/"]] }),
        block("email", { action: "Write", recipient: "a@example.org" }),
        block("download", { action: "Get file", href: "/sheet/" }),
    ]);
    const text = (selector: string) =>
        container.querySelector(selector)?.textContent;
    expect(container.querySelector(".striped, .glow")).toBeNull();
    expect(text("aside.feature.hue-sky.icon-Book > header small")).toBe(
        "Gangs",
    );
    expect(text("aside.dice-roll > p")).toBe("Body");
    expect(
        [...container.querySelectorAll("aside > details > summary")].map(
            (el) => el.textContent,
        ),
    ).toEqual(["More information", "Show worked example"]);
    expect(text("ol.slides > li > p")).toBe("Here.");
    expect(text("ul > li > a")).toBe("Read more");
    expect(container.querySelectorAll("aside > a.action")).toHaveLength(2);
    expect(container.querySelector("a[href]")).toBeNull();
});

it("keeps the inline image editable alongside the paragraph text", () => {
    const image = {
        type: "inlineImage",
        src: "/diagram.gif",
        alt: "Diagram",
        children: [{ text: "" }],
    };
    const { edit, container } = show([
        {
            type: "p",
            id: "guide",
            children: [{ text: "Instructions" }, image, { text: "After" }],
        },
    ]);
    expect(container.querySelector(".fp-body img")?.getAttribute("alt")).toBe(
        "Diagram",
    );
    fireEvent.click(screen.getByRole("button", { name: "Edit image" }));
    expect(edit).toHaveBeenCalledWith(expect.objectContaining(image));
});

it("matches the reader's highlights and both kinds of responsive image", () => {
    const image = {
        type: "img",
        id: "poster",
        src: "/poster.png",
        alt: "Map",
        width: "66%",
        mobileWidth: "100%",
        children: [{ text: "" }],
    };
    const { container } = show([
        image,
        {
            type: "p",
            id: "directions",
            children: [
                { text: "Old", highlight: true },
                { text: "New", highlight: "blue" },
                {
                    ...image,
                    id: "inline",
                    type: "inlineImage",
                    mobileWidth: "50%",
                },
            ],
        },
    ]);
    const [original, coloured] = container.querySelectorAll("mark");
    expect(original.className).not.toContain("highlight-");
    expect(coloured.classList.contains("highlight-blue")).toBe(true);
    const [standalone, inline] = container.querySelectorAll("img");
    expect(standalone.getAttribute("width")).toBe("66%");
    expect(standalone.className).toBe("mobile-width-100");
    expect(inline.className).toBe("mobile-width-50");
});

it("renders formatted carousel answers and worked examples without an editor for each row", () => {
    const answer = [
        {
            type: "p",
            children: [
                { text: "Bring ", bold: true },
                {
                    type: "a",
                    href: "/rules/",
                    children: [{ text: "rules", italic: true }],
                },
            ],
        },
        {
            type: "ol",
            children: [{ type: "li", children: [{ text: "Roll" }] }],
        },
    ];
    const { container } = show([
        {
            type: "example",
            id: "example",
            label: "Rules",
            detail: answer,
            children: [{ text: "Intro" }],
        },
        {
            type: "carousel",
            id: "carousel",
            label: "FAQ",
            items: [
                ["What?", answer],
                ["When?", "Later"],
            ],
            children: [{ text: "Intro" }],
        },
    ]);
    for (const root of [".slides > li:first-child", "aside > details"]) {
        expect(container.querySelector(root + " p strong")?.textContent).toBe(
            "Bring ",
        );
        expect(
            container.querySelector(root + " .fp-link em")?.textContent,
        ).toBe("rules");
        expect(container.querySelector(root + " ol li")?.textContent).toBe(
            "Roll",
        );
    }
    expect(
        container.querySelector(".slides > li:last-child p")?.textContent,
    ).toBe("Later");
    expect(container.querySelectorAll("[data-slate-editor]")).toHaveLength(1);
});
