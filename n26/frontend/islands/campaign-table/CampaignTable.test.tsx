import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, expect, test, vi } from "vitest";
import { CampaignTable, type CampaignTableProps } from "./CampaignTable";

beforeAll(() => {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});

const page: CampaignTableProps = {
    title: "Dust Falls Turf",
    lead: "Rolled with a D3. Assign each roll to one territory.",
    action: "/n26/campaigns/dust/tables/turf/",
    csrfToken: "csrf",
    submitLabel: "Add territory",
    submitVariant: "success",
    cancelUrl: "/n26/campaigns/dust/tables/manage/",
    cancelLabel: "Manage tables",
    recoveryKey: "n26-campaign-table:dust:1",
    breadcrumbs: [{ label: "Dust Falls Turf" }],
    errors: {},
    values: {
        request_key: "46ebdbaa-4618-45b6-8d27-e25ca7c2b200",
        asset: "",
        revision: "initial",
        roll_low: "",
        roll_high: "",
    },
    rolled: true,
    listTitle: "Territories",
    emptyList: "No territories yet. Add the territories a roll can land on.",
    removeTitle: "Remove this territory",
    rows: [
        {
            entry: "ruins-row",
            band: "1-3",
            label: "Old Ruins",
            removeLabel: "Remove Old Ruins",
            requestKey: "11111111-1111-4111-8111-111111111111",
            removeHref:
                "/n26/campaigns/dust/tables/turf/entries/ruins-row/remove/",
        },
    ],
    coverage: {
        tone: "success",
        summary: "3 of 3 rolls covered.",
        lines: [],
        nextRoll: null,
    },
    addTitle: "Add a territory",
    assetLegend: "Territory",
    assetPlaceholder: "Choose a territory",
    assets: [{ value: "chem", label: "Chem Pit" }],
    nothingTitle: "Nothing to add",
    nothingBody:
        "This campaign has no territories yet. Create one from the campaign page first.",
    lowLabel: "Lowest roll",
    highLabel: "Highest roll",
    highDescription:
        "The highest roll that lands here. Leave blank for a band of one roll.",
};

const json = (data: unknown, status = 200) => ({
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => data,
});

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
});

const noRows: CampaignTableProps = {
    ...page,
    values: { ...page.values, request_key: "fresh", revision: "after-removal" },
    rows: [],
    coverage: {
        tone: "warning",
        summary: "0 of 3 rolls covered.",
        lines: [],
        nextRoll: 1,
    },
};
function withResult(request_key: string, revision: string): CampaignTableProps {
    return {
        ...page,
        values: { ...page.values, request_key, revision },
        rows: [
            ...page.rows,
            {
                ...page.rows[0],
                entry: "new",
                band: "2",
                label: "Chem Pit",
                removeLabel: "Remove Chem Pit",
            },
        ],
        coverage: {
            tone: "warning",
            summary: "3 of 3 rolls covered.",
            lines: ["2 is claimed by more than one result."],
            nextRoll: null,
        },
    };
}
const saved = (requestKey: string, updated: CampaignTableProps) =>
    json({ requestKey, notice: "Saved.", page: updated });
const removed = () => saved(page.rows[0].requestKey, noRows);
const conflict = (
    next: CampaignTableProps,
    requestKey = page.values.request_key,
) =>
    json(
        {
            recorded: true,
            requestKey,
            errors: { __all__: ["This table has changed."] },
            page: next,
        },
        409,
    );
const button = (name: string) => screen.getByRole("button", { name });
const asset = () => screen.getByRole("combobox", { name: "Territory *" });
const low = () => screen.getByRole("spinbutton", { name: "Lowest roll" });
const high = () => screen.getByRole("spinbutton", { name: "Highest roll" });
const add = () => userEvent.click(button("Add territory"));
const remove = () => userEvent.click(button("Remove Old Ruins"));
const confirm = () => userEvent.click(button("Remove"));
async function draft() {
    await userEvent.selectOptions(asset(), "chem");
    await userEvent.type(low(), "2");
}

test("adds consecutive results in place with fresh keys and coverage", async () => {
    const first = withResult("two", "revision2");
    const second = withResult("three", "revision3");
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(saved(page.values.request_key, first))
        .mockResolvedValueOnce(saved(first.values.request_key, second));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    const selector = asset();
    await draft();
    await add();
    expect(
        await screen.findByText("2 is claimed by more than one result."),
    ).toBeTruthy();
    expect(screen.getByRole("cell", { name: "Chem Pit" })).toBeTruthy();
    expect(asset()).toBe(selector);
    expect(document.activeElement).toBe(selector);
    expect(low()).toHaveProperty("value", "");
    expect(asset()).toHaveProperty("value", "");
    await userEvent.selectOptions(asset(), "chem");
    await userEvent.type(low(), "3");
    await add();
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(Object.fromEntries(fetch.mock.calls[0][1].body)).toMatchObject({
        request_key: page.values.request_key,
        revision: "initial",
        asset: "chem",
        roll_low: "2",
    });
    expect(Object.fromEntries(fetch.mock.calls[1][1].body)).toMatchObject({
        request_key: "two",
        revision: "revision2",
        asset: "chem",
        roll_low: "3",
    });
    expect(
        screen
            .getByRole("link", { name: "Manage tables" })
            .getAttribute("href"),
    ).toBe(page.cancelUrl);
});

test("confirms removal and keeps a partially entered result", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(removed())
        .mockResolvedValueOnce(saved("fresh", page));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await draft();
    await remove();
    expect(
        screen.getByRole("dialog", { name: "Remove Old Ruins?" }),
    ).toBeTruthy();
    expect(screen.getByText(/copies already rolled/)).toBeTruthy();
    await userEvent.click(button("Cancel"));
    expect(fetch).not.toHaveBeenCalled();
    await remove();
    await confirm();
    expect(await screen.findByText(noRows.emptyList)).toBeTruthy();
    expect(asset()).toHaveProperty("value", "chem");
    expect(low()).toHaveProperty("value", "2");
    expect(fetch.mock.calls[0][0]).toBe(page.rows[0].removeHref);
    expect(Object.fromEntries(fetch.mock.calls[0][1].body)).toMatchObject({
        entry: "ruins-row",
        revision: "initial",
        request_key: page.rows[0].requestKey,
    });
    expect(fetch.mock.calls[0][1].body.has("asset")).toBe(false);
    await userEvent.click(button("Use roll 1"));
    expect(low()).toHaveProperty("value", "1");
    expect(document.activeElement).toBe(low());
    await add();
    expect(Object.fromEntries(fetch.mock.calls[1][1].body)).toMatchObject({
        asset: "chem",
        request_key: "fresh",
        revision: "after-removal",
        roll_low: "1",
    });
});

test("retries a lost removal with the same request key", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("network"))
        .mockResolvedValueOnce(removed());
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await remove();
    await confirm();
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);
    await userEvent.click(button("Cancel"));
    expect(asset().closest("fieldset[disabled]")).toBeTruthy();
    await userEvent.click(button("Check removal"));
    await userEvent.click(button("Retry save"));
    expect(String(fetch.mock.calls[0][1].body)).toBe(
        String(fetch.mock.calls[1][1].body),
    );
    expect(sessionStorage.getItem(page.recoveryKey + ":remove")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    const gone = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(gone);
    expect(gone.defaultPrevented).toBe(false);
});

test("a restored editor reloads when a removal is still unconfirmed", async () => {
    const reload = vi.fn();
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(removed());
    vi.stubGlobal("fetch", fetch);
    const view = render(<CampaignTable {...page} onReload={reload} />);
    await remove();
    await confirm();
    window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
    );
    expect(reload).toHaveBeenCalledOnce();
    view.unmount();
    render(
        <CampaignTable
            {...page}
            rows={[{ ...page.rows[0], requestKey: "later" }]}
        />,
    );
    await userEvent.click(button("Retry save"));
    expect(String(fetch.mock.calls[0][1].body)).toBe(
        String(fetch.mock.calls[1][1].body),
    );
});

test("a blocked browser store does not leave an unload warning", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
        throw new DOMException("denied", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
        throw new DOMException("denied", "SecurityError");
    });
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await remove();
    await confirm();
    expect(
        await screen.findByText(/could not keep this save for recovery/),
    ).toBeTruthy();
    expect(fetch).not.toHaveBeenCalled();
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(false);
});

test("retries an unconfirmed add from an older form when nothing is left to choose", async () => {
    sessionStorage.setItem(
        page.recoveryKey,
        new URLSearchParams({
            request_key: page.values.request_key,
            asset: "chem",
            roll_low: "1",
            roll_high: "3",
        }).toString(),
    );
    const fetch = vi
        .fn()
        .mockResolvedValue(saved(page.values.request_key, page));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} assets={[]} />);
    await userEvent.click(button("Retry save"));
    const body = fetch.mock.calls[0][1].body;
    expect(body.get("asset")).toBe("chem");
    expect(body.get("request_key")).toBe(page.values.request_key);
    expect(body.has("revision")).toBe(false);
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
});

test("displays issues by the affected controls and the submit button", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            json(
                {
                    errors: {
                        asset: ["Choose a territory."],
                        roll_high: ["Enter 2 or more."],
                    },
                },
                422,
            ),
        ),
    );
    render(<CampaignTable {...page} />);
    await userEvent.type(low(), "2");
    await userEvent.type(high(), "1");
    await add();
    expect(screen.getByText("Please fix 2 issues in the form.")).toBeTruthy();
    expect(asset().getAttribute("aria-invalid")).toBe("true");
    expect(high().getAttribute("aria-invalid")).toBe("true");
    await userEvent.selectOptions(asset(), "chem");
    expect(screen.queryByText("Choose a territory.")).toBeNull();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    await userEvent.clear(high());
    expect(screen.queryByText(/Please fix/)).toBeNull();
    expect(low()).toHaveProperty("value", "2");
});

test("reviews an older add against the latest table and preserves its draft", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(conflict(noRows))
        .mockResolvedValueOnce(saved("fresh", page));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await draft();
    await add();
    expect(screen.getByText("This table has changed.")).toBeTruthy();
    await userEvent.click(button("Review changes"));
    expect(screen.getByText(noRows.emptyList)).toBeTruthy();
    expect(low()).toHaveProperty("value", "2");
    expect(asset()).toHaveProperty("value", "chem");
    await add();
    expect(fetch.mock.calls[1][1].body.get("request_key")).toBe("fresh");
    expect(fetch.mock.calls[1][1].body.get("revision")).toBe("after-removal");
});

test("reviews a row removed elsewhere without posting another change", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(conflict(noRows, page.rows[0].requestKey));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await draft();
    await remove();
    await confirm();
    await userEvent.click(button("Review changes"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText(noRows.emptyList)).toBeTruthy();
    expect(asset()).toHaveProperty("value", "chem");
    expect(fetch).toHaveBeenCalledOnce();
});

test("refuses a mismatched result and freezes both actions for an exact retry", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(saved("wrong-key", noRows))
        .mockResolvedValueOnce(
            saved(page.values.request_key, withResult("next", "new")),
        );
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await draft();
    await add();
    expect(button("Remove Old Ruins")).toHaveProperty("disabled", true);
    await userEvent.click(button("Retry save"));
    expect(String(fetch.mock.calls[0][1].body)).toBe(
        String(fetch.mock.calls[1][1].body),
    );
    expect(screen.getByRole("cell", { name: "Chem Pit" })).toBeTruthy();
});

test("a confirmed rejection after a lost reply restores an editable draft", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost reply"))
        .mockResolvedValueOnce(
            json(
                {
                    errors: { roll_high: ["Enter 2 or more."] },
                    recorded: true,
                    requestKey: page.values.request_key,
                    page: {
                        ...page,
                        values: { ...page.values, request_key: "fresh" },
                    },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(saved("fresh", withResult("next", "new")));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await draft();
    await userEvent.type(high(), "1");
    await add();
    await userEvent.click(button("Retry save"));
    expect(String(fetch.mock.calls[0][1].body)).toBe(
        String(fetch.mock.calls[1][1].body),
    );
    await userEvent.click(button("Review changes"));
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(high().getAttribute("aria-invalid")).toBe("true");
    expect(asset()).toHaveProperty("value", "chem");
    expect(low()).toHaveProperty("value", "2");
    await userEvent.clear(high());
    await add();
    expect(fetch.mock.calls[2][1].body.get("request_key")).toBe("fresh");
    expect(screen.getByRole("cell", { name: "Chem Pit" })).toBeTruthy();
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
});

test("emits exactly one shell toast per confirmed edit, including a retry", async () => {
    const toast = vi.fn();
    window.addEventListener("toast", toast);
    try {
        vi.stubGlobal(
            "fetch",
            vi
                .fn()
                .mockRejectedValueOnce(new Error("offline"))
                .mockResolvedValueOnce(removed())
                .mockResolvedValueOnce(saved("fresh", page)),
        );
        render(<CampaignTable {...page} />);
        await remove();
        await confirm();
        expect(toast).not.toHaveBeenCalled();
        await userEvent.click(button("Retry save"));
        expect(toast).toHaveBeenCalledOnce();
        expect(toast.mock.calls[0][0].detail).toMatchObject({
            variant: "success",
            message: "Saved.",
        });
        await draft();
        await add();
        expect(toast).toHaveBeenCalledTimes(2);
        expect(screen.queryByText("Saved.")).toBeNull();
    } finally {
        window.removeEventListener("toast", toast);
    }
});

test("correcting a recorded refusal keeps the draft with a fresh key", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            json(
                {
                    recorded: true,
                    requestKey: page.values.request_key,
                    page: {
                        ...page,
                        values: { ...page.values, request_key: "fresh" },
                    },
                    errors: { roll_high: ["Enter 2 or more."] },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(saved("fresh", withResult("next", "saved")));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await draft();
    await userEvent.type(high(), "1");
    await add();
    expect(high().getAttribute("aria-invalid")).toBe("true");
    await userEvent.clear(high());
    await add();
    expect(fetch.mock.calls[1][1].body.get("request_key")).toBe("fresh");
    expect(fetch.mock.calls[1][1].body.get("asset")).toBe("chem");
    expect(screen.getByRole("cell", { name: "Chem Pit" })).toBeTruthy();
});

test("a generic refusal cannot release a lost submission", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost reply"))
        .mockResolvedValueOnce(
            json(
                {
                    requestKey: page.values.request_key,
                    page,
                    errors: { asset: ["Unavailable."] },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(conflict(noRows, "different"));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} />);
    await draft();
    await add();
    await userEvent.click(button("Retry save"));
    await userEvent.click(button("Retry save"));
    expect(button("Retry save")).toBeTruthy();
    expect(asset().closest("fieldset[disabled]")).toBeTruthy();
    expect(String(fetch.mock.calls[2][1].body)).toBe(
        String(fetch.mock.calls[0][1].body),
    );
    expect(sessionStorage.getItem(page.recoveryKey)).not.toBeNull();
});
