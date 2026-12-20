import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Equip } from "./Equip";
import { harness, page, response, sell } from "./fixtures";
import type { EquipProps } from "./types";
import { model } from "../../test/modelCard";

beforeEach(() => {
    sessionStorage.clear();
    window.history.replaceState({}, "", "/equip/?list=house");
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});
afterEach(() => vi.unstubAllGlobals());

const rook = {
    ...page,
    model: {
        ...model,
        name: "Rook",
        card: {
            ...model.card,
            name: "Rook",
            stored: { ...model.card.stored, id: "rook" },
        },
        budget: { ...model.budget!, activity: "rook-activity" },
    },
    action: "/rook/equip/?list=house",
    listingHref: "/rook/equip/?list=house",
    displayHref: "/rook/equip/display/",
    commandHref: "/rook/equip/command/",
    recoveryKey: "equip:owner:rook",
    csrfToken: "rook-csrf",
};
const stash = {
    ...page,
    scope: "stash",
    scopeLabel: "In stash",
    action: "/equip/?list=stash",
    listingHref: "/equip/?list=stash",
    scopeTabs: page.scopeTabs.map((tab) => ({
        ...tab,
        current: tab.key === "stash",
    })),
};
function confirmFor(holder: EquipProps) {
    return (_href: unknown, { body }: { body: URLSearchParams }) =>
        Promise.resolve(
            response({
                outcome: "completed",
                confirmation: null,
                requestKey: body.get("request_key"),
                page: {
                    ...holder,
                    dialog: null,
                    messages: [{ tone: "success", text: "Updated equipment." }],
                },
            }),
        );
}
async function switchFighter() {
    await userEvent.click(
        screen.getByRole("button", { name: "Equip another fighter" }),
    );
    await userEvent.click(
        await screen.findByRole("menuitem", { name: /Rook/ }),
    );
}
function harnessPrice() {
    return screen.getByRole<HTMLInputElement>("spinbutton", {
        name: "Base price for Harness",
    });
}
function visitHistory(href: string) {
    act(() => {
        window.history.replaceState({}, "", href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
}

test("buying after switching fighter uses that fighter's prices and command", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(response({ page: rook }))
        .mockImplementationOnce(confirmFor(rook))
        .mockResolvedValueOnce(response({ page: { ...page, model } }));
    vi.stubGlobal("fetch", fetcher);
    render(<Equip {...page} model={model} />);
    await userEvent.type(screen.getByRole("searchbox"), "Harness");
    fireEvent.change(harnessPrice(), { target: { value: "17" } });
    await userEvent.click(screen.getByRole("radio", { name: /Armed/ }));
    await switchFighter();
    const title = await screen.findByRole("heading", {
        level: 1,
        name: "Rook",
    });
    expect(document.activeElement).toBe(title);
    expect(new URL(String(fetcher.mock.calls[0][0])).pathname).toBe(
        "/rook/equip/display/",
    );
    expect(location.pathname).toBe("/rook/equip/");
    expect(screen.getByRole<HTMLInputElement>("searchbox").value).toBe(
        "Harness",
    );
    expect(harnessPrice().value).toBe("30");
    expect(
        screen.getByRole<HTMLInputElement>("radio", { name: /Plain/ }).checked,
    ).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Buy Harness" }));
    await screen.findByText("Updated equipment.");
    const [path, request] = fetcher.mock.calls[1];
    expect(path).toBe(rook.commandHref);
    expect(Object.fromEntries(request.body)).toMatchObject({
        action: "buy",
        list: "house",
        paid: "30",
        selection: '["plain"]',
        recovery_key: rook.recoveryKey,
        personal_activity: "rook-activity",
        csrfmiddlewaretoken: "rook-csrf",
    });
    visitHistory(page.action);
    await screen.findByRole("heading", { name: "Vex", level: 1 });
    expect(harnessPrice().value).toBe("17");
    expect(
        screen.getByRole<HTMLInputElement>("radio", { name: /Armed/ }).checked,
    ).toBe(true);
    expect(fetcher).toHaveBeenCalledTimes(3);
});

test("a stash visit and Back restore the search, price and open equipment", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(response({ page: stash }))
        .mockResolvedValueOnce(response({ page }));
    vi.stubGlobal("fetch", fetcher);
    render(<Equip {...page} />);
    await userEvent.click(
        screen.getByRole("button", { name: "Show Autogun in stash (1)" }),
    );
    fireEvent.change(harnessPrice(), { target: { value: "21" } });
    const back = location.href;
    await userEvent.type(screen.getByRole("searchbox"), "harn");
    await userEvent.click(screen.getByRole("link", { name: "In stash" }));
    await waitFor(() => expect(screen.queryByRole("searchbox")).toBeNull());
    expect(new URL(String(fetcher.mock.calls[0][0])).search).toBe(
        "?list=stash",
    );
    expect(document.activeElement).toBe(
        screen.getByRole("link", { name: "In stash" }),
    );
    visitHistory(back);
    await screen.findByRole("searchbox");
    expect(screen.getByRole<HTMLInputElement>("searchbox").value).toBe("harn");
    expect(harnessPrice().value).toBe("21");
    await userEvent.clear(screen.getByRole("searchbox"));
    expect(
        screen.getByRole("button", { name: "Hide Autogun in stash (1)" }),
    ).toBeTruthy();
    expect(fetcher).toHaveBeenCalledTimes(2);
});

test("a later history visit wins when a previous fighter read resolves last", async () => {
    let finish!: (result: Response) => void;
    const fetcher = vi
        .fn()
        .mockImplementationOnce(
            () =>
                new Promise<Response>((resolve) => {
                    finish = resolve;
                }),
        )
        .mockResolvedValueOnce(
            response({
                page: {
                    ...page,
                    model,
                    messages: [{ tone: "success", text: "Current holder." }],
                },
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    render(<Equip {...page} model={model} />);
    await switchFighter();
    expect(fetcher).toHaveBeenCalledTimes(1);
    visitHistory(page.action);
    await screen.findByText("Current holder.");
    expect(fetcher.mock.calls[0][1].signal.aborted).toBe(true);
    await act(async () => finish(response({ page: rook })));
    expect(location.pathname).toBe("/equip/");
    expect(screen.getByRole("heading", { name: "Vex", level: 1 })).toBeTruthy();
});

test("an unreadable Back restores the right holder until a successful read-only retry", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            response({ page: { ...rook, navigationKey: "another-account" } }),
        )
        .mockResolvedValueOnce(
            response({ page: { ...rook, commandHref: page.commandHref } }),
        )
        .mockResolvedValueOnce(response({ page: rook }));
    vi.stubGlobal("fetch", fetcher);
    render(<Equip {...page} model={model} />);
    visitHistory(rook.action);
    const retry = () => screen.getByRole("button", { name: "Try again" });
    await screen.findByText(
        "The equipment details could not be loaded. Try again.",
    );
    expect(document.activeElement?.textContent).toContain(
        "could not be loaded",
    );
    expect(location.pathname).toBe("/equip/");
    expect(screen.getByRole("heading", { name: "Vex", level: 1 })).toBeTruthy();
    await userEvent.click(retry());
    await waitFor(() => expect(retry().hasAttribute("disabled")).toBe(false));
    expect(location.pathname).toBe("/equip/");
    await userEvent.click(retry());
    await screen.findByRole("heading", { name: "Rook", level: 1 });
    expect(location.pathname).toBe("/rook/equip/");
    expect(fetcher.mock.calls.every(([, options]) => !options.body)).toBe(true);
});

test("a pending buy pins the holder through Back, a mismatched reply and Retry", async () => {
    let finish!: (result: Response) => void;
    const fetcher = vi
        .fn()
        .mockImplementationOnce(
            () =>
                new Promise<Response>((resolve) => {
                    finish = resolve;
                }),
        )
        .mockImplementationOnce(confirmFor({ ...page, model }));
    vi.stubGlobal("fetch", fetcher);
    render(<Equip {...page} model={model} />);
    await userEvent.type(screen.getByRole("searchbox"), "Harness");
    await userEvent.click(screen.getByRole("button", { name: "Buy Harness" }));
    const original = fetcher.mock.calls[0][1];
    visitHistory(rook.action);
    expect(location.pathname).toBe("/equip/");
    expect(fetcher).toHaveBeenCalledTimes(1);
    await act(async () => finish(await confirmFor(rook)(null, original)));
    const retry = await screen.findByRole("button", { name: "Retry change" });
    expect(sessionStorage.getItem(page.recoveryKey)).toContain("action=buy");
    visitHistory(rook.action);
    expect(location.pathname).toBe("/equip/");
    await userEvent.click(retry);
    await screen.findByText("Updated equipment.");
    expect([...fetcher.mock.calls[1][1].body]).toEqual([...original.body]);
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
});

test("a delayed sale unlocks only after the matching holder and receipt reject it", async () => {
    const rejected =
        (terminal: boolean) =>
        (_href: unknown, { body }: { body: URLSearchParams }) =>
            Promise.resolve(
                response(
                    {
                        terminal,
                        requestKey: body.get("request_key"),
                        page,
                        errors: { __all__: ["No longer in the stash."] },
                    },
                    409,
                ),
            );
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("lost"))
        .mockImplementationOnce(rejected(false))
        .mockImplementationOnce(rejected(true));
    vi.stubGlobal("fetch", fetcher);
    render(<Equip {...page} dialog={sell} />);
    await userEvent.click(screen.getByRole("button", { name: "Sell" }));
    await userEvent.click(
        await screen.findByRole("button", { name: "Retry change" }),
    );
    await screen.findByText("No longer in the stash.");
    expect(sessionStorage.getItem(page.recoveryKey)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Retry change" }));
    await waitFor(() =>
        expect(sessionStorage.getItem(page.recoveryKey)).toBeNull(),
    );
    expect(screen.queryByRole("button", { name: "Sell" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Retry change" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
});

test("selling, refunding and removing gear refresh the current fighter", async () => {
    for (const [kind, label] of [
        ["sell", "Sell"],
        ["refund", "Refund"],
        ["remove", "Remove"],
    ]) {
        const fetcher = vi.fn().mockImplementation(confirmFor(rook));
        vi.stubGlobal("fetch", fetcher);
        const view = render(
            <Equip {...rook} dialog={{ ...sell, kind, submit_label: label }} />,
        );
        await userEvent.click(screen.getByRole("button", { name: label }));
        await screen.findByText("Updated equipment.");
        expect(fetcher).toHaveBeenCalledTimes(1);
        const [path, request] = fetcher.mock.calls[0];
        expect(path).toBe(rook.commandHref);
        expect(Object.fromEntries(request.body)).toMatchObject({
            action: kind,
            assignment: sell.assignment,
            recovery_key: rook.recoveryKey,
        });
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(
            screen.getByRole("heading", { level: 1, name: "Rook" }),
        ).toBeTruthy();
        view.unmount();
    }
});

test("changing options and adding accessories submit to the holder on the page", async () => {
    for (const holder of [rook, stash]) {
        for (const kind of ["accessorise", "rechoose"]) {
            const options = kind === "rechoose";
            const dialog = {
                ...sell,
                kind,
                submit_label: "Save",
                choices: options ? harness.purchase!.choices : [],
                accessories: [
                    { pk: "scope", name: "Scope", price: 5 },
                    { pk: "sight", name: "Sight", price: 10 },
                ],
            };
            const fetcher = vi.fn().mockImplementation(confirmFor(holder));
            vi.stubGlobal("fetch", fetcher);
            const view = render(<Equip {...holder} dialog={dialog} />);
            const panel = within(screen.getByRole("dialog"));
            if (options)
                await userEvent.click(
                    panel.getByRole("radio", { name: /Armed/ }),
                );
            else
                await userEvent.selectOptions(
                    panel.getByRole("combobox", { name: /Accessory/ }),
                    "sight",
                );
            await userEvent.click(panel.getByRole("button", { name: "Save" }));
            await screen.findByText("Updated equipment.");
            expect(fetcher).toHaveBeenCalledTimes(1);
            const [path, request] = fetcher.mock.calls[0];
            expect(path).toBe(holder.commandHref);
            expect(Object.fromEntries(request.body)).toMatchObject({
                action: kind,
                assignment: sell.assignment,
                recovery_key: holder.recoveryKey,
                ...(options
                    ? { selection: '["armed"]' }
                    : { accessory: "sight" }),
            });
            view.unmount();
        }
    }
});
