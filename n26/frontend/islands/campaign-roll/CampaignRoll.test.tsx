import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { openCampaignRoll } from "../../ui";
import { CampaignRoll } from "./CampaignRoll";
import { mount } from "./entry";
import type { CampaignRollProps, Prompt, RollResult } from "./roll";

const href = "/n26/campaigns/1/";
const stored = "n26:campaign-roll:owner:1";
const table = {
    value: "selection",
    label: "Territory Selection Table",
    die: "D66",
    lowest: 11,
    highest: 66,
    revision: "selection-v1",
    faces: {
        "11": null,
        "34": { name: "Corpse Farm", available: true },
        "65": { name: "Old Ruins", available: true },
    },
};
const other = {
    value: "journal",
    label: "Goliath Territories",
    die: "D6",
    lowest: 1,
    highest: 6,
    revision: "journal-v1",
    faces: { "3": { name: "Mines", available: true } },
};
const pool: Prompt = {
    kind: "pool",
    title: "Roll territories",
    lead: "Add unclaimed territories to the campaign pool.",
    action: href + "roll/",
    href: href + "?roll=territory",
    table: "selection",
    tables: [table],
    assetType: "territory",
    gangId: "",
    inputId: "pool-roll",
    requestKey: "first",
    allocating: false,
    rolled: {
        label: "Your own roll",
        helpText: "Enter a roll you have made.",
        value: "",
    },
    count: { label: "Number to roll", value: "9", helpText: "Three per gang." },
    avoidDuplicates: {
        label: "Avoid duplicate territories",
        helpText: "Re-roll results already in this campaign.",
        checked: false,
    },
    cancelUrl: href,
    poolHref: "",
    errors: {},
};
const starting: Prompt = {
    ...pool,
    kind: "starting",
    title: "Allocate starting territory for Rust Kings",
    lead: "Allocate a territory.",
    gangId: "kings",
    requestKey: "second",
    href: href + "?starting=kings&type=territory",
    action: href + "gangs/kings/roll/",
    count: null,
    allocating: true,
    avoidDuplicates: null,
    poolHref: pool.href,
    inputId: "starting-roll",
    tables: [
        {
            ...table,
            availableCount: 2,
            faces: {
                ...table.faces,
                "65": { name: "Old Ruins", available: false },
            },
        },
    ],
};

function page(prompt: Prompt | null = pool): CampaignRollProps {
    return {
        href,
        csrfToken: "token",
        recoveryKey: stored,
        prompt,
        result: null,
        action: prompt?.action ?? "",
        unavailable: "",
    };
}
const changes = {
    href,
    assets: [{ typeId: "territory", entries: [] }],
    gangs: { gangs: [], labels: [], counters: [] },
    activity: { acts: [], earlier: "" },
    setup: null,
};
function result(prompt: Prompt): RollResult {
    return {
        gangId: prompt.gangId,
        assetType: prompt.assetType,
        gangName: prompt.gangId ? "Rust Kings" : "",
        table: table.label,
        die: table.die,
        manual: false,
        allocating: prompt.allocating,
        draws: prompt.gangId
            ? [{ face: 34, name: "Corpse Farm" }]
            : [
                  { face: 34, name: "Corpse Farm" },
                  { face: 65, name: "Old Ruins" },
              ],
        again: prompt.gangId ? "" : pool.href,
        nextGang: {
            label: "Sump Dogs",
            href: href + "?starting=dogs&type=territory",
        },
        href: href + "?asset_roll=" + prompt.requestKey,
    };
}
function saved(prompt: Prompt) {
    return {
        result: result(prompt),
        requestKey: prompt.requestKey,
        notice: "Roll saved.",
        changes,
    };
}
function refused(
    prompt: Prompt | null,
    status: number,
    errors: Record<string, string[]>,
) {
    return Response.json(
        { requestKey: "first", recorded: true, prompt, changes, errors },
        { status },
    );
}
beforeEach(() => {
    history.replaceState(null, "", pool.href);
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.open = true;
        },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.open = false;
        },
    });
});
afterEach(() => {
    sessionStorage.clear();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});
function start(prompt: Prompt = pool) {
    history.replaceState(
        null,
        "",
        prompt.href + "&asset_group=holder&sort=-name",
    );
    const fetcher = vi.fn();
    vi.stubGlobal("fetch", fetcher);
    const view = render(<CampaignRoll {...page(prompt)} />);
    return { fetcher, view, user: userEvent.setup() };
}
const button = (name: string) =>
    screen.getByRole<HTMLButtonElement>("button", { name });
const input = (name: string) =>
    screen.getByRole<HTMLInputElement>("spinbutton", { name });
const roll = () => input("Your own roll");
const count = () => input("Number to roll");

test("adds a batch in place and offers another roll", async () => {
    const { fetcher, user } = start();
    const toast = vi.fn();
    const refresh = vi.fn();
    window.addEventListener("toast", toast);
    window.addEventListener("n26:campaign-updated", refresh);
    try {
        fireEvent.change(count(), { target: { value: "2" } });
        await user.click(screen.getByRole("checkbox"));
        fetcher
            .mockResolvedValueOnce(Response.json(saved(pool)))
            .mockResolvedValueOnce(
                Response.json(page({ ...pool, requestKey: "next" })),
            );
        await user.click(button("Add to pool"));
        expect(await screen.findByText("Added to the pool")).toBeTruthy();
        expect(
            screen.getByRole("list", { name: "Roll results" }).textContent,
        ).toBe("34Corpse Farm65Old Ruins");
        const [url, request] = fetcher.mock.calls[0];
        expect(url).toBe(pool.action + "?sort=-name&asset_group=holder");
        expect(request.method).toBe("POST");
        expect(request.headers.Accept).toBe("application/json");
        expect(Object.fromEntries(request.body)).toMatchObject({
            count: "2",
            table: "selection",
            request_key: "first",
            revision: "selection-v1",
            avoid_duplicates: "on",
            csrfmiddlewaretoken: "token",
        });
        expect(refresh).toHaveBeenCalledTimes(1);
        expect(refresh.mock.calls[0][0].detail).toEqual(changes);
        expect(toast).toHaveBeenCalledTimes(1);
        expect(toast.mock.calls[0][0].detail).toMatchObject({
            message: "Roll saved.",
            variant: "success",
        });
        expect(location.search).toContain("asset_roll=first");
        expect(location.search).toContain("asset_group=holder");
        expect(sessionStorage.getItem(stored)).toBeNull();
        await user.click(button("Roll again"));
        expect(count().value).toBe("9");
        expect(fetcher.mock.calls[1][0]).toBe(
            pool.href + "&sort=-name&asset_group=holder",
        );
        await user.click(button("Cancel"));
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(location.search).toBe("?sort=-name&asset_group=holder");
    } finally {
        window.removeEventListener("toast", toast);
        window.removeEventListener("n26:campaign-updated", refresh);
    }
});

test("allocates a starting asset and offers the next gang", async () => {
    const { user, fetcher } = start(starting);
    const next = {
        ...starting,
        requestKey: "third",
        gangId: "dogs",
        title: "Allocate starting territory for Sump Dogs",
        action: href + "gangs/dogs/roll/",
        href: result(starting).nextGang!.href,
    };
    fetcher
        .mockResolvedValueOnce(Response.json(saved(starting)))
        .mockResolvedValueOnce(Response.json(page(next)));
    expect(
        screen.getByText("2 matching territories available in the pool."),
    ).toBeTruthy();
    await user.type(roll(), "65");
    expect(
        screen.getByText("No unclaimed Old Ruins is available in the pool."),
    ).toBeTruthy();
    await user.clear(roll());
    await user.type(roll(), "34");
    await user.click(button("Use my roll and allocate"));
    expect(await screen.findByText("Assigned to Rust Kings")).toBeTruthy();
    const [url, request] = fetcher.mock.calls[0];
    expect(url).toContain(starting.action);
    expect(request.method).toBe("POST");
    expect(request.body.get("gang")).toBe("kings");
    expect(request.body.get("rolled")).toBe("34");
    await user.click(button("Next gang · Sump Dogs"));
    expect(await screen.findByText(next.title)).toBeTruthy();
    expect(roll().value).toBe("");
    expect(location.search).toContain("starting=dogs");
});

test("a typed or pasted value previews only valid die faces and makes the count one", async () => {
    const { user, fetcher } = start();
    const checkbox = screen.getByRole<HTMLInputElement>("checkbox");
    await user.click(checkbox);
    expect(count().value).toBe("9");
    fireEvent.input(roll(), { target: { value: "34" } });
    expect(screen.getByText("Preview: Corpse Farm.")).toBeTruthy();
    expect(count().value).toBe("1");
    expect(count().readOnly).toBe(true);
    expect(checkbox.disabled).toBe(true);
    expect(screen.getByText(/Clear ‘Your own roll’/)).toBeTruthy();
    expect(
        document.getElementById(
            roll().getAttribute("aria-describedby")!.split(" ")[0],
        ),
    ).toBeTruthy();
    fireEvent.input(roll(), { target: { value: "17" } });
    expect(screen.getByText("You cannot roll 17 on a D66.")).toBeTruthy();
    fireEvent.input(roll(), { target: { value: "11" } });
    expect(screen.getByText("No entry covers this roll.")).toBeTruthy();
    await user.clear(roll());
    expect(count().readOnly).toBe(false);
    expect(checkbox.disabled).toBe(false);
    expect(checkbox.checked).toBe(true);
    expect(fetcher).not.toHaveBeenCalled();
    await user.type(roll(), "34");
    fetcher.mockResolvedValueOnce(Response.json(saved(pool)));
    await user.click(button("Use my roll"));
    expect(Object.fromEntries(fetcher.mock.calls[0][1].body)).toMatchObject({
        count: "1",
        rolled: "34",
        avoid_duplicates: "",
    });
});

test("a single table has a definition, a hidden control and visible server errors", () => {
    start({
        ...pool,
        errors: {
            table: ["The selected table is unavailable."],
            rolled: ["Try again."],
        },
        rolled: { ...pool.rolled, value: "7" },
    });
    expect(screen.queryByRole("radio")).toBeNull();
    expect(screen.getByRole("term").textContent).toBe("Table");
    expect(screen.getByRole("definition").textContent).toBe(
        "Territory Selection Table · D66",
    );
    expect(new FormData(roll().form!).get("table")).toBe("selection");
    expect(screen.getByText("The selected table is unavailable.")).toBeTruthy();
    expect(screen.getByText("Please fix 2 issues in the form.")).toBeTruthy();
    expect(roll().getAttribute("aria-invalid")).toBe("true");
    expect(roll().value).toBe("7");
    expect(count().value).toBe("1");
});

test("changing tables updates guidance, preview and submitted revision together", async () => {
    const { user, fetcher } = start({ ...pool, tables: [table, other] });
    await user.type(roll(), "3");
    expect(screen.getByText("A D66 roll is 11 to 66.")).toBeTruthy();
    await user.click(screen.getByRole("radio", { name: /Goliath/ }));
    expect(screen.getByText("A D6 roll is 1 to 6.")).toBeTruthy();
    expect(screen.getByText("Preview: Mines.")).toBeTruthy();
    fetcher.mockResolvedValueOnce(Response.json(saved(pool)));
    await user.click(button("Use my roll"));
    expect(Object.fromEntries(fetcher.mock.calls[0][1].body)).toMatchObject({
        revision: "journal-v1",
        table: "journal",
        rolled: "3",
    });
});

test("an empty house table stays selected and offers a way to fill the pool", async () => {
    const { user, fetcher } = start({
        ...starting,
        tables: [{ ...other, availableCount: 0 }, ...starting.tables],
        table: other.value,
    });
    expect(screen.getByRole("radio", { name: /Goliath/ })).toHaveProperty(
        "checked",
        true,
    );
    expect(screen.queryByText("Roll and allocate")).toBeNull();
    expect(
        screen.getByText(
            "No unclaimed territories from this table in the pool.",
        ),
    ).toBeTruthy();
    fireEvent.submit(button("Roll for the pool").form!);
    expect(fetcher).not.toHaveBeenCalled();
    await user.click(
        screen.getByRole("radio", { name: /Territory Selection/ }),
    );
    expect(button("Roll and allocate").disabled).toBe(false);
    await user.click(screen.getByRole("radio", { name: /Goliath/ }));
    fetcher.mockResolvedValueOnce(Response.json(page()));
    await user.click(button("Roll for the pool"));
    expect(count().value).toBe("9");
    expect(location.search).toContain("roll=territory");
});

test.each([
    "rolled",
    "count",
    "table:journal",
    "submit",
    "cancel",
    "avoid_duplicates",
])("preserves pre-mount edits and focus on %s", async (focused) => {
    const host = document.createElement("div");
    host.innerHTML =
        '<input type="radio" name="table" value="journal" checked><input name="count" value="8"><input name="rolled" value=""><input type="checkbox" name="avoid_duplicates" checked><button type="submit">Roll</button><a href="/">Cancel</a>';
    document.body.append(host);
    const target =
        focused === "cancel"
            ? "a"
            : focused === "submit"
              ? "button"
              : '[name="' + focused.split(":")[0] + '"]';
    host.querySelector<HTMLElement>(target)!.focus();
    let dispose!: () => void;
    try {
        await act(async () => {
            dispose = mount(host, page({ ...pool, tables: [table, other] }));
        });
        expect(count().value).toBe("8");
        expect(screen.getByRole("checkbox")).toHaveProperty("checked", true);
        expect(new FormData(roll().form!).get("table")).toBe("journal");
        const expected =
            focused === "submit"
                ? button("Add to pool")
                : focused === "cancel"
                  ? button("Cancel")
                  : focused === "table:journal"
                    ? screen.getByRole("radio", { name: /Goliath/ })
                    : roll().form!.querySelector(target);
        await waitFor(() => expect(document.activeElement).toBe(expected));
    } finally {
        await act(async () => dispose());
        host.remove();
    }
});

test("keeps validation beside the rejected value and uses the fresh key after correction", async () => {
    const { user, fetcher } = start();
    const next = { ...pool, requestKey: "corrected" };
    fetcher
        .mockResolvedValueOnce(
            refused(next, 422, { rolled: ["No entry here."] }),
        )
        .mockResolvedValueOnce(Response.json(saved(next)));
    await user.type(roll(), "11");
    await user.click(button("Use my roll"));
    expect(roll().value).toBe("11");
    expect(roll().getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("No entry here.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(sessionStorage.getItem(stored)).toBeNull();
    fireEvent.input(roll(), { target: { value: "34" } });
    expect(screen.queryByText("No entry here.")).toBeNull();
    await user.click(button("Use my roll"));
    expect(fetcher.mock.calls[1][1].body.get("request_key")).toBe(
        next.requestKey,
    );
    expect(await screen.findByText("Added to the pool")).toBeTruthy();
});

test("a changed table requires review before the manual value may be resubmitted", async () => {
    const { user, fetcher } = start();
    const next = {
        ...pool,
        requestKey: "approved",
        tables: [
            {
                ...table,
                revision: "v2",
                faces: { "34": { name: "Vent Network", available: true } },
            },
        ],
    };
    fetcher
        .mockResolvedValueOnce(
            refused(next, 409, { __all__: ["The table changed."] }),
        )
        .mockResolvedValueOnce(Response.json(saved(next)));
    await user.type(roll(), "34");
    await user.click(button("Use my roll"));
    expect(screen.getByText("The table changed.")).toBeTruthy();
    expect(roll().matches(":disabled")).toBe(true);
    fireEvent.submit(roll().form!);
    expect(fetcher).toHaveBeenCalledTimes(1);
    await user.click(button("Review changes"));
    expect(roll().value).toBe("34");
    expect(screen.getByText("Preview: Vent Network.")).toBeTruthy();
    expect(sessionStorage.getItem(stored)).toBeNull();
    await user.click(button("Use my roll"));
    expect(Object.fromEntries(fetcher.mock.calls[1][1].body)).toMatchObject({
        request_key: "approved",
        revision: "v2",
        rolled: "34",
    });
});

test("a withdrawn choice cannot be saved and closing clears the recorded refusal", async () => {
    const { user, fetcher } = start();
    fetcher.mockResolvedValueOnce(
        refused(null, 409, { __all__: ["This roll is no longer available."] }),
    );
    await user.click(button("Add to pool"));
    expect(screen.getByText("This roll is no longer available.")).toBeTruthy();
    expect(screen.queryByText("Review changes")).toBeNull();
    await user.click(button("Close"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(sessionStorage.getItem(stored)).toBeNull();
});

test("a double submission cannot create another batch while the first is in flight", async () => {
    const { fetcher } = start();
    let finish!: (res: Response) => void;
    fetcher.mockReturnValueOnce(
        new Promise<Response>((resolve) => {
            finish = resolve;
        }),
    );
    const form = count().form!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(button("Add to pool").getAttribute("aria-busy")).toBe("true");
    expect(button("Cancel").disabled).toBe(true);
    fireEvent(
        screen.getByRole("dialog"),
        new Event("cancel", { cancelable: true }),
    );
    expect(count().matches(":disabled")).toBe(true);
    await act(async () => finish(Response.json(saved(pool))));
    expect(screen.getByText("Added to the pool")).toBeTruthy();
});

test("an unconfirmed allocation survives a reload even after the action disappeared", async () => {
    const { user, view, fetcher } = start(starting);
    fetcher.mockRejectedValueOnce(new Error("offline"));
    await user.type(roll(), "34");
    await user.click(button("Use my roll and allocate"));
    expect(button("Retry roll")).toBeTruthy();
    const body = fetcher.mock.calls[0][1].body;
    view.unmount();
    const gone = {
        ...page(null),
        action: starting.action,
        csrfToken: "new-token",
        unavailable: "Already allocated.",
    };
    render(<CampaignRoll {...gone} />);
    expect(screen.getByText("Your own roll was 34.")).toBeTruthy();
    expect(screen.getByText(starting.title)).toBeTruthy();
    fetcher.mockResolvedValueOnce(Response.json(saved(starting)));
    await user.click(button("Retry roll"));
    expect(fetcher.mock.calls[1][0]).toContain(starting.action);
    expect(Object.fromEntries(fetcher.mock.calls[1][1].body)).toEqual({
        ...Object.fromEntries(body),
        csrfmiddlewaretoken: "new-token",
    });
    expect(screen.getByText("Assigned to Rust Kings")).toBeTruthy();
    expect(sessionStorage.getItem(stored)).toBeNull();
});

test("another link resumes the saved campaign command instead of sending it to a different route", async () => {
    const { user, view, fetcher } = start(starting);
    fetcher.mockResolvedValueOnce(
        Response.json({ ...saved(starting), requestKey: "unrelated" }),
    );
    await user.click(button("Roll and allocate"));
    expect(button("Retry roll")).toBeTruthy();
    view.unmount();
    history.replaceState(null, "", pool.href);
    fetcher
        .mockResolvedValueOnce(Response.json(page(starting)))
        .mockResolvedValueOnce(Response.json(saved(starting)));
    render(<CampaignRoll {...page()} />);
    await screen.findByText("Retry roll");
    expect(fetcher.mock.calls[1][0]).toBe(starting.href);
    await user.click(button("Retry roll"));
    expect(fetcher.mock.calls[2][0]).toBe(starting.action);
    expect(screen.getByText("Assigned to Rust Kings")).toBeTruthy();
});

test("an uncertain batch stays frozen after an unrecognised response", async () => {
    const { user, fetcher } = start();
    fetcher
        .mockResolvedValueOnce(
            Response.json({
                ...saved(pool),
                changes: { ...changes, href: "/another/" },
            }),
        )
        .mockResolvedValueOnce(
            Response.json(
                { errors: { __all__: ["Try again."] } },
                { status: 422 },
            ),
        )
        .mockResolvedValueOnce(Response.json(saved(pool)));
    await user.click(button("Add to pool"));
    await user.click(button("Retry roll"));
    expect(count().matches(":disabled")).toBe(true);
    expect(sessionStorage.getItem(stored)).toContain("request_key=first");
    await user.click(button("Retry roll"));
    expect(fetcher.mock.calls[2][1].body.toString()).toBe(
        fetcher.mock.calls[0][1].body.toString(),
    );
    expect(screen.getByText("Added to the pool")).toBeTruthy();
});

test("Back closes a dialog and a late read cannot reopen it", async () => {
    history.replaceState(null, "", href);
    render(<CampaignRoll {...page(null)} />);
    let finish!: (res: Response) => void;
    const fetcher = vi
        .fn()
        .mockReturnValueOnce(
            new Promise<Response>((resolve) => {
                finish = resolve;
            }),
        )
        .mockResolvedValueOnce(Response.json(page()));
    vi.stubGlobal("fetch", fetcher);
    let first!: Promise<void>;
    act(() => {
        first = openCampaignRoll(pool.href);
    });
    act(() => {
        history.replaceState(null, "", href + "?sort=-name");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await act(async () => {
        finish(Response.json(page()));
        await first;
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    await act(async () => openCampaignRoll(pool.href));
    expect(count().value).toBe("9");
    expect(location.search).toContain("sort=-name");
    act(() => {
        history.replaceState(null, "", href + "?sort=-name");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(screen.queryByRole("dialog")).toBeNull();
});

test("reopening a saved result uses a read and never rolls again", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json({ ...page(null), result: result(pool) }),
        );
    vi.stubGlobal("fetch", fetcher);
    history.replaceState(null, "", href);
    render(<CampaignRoll {...page(null)} />);
    act(() => {
        history.replaceState(null, "", result(pool).href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByText("Added to the pool")).toBeTruthy();
    expect(fetcher.mock.calls[0][0]).toBe(result(pool).href);
    expect(fetcher.mock.calls[0][1].method).toBeUndefined();
});

test("an incomplete manual number cannot submit a random pool batch", () => {
    const { fetcher } = start();
    Object.defineProperty(roll(), "validity", {
        configurable: true,
        value: { badInput: true },
    });
    const report = vi.spyOn(roll(), "reportValidity").mockReturnValue(false);
    fireEvent.submit(roll().form!);
    expect(report).toHaveBeenCalledOnce();
    expect(fetcher).not.toHaveBeenCalled();
});
