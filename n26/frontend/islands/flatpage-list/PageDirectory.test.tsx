import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { PageDirectory, type DirectoryProps } from "./PageDirectory";

const pages: DirectoryProps["pages"] = [
    {
        label: "Guide",
        href: "/edit/1",
        description: "/guide/",
        access: "Public",
        edited: null,
        custom: false,
    },
    {
        label: "Rules",
        href: "/edit/2",
        description: "/guide/play/",
        access: "Groups",
        edited: "2026-12-15T12:00:00Z",
        custom: false,
    },
    {
        label: "News",
        href: "/edit/3",
        description: "/news/",
        access: "Signed in",
        edited: null,
        custom: false,
    },
];
afterEach(() => history.replaceState(null, "", "/"));
const nested = [
    {
        ...pages[0],
        label: "Dice",
        description: "/guide/play/dice/",
        href: "/edit/4",
    },
    ...pages,
    {
        ...pages[0],
        label: "Other",
        description: "/guide/other/",
        href: "/edit/5",
    },
];
const links = () => screen.getAllByRole("link").map((link) => link.textContent);
it("opens the whole path to a result and restores folded branches on clearing search", () => {
    render(<PageDirectory pages={nested} />);
    fireEvent.click(screen.getByRole("button", { name: "Collapse Guide" }));
    expect(links()).toEqual(["Guide", "News"]);
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "PLAY dice" },
    });
    expect(links()).toEqual(["Guide", "Rules", "Dice"]);
    for (const name of ["Collapse Guide", "Collapse Rules"]) {
        expect(
            screen.getByRole("button", { name }).hasAttribute("disabled"),
        ).toBe(true);
    }
    expect(new URLSearchParams(location.search).get("q")).toBe("PLAY dice");
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "missing" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect(location.search).toBe("");
    expect(links()).toEqual(["Guide", "News"]);
    fireEvent.click(screen.getByRole("button", { name: "Expand Guide" }));
    expect(links()).toContain("Dice");
});
it("uses unlinked folders for missing segments and keeps similar paths separate", () => {
    history.replaceState(null, "", "/?q=dice");
    render(
        <PageDirectory
            pages={[
                nested[0],
                { ...pages[0], description: "/guid/" },
                pages[1],
            ]}
        />,
    );
    expect(links()).toEqual(["Rules", "Dice"]);
    expect(screen.getByText("/guide/")).toBeTruthy();
});
it("retains a home page and parents with no trailing slash", () => {
    history.replaceState(null, "", "/?q=rules");
    render(
        <PageDirectory
            pages={[
                { ...pages[2], description: "/" },
                { ...pages[0], description: "/guide" },
                pages[1],
            ]}
        />,
    );
    expect(links()).toEqual(["News", "Guide", "Rules"]);
});

it("keeps a disabled chevron when only the folder title matches", () => {
    render(
        <PageDirectory
            pages={[{ ...pages[0], label: "Handbook" }, pages[1]]}
        />,
    );
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "Handbook" },
    });
    expect(links()).toEqual(["Handbook"]);
    expect(
        screen
            .getByRole("button", { name: "Expand Handbook" })
            .hasAttribute("disabled"),
    ).toBe(true);
});

it("folds every branch and restores the full tree", () => {
    render(<PageDirectory pages={nested} />);
    fireEvent.click(screen.getByRole("button", { name: "Collapse all" }));
    expect(links()).toEqual(["Guide", "News"]);
    fireEvent.click(screen.getByRole("button", { name: "Expand all" }));
    expect(links()).toContain("Dice");
});

it("offers page-specific tools and carries the parent into a new subpage", () => {
    render(
        <PageDirectory
            pages={[{ ...pages[0], settings: "/admin/1/" }]}
            create="/new/"
        />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Actions for Guide" }));
    for (const [name, href] of [
        ["Edit page", "/edit/1"],
        ["View live page", "/guide/"],
        ["New subpage", "/new/?parent=%2Fguide%2F"],
        ["Page settings", "/admin/1/"],
    ]) {
        expect(
            screen.getByRole("menuitem", { name }).getAttribute("href"),
        ).toBe(href);
    }
});

it("keeps pending titles and authors searchable with their live ancestors", () => {
    render(
        <PageDirectory
            pages={[
                pages[0],
                {
                    ...pages[1],
                    draft: "changed",
                    draftTitle: "First battle",
                    savedBy: "Louis",
                },
            ]}
        />,
    );
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "battle louis" },
    });
    expect(links()).toEqual(["Guide", "First battle"]);
    expect(
        screen.getByRole("button", { name: "Actions for First battle" }),
    ).toBeTruthy();
    expect(screen.getAllByText("Draft changes").length).toBeGreaterThan(0);
});

it("shows new drafts once even with missing or duplicate paths and never links a proposed URL", () => {
    const drafts: DirectoryProps["pages"] = [
        "",
        "/guide/",
        "/next/",
        "/next/",
        "/guide/child/",
        "https://example.org/",
    ].map((description, i) => ({
        label: "Note " + i,
        href: "/draft/" + i,
        description,
        draft: "new",
        edited: null,
        savedBy: "A",
    }));
    render(<PageDirectory pages={[pages[0], ...drafts]} create="/new/" />);
    expect(links()).toEqual([
        "Note 0",
        "Note 1",
        "Note 2",
        "Note 3",
        "Note 5",
        "Guide",
        "Note 4",
    ]);
    expect(
        screen.queryByRole("button", { name: "Actions for Note 4" }),
    ).toBeNull();
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "child" },
    });
    expect(links()).toEqual(["Guide", "Note 4"]);
});

it("makes a discarded page recoverable without mixing it into the tree", () => {
    render(
        <PageDirectory
            pages={[
                pages[0],
                {
                    label: "Old copy",
                    draft: "discarded",
                    description: "",
                    href: "/recover/",
                    edited: null,
                },
            ]}
        />,
    );
    expect(screen.getByText("Old copy").closest("details")?.open).toBe(false);
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "old" },
    });
    const link = screen.getByRole("link", { name: "Old copy" });
    expect(link.closest("details")?.open).toBe(true);
    expect(link.getAttribute("href")).toBe("/recover/");
    expect(screen.queryByText("No matching pages")).toBeNull();
});
