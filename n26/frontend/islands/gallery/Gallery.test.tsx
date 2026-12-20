import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { Gallery, type GalleryProps } from "./Gallery";

const entry = {
    name: "button",
    href: "/c/button/",
    variants: "/gallery/?component=button",
    examples: [
        {
            slug: "variants",
            title: "Variants",
            implementation: "React" as const,
            preview: "/variants/",
            source: "/c/button/#demo-variants",
        },
        {
            slug: "sizes",
            title: "Sizes",
            preview: "/sizes/",
            source: "/c/button/#demo-sizes",
            implementation: "Cotton" as const,
        },
    ],
};
const props: GalleryProps = {
    groups: [
        {
            heading: "Actions",
            anchor: "actions",
            entries: [
                entry,
                {
                    ...entry,
                    name: "link",
                    href: "/c/link/",
                    examples: [
                        {
                            slug: "basic",
                            title: "Basic",
                            implementation: "React",
                            preview: "/basic/",
                            source: "/c/link/#demo-basic",
                        },
                    ],
                },
            ],
        },
    ],
};

function observeLayout() {
    let resize: () => void = () => {};
    const observe = vi.fn();
    const disconnect = vi.fn();
    vi.stubGlobal(
        "ResizeObserver",
        class {
            constructor(callback: () => void) {
                resize = callback;
            }
            observe = observe;
            disconnect = disconnect;
        },
    );
    return { observe, disconnect, resize: () => resize() };
}

function clickLink(link: HTMLElement, options?: MouseEventInit) {
    // Let React handle the click before preventing jsdom from navigating away.
    document.addEventListener("click", (event) => event.preventDefault(), {
        once: true,
    });
    fireEvent.click(link, options);
}

afterEach(() => {
    vi.unstubAllGlobals();
    history.replaceState(null, "", "/");
});

it("keeps examples adjacent and links to the displayed source", async () => {
    const user = userEvent.setup();
    render(<Gallery {...props} />);
    const frame = screen.getByTitle("link · Basic");
    expect(frame.getAttribute("loading")).toBe("lazy");
    expect(
        screen
            .getByRole("link", { name: "All 2 examples for button" })
            .getAttribute("href"),
    ).toBe(entry.variants);
    expect(screen.getAllByRole("combobox")).toHaveLength(1);
    const picker = screen.getByRole("combobox", { name: "Example for button" });
    expect(screen.getByTitle("button · Variants").getAttribute("src")).toBe(
        "/variants/",
    );
    expect(
        screen.getByRole("link", { name: "React code for button · Variants" })
            .textContent,
    ).toBe("React code");
    await user.selectOptions(picker, "Sizes");
    expect(
        screen.getByRole("link", { name: "Cotton code for button · Sizes" })
            .textContent,
    ).toBe("Cotton code");
    expect(screen.getByTitle("button · Sizes").getAttribute("src")).toBe(
        "/sizes/",
    );
    expect(
        screen
            .getByRole("link", { name: "Cotton code for button · Sizes" })
            .getAttribute("href"),
    ).toBe("/c/button/#demo-sizes");
    expect(
        screen
            .getByRole("link", { name: "Open button · Sizes at full width" })
            .getAttribute("href"),
    ).toBe("/sizes/");
    expect(screen.getByTitle("link · Basic")).toBe(frame);
});

it("restores adjacent choices and keeps the preview and source in step with history", async () => {
    const user = userEvent.setup();
    history.replaceState(
        { other: true },
        "",
        "/gallery/?level=primitives&example.link=sizes",
    );
    observeLayout();
    const length = history.length;
    const groups = [
        { ...props.groups[0], entries: [entry, { ...entry, name: "link" }] },
    ];
    const { unmount } = render(<Gallery groups={groups} />);
    const button = screen.getByRole("combobox", { name: "Example for button" });
    await user.selectOptions(button, "Sizes");
    expect(history.length).toBe(length);
    expect(history.state.other).toBe(true);
    expect(location.search).toBe(
        "?level=primitives&example.link=sizes&example.button=sizes",
    );
    unmount();

    render(<Gallery groups={groups} />);
    expect(screen.getAllByDisplayValue("Sizes")).toHaveLength(2);
    expect(document.activeElement).toBe(
        screen.getByTitle("button · Sizes").closest("article"),
    );
    expect(
        screen
            .getByRole("link", { name: "Cotton code for button · Sizes" })
            .getAttribute("href"),
    ).toBe("/c/button/#demo-sizes");

    history.replaceState(null, "", "?level=primitives&example.button=unknown");
    fireEvent.popState(window);
    expect(screen.getAllByDisplayValue("Variants")).toHaveLength(2);
    expect(screen.getByTitle("button · Variants")).toBeDefined();
    const picker = screen.getByRole("combobox", { name: "Example for button" });
    await user.selectOptions(picker, "Sizes");
    await user.selectOptions(picker, "Variants");
    expect(location.search).toBe("?level=primitives");
});

it("records the card only when a link leaves the gallery in this tab", () => {
    history.replaceState({ other: true }, "", "/gallery/?level=primitives");
    render(<Gallery {...props} />);
    const preview = screen.getByRole("link", {
        name: "Open button · Variants at full width",
    });
    for (const key of ["metaKey", "ctrlKey", "shiftKey", "altKey"]) {
        clickLink(preview, { [key]: true });
    }
    clickLink(preview, { button: 1 });
    preview.setAttribute("target", "_blank");
    clickLink(preview);
    expect(location.hash).toBe("");
    preview.removeAttribute("target");
    clickLink(preview);
    expect(location.hash).toBe("#example:button");
    expect(history.state.other).toBe(true);
    expect(location.search).toBe("?level=primitives");
});

function pairedGallery() {
    const example = entry.examples[0];
    return (
        <Gallery
            groups={[
                {
                    heading: "Button",
                    anchor: "button",
                    href: entry.href,
                    total: 2,
                    pairs: [
                        [
                            {
                                ...entry,
                                implementation: "React",
                                examples: [
                                    {
                                        ...example,
                                        preview: "/react/",
                                        source: "/react/source",
                                    },
                                ],
                            },
                            {
                                ...entry,
                                implementation: "Cotton",
                                examples: [example],
                            },
                        ],
                    ],
                },
            ]}
        />
    );
}

it("groups related implementations and gives each source a distinct name", () => {
    render(pairedGallery());
    expect(
        screen
            .getByRole("group", { name: "Variants" })
            .querySelectorAll("iframe"),
    ).toHaveLength(2);
    expect(
        screen.getByRole("link", { name: "Button" }).getAttribute("href"),
    ).toBe(entry.href);
    expect(screen.getByText("1 of 2 paired")).toBeDefined();
    expect(screen.getAllByText("Variants")).toHaveLength(1);
    expect(
        screen.getByRole("link", { name: "button · Variants · Cotton" }),
    ).toBeDefined();
    expect(
        screen
            .getByRole("link", { name: "Code for button · Variants · React" })
            .getAttribute("href"),
    ).toBe("/react/source");
});

it("restores the reading position within a pair as earlier examples load", () => {
    const { unmount } = render(pairedGallery());
    history.replaceState(
        null,
        "",
        "/gallery/?level=primitives&compare=1#button",
    );
    const pair = screen.getByRole("group", { name: "Variants" });
    vi.spyOn(pair, "getBoundingClientRect").mockReturnValue(
        new DOMRect(0, 220),
    );
    clickLink(
        screen.getByRole("link", {
            name: "Code for button · Variants · React",
        }),
    );
    expect(location.hash).toBe("#example:button:variants");
    expect(location.search).toBe("?level=primitives&compare=1");
    unmount();

    const { resize } = observeLayout();
    const scrollBy = vi.fn();
    vi.stubGlobal("scrollBy", scrollBy);
    render(pairedGallery());
    const restored = screen.getByRole("group", { name: "Variants" });
    expect(document.activeElement).toBe(restored);
    vi.spyOn(restored, "getBoundingClientRect").mockReturnValue(
        new DOMRect(0, 820),
    );
    resize();
    expect(scrollBy).toHaveBeenCalledWith(0, 600);
});

it("keeps a link to documentation if a demonstration is missing", () => {
    render(
        <Gallery
            groups={[
                { ...props.groups[0], entries: [{ ...entry, examples: [] }] },
            ]}
        />,
    );
    expect(
        screen.getByRole("link", { name: "button" }).getAttribute("href"),
    ).toBe("/c/button/");
    expect(screen.getByText("No examples yet.")).toBeDefined();
});

it("leaves an earlier focus choice alone when the gallery finishes loading", () => {
    const { observe } = observeLayout();
    history.replaceState(null, "", "#actions");
    render(<input aria-label="Find a component" />);
    const search = screen.getByRole("textbox");
    search.focus();
    render(<Gallery {...props} />);
    expect(document.activeElement).toBe(search);
    expect(observe).not.toHaveBeenCalled();
});

it("keeps the linked family visible during loading until the reader moves on", () => {
    const { resize, disconnect } = observeLayout();
    history.replaceState(null, "", "#actions");
    const { container } = render(<Gallery {...props} />);
    const family = container.querySelector<HTMLElement>("#actions")!;
    expect(document.activeElement).toBe(family);
    family.scrollIntoView = vi.fn();
    resize();
    expect(family.scrollIntoView).toHaveBeenCalledTimes(1);
    fireEvent.wheel(window);
    expect(disconnect).toHaveBeenCalledOnce();
});

it("keeps ordinary clicks in the sample and allows opening a new tab", () => {
    observeLayout();
    render(
        <Gallery
            groups={[
                {
                    ...props.groups[0],
                    entries: [{ ...entry, document: "<div></div>" }],
                },
            ]}
        />,
    );
    const frame = screen.getByTitle<HTMLIFrameElement>("button · Variants");
    const doc = frame.contentDocument!;
    doc.body.innerHTML =
        '<div data-gallery-example><a href="#target">Link</a></div>';
    fireEvent.load(frame);
    const link = doc.querySelector("a")!;
    expect(fireEvent.click(link)).toBe(false);
    for (const key of ["metaKey", "ctrlKey", "shiftKey", "altKey"]) {
        expect(fireEvent.click(link, { [key]: true })).toBe(true);
    }
    link.target = "_blank";
    expect(fireEvent.click(link)).toBe(true);
});
