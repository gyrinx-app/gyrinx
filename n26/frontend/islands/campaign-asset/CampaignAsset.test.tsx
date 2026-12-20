import {
    mountHoldingDialogs,
    holdingForm,
    removeForm,
} from "../../test/holdings";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { CampaignAsset, type CampaignAssetProps } from "./CampaignAsset";

const props: CampaignAssetProps = {
    title: "Ruins by the sump",
    breadcrumbs: [
        { label: "Campaigns", href: "/campaigns/" },
        { label: "Dust Falls", href: "/campaign/#assets" },
        { label: "Ruins by the sump" },
    ],
    actions: [
        {
            label: "Edit",
            href: "/asset/edit/?from=detail",
            variant: "default",
            dialog: true,
        },
        {
            label: "Transfer",
            href: "/asset/transfer/?from=detail",
            variant: "default",
            dialog: true,
        },
        {
            label: "Remove",
            href: "/asset/remove/?from=detail",
            variant: "danger",
            dialog: true,
        },
    ],
    details: {
        kind: "Territory",
        catalogue: "Old Ruins",
        holder: "Rust Kings",
        holderHref: "/gang/rust/",
        created: "11 Dec 2026, 15:44",
        income: {
            value: 30,
            contributed: 30,
            adjustment: 0,
            currency: true,
            showAdjustment: false,
        },
    },
    editor: null,
    choiceContext: null,
    boons: [],
    battles: [],
    history: [
        {
            datetime: "2026-12-11T15:44:00+00:00",
            when: "11 Dec 2026, 15:44",
            text: "Ruins by the sump went to Rust Kings",
        },
    ],
    pages: null,
    csrfToken: "csrf",
};

function renderPage(extra: Partial<CampaignAssetProps> = {}) {
    const onOpenDialog = vi.fn().mockResolvedValue(undefined);
    render(<CampaignAsset {...props} {...extra} onOpenDialog={onOpenDialog} />);
    return { onOpenDialog };
}

it("shows the holding, its income and the ownership line", () => {
    renderPage();
    expect(
        screen.getByRole("heading", { name: "Ruins by the sump" }),
    ).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Rust Kings" }).getAttribute("href"),
    ).toBe("/gang/rust/");
    expect(
        screen.getByText("Added to the campaign 11 Dec 2026, 15:44."),
    ).toBeTruthy();
    expect(screen.getByLabelText("Income breakdown: 30¢")).toBeTruthy();
    expect(
        screen.getByText("Ruins by the sump went to Rust Kings"),
    ).toBeTruthy();
    expect(
        screen.getByText("This territory has not been staked in a battle."),
    ).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Edit" }).getAttribute("href"),
    ).toBe("/asset/edit/?from=detail");
    expect(
        screen.getByRole("link", { name: "Remove" }).getAttribute("href"),
    ).toBe("/asset/remove/?from=detail");
});

it("opens a dialog from the transfer link and leaves modified clicks alone", async () => {
    const user = userEvent.setup();
    const { onOpenDialog } = renderPage();
    const transfer = screen.getByRole("link", { name: "Transfer" });
    fireEvent.click(transfer, { metaKey: true });
    expect(onOpenDialog).not.toHaveBeenCalled();
    await user.click(transfer);
    expect(onOpenDialog).toHaveBeenCalledWith("/asset/transfer/?from=detail");
});

it("keeps the transfer link usable when the dialog does not open", async () => {
    const user = userEvent.setup();
    const onOpenDialog = vi
        .fn()
        .mockRejectedValue(new Error("Dialog unavailable"));
    render(<CampaignAsset {...props} onOpenDialog={onOpenDialog} />);
    await user.click(screen.getByRole("link", { name: "Transfer" }));
    expect(
        await screen.findByText(
            "The form could not load. Reload the page and try again.",
        ),
    ).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Transfer" }).getAttribute("href"),
    ).toBe("/asset/transfer/?from=detail");
});

it("lists a staked battle and pages the ownership history", () => {
    renderPage({
        battles: [
            {
                title: "At the sump",
                href: "/battle/1/",
                date: "11 Dec 2026",
                gangs: "Rust Kings, Ash Vipers",
                outcome: "Winners: Rust Kings",
                transferredTo: "Ash Vipers",
            },
        ],
        pages: {
            previous: "",
            next: "?page=2",
            label: "Page 1 of 2 · 51 changes",
            numbers: [
                { elided: false, label: 1, href: "?page=1", current: true },
                { elided: false, label: 2, href: "?page=2", current: false },
            ],
        },
    });
    expect(
        screen.getByRole("link", { name: "At the sump" }).getAttribute("href"),
    ).toBe("/battle/1/");
    expect(screen.getByText("Transfer recorded to Ash Vipers.")).toBeTruthy();
    expect(screen.getByText("Page 1 of 2 · 51 changes")).toBeTruthy();
    expect(screen.queryByText(/has not been staked/)).toBeNull();
});

it("shows a saved boon choice and its dismiss control", () => {
    renderPage({
        choiceContext: {
            key: "territory:agent:rust:asset@1",
            scope: "agent:rust",
            gangHref: "/gang/rust/",
            signInHref: "/sign-in/",
            csrfToken: "csrf",
            detailUrl: "/asset/",
            saveUrl: "/asset/boons/",
            recoveryKey: "territory-boons:agent:asset",
            dismissals: {},
        },
        boons: [
            {
                name: "Workshop",
                label: "Boon",
                choices: [
                    {
                        key: "boon",
                        label: "Boon",
                        href: "/choose/boon/",
                        dismissHref: "/dismiss/boon/",
                        restoreHref: "",
                        back: "/asset/",
                        resolved: true,
                        full: true,
                        several: false,
                        followsStatus: false,
                        chosen: "Extra income",
                        dismissed: false,
                    },
                ],
                effects: [{ name: "Income", text: "+5¢" }],
            },
        ],
    });
    expect(
        screen.getByRole("link", { name: "Extra income" }).getAttribute("href"),
    ).toBe("/choose/boon/");
    expect(
        screen
            .getByRole("button", { name: "Dismiss Boon" })
            .getAttribute("type"),
    ).toBe("button");
    expect(screen.getByText("+5¢")).toBeTruthy();
    expect(screen.getByText("Extra income").closest("dd")).toBeTruthy();
});

it("shows an em dash when a status boon has no picker", () => {
    const choice = {
        key: "status",
        label: "Status",
        href: "",
        dismissHref: "",
        restoreHref: "",
        back: "",
        resolved: false,
        full: false,
        several: false,
        followsStatus: true,
        chosen: "",
        dismissed: false,
    };
    renderPage({
        boons: [
            { name: "Workshop", label: "", choices: [choice], effects: [] },
        ],
    });
    expect(screen.getByText("—")).toBeTruthy();
    expect(screen.queryByText("Resolve →")).toBeNull();
});

it("renames an asset and shows its updated income", async () => {
    mountHoldingDialogs();
    const user = userEvent.setup();
    const detail = {
        ...props,
        title: "Foundry",
        details: {
            ...props.details,
            income: { ...props.details.income, value: 49, contributed: 49 },
        },
    };
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(Response.json(holdingForm(true)))
        .mockResolvedValueOnce(
            Response.json({ message: "Asset saved.", detail }),
        );
    vi.stubGlobal("fetch", fetcher);
    try {
        render(<CampaignAsset {...props} />);
        await user.click(screen.getByRole("link", { name: "Edit" }));
        const editor = within(await screen.findByRole("dialog"));
        await user.type(editor.getByRole("textbox"), "Foundry");
        await user.type(editor.getByRole("spinbutton"), "49");
        await user.click(editor.getByRole("button", { name: "Save" }));
        expect(
            await screen.findByRole("heading", { name: "Foundry" }),
        ).toBeTruthy();
        expect(
            screen.getByRole("button", { name: "Income breakdown: 49¢" }),
        ).toBeTruthy();
        expect(document.title).toBe("Foundry | Gyrinx");
        expect(fetcher.mock.calls[1][0]).toContain("?from=detail&dialog=1");
        expect(document.activeElement).toBe(
            screen.getByRole("link", { name: "Edit" }),
        );
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});

it("returns to the campaign only after removing the open holding", async () => {
    mountHoldingDialogs();
    const user = userEvent.setup();
    const navigate = vi.fn();
    const nextUrl = "/campaign/?asset_group=holder#assets";
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(Response.json(removeForm(true)))
        .mockResolvedValueOnce(
            Response.json({
                nextUrl,
                requestKey: "remove",
                message: "Removed Foundry.",
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    try {
        render(
            <CampaignAsset
                {...props}

                onNavigate={navigate}
            />,
        );
        await user.click(screen.getByRole("link", { name: "Remove" }));
        const confirmation = within(await screen.findByRole("dialog"));
        expect(navigate).not.toHaveBeenCalled();
        await user.click(confirmation.getByRole("button", { name: "Remove" }));
        expect(navigate).toHaveBeenCalledWith(nextUrl);
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});
