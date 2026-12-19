import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { GangIndex, type GangIndexProps, type GangRow } from "./GangIndex";

const gang = (over: Partial<GangRow> = {}): GangRow => ({
    id: "ashen",
    name: "The Ashen Choir",
    type: "Escher",
    artwork: { tag: "svg", props: { viewBox: "0 0 24 24" }, children: [] },
    colour: "var(--color-teal-500)",
    href: "/n26/gangs/ashen/",
    owner: "",
    campaignName: "Dust Falls",
    campaignHref: "/n26/campaigns/dust/",
    models: 3,
    rating: 100,
    credits: 40,
    equipment: 5,
    wealth: 145,
    ...over,
});

const props: GangIndexProps = {
    filters: {
        action: "/n26/gangs/",
        query: "",
        noun: "gangs",
        singular: "gang",
        typeOptions: [
            { value: "Escher", label: "Escher" },
            { value: "Goliath", label: "Goliath" },
        ],
        mineOnly: true,
    },
    rows: [
        gang(),
        gang({
            id: "hammers",
            name: "Hammers",
            type: "Goliath",
            href: "/n26/gangs/hammers/",
            colour: "",
            artwork: null,
            campaignHref: "",
            owner: "player",
            credits: null,
            models: 0,
        }),
    ],
    total: 2,
    pages: {
        previous: "",
        next: "?page=2",
        label: "Page 1 of 2",
        numbers: [
            { elided: false, label: 1, href: "?page=1", current: true },
            { elided: false, label: 2, href: "?page=2", current: false },
        ],
    },
    empty: {
        matched: "No gangs match that. Try a shorter search.",
        none: "No gangs yet — ",
        action: "Create one",
        href: "/n26/gangs/new/",
    },
};

it("filters the loaded gangs by type and by what you type", async () => {
    const user = userEvent.setup();
    render(<GangIndex {...props} />);
    expect(screen.getByText(/of 2 gangs/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Type" }));
    await user.click(screen.getByRole("checkbox", { name: "Escher" }));
    await user.click(screen.getByRole("button", { name: "OK" }));
    expect(screen.queryByRole("link", { name: "The Ashen Choir" })).toBeNull();
    expect(screen.getByRole("link", { name: "Hammers" })).toBeTruthy();
    expect(document.body.textContent).toContain("1 of 2 gangs");

    await user.type(
        screen.getByRole("searchbox", { name: "Search gangs" }),
        "nope",
    );
    expect(
        screen.getByText("No gangs match that. Try a shorter search."),
    ).toBeTruthy();
});

it("links the gang name and View gang action to the same sheet", () => {
    render(<GangIndex {...props} />);
    const name = screen.getByRole("link", { name: "The Ashen Choir" });
    expect(name.getAttribute("href")).toBe("/n26/gangs/ashen/");
    expect(
        name.querySelector("[aria-hidden='true']")?.getAttribute("style"),
    ).toContain("var(--color-teal-500)");
    const plain = screen.getByRole("link", { name: "Hammers" });
    expect(plain.querySelector("[aria-hidden='true']")).toBeNull();
    const views = screen.getAllByRole("link", { name: "View gang" });
    expect(views.map((link) => link.getAttribute("href"))).toEqual([
        "/n26/gangs/ashen/",
        "/n26/gangs/hammers/",
    ]);
    expect(screen.queryByRole("button", { name: /Actions for/ })).toBeNull();
    expect(screen.getByText(/· player/)).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Dust Falls" }).getAttribute("href"),
    ).toBe("/n26/campaigns/dust/");
});

it("names the model count and explains unlimited credits", async () => {
    const user = userEvent.setup();
    render(<GangIndex {...props} />);
    expect(
        screen.getAllByRole("img", { name: "Models in the gang" }),
    ).toHaveLength(2);
    const credits = screen.getAllByText("Cr")[1];
    expect(credits.className).toContain("z-10");
    expect(credits.tabIndex).toBe(0);
    act(() => credits.focus());
    expect(screen.getByRole("tooltip").textContent).toBe("Credits");
    await user.tab();
    const unlimited = screen.getByText("—");
    expect(unlimited.className).toContain("z-10");
    expect(document.activeElement).toBe(unlimited);
    expect(screen.getByRole("tooltip").textContent).toBe("Unlimited credits");
});

it("offers founding only when you have no gangs and no search", () => {
    render(
        <GangIndex
            {...props}
            rows={[]}
            total={0}
            pages={null}
            filters={{ ...props.filters, typeOptions: [] }}
        />,
    );
    expect(
        screen.getByRole("link", { name: "Create one" }).getAttribute("href"),
    ).toBe("/n26/gangs/new/");
    expect(screen.queryByRole("navigation", { name: "Pagination" })).toBeNull();
});

it("disables the pager end that has nowhere to go", () => {
    render(<GangIndex {...props} />);
    const pager = screen.getByRole("navigation", { name: "Pagination" });
    const previous = within(pager).getByRole("link", { name: "Previous page" });
    expect(previous.getAttribute("aria-disabled")).toBe("true");
    expect(previous.getAttribute("href")).toBe("#");
    expect(
        within(pager)
            .getByRole("link", { name: "Next page" })
            .getAttribute("href"),
    ).toBe("?page=2");
    expect(screen.getByText("Page 1 of 2")).toBeTruthy();
});

it("submits everyone's gangs without dropping the search", async () => {
    const user = userEvent.setup();
    render(<GangIndex {...props} />);
    const field = screen.getByRole("searchbox", { name: "Search gangs" });
    const form = field.closest("form")!;
    const submissions: FormData[] = [];
    vi.spyOn(form, "requestSubmit").mockImplementation(() => {
        submissions.push(new FormData(form));
    });
    await user.type(field, "ashen");
    await user.click(screen.getByRole("switch", { name: "Your gangs only" }));
    expect(submissions).toHaveLength(1);
    expect(submissions[0].get("q")).toBe("ashen");
    expect(submissions[0].get("everyone")).toBe("1");
    expect(form.getAttribute("action")).toBe("/n26/gangs/");
});
