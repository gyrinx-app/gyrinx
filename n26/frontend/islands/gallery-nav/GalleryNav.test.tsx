import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GalleryNav, type GalleryNavProps } from "./GalleryNav";
import { mount } from "./entry";

const component = (slug: string, group: string, extra = {}) => ({
    slug,
    href: `/n26/design/c/${slug}/`,
    current: false,
    reactLabel: "",
    reactNames: [],
    examples: [],
    parts: 0,
    term: `${slug} c-ui.${slug} ${group}`.toLowerCase(),
    ...extra,
});

const props: GalleryNavProps = {
    standalone: [
        { label: "BulkSelection", href: "/n26/design/react/ui/#BulkSelection" },
    ],
    pages: [
        { label: "Overview", href: "/n26/design/", current: false },
        { label: "Gallery", href: "/n26/design/gallery/", current: false },
        { label: "Tokens", href: "/n26/design/tokens/", current: true },
    ],
    shell: { label: "App shell", href: "/n26/design/shell/" },
    levels: [
        {
            name: "Primitives",
            href: "/n26/design/#primitives",
            current: true,
            families: [
                {
                    name: "Actions",
                    href: "/n26/design/#actions",
                    scope: "",
                    components: [
                        component("button", "Actions", {
                            current: true,
                            parts: 2,
                            reactNames: ["Button", "ButtonLink"],
                            term: "button c-ui.button actions buttonlink",
                            examples: [
                                {
                                    title: "Disabled buttons",
                                    href: "/n26/design/c/button/?source=disabled#demo-disabled",
                                    react: true,
                                },
                                {
                                    title: "Inside a form with validation",
                                    href: "/n26/design/c/button/?source=submit#demo-submit",
                                    react: false,
                                },
                            ],
                        }),
                        component("dropdown", "Actions", {
                            reactLabel: "React adapters",
                        }),
                    ],
                },
            ],
        },
        {
            name: "Compositions",
            href: "/n26/design/#compositions",
            current: false,
            families: [
                {
                    name: "Forms",
                    scope: "Controls",
                    href: "/n26/design/#forms",
                    components: [component("input", "Forms")],
                },
                {
                    name: "Gang roster cards",
                    scope: "Panels",
                    href: "/n26/design/#gang-roster-cards",
                    components: [component("model-card", "Gang roster cards")],
                },
            ],
        },
    ],
};

const filter = () =>
    screen.getByRole("searchbox", { name: "Filter components" });

beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
    vi.restoreAllMocks();
});

describe("gallery nav", () => {
    it("lists the pages, groups and components with the current one marked", () => {
        render(<GalleryNav {...props} />);
        expect(
            screen.getByRole("link", { name: "Overview" }).getAttribute("href"),
        ).toBe("/n26/design/");
        expect(
            screen.getByRole("link", { name: "Gallery" }).getAttribute("href"),
        ).toBe("/n26/design/gallery/");
        expect(screen.getByRole("link", { name: "App shell" })).toBeTruthy();
        expect(
            screen
                .getByRole("link", { name: "Tokens" })
                .getAttribute("aria-current"),
        ).toBe("page");
        expect(
            screen
                .getByRole("link", { name: "Overview" })
                .hasAttribute("aria-current"),
        ).toBe(false);
        const button = screen.getByRole("link", { name: /^button/ });
        expect(button.getAttribute("aria-current")).toBe("page");
        expect(button.className).toContain("nav-current");
        expect(button.textContent).toContain("+2");
        expect(
            screen
                .getByRole("link", { name: /dropdown/ })
                .querySelector("svg")
                ?.getAttribute("aria-label"),
        ).toBe("React adapters");
        expect(button.closest("details")?.open).toBe(true);
        const compositions = screen
            .getByText("Compositions")
            .closest("details");
        expect(compositions?.open).toBe(false);
        expect(
            screen.getByRole("link", { name: "Actions" }).getAttribute("href"),
        ).toBe("/n26/design/#actions");
    });

    it("links a matching React import to its declaration and keeps the component overview", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        await user.type(filter(), "ButtonLink");
        expect(
            screen
                .getByRole("link", { name: "ButtonLink" })
                .getAttribute("href"),
        ).toBe("/n26/design/c/button/#ButtonLink");
        expect(
            screen.getByRole("link", { name: /^button/ }).getAttribute("href"),
        ).toBe("/n26/design/c/button/");
    });

    it("keeps exact names focused on the component and its API", () => {
        render(<GalleryNav {...props} query="Button" />);
        expect(screen.queryByText("Disabled buttons")).toBeNull();
        expect(
            screen.getByRole("link", { name: "Button" }).getAttribute("href"),
        ).toBe("/n26/design/c/button/#Button");
    });

    it("opens matching examples with code in the context of their component", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        expect(screen.queryByText("Disabled buttons")).toBeNull();
        await user.type(filter(), "di");
        expect(screen.queryByText("Disabled buttons")).toBeNull();
        await user.type(filter(), "SABLED");
        const example = screen.getByRole("link", {
            name: "Disabled buttons React code",
        });
        expect(example.getAttribute("href")).toBe(
            "/n26/design/c/button/?source=disabled#demo-disabled",
        );
        const button = screen.getByRole("link", { name: /^button/ });
        expect(example.closest("li")).toBe(button.closest("li"));
        expect(screen.queryByText("Inside a form with validation")).toBeNull();
        await user.clear(filter());
        await user.type(filter(), "with");
        expect(screen.queryByText("Inside a form with validation")).toBeNull();
        await user.clear(filter());
        await user.type(filter(), "inside-a-form");
        expect(
            screen
                .getByRole("link", {
                    name: "Inside a form with validation Cotton code",
                })
                .getAttribute("href"),
        ).toBe("/n26/design/c/button/?source=submit#demo-submit");
        await user.clear(filter());
        expect(screen.queryByText("Inside a form with validation")).toBeNull();
    });

    it("finds React components without a Cotton entry by import name", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        expect(
            screen.queryByRole("link", { name: "BulkSelection" }),
        ).toBeNull();
        await user.type(filter(), "bulkselection");
        expect(
            screen
                .getByRole("link", { name: "BulkSelection" })
                .getAttribute("href"),
        ).toBe("/n26/design/react/ui/#BulkSelection");
        expect(screen.queryByText(/Nothing matches/)).toBeNull();
    });

    it("centres an offscreen entry without moving the document", () => {
        vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(400);
        vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(
            function (this: Element) {
                return this.tagName === "NAV"
                    ? new DOMRect(0, 120, 280, 400)
                    : new DOMRect(0, 800, 280, 32);
            },
        );
        render(<GalleryNav {...props} />);
        expect(screen.getByRole("navigation").scrollTop).toBe(496);
        expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
    });

    it("narrows to matching components, hides empty groups and the pages", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        await user.type(filter(), "  FORMS ");
        expect(screen.queryByRole("link", { name: "Overview" })).toBeNull();
        expect(screen.queryByRole("link", { name: "Actions" })).toBeNull();
        expect(screen.getByRole("link", { name: "input" })).toBeTruthy();
        await user.clear(filter());
        expect(screen.getByRole("link", { name: "Overview" })).toBeTruthy();
        await user.click(screen.getByText("Compositions"));
        expect(
            screen.getAllByRole("link", { name: /button|dropdown|input/ }),
        ).toHaveLength(3);
    });

    it("reopens matching results when a search is narrowed", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        await user.type(filter(), "m");
        const title = screen.getByText("Compositions");
        await user.click(title);
        expect(title.closest("details")?.open).toBe(false);
        await user.type(filter(), "odel");
        expect(
            screen.getByRole("link", { name: "model-card" }).closest("details")
                ?.open,
        ).toBe(true);
    });

    it("hides the pages but keeps every component for a query of spaces", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        await user.type(filter(), "   ");
        expect(screen.queryByRole("link", { name: "Overview" })).toBeNull();
        expect(
            screen.getAllByRole("link", { name: /button|dropdown|input/ }),
        ).toHaveLength(3);
        expect(screen.queryByText(/Nothing matches/)).toBeNull();
    });

    it("reveals the matching purpose and accepts a spaced component name", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        await user.type(filter(), "model card");
        expect(screen.getByText("Panels")).toBeTruthy();
        expect(screen.queryByText("Controls")).toBeNull();
        expect(
            screen.getByRole("link", { name: "model-card" }).closest("details")
                ?.open,
        ).toBe(true);
        await user.clear(filter());
        expect(screen.getByText("Compositions").closest("details")?.open).toBe(
            false,
        );
    });

    it("says what was typed when nothing matches", async () => {
        const user = userEvent.setup();
        render(<GalleryNav {...props} />);
        await user.type(filter(), "zz<b>");
        expect(screen.getByText("Nothing matches “zz<b>”.")).toBeTruthy();
        expect(screen.queryAllByRole("link")).toHaveLength(0);
    });

    it("keeps a filter typed, and focus, before it mounts", async () => {
        const host = document.createElement("div");
        host.innerHTML = '<input id="component-filter" value="inp">';
        document.body.append(host);
        host.querySelector<HTMLInputElement>("#component-filter")!.focus();
        let dispose: () => void;
        await act(async () => {
            dispose = mount(host, props);
        });
        await waitFor(() => expect(filter()).toHaveProperty("value", "inp"));
        expect(document.activeElement).toBe(filter());
        expect(screen.queryByRole("link", { name: /button/ })).toBeNull();
        await act(async () => {
            dispose!();
        });
        host.remove();
    });
});
