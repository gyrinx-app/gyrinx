import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { captureSuccessToasts } from "../../test/toasts";
import {
    mountHoldingDialogs,
    holdingForm,
    removeForm,
} from "../../test/holdings";
import { CampaignAssets } from "./CampaignAssets";
import { mount as mountAssets } from "./entry";
import {
    assetGroups,
    type AssetEntry,
    type CampaignAssetsProps,
} from "./table";

function entry(
    id: string,
    name: string,
    income: number,
    holder = "",
    holderId = "",
): AssetEntry {
    return {
        id,
        name,
        assetName: "",
        boon: id === "b" ? "Armour" : "Income",
        held: Boolean(holder),
        holder,
        holderId,
        holderHref: `/gang/${holderId}/`,
        href: `/asset/${id}/`,
        income: {
            value: income,
            contributed: income,
            adjustment: 0,
            currency: true,
        },
        sortValues: {
            name: name.toLowerCase(),
            holder: holder.toLowerCase(),
            income,
        },
        actions: holder
            ? []
            : [
                  {
                      label: "Assign",
                      href: `/asset/${id}/assign/`,
                      dialog: true,
                      tone: "default",
                      separatorBefore: false,
                  },
              ],
    };
}
function props(): CampaignAssetsProps {
    return {
        label: "Territory",
        plural: "Territories",
        typeId: "territory",
        href: "/campaign/",
        sort: "name",
        group: "status",
        entries: [
            entry("b", "Ruins", 20, "Zulu", "z"),
            entry("c", "Workshop", 30),
            entry("a", "Ruins", 10, "Alpha", "a"),
            entry("d", "Cave", 5),
        ],
    };
}
beforeEach(() =>
    window.history.replaceState(null, "", "/campaign/?sort=-rating&group="),
);

test.each([
    ["name", ["d", "a", "b", "c"]],
    ["-name", ["c", "a", "b", "d"]],
    ["income", ["d", "a", "b", "c"]],
    ["-income", ["c", "b", "a", "d"]],
    ["holder", ["a", "b", "d", "c"]],
    ["-holder", ["d", "c", "b", "a"]],
])("%s sorting retains separate copies and their facts", (sort, expected) => {
    const data = props();
    const groups = assetGroups(data, { sort: sort as string, group: "" });
    expect(groups[0].rows.map((row) => row.id)).toEqual(expected);
    expect(groups[0].rows.find((row) => row.id === "b")?.boon).toBe("Armour");
    expect(data.entries.map((row) => row.id)).toEqual(["b", "c", "a", "d"]);
});

test.each([
    [
        "holder",
        "status",
        [
            ["held", ["a", "b"]],
            ["unclaimed", ["d", "c"]],
        ],
    ],
    [
        "-holder",
        "status",
        [
            ["unclaimed", ["d", "c"]],
            ["held", ["b", "a"]],
        ],
    ],
    [
        "holder",
        "holder",
        [
            ["a", ["a"]],
            ["z", ["b"]],
            ["unclaimed", ["d", "c"]],
        ],
    ],
    [
        "-holder",
        "holder",
        [
            ["unclaimed", ["d", "c"]],
            ["z", ["b"]],
            ["a", ["a"]],
        ],
    ],
])(
    "%s sorting orders %s groups in the same direction",
    (sort, group, expected) => {
        expect(
            assetGroups(props(), {
                sort: sort as string,
                group: group as string,
            }).map((group) => [group.id, group.rows.map((row) => row.id)]),
        ).toEqual(expected);
    },
);

test.each(["holder", "-holder"])(
    "%s sorting keeps same-named gangs separate and territories alphabetical",
    (sort) => {
        const data = props();
        const held = data.entries.filter((entry) => entry.held);
        for (const entry of held) {
            entry.holder = "Same name";
            entry.sortValues.holder = "same name";
        }
        data.entries.push(entry("e", "Cave", 5, "Same name", "a"));
        const groups = assetGroups(data, { sort, group: "holder" });
        expect(groups.map((group) => group.id)).toEqual(
            sort === "holder"
                ? ["a", "z", "unclaimed"]
                : ["unclaimed", "z", "a"],
        );
        expect(
            groups.find((group) => group.id === "a")?.rows.map((row) => row.id),
        ).toEqual(["e", "a"]);
    },
);

test("Held by headers reverse group order and restore it from the URL", async () => {
    const user = userEvent.setup();
    render(
        <CampaignAssets {...props()} group="holder" onOpenDialog={vi.fn()} />,
    );
    const groupLabels = () =>
        screen
            .getAllByRole("rowheader")
            .filter((node) => node.getAttribute("scope") === "rowgroup")
            .map((node) => node.textContent);
    await user.click(screen.getByRole("link", { name: "Held by" }));
    const ascendingUrl = window.location.href;
    expect(groupLabels()).toEqual([
        "Alpha · 1 territory",
        "Zulu · 1 territory",
        "Unclaimed · 2 territories",
    ]);
    expect(new URL(ascendingUrl).searchParams.get("asset_sort")).toBe("holder");
    await user.click(screen.getByRole("link", { name: "Held by" }));
    expect(groupLabels()).toEqual([
        "Unclaimed · 2 territories",
        "Zulu · 1 territory",
        "Alpha · 1 territory",
    ]);
    expect(new URL(window.location.href).searchParams.get("asset_sort")).toBe(
        "-holder",
    );
    act(() => {
        window.history.replaceState(null, "", ascendingUrl);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(groupLabels()).toEqual([
        "Alpha · 1 territory",
        "Zulu · 1 territory",
        "Unclaimed · 2 territories",
    ]);
});

test("default and holder groups put unclaimed first without merging same-named gangs", () => {
    const data = props();
    expect(
        assetGroups(data, { sort: "name", group: "status" }).map((group) => [
            group.label,
            group.rows.map((row) => row.id),
        ]),
    ).toEqual([
        ["Unclaimed", ["d", "c"]],
        ["Held", ["a", "b"]],
    ]);
    for (const row of data.entries)
        if (row.held) {
            row.holder = "Same name";
            row.sortValues.holder = "same name";
        }
    const groups = assetGroups(data, { sort: "-income", group: "holder" });
    expect(groups.map((group) => group.label)).toEqual([
        "Unclaimed",
        "Same name",
        "Same name",
    ]);
    expect(groups.map((group) => group.rows.length)).toEqual([2, 1, 1]);
});

test("one territory keeps its saved sort in grouping and detail links", async () => {
    const user = userEvent.setup();
    const data = props();
    data.entries = [data.entries[0]];
    window.history.replaceState(
        null,
        "",
        "/campaign/?sort=-rating&group=&asset_sort=-income&asset_group=status",
    );
    render(<CampaignAssets {...data} sort="-income" onOpenDialog={vi.fn()} />);
    expect(screen.queryByLabelText("Sort by")).toBeNull();
    expect(screen.queryByRole("link", { name: "Income" })).toBeNull();
    await user.selectOptions(screen.getByLabelText("View groups by"), "holder");
    expect(window.location.search).toBe(
        "?sort=-rating&group=&asset_sort=-income&asset_group=holder",
    );
    expect(
        screen.getByRole("link", { name: "Ruins" }).getAttribute("href"),
    ).toBe("/asset/b/" + window.location.search);
});

test("headers and grouping change in place, preserve gang state and restore on Back", async () => {
    const user = userEvent.setup();
    render(<CampaignAssets {...props()} onOpenDialog={vi.fn()} />);
    const region = screen.getByRole("region", {
        name: "Territories inventory",
    });
    await user.selectOptions(
        within(region).getByRole("combobox", { name: "View groups by" }),
        "",
    );
    await user.click(within(region).getByRole("link", { name: "Income" }));
    await user.click(within(region).getByRole("link", { name: "Income" }));
    expect(window.location.search).toBe(
        "?sort=-rating&group=&asset_sort=-income&asset_group=",
    );
    expect(
        within(region)
            .getByRole("columnheader", { name: "Income" })
            .getAttribute("aria-sort"),
    ).toBe("descending");
    expect(
        within(region)
            .getAllByRole("rowheader")
            .map((node) => node.textContent),
    ).toEqual(["Workshop", "Ruins", "Ruins", "Cave"]);
    act(() => {
        window.history.replaceState(
            null,
            "",
            "/campaign/?sort=-wealth&group=&asset_sort=name&asset_group=holder",
        );
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(
        within(region).getByRole("rowheader", {
            name: "Unclaimed · 2 territories",
        }),
    ).toBeTruthy();
    expect(
        within(region).getByRole("rowheader", { name: "Alpha · 1 territory" }),
    ).toBeTruthy();
    expect(
        within(region)
            .getByRole("link", { name: "Workshop" })
            .getAttribute("href"),
    ).toContain("sort=-wealth");
});

test("dialog actions keep the view, pause sorting and show failures", async () => {
    const user = userEvent.setup();
    let reject!: (reason: Error) => void;
    const opening = new Promise<void>((_, fail) => {
        reject = fail;
    });
    const open = vi.fn().mockReturnValue(opening);
    render(<CampaignAssets {...props()} onOpenDialog={open} />);
    await user.click(
        screen.getByRole("button", { name: "Actions for Workshop" }),
    );
    const assign = screen.getByRole("menuitem", { name: "Assign" });
    fireEvent.click(assign, { ctrlKey: true });
    expect(open).not.toHaveBeenCalled();
    await user.click(
        screen.getByRole("button", { name: "Actions for Workshop" }),
    );
    await user.click(screen.getByRole("menuitem", { name: "Assign" }));
    expect(open).toHaveBeenCalledWith(
        "/asset/c/assign/?sort=-rating&group=&asset_sort=name&asset_group=status",
    );
    expect(
        (screen.getByRole("combobox", { name: "Sort by" }) as HTMLSelectElement)
            .disabled,
    ).toBe(true);
    await act(async () => reject(new Error("offline")));
    expect(screen.getByRole("alert").textContent).toContain(
        "The form could not load.",
    );
    expect(
        (screen.getByRole("combobox", { name: "Sort by" }) as HTMLSelectElement)
            .disabled,
    ).toBe(false);
});

test("external gang views refresh every inventory action link and pending dialogs pause headers", async () => {
    const user = userEvent.setup();
    render(<CampaignAssets {...props()} onOpenDialog={vi.fn()} />);
    const request = {};
    act(() => {
        window.history.replaceState(
            null,
            "",
            "/campaign/?sort=-wealth&group=&asset_sort=name&asset_group=status",
        );
        window.dispatchEvent(new Event("n26:location-changed"));
        window.dispatchEvent(
            new CustomEvent("n26:campaign-dialog-request", {
                detail: { request, pending: true },
            }),
        );
    });
    expect(
        screen.getByRole("link", { name: "Workshop" }).getAttribute("href"),
    ).toContain("sort=-wealth");
    await user.click(screen.getByRole("link", { name: "Income" }));
    expect(
        screen
            .getByRole("columnheader", { name: "Territory" })
            .getAttribute("aria-sort"),
    ).toBe("ascending");
    act(() =>
        window.dispatchEvent(
            new CustomEvent("n26:campaign-dialog-request", {
                detail: { request, pending: false },
            }),
        ),
    );
    await user.click(screen.getByRole("link", { name: "Income" }));
    expect(
        screen
            .getByRole("columnheader", { name: "Income" })
            .getAttribute("aria-sort"),
    ).toBe("ascending");
});

test("Back dismisses a roll dialog and restores inventory preferences with no gang island", async () => {
    const user = userEvent.setup();
    const host = document.createElement("div");
    host.id = "n26-campaign-assets";
    const root = document.createElement("div");
    host.append(root);
    const outside = document.createElement("div");
    outside.id = "n26-roll-dialog-host";
    document.body.append(host, outside);
    const initialUrl = window.location.pathname + window.location.search;
    let dispose = () => {};
    act(() => {
        dispose = mountAssets(root, props());
    });
    try {
        await user.selectOptions(screen.getByLabelText("Sort by"), "-income");
        const dialogUrl = window.location.pathname + window.location.search;
        const dialog = document.createElement("dialog");
        dialog.setAttribute("open", "");
        dialog.close = vi.fn((reason?: string) => {
            dialog.removeAttribute("open");
            if (reason !== "n26-history")
                window.history.replaceState({}, "", dialogUrl);
        });
        outside.append(dialog);
        act(() => {
            window.history.replaceState({ htmx: false }, "", initialUrl);
            window.dispatchEvent(new PopStateEvent("popstate"));
        });
        expect(dialog.close).toHaveBeenCalledWith("n26-history");
        expect(dialog.hasAttribute("open")).toBe(false);
        expect(
            (screen.getByLabelText("Sort by") as HTMLSelectElement).value,
        ).toBe("name");
        expect(window.location.pathname + window.location.search).toBe(
            initialUrl,
        );
    } finally {
        act(() => dispose());
        host.remove();
        outside.remove();
    }
});

test("cancelled dialogs keep modified header navigation on the campaign", async () => {
    const user = userEvent.setup();
    const returnUrl = window.location.pathname + window.location.search;
    const open = vi.fn(async (href: string) => {
        window.history.replaceState({}, "", href);
    });
    render(<CampaignAssets {...props()} onOpenDialog={open} />);
    await user.click(
        screen.getByRole("button", { name: "Actions for Workshop" }),
    );
    await user.click(screen.getByRole("menuitem", { name: "Assign" }));
    window.history.replaceState({}, "", returnUrl);
    const header = screen.getByRole("link", { name: "Income" });
    expect(header.getAttribute("href")).toBe(
        "/campaign/?sort=-rating&group=&asset_sort=income&asset_group=status",
    );
    fireEvent.click(header, { ctrlKey: true });
    expect(window.location.pathname + window.location.search).toBe(returnUrl);
});

test.each([
    { group: "status", afterSave: "covered" },
    { group: "", afterSave: "covered" },
    { group: "holder", afterSave: "no actions" },
    { group: "holder", afterSave: "visible" },
    { group: "", afterSave: "moved on" },
])(
    "returns to the holding after a dialog (group '$group', $afterSave)",
    checkReturnToHolding,
);

async function checkReturnToHolding({
    group,
    afterSave,
}: {
    group: string;
    afterSave: string;
}) {
    const keepMenu = afterSave !== "no actions";
    const toasts = captureSuccessToasts();
    const user = userEvent.setup();
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    const page = {
        requestKey: "claim",
        recoveryKey: "claim-c",
        revision: "1",
        title: "Assign Workshop",
        verb: "Assign",
        action: "/asset/c/assign/",
        csrfToken: "token",
        cancelUrl: "/campaign/",
        legend: "Gang",
        errors: [],
        membershipErrors: [],
        gangs: [{ value: "a", label: "Alpha", description: "", checked: true }],
    };
    const table = props();
    table.entries[1] = {
        ...entry("c", "Workshop", 30, "Alpha", "a"),
        actions: [
            {
                ...table.entries[1].actions[0],
                label: "Transfer",
                href: "/asset/c/transfer/",
            },
        ],
    };
    if (!keepMenu) table.entries[1].actions = [];
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(Response.json(page))
        .mockResolvedValueOnce(Response.json(page))
        .mockResolvedValueOnce(
            Response.json({
                requestKey: "claim",
                message: "Assigned Workshop.",
                table,
                nextUrl: "/campaign/",
            }),
        );
    vi.stubGlobal("fetch", fetchMock);
    let complete!: () => void;
    const refresh = new Promise<void>((resolve) => {
        complete = resolve;
    });
    const reveal = vi.fn();
    const originalHit = document.elementFromPoint;
    const originalScroll = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = reveal;
    try {
        render(
            <CampaignAssets
                {...props()}
                sort="holder"
                group={group}
                refresh={() => refresh}
            />,
        );
        const menu = () =>
            screen.getByRole("button", { name: "Actions for Workshop" });
        const open = async () => {
            await user.click(menu());
            await user.click(screen.getByRole("menuitem", { name: "Assign" }));
            await screen.findByRole("dialog");
        };
        await open();
        await user.click(screen.getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(document.activeElement).toBe(menu()));
        expect(toasts).toHaveLength(0);
        expect(reveal).not.toHaveBeenCalled();
        await open();
        await user.click(screen.getByRole("button", { name: "Assign" }));
        await waitFor(() => expect(toasts).toEqual(["Assigned Workshop."]));
        const target = keepMenu
            ? menu()
            : screen.getByRole("link", { name: "Workshop" });
        if (keepMenu) expect(target.closest("fieldset")?.disabled).toBe(true);
        const elsewhere = screen.getByRole("link", { name: "Cave" });
        if (afterSave === "moved on") elsewhere.focus();
        // The success message appears on the frame after saving.
        let covered = false;
        const hit = vi.fn(() => (covered ? null : target));
        document.elementFromPoint = hit;
        requestAnimationFrame(() => {
            covered = afterSave !== "visible";
        });
        await act(async () => complete());
        if (afterSave === "moved on") {
            expect(document.activeElement).toBe(elsewhere);
            expect(reveal).not.toHaveBeenCalled();
            return;
        }
        await waitFor(() => expect(document.activeElement).toBe(target));
        await waitFor(() => expect(hit).toHaveBeenCalled());
        if (afterSave === "visible") {
            expect(reveal).not.toHaveBeenCalled();
        } else {
            expect(reveal.mock.contexts).toEqual([target]);
            expect(reveal).toHaveBeenCalledWith({
                block: "center",
                inline: "nearest",
            });
        }
        if (keepMenu) {
            await user.keyboard("{Enter}");
            expect(
                screen.getByRole("menuitem", { name: "Transfer" }),
            ).toBeTruthy();
        }
    } finally {
        document.elementFromPoint = originalHit;
        Element.prototype.scrollIntoView = originalScroll;
        vi.unstubAllGlobals();
    }
}

test("keyboard dialog requests retain the actions button as their focus return target", async () => {
    const user = userEvent.setup();
    let focusAtRequest: Element | null = null;
    const open = vi.fn(async () => {
        focusAtRequest = document.activeElement;
        throw new Error("offline");
    });
    render(<CampaignAssets {...props()} onOpenDialog={open} />);
    const button = screen.getByRole("button", { name: "Actions for Workshop" });
    button.focus();
    await user.keyboard("{Enter}");
    expect(document.activeElement).toBe(
        screen.getByRole("menuitem", { name: "Assign" }),
    );
    await user.keyboard("{Enter}");
    expect(open).toHaveBeenCalledOnce();
    expect(focusAtRequest).toBe(button);
    await waitFor(() => expect(document.activeElement).toBe(button));
    expect(screen.getByRole("alert").textContent).toContain(
        "The form could not load.",
    );
});

test("edits and removes a holding without losing sort or group", async () => {
    const user = userEvent.setup();
    mountHoldingDialogs();
    const table = props();
    const workshop = table.entries[1];
    workshop.actions.push({
        ...workshop.actions[0],
        label: "Edit",
        href: "/asset/c/edit/",
    });
    const foundry = entry("c", "Foundry", 48);
    foundry.actions.push({
        ...foundry.actions[0],
        label: "Remove",
        tone: "danger",
        href: "/asset/c/remove/",
    });
    const saved = { ...table, entries: [foundry, table.entries[3]] };
    function changes(inventory: CampaignAssetsProps) {
        return {
            href: "/campaign/",
            assets: [inventory],
            gangs: { gangs: [], labels: [], counters: [] },
            activity: { acts: [] },
            setup: null,
        };
    }
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(Response.json(holdingForm()))
        .mockResolvedValueOnce(
            Response.json({ message: "Asset saved.", changes: changes(saved) }),
        )
        .mockResolvedValueOnce(Response.json(removeForm()))
        .mockResolvedValueOnce(
            Response.json({
                message: "Removed Foundry.",
                requestKey: "remove",
                changes: changes({ ...saved, entries: [table.entries[3]] }),
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    const toasts = captureSuccessToasts();
    try {
        render(<CampaignAssets {...table} />);
        await user.click(screen.getByRole("link", { name: "Income" }));
        const before = location.search;
        await user.click(
            screen.getByRole("button", { name: "Actions for Workshop" }),
        );
        await user.click(screen.getByRole("menuitem", { name: "Edit" }));
        const editor = within(await screen.findByRole("dialog"));
        await user.type(editor.getByRole("textbox"), "Foundry");
        await user.type(editor.getByRole("spinbutton"), "48");
        await user.click(editor.getByRole("button", { name: "Save" }));
        expect(fetcher.mock.calls[1][1].body.get("income")).toBe("48");
        const actions = await screen.findByRole("button", {
            name: "Actions for Foundry",
        });
        expect(
            screen.getByRole("button", { name: "Income breakdown: 48¢" }),
        ).toBeTruthy();
        await user.click(actions);
        await user.click(screen.getByRole("menuitem", { name: "Remove" }));
        await user.click(
            within(await screen.findByRole("dialog")).getByRole("button", {
                name: "Remove",
            }),
        );
        await waitFor(() =>
            expect(document.activeElement).toBe(
                screen.getByRole("button", { name: "Actions for Cave" }),
            ),
        );
        expect(screen.queryByText("Foundry")).toBeNull();
        expect(fetcher.mock.calls[3][1].body.get("revision")).toBe("checked");
        expect(toasts).toEqual(["Asset saved.", "Removed Foundry."]);
        expect(location.search).toBe(before);
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});

test("reviewing a conflict refreshes the table before reopening the form", async () => {
    mountHoldingDialogs();
    const user = userEvent.setup();
    const table = props();
    const workshop = table.entries[1];
    workshop.actions.push({
        ...workshop.actions[0],
        label: "Edit",
        href: "/asset/c/edit/",
    });
    const latest = holdingForm();
    latest.values = { name: "Foundry", income: "65", snapshot: "new" };
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(Response.json(holdingForm()))
        .mockResolvedValueOnce(
            Response.json(
                {
                    code: "revision_conflict",
                    errors: { __all__: ["This asset has changed."] },
                    current: { name: "Foundry", income: 65 },
                },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(Response.json(latest));
    vi.stubGlobal("fetch", fetcher);
    const refresh = vi.fn(async () => {
        expect(fetcher).toHaveBeenCalledTimes(2);
    });
    try {
        render(<CampaignAssets {...table} refresh={refresh} />);
        await user.click(
            screen.getByRole("button", { name: "Actions for Workshop" }),
        );
        await user.click(screen.getByRole("menuitem", { name: "Edit" }));
        const editor = within(await screen.findByRole("dialog"));
        await user.type(editor.getByRole("textbox"), "Smithy");
        await user.click(editor.getByRole("button", { name: "Save" }));
        expect(refresh).not.toHaveBeenCalled();
        await user.click(
            await screen.findByRole("button", { name: "Review current asset" }),
        );
        await waitFor(() =>
            expect(
                (screen.getByRole("textbox") as HTMLInputElement).value,
            ).toBe("Foundry"),
        );
        expect(refresh).toHaveBeenCalledOnce();
        expect(fetcher).toHaveBeenCalledTimes(3);
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});
