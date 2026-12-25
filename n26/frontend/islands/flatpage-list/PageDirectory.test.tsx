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
it("filters by title, path and access, preserves the URL and clears empty results", () => {
    render(<PageDirectory pages={pages} />);
    fireEvent.click(screen.getByRole("button", { name: "Restricted" }));
    expect(screen.queryByRole("link", { name: "News" })).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "PLAY rules" },
    });
    expect(
        screen.getByRole("link", { name: "Rules" }).getAttribute("href"),
    ).toBe("/edit/2");
    expect(screen.queryByRole("link", { name: "News" })).toBeNull();
    expect(location.search).toContain("access=restricted");
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "missing" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(location.search).toBe("");
    expect(screen.getByText("3 of 3 pages")).toBeTruthy();
});
it("sorts by the last published revision", () => {
    render(<PageDirectory pages={pages} />);
    fireEvent.change(screen.getByLabelText("Sort pages"), {
        target: { value: "recent" },
    });
    expect(document.querySelector("section li a")?.textContent).toBe("Rules");
});
