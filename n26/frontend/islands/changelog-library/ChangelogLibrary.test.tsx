import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { ChangelogLibrary, type LibraryProps } from "./ChangelogLibrary";

const items: LibraryProps["items"] = [
    {
        title: "Campaign tools",
        date: "2026-12-31",
        href: "/tools/edit/",
        live: "/tools/",
        copy: "/new/?copy=1",
        tags: ["N26", "Campaigns"],
        status: "changes",
    },
    {
        title: "Starting out",
        date: "2027-01-01",
        href: "/start/edit/",
        live: "/start/",
        tags: ["N23"],
        status: "published",
    },
    {
        title: "Next update",
        date: null,
        href: "/draft/",
        live: null,
        tags: ["N26"],
        status: "draft",
    },
    {
        title: "Older",
        date: "2025-06-30",
        href: "/archive/",
        live: null,
        tags: [],
        status: "archived",
    },
    {
        title: "Unused",
        date: null,
        href: "/discarded/",
        live: null,
        tags: [],
        status: "discarded",
    },
];
afterEach(() => history.replaceState(null, "", "/"));

it("groups entries by release month and keeps non-public work out of live links", () => {
    render(
        <ChangelogLibrary
            csrfToken="csrf"
            items={[...items].sort((a, b) =>
                (b.date ?? "").localeCompare(a.date ?? ""),
            )}
        />,
    );
    expect(screen.getAllByRole("heading").map((el) => el.textContent)).toEqual([
        "January 2027",
        "December 2026",
        "No release date",
    ]);
    expect(
        screen.getByRole("link", { name: "Next update" }).getAttribute("href"),
    ).toBe("/draft/");
    expect(
        screen.getAllByRole("button", { name: /^Actions for / }),
    ).toHaveLength(2);
    fireEvent.click(
        screen.getByRole("button", { name: "Actions for Campaign tools" }),
    );
    expect(
        screen.getByText("View live entry").closest("a")?.getAttribute("href"),
    ).toBe("/tools/");
    const form = screen.getByText("Duplicate live entry").closest("form")!;
    expect(form.getAttribute("action")).toBe("/new/?copy=1");
    expect(new FormData(form).get("csrfmiddlewaretoken")).toBe("csrf");
    expect(screen.queryByText("Older")).toBeNull();
    expect(screen.queryByText("Unused")).toBeNull();
});
it("restores shared filters and clears a search without replacing unrelated parameters", () => {
    history.replaceState(null, "", "/?tag=N26&other=1");
    render(
        <ChangelogLibrary
            csrfToken="csrf"
            items={[...items].sort((a, b) =>
                (b.date ?? "").localeCompare(a.date ?? ""),
            )}
        />,
    );
    expect(screen.queryByText("Starting out")).toBeNull();
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "tool campaign" },
    });
    expect(screen.getByText("Campaign tools")).toBeTruthy();
    expect(screen.queryByText("Next update")).toBeNull();
    fireEvent.change(screen.getByLabelText("Status"), {
        target: { value: "archived" },
    });
    expect(location.search).toContain("status=archived");
    fireEvent.click(screen.getByText("Clear filters"));
    expect(location.search).toBe("?other=1");
    fireEvent.change(screen.getByLabelText("Status"), {
        target: { value: "discarded" },
    });
    expect(
        screen.getByRole("link", { name: "Unused" }).getAttribute("href"),
    ).toBe("/discarded/");
});
