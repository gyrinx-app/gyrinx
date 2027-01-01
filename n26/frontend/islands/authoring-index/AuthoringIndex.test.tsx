import { render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { AuthoringIndex, type AuthoringIndexProps } from "./AuthoringIndex";

const props: AuthoringIndexProps = {
    title: "Content management",
    destinations: [
        {
            key: "builder",
            label: "Action builder",
            href: "/n26/authoring/action/new/",
            icon: "layout-grid",
            featured: true,
        },
        {
            key: "staged",
            label: "Staged content",
            href: "/n26/authoring/staged/",
            icon: "layers",
            featured: false,
        },
        {
            key: "docs",
            label: "Documentation",
            href: "/n26/authoring/docs/",
            icon: "book-open",
            featured: false,
        },
    ],
    stagedCount: 2,
    families: [
        {
            id: "types-kit",
            label: "Kit",
            kinds: [
                {
                    kind: "weapon",
                    label: "Weapon",
                    href: "/n26/authoring/weapon/",
                    summary: ["A gun a fighter can carry."],
                    count: 4,
                    rows: [],
                },
                {
                    kind: "slot-type",
                    label: "Slot type",
                    href: "/n26/authoring/slot-type/",
                    summary: [],
                    count: 1,
                    rows: [
                        {
                            label: "Gang Legacy",
                            href: "/n26/authoring/slot-type/legacy/",
                            notes: ["Gang", "Pick one"],
                        },
                    ],
                },
            ],
        },
    ],
    switcher: {
        label: "",
        href: "",
        heading: "Kinds of content",
        menuLabel: "Find a content type",
        placeholder: "Search kinds",
        empty: "No kinds match",
        align: "end",
        minWidth: "16rem",
        hotkey: "",
        triggerWords: "Find a type",
        items: [{ label: "Weapons", href: "/n26/authoring/weapon/" }],
        current: "",
        source: "",
        next: null,
    },
};

it("lists destinations, staged count and content types", () => {
    render(<AuthoringIndex {...props} />);
    expect(
        screen.getByRole("heading", { name: "Content management" }),
    ).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Action builder" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/action/new/");
    expect(screen.getByText("2 awaiting publication")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Kit" }).getAttribute("href")).toBe(
        "#types-kit",
    );
    const table = screen.getByRole("table");
    expect(
        within(table)
            .getByRole("link", { name: "Weapon" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/weapon/");
    expect(within(table).getByText("A gun a fighter can carry.")).toBeTruthy();
    expect(within(table).getByText("4")).toBeTruthy();
    expect(
        within(table)
            .getByRole("link", { name: "Gang Legacy" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/slot-type/legacy/");
    expect(within(table).getByText("Gang · Pick one")).toBeTruthy();
    expect(
        screen.getByRole("button", { name: "Find a content type" }),
    ).toBeTruthy();
});

it("says when nothing is staged", () => {
    render(<AuthoringIndex {...props} stagedCount={0} />);
    expect(screen.getByText("Nothing is staged.")).toBeTruthy();
    expect(screen.queryByText("awaiting publication")).toBeNull();
});

it("keeps family jump targets clear of the sticky header", () => {
    render(<AuthoringIndex {...props} />);
    expect(document.getElementById("types-kit")?.className).toContain(
        "scroll-mt-20",
    );
});

it("scrolls to a family named in the address after mount", () => {
    const scrolled = vi.fn();
    const previous = HTMLElement.prototype.scrollIntoView;
    HTMLElement.prototype.scrollIntoView = scrolled;
    window.location.hash = "#types-kit";
    render(<AuthoringIndex {...props} />);
    expect(scrolled).toHaveBeenCalled();
    HTMLElement.prototype.scrollIntoView = previous;
    window.location.hash = "";
});
