import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { PublicProfile, type PublicProfileProps } from "./PublicProfile";

const base = "/user/@ash-road/";
const row = {
    id: "1",
    name: "Iron Saints",
    href: "/gang/1/",
    type: "Orlock",
    artwork: null,
    colour: "",
    campaignHref: "",
    campaignName: "",
    models: 6,
    rating: 123,
    equipment: 7,
    credits: 20,
    wealth: 150,
    pinKey: "gang:1",
    pinned: false,
};
const listing = {
    base,
    state: { tab: "n23", category: "lists", sort: "name", q: "" },
    groups: [
        {
            edition: "N23",
            items: [
                {
                    href: base + "?tab=n23&category=lists",
                    label: "Lists",
                    current: true,
                    count: 8,
                },
            ],
        },
        {
            edition: "N26",
            items: [
                {
                    href: base + "?tab=n26&category=gangs",
                    label: "Gangs",
                    current: false,
                    count: 0,
                },
            ],
        },
    ],
    title: "Lists",
    empty: "No lists yet.",
    newHref: "",
    gang: true,
    total: 8,
    matches: 8,
    rows: [row],
    sorts: [{ label: "Name", href: base, current: true }],
    pages: null,
    pinUrl: base + "pins/",
};
const props: PublicProfileProps = {
    name: "ash-road",
    joined: "today",
    staff: false,
    badge: "",
    badgeLabel: "",
    picture: "",
    bio: "<script>text</script>",
    location: "",
    contacts: [],
    settings: {
        actionUrl: base + "settings/",
        snapshot: "abc",
        bio: "Painting",
        location: "",
        links: [],
        instagram: "",
        discord: "",
        discordUserId: "",
        colour: "",
        cropMax: 1600,
    },
    shareUrl: base + "?tab=n23",
    actions: [],
    impersonate: "",
    next: base,
    csrfToken: "token",
    listing,
};
afterEach(() => {
    vi.unstubAllGlobals();
    window.history.replaceState(null, "", "/");
});

it("draws the profile badge in the heading at the title size", () => {
    render(
        <PublicProfile
            {...props}
            badge="data:image/svg+xml,badge"
            badgeLabel="Guilder supporter"
        />,
    );
    const heading = screen.getByRole("heading", { name: /ash-road/ });
    const badge = screen.getByRole("img", { name: "Guilder supporter" });
    expect(heading.contains(badge)).toBe(true);
    expect(badge.className).toContain("n26-icon-inline");
    expect(badge.className).toContain("[--n26-icon-size:1em]");
    expect(badge.querySelector("img")?.getAttribute("src")).toBe(
        "data:image/svg+xml,badge",
    );
});
it("shows the profile identity, edition destinations and the persisted gang figures", () => {
    render(<PublicProfile {...props} />);
    expect(screen.getByRole("heading", { name: "ash-road" })).toBeTruthy();
    expect(screen.getByText(props.bio)).toBeTruthy();
    const nav = screen.getByRole("navigation", { name: "Profile contents" });
    expect(within(nav).getAllByRole("link")).toHaveLength(2);
    expect(
        screen.getByRole("link", { name: row.name }).getAttribute("href"),
    ).toBe(row.href);
    expect(screen.getByText("150¢")).toBeTruthy();
    const pin = screen.getByRole("button", {
        name: "Pin Iron Saints to your profile",
    });
    expect(pin.getAttribute("aria-pressed")).toBe("false");
    expect(new FormData(pin.closest("form")!).get("pinned")).toBe("true");
});
it("keeps pins visible to visitors without management controls", () => {
    render(
        <PublicProfile
            {...props}
            settings={null}
            listing={{
                ...listing,
                rows: [{ ...row, pinned: true, pinKey: "" }],
            }}
        />,
    );
    expect(
        screen.queryByRole("button", { name: /profile settings|pin iron/i }),
    ).toBeNull();
    expect(screen.getByLabelText("Pinned")).toBeTruthy();
});
it("searches the full collection and records the query in the address", async () => {
    const user = userEvent.setup();
    const fetch = vi.fn().mockResolvedValue(
        Response.json({
            ...listing,
            state: { ...listing.state, q: "moon" },
            matches: 0,
            rows: [],
        }),
    );
    vi.stubGlobal("fetch", fetch);
    render(<PublicProfile {...props} />);
    await user.type(screen.getByRole("searchbox"), "moon");
    expect(await screen.findByText("No matching lists.")).toBeTruthy();
    expect(window.location.search).toContain("q=moon");
    expect(screen.queryByText(row.name)).toBeNull();
});
it("keeps the draft on rejection, clears the corrected error and discards edits on cancel", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValue(
                Response.json(
                    { errors: { link_0: ["Check this link."] } },
                    { status: 400 },
                ),
            ),
    );
    render(<PublicProfile {...props} />);
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    const settings = screen.getByRole("button", { name: "Profile settings" });
    await user.click(settings);
    await user.type(screen.getByLabelText("Bio"), " again");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByText("Check this link.")).toBeTruthy();
    expect((screen.getByLabelText("Bio") as HTMLTextAreaElement).value).toBe(
        "Painting again",
    );
    await user.type(screen.getByLabelText("Link or email 1"), "a");
    await waitFor(() =>
        expect(screen.queryByText("Check this link.")).toBeNull(),
    );
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(settings);
    expect((screen.getByLabelText("Bio") as HTMLTextAreaElement).value).toBe(
        "Painting",
    );
});
