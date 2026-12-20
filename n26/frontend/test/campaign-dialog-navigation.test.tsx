import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { applyCampaignChanges } from "../ui";
import { CampaignAssets } from "../islands/campaign-assets/CampaignAssets";
import { CampaignSetup } from "../islands/campaign-setup/CampaignSetup";
import { RecentActivity } from "../islands/campaign-log/CampaignLog";
import { CampaignGangs } from "../islands/campaign-gangs/CampaignGangs";
import { CampaignViewLink } from "../islands/campaign-assets/CampaignViewLink";

test.each([false, true])(
    "an external asset dialog holds the table view until completion (failure=%s)",
    async (failure) => {
        window.history.replaceState(
            null,
            "",
            "/campaign/?sort=name&group=label%3Adivision",
        );
        const user = userEvent.setup();
        let finish: () => void = () => {};
        const open = vi.fn(
            () =>
                new Promise<void>((resolve, reject) => {
                    finish = () =>
                        failure ? reject(new Error("Offline")) : resolve();
                }),
        );
        render(
            <>
                <CampaignGangs
                    href="/campaign/"
                    sort="name"
                    group="label:division"
                    defaultGroup="label:division"
                    counters={[]}
                    labels={[
                        {
                            token: "label:division",
                            label: "Division",
                            colours: {},
                        },
                    ]}
                    gangs={["Rust Kings", "Dust Runners"].map((name) => ({
                        id: name,
                        name,
                        type: "Goliath",
                        artwork: "",
                        owner: null,
                        colour: "",
                        href: `/gang/${encodeURIComponent(name)}/`,
                        rating: 100,
                        credits: 0,
                        wealth: 100,
                        creditsHref: "",
                        removeHref: "",
                        overBudget: false,
                        sortValues: {
                            name: name.toLowerCase(),
                            rating: 100,
                            "label:division": "upper",
                        },
                        labels: ["Upper"],
                        assets: [],
                        rolls: [],
                        counters: [],
                    }))}
                    badges={{}}
                    artwork={{}}
                    onOpenDialog={vi.fn()}
                />
                <CampaignViewLink
                    href="/assets/transfer/"
                    label="Transfer"
                    variant="ghost"
                    className=""
                    dialog
                    onOpenDialog={open}
                />
            </>,
        );
        await user.click(screen.getByRole("link", { name: "Transfer" }));
        expect(
            (screen.getByLabelText("Sort by") as HTMLSelectElement).disabled,
        ).toBe(true);
        expect(
            (screen.getByLabelText("View groups by") as HTMLSelectElement)
                .disabled,
        ).toBe(true);
        fireEvent.click(screen.getByRole("link", { name: "Rating" }));
        fireEvent.change(screen.getByLabelText("View groups by"), {
            target: { value: "" },
        });
        expect(window.location.search).toBe(
            "?sort=name&group=label%3Adivision",
        );
        await act(async () => finish());
        expect(
            (screen.getByLabelText("Sort by") as HTMLSelectElement).disabled,
        ).toBe(false);
        await user.selectOptions(screen.getByLabelText("View groups by"), "");
        await user.click(screen.getByRole("link", { name: "Rating" }));
        expect(window.location.search).toBe("?sort=rating&group=");
        expect(
            screen.getByRole("link", { name: "Transfer" }).getAttribute("href"),
        ).toBe("/assets/transfer/?sort=rating&group=");
    },
);

test("the same roll updates all four sections without replacing the current table controls", () => {
    const href = "/campaign/";
    const search = "?sort=-rating&group=&asset_sort=-income&asset_group=holder";
    history.replaceState(null, "", href + search);
    const gang = {
        id: "kings",
        name: "Rust Kings",
        type: "Goliath",
        artwork: "",
        owner: null,
        colour: "",
        href: "/gang/",
        rating: 100,
        credits: 0,
        wealth: 100,
        creditsHref: "",
        removeHref: "",
        overBudget: false,
        sortValues: { name: "rust kings", rating: 100 },
        labels: [],
        assets: [],
        counters: [],
        rolls: [
            {
                label: "Roll starting territory",
                href: href + "?starting=kings&type=territory",
            },
        ],
    };
    const rival = {
        ...gang,
        id: "runners",
        name: "Dust Runners",
        href: "/gang/runners/",
        sortValues: { name: "dust runners", rating: 100 },
        rolls: [],
    };
    const gangs = {
        href,
        sort: "-rating",
        group: "",
        defaultGroup: "",
        counters: [],
        labels: [],
        gangs: [gang, rival],
        artwork: {},
        badges: {},
    };
    const table = {
        href,
        sort: "-income",
        group: "holder",
        typeId: "territory",
        label: "Territory",
        plural: "Territories",
        holdingCount: "0 held",
        entries: [],
    };
    const setup = {
        storageKey: "campaign-setup:1",
        items: [
            { label: "Invite players", complete: true, href: "/invite/" },
            { label: "Roll territories", complete: false, href: "#assets" },
        ],
    };
    const activity = {
        href,
        logHref: "/log/",
        recordHref: "",
        recent: { acts: [], earlier: "" },
    };
    render(
        <>
            <CampaignGangs {...gangs} onOpenDialog={vi.fn()} />
            <CampaignAssets {...table} />
            <CampaignSetup {...setup} />
            <RecentActivity {...activity} />
        </>,
    );
    const gangSort = screen.getByLabelText("Sort by");
    expect(screen.queryByLabelText("View groups by")).toBeNull();
    expect(screen.getByText("Roll starting territory")).toBeTruthy();
    expect(screen.getByText("Nothing in the log yet.")).toBeTruthy();
    const facts = {
        href,
        gangs: {
            ...gangs,
            gangs: [
                {
                    ...gang,
                    rolls: [],
                    assets: [
                        {
                            label: "Territory",
                            names: [{ name: "Ruins", count: 1, text: "Ruins" }],
                        },
                    ],
                },
                rival,
            ],
        },
        assets: [
            {
                ...table,
                holdingCount: "1 held",
                entries: [
                    {
                        id: "one",
                        href: "/assets/one/",
                        name: "Ruins",
                        assetName: "",
                        boon: "",
                        held: true,
                        holder: "Rust Kings",
                        holderId: "kings",
                        holderHref: "/gang/",
                        actions: [],
                        income: {
                            value: 10,
                            contributed: 10,
                            adjustment: 0,
                            currency: true,
                        },
                        sortValues: {
                            name: "ruins",
                            holder: "rust kings",
                            income: 10,
                        },
                    },
                ],
            },
        ],
        setup: {
            ...setup,
            items: setup.items.map((item) => ({ ...item, complete: true })),
        },
        activity: {
            earlier: "",
            acts: [
                {
                    actor: "You",
                    time: "12:34",
                    datetime: "2026-01-01",
                    spans: [{ text: "rolled a 2." }],
                },
            ],
        },
    };
    expect(applyCampaignChanges({ ...facts, href: "/elsewhere/" })).toBe(false);
    expect(screen.getByText("0 held")).toBeTruthy();
    act(() => {
        expect(applyCampaignChanges(facts)).toBe(true);
    });
    expect(screen.queryByText("Roll starting territory")).toBeNull();
    expect(screen.getAllByText("Ruins").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("1 held")).toBeTruthy();
    expect(screen.getByText("rolled a 2.")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Roll territories" })).toBeNull();
    const completed = screen.getByRole("button", {
        name: "2 done. Show completed setup steps",
    });
    expect(completed.getAttribute("aria-expanded")).toBe("false");
    expect(completed.textContent).toContain("2 done");
    fireEvent.click(completed);
    expect(screen.getAllByLabelText("Complete")).toHaveLength(2);
    fireEvent.click(completed);
    expect(screen.queryByRole("link", { name: "Invite players" })).toBeNull();
    expect(screen.getByLabelText("Sort by")).toBe(gangSort);
    const grouping = screen.getByLabelText("View groups by");
    expect(grouping).toHaveProperty("value", "holder");
    act(() => {
        expect(applyCampaignChanges(facts)).toBe(true);
    });
    expect(screen.getByLabelText("View groups by")).toBe(grouping);

    // The second territory restores the order from the original link.
    const inventory = facts.assets[0];
    const second = { ...inventory.entries[0], id: "two", href: "/assets/two/" };
    act(() => {
        applyCampaignChanges({
            ...facts,
            assets: [
                {
                    ...inventory,
                    holdingCount: "2 held",
                    entries: [...inventory.entries, second],
                },
            ],
        });
    });
    expect(screen.getAllByLabelText("Sort by")[1]).toHaveProperty(
        "value",
        "-income",
    );
    expect(screen.getByLabelText("View groups by")).toBe(grouping);
    expect(location.search).toBe(search);
});
