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
            title: "Variants",
            implementation: "React" as const,
            preview: "/variants/",
            source: "/c/button/#demo-variants",
        },
        {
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

it("groups related implementations and gives each source a distinct name", () => {
    const example = entry.examples[0];
    render(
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
        />,
    );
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

afterEach(() => vi.unstubAllGlobals());

it("leaves an earlier focus choice alone when the gallery finishes loading", () => {
    const observe = vi.fn();
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe = observe;
            disconnect() {}
        },
    );
    window.history.replaceState(null, "", "#actions");
    try {
        render(<input aria-label="Find a component" />);
        const search = screen.getByRole("textbox");
        search.focus();
        render(<Gallery {...props} />);
        expect(document.activeElement).toBe(search);
        expect(observe).not.toHaveBeenCalled();
    } finally {
        window.history.replaceState(null, "", window.location.pathname);
    }
});

it("keeps the linked family visible during loading until the reader moves on", () => {
    let resized: () => void = () => {};
    const disconnect = vi.fn();
    vi.stubGlobal(
        "ResizeObserver",
        class {
            constructor(callback: () => void) {
                resized = callback;
            }
            observe() {}
            disconnect = disconnect;
        },
    );
    window.history.replaceState(null, "", "#actions");
    try {
        const { container } = render(<Gallery {...props} />);
        const family = container.querySelector<HTMLElement>("#actions")!;
        expect(document.activeElement).toBe(family);
        family.scrollIntoView = vi.fn();
        resized();
        expect(family.scrollIntoView).toHaveBeenCalledTimes(1);
        fireEvent.wheel(window);
        expect(disconnect).toHaveBeenCalledOnce();
    } finally {
        window.history.replaceState(null, "", window.location.pathname);
    }
});

it("keeps ordinary clicks in the sample and allows opening a new tab", () => {
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    );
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
