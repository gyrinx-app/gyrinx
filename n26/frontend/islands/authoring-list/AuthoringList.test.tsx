import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuthoringList, type AuthoringRow } from "./AuthoringList";

const rows: AuthoringRow[] = [
    {
        pk: "1",
        label: "Lasgun",
        qualifier: "House",
        url: "/weapons/1/",
        notes: ["Basic", "15¢"],
        help: "A rifle",
        staged: false,
        search: "lasgun house basic 15¢ a rifle",
    },
    {
        pk: "2",
        label: "Lasgun",
        qualifier: "Trading post",
        url: "/weapons/2/",
        notes: [],
        help: "",
        staged: true,
        search: "lasgun trading post staged",
    },
    {
        pk: "3",
        label: "Autopistol",
        qualifier: "",
        url: "/weapons/3/",
        notes: ["Pistol"],
        help: "",
        staged: false,
        search: "autopistol pistol",
    },
];

function setup(bulkActionUrl: string | null = "/attach/", maxGetLength = 2000) {
    const user = userEvent.setup();
    const view = render(
        <AuthoringList
            rows={rows}
            pluralLabel="weapons"
            bulkActionUrl={bulkActionUrl}
            maxGetLength={maxGetLength}
            csrfToken="masked-token"
        />,
    );
    return {
        user,
        ...view,
        search: screen.getByRole("searchbox", { name: "Search weapons" }),
    };
}

describe("authoring list", () => {
    it("filters the server's full search text and clears with keyboard focus", async () => {
        const { user, search } = setup();
        await user.type(search, "  RIFLE  ");
        expect(screen.getAllByRole("row")).toHaveLength(1);
        expect(
            screen.getByRole("status", { name: "Search results" }).textContent,
        ).toBe("1 of 3 weapons");
        await user.click(screen.getByRole("button", { name: "Clear search" }));
        expect(document.activeElement).toBe(search);
        expect(screen.getAllByRole("row")).toHaveLength(3);
        await user.type(search, "staged");
        expect(screen.getAllByRole("row")).toHaveLength(1);
        expect(
            screen.getByRole("link", { name: "Lasgun" }).getAttribute("href"),
        ).toBe("/weapons/2/");
    });

    it("disables attachment until a selection can be reviewed", async () => {
        const { user } = setup();
        const attach = screen.getByRole<HTMLButtonElement>("button", {
            name: "Attach a modifier",
        });
        expect(attach.disabled).toBe(true);
        expect(
            screen.queryByRole("button", { name: "Clear selection" }),
        ).toBeNull();
        const shown = screen.getByRole("checkbox", {
            name: "Select all shown",
        });
        shown.focus();
        await user.keyboard(" ");
        expect(attach.disabled).toBe(false);
        await user.tab();
        expect(document.activeElement).toBe(
            screen.getByRole("button", { name: "Clear selection" }),
        );
        await user.keyboard("{Enter}");
        expect(document.activeElement).toBe(shown);
        expect(attach.disabled).toBe(true);
        expect(
            screen.getByRole("status", { name: "Selection" }).textContent,
        ).toBe("0 selected");
    });

    it("submits selected IDs even after a filter hides those rows", async () => {
        const { user, search, container } = setup();
        await user.click(
            screen.getByRole("checkbox", { name: "Select Autopistol" }),
        );
        await user.type(search, "house");
        await user.click(
            screen.getByRole("checkbox", { name: "Select all shown" }),
        );
        const form = container.querySelector("form")!;
        expect(form.method).toBe("get");
        expect(form.getAttribute("action")).toBe("/attach/");
        const count = screen.getByRole("status", { name: "Selection" });
        expect(count.textContent).toContain("2 selected");
        expect(count.textContent).toContain("1 hidden by search");
        expect(new FormData(form).getAll("pk")).toEqual(["3", "1"]);
        await user.click(
            screen.getByRole("checkbox", { name: "Select all shown" }),
        );
        expect(new FormData(form).getAll("pk")).toEqual(["3"]);
        expect(count.textContent).toContain("1 selected");
        expect(count.textContent).toContain("1 hidden by search");
        await user.click(screen.getByRole("button", { name: "Clear search" }));
        expect(count.textContent).toBe("1 selected");
        expect(new FormData(form).getAll("pk")).toEqual(["3"]);
    });

    it("posts one complete selection only when the review link would be too long", async () => {
        const { user, container, search } = setup(
            "/attach/",
            "/attach/?pk=1&pk=2".length,
        );
        const form = container.querySelector("form")!;
        await user.click(
            screen.getByRole("checkbox", { name: "Select all shown" }),
        );
        await user.type(search, "pistol");
        expect(form.method).toBe("post");
        expect(Object.fromEntries(new FormData(form))).toEqual({
            csrfmiddlewaretoken: "masked-token",
            intent: "review",
            selection: JSON.stringify(["1", "2", "3"]),
        });
        await user.click(
            screen.getByRole("checkbox", { name: "Select Autopistol" }),
        );
        expect(form.method).toBe("get");
        expect([...new FormData(form)]).toEqual([
            ["pk", "1"],
            ["pk", "2"],
        ]);
    });

    it("can review or clear hidden selections with no matches and keep the search", async () => {
        const { user, search, container } = setup();
        const shown = screen.getByRole<HTMLInputElement>("checkbox", {
            name: "Select all shown",
        });
        const attach = screen.getByRole<HTMLButtonElement>("button", {
            name: "Attach a modifier",
        });
        await user.click(shown);
        await user.type(search, "missing");
        expect(shown.disabled).toBe(true);
        expect(attach.disabled).toBe(false);
        expect(
            screen.getByRole("status", { name: "Selection" }).textContent,
        ).toContain("3 hidden by search");
        const form = container.querySelector("form")!;
        expect(new FormData(form).getAll("pk")).toEqual(["1", "2", "3"]);
        await user.click(
            screen.getByRole("button", { name: "Clear selection" }),
        );
        expect(new FormData(form).getAll("pk")).toEqual([]);
        expect(attach.disabled).toBe(true);
        expect(
            screen.queryByRole("button", { name: "Clear selection" }),
        ).toBeNull();
        expect(document.activeElement).toBe(search);
        expect(screen.getByText("No weapons match that.")).toBeTruthy();
    });

    it("keeps duplicate names independent and reports partial selection", async () => {
        const { user, container } = setup();
        await user.click(
            screen.getByRole("checkbox", {
                name: "Select Lasgun — Trading post",
            }),
        );
        expect(
            (
                screen.getByRole("checkbox", {
                    name: "Select all shown",
                }) as HTMLInputElement
            ).indeterminate,
        ).toBe(true);
        expect(
            new FormData(container.querySelector("form")!).getAll("pk"),
        ).toEqual(["2"]);
    });

    it("has an empty result and exposes no bulk controls without the capability", async () => {
        const { user, search } = setup(null);
        expect(screen.queryByRole("checkbox")).toBeNull();
        expect(
            screen.queryByRole("button", { name: "Attach a modifier" }),
        ).toBeNull();
        await user.type(search, "missing");
        expect(screen.getByText("No weapons match that.")).toBeTruthy();
    });

    it("treats labels as text and keeps the qualifier outside the link", () => {
        const label = '<img src=x onerror="alert(1)">';
        const { container } = render(
            <AuthoringList
                rows={[{ ...rows[0], label }]}
                pluralLabel="weapons"
                bulkActionUrl={null}
                csrfToken=""
                maxGetLength={2000}
            />,
        );
        expect(screen.getByRole("link", { name: label }).textContent).toBe(
            label,
        );
        expect(container.querySelector("img")).toBeNull();
        expect(screen.getByRole("link").textContent).not.toContain("House");
    });
});
