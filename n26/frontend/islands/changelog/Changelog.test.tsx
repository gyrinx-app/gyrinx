import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import type { RichTextNode } from "../../ui";
import cotton from "../../generated/cotton.json";
import { Changelog, type ChangelogProps } from "./Changelog";

const body: RichTextNode[] = [
    {
        tag: "p",
        attributes: {},
        children: ["The opening."],
    },
    {
        tag: "ul",
        attributes: {},
        children: [
            {
                tag: "li",
                attributes: {},
                children: [
                    {
                        tag: "strong",
                        attributes: {},
                        children: ["First point"],
                    },
                ],
            },
        ],
    },
];

const index: ChangelogProps = {
    kind: "index",
    title: "Changelog",
    lead: "Changes tagged N26.",
    leadDate: "",
    breadcrumb: null,
    filters: [
        {
            name: "All",
            href: "/changelog/",
            color: "ink",
            current: false,
        },
        {
            name: "N26",
            href: "/changelog/?tag=N26",
            color: "sky",
            current: true,
        },
        {
            name: "N23",
            href: "/changelog/?tag=N23",
            color: "amber",
            current: false,
        },
    ],
    empty: "Nothing tagged N26 yet.",
    entries: [
        {
            id: "new",
            title: "Newest in the menu",
            date: "19 Aug 2026",
            href: "/changelog/new/?tag=N26",
            tags: [
                {
                    name: "N26",
                    href: "/changelog/?tag=N26",
                    color: "sky",
                },
            ],
            body,
        },
        {
            id: "old",
            title: "Oldest in the menu",
            date: "1 Aug 2026",
            href: "/changelog/old/?tag=N26",
            tags: [],
            body: [],
        },
    ],
    body: [],
    tags: [],
    sidebar: [
        {
            title: "Newest in the menu",
            date: "19 Aug 2026",
            href: "/changelog/new/?tag=N26",
            current: false,
            flairs: [],
        },
        {
            title: "Oldest in the menu",
            date: "1 Aug 2026",
            href: "/changelog/old/?tag=N26",
            current: false,
            flairs: [],
        },
    ],
};

it("keeps both flairs inside the menu link and pulses only the selected badge", () => {
    const flairs = [
        { text: "<b>New</b>", colour: "teal", pulse: true },
        { text: "Updated", colour: "violet", pulse: false },
    ] as const;
    render(
        <Changelog
            {...index}
            sidebar={[{ ...index.sidebar[0], flairs: [...flairs] }]}
        />,
    );
    const link = within(menu().getByRole("link"));
    const first = link.getByText("<b>New</b>");
    expect(first.className.trim()).toBe(cotton.badge.teal);
    expect(first.parentElement?.className).toContain(
        "n26-changelog-flair-pulse",
    );
    expect(link.getByText("Updated").parentElement?.className).not.toContain(
        "n26-changelog-flair-pulse",
    );
});

function menu() {
    return within(
        screen.getByRole("navigation", { name: "Changelog entries" }),
    );
}

it("filters the index, previews rich text, and lists entries newest first", () => {
    render(<Changelog {...index} />);
    expect(
        screen.getByRole("heading", { level: 1, name: "Changelog" }),
    ).toBeTruthy();
    expect(screen.getByText("Changes tagged N26.")).toBeTruthy();

    const filters = within(
        screen.getByRole("navigation", { name: "Filter by tag" }),
    );
    const current = filters.getByRole("link", { name: "N26" });
    expect(current.getAttribute("aria-current")).toBe("page");
    expect(current.className).toBe(cotton.badgeLink.solid.sky);
    expect(current.className).toContain("bg-sky-600");
    const resting = filters.getByRole("link", { name: "N23" });
    expect(resting.getAttribute("aria-current")).toBeNull();
    expect(resting.className).toBe(cotton.badgeLink.soft.amber);
    expect(resting.className).toContain("bg-amber-100");
    expect(
        filters.getByRole("link", { name: "All" }).getAttribute("href"),
    ).toBe("/changelog/");

    const titles = screen
        .getAllByRole("heading", { level: 3 })
        .map((heading) => heading.textContent);
    expect(titles).toEqual(["Newest in the menu", "Oldest in the menu"]);
    expect(
        screen
            .getByRole("link", { name: "Newest in the menu" })
            .getAttribute("href"),
    ).toBe("/changelog/new/?tag=N26");

    const preview = document.querySelector(".n26-clamp-2");
    expect(preview?.textContent).toContain("First point");
    expect(preview?.querySelector("strong")?.textContent).toBe("First point");
    expect(preview?.querySelector("script")).toBeNull();
    const entryTag = screen
        .getAllByRole("link", { name: "N26" })
        .find((link) => link.getAttribute("aria-current") !== "page");
    expect(entryTag?.className).toBe(cotton.badgeLink.solid.sky);
    expect(entryTag?.getAttribute("href")).toBe("/changelog/?tag=N26");

    const sidebar = menu();
    expect(
        sidebar
            .getByRole("link", { name: /Newest in the menu/ })
            .getAttribute("href"),
    ).toBe("/changelog/new/?tag=N26");
    expect(
        sidebar.getByRole("link", { name: /Oldest in the menu/ }).className,
    ).not.toContain("is-current");
    expect(sidebar.getByText("19 Aug 2026")).toBeTruthy();
    expect(screen.queryByText(index.empty)).toBeNull();
});

it("says when the filter matches nothing", () => {
    render(<Changelog {...index} entries={[]} />);
    expect(screen.getByText("Nothing tagged N26 yet.")).toBeTruthy();
    expect(screen.queryByRole("heading", { level: 3 })).toBeNull();
    expect(document.querySelector(".n26-clamp-2")).toBeNull();
});

it("shows one entry in full, with its date, tags and the current menu item", () => {
    render(
        <Changelog
            {...index}
            kind="entry"
            title="Newest in the menu"
            lead="19 August 2026"
            leadDate="2026-08-19"
            breadcrumb={[
                { label: "Changelog", href: "/changelog/?tag=N26" },
                { label: "Newest in the menu" },
            ]}
            filters={[]}
            entries={[]}
            body={body}
            tags={index.entries[0].tags}
            sidebar={index.sidebar.map((item) =>
                item.title === "Newest in the menu"
                    ? { ...item, current: true }
                    : item,
            )}
        />,
    );
    expect(
        screen.getByRole("heading", { level: 1, name: "Newest in the menu" }),
    ).toBeTruthy();
    expect(screen.getByText("19 August 2026").tagName).toBe("TIME");
    expect(screen.getByText("19 August 2026").getAttribute("datetime")).toBe(
        "2026-08-19",
    );
    expect(
        screen.getByRole("link", { name: "Changelog" }).getAttribute("href"),
    ).toBe("/changelog/?tag=N26");
    expect(
        screen.queryByRole("navigation", { name: "Filter by tag" }),
    ).toBeNull();
    expect(document.querySelector(".n26-clamp-2")).toBeNull();
    expect(document.querySelector(".rich-text")?.textContent).toContain(
        "The opening.",
    );
    expect(document.querySelector(".changelog-prose strong")?.textContent).toBe(
        "First point",
    );
    expect(document.querySelector(".rich-text strong")?.textContent).toBe(
        "First point",
    );
    const current = menu().getByRole("link", { name: /Newest in the menu/ });
    expect(current.getAttribute("aria-current")).toBe("page");
    expect(current.className).toContain("is-current");
    expect(current.className).toBe(cotton.navlistSidebar.current);
});

it("remembers the sidebar scroll when a menu link is used", () => {
    sessionStorage.clear();
    const first = render(<Changelog {...index} />);
    const nav = screen.getByRole("navigation", { name: "Changelog entries" });
    nav.scrollTop = 48;
    fireEvent.click(menu().getByRole("link", { name: /Oldest in the menu/ }));
    expect(sessionStorage.getItem("cotton-navlist:n26-changelog")).toBe("48");
    expect(sessionStorage.getItem("cotton-navlist-armed:n26-changelog")).toBe(
        "1",
    );
    first.unmount();

    sessionStorage.setItem("cotton-navlist:n26-changelog", "48");
    sessionStorage.setItem("cotton-navlist-armed:n26-changelog", "1");
    render(<Changelog {...index} />);
    expect(
        screen.getByRole("navigation", { name: "Changelog entries" }).scrollTop,
    ).toBe(48);
    expect(
        sessionStorage.getItem("cotton-navlist-armed:n26-changelog"),
    ).toBeNull();
});

it("still shows the changelog when site storage is blocked", () => {
    vi.stubGlobal("sessionStorage", {
        getItem: () => {
            throw new DOMException("blocked", "SecurityError");
        },
        setItem: () => {
            throw new DOMException("blocked", "SecurityError");
        },
        removeItem: () => {
            throw new DOMException("blocked", "SecurityError");
        },
    });
    try {
        render(<Changelog {...index} />);
        expect(
            screen.getByRole("heading", { level: 1, name: "Changelog" }),
        ).toBeTruthy();
        fireEvent.click(
            menu().getByRole("link", { name: /Oldest in the menu/ }),
        );
        expect(screen.getByText("Changes tagged N26.")).toBeTruthy();
    } finally {
        vi.unstubAllGlobals();
    }
});
