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
import { ModelScreens } from "./ModelScreens";
import {
    confirmFor,
    harness,
    page,
    response,
    sell,
} from "../../test/equipment";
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
        .mockResolvedValueOnce(
            response({
                page: {
                    ...page,
                    model,
                    action: "/vex/equip/?list=house",
                    listingHref: "/vex/equip/?list=house",
                    displayHref: "/vex/equip/display/",
                    commandHref: "/vex/equip/command/",
                },
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    render(<ModelScreens {...page} model={model} />);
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
    visitHistory("/vex/equip/?list=house");
    await screen.findByRole("heading", { name: "Vex", level: 1 });
    expect(harnessPrice().value).toBe("17");
    expect(
        screen.getByRole<HTMLInputElement>("radio", { name: /Armed/ }).checked,
    ).toBe(true);
    expect(fetcher).toHaveBeenCalledTimes(3);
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
    render(<ModelScreens {...page} model={model} />);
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
    render(<ModelScreens {...page} model={model} />);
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
    render(<ModelScreens {...page} model={model} />);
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

test("selling, refunding and removing gear refresh the current fighter", async () => {
    for (const [kind, label] of [
        ["sell", "Sell"],
        ["refund", "Refund"],
        ["remove", "Remove"],
    ]) {
        const fetcher = vi.fn().mockImplementation(confirmFor(rook));
        vi.stubGlobal("fetch", fetcher);
        const view = render(
            <ModelScreens
                {...rook}
                dialog={{ ...sell, kind, submit_label: label, review: "terms" }}
            />,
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
            equipment_review: "terms",
        });
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(
            screen.getByRole("heading", { level: 1, name: "Rook" }),
        ).toBeTruthy();
        view.unmount();
    }
});

test("only a matching receipt can take Equip back to the gang after the model leaves", async () => {
    const navigate = vi.fn();
    vi.stubGlobal("location", {
        href: location.href,
        origin: location.origin,
        pathname: location.pathname,
        assign: navigate,
    });
    const send = vi
        .fn()
        .mockImplementationOnce(() =>
            response({
                requestKey: "wrong",
                outcome: "completed",
                reviewHref: rook.gangHref,
            }),
        )
        .mockImplementationOnce((_url, request) =>
            response({
                requestKey: request.body.get("request_key"),
                outcome: "completed",
                reviewHref: rook.gangHref,
            }),
        );
    vi.stubGlobal("fetch", send);
    render(<ModelScreens {...rook} dialog={{ ...sell, review: "terms" }} />);
    await userEvent.click(screen.getByRole("button", { name: "Sell" }));
    const retry = await screen.findByRole("button", { name: "Retry change" });
    expect(navigate).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(rook.recoveryKey)).toContain(
        "equipment_review=terms",
    );
    await userEvent.click(retry);
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(rook.gangHref));
    expect(send.mock.calls[0][1].body.toString()).toBe(
        send.mock.calls[1][1].body.toString(),
    );
    expect(sessionStorage.getItem(rook.recoveryKey)).toBeNull();
});

test("changing options and adding accessories submit to the holder on the page", async () => {
    const holder = rook;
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
        const view = render(<ModelScreens {...holder} dialog={dialog} />);
        const panel = within(screen.getByRole("dialog"));
        if (options)
            await userEvent.click(panel.getByRole("radio", { name: /Armed/ }));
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
            ...(options ? { selection: '["armed"]' } : { accessory: "sight" }),
        });
        view.unmount();
    }
});

test("in-place counter changes use fresh keys and preserve an edited purchase through refresh", async () => {
    const changed = {
        ...model,
        card: {
            ...model.card,
            details: [
                {
                    ...model.card.details[0],
                    parts: [{ ...model.card.details[0].parts[0], value: 4 }],
                },
                model.card.details[1],
            ],
        },
    };
    const fetcher = vi.fn().mockImplementation((_href, options) =>
        Promise.resolve(
            response({
                requestKey: options.body.get("request_key"),
                outcome: "completed",
                confirmation: null,
                page: { ...page, model: changed },
            }),
        ),
    );
    vi.stubGlobal("fetch", fetcher);
    render(<ModelScreens {...page} model={model} />);
    await userEvent.click(screen.getByRole("button", { name: "Expand all" }));
    await userEvent.click(screen.getByRole("radio", { name: /Armed/ }));
    await userEvent.click(
        screen.getByRole("button", { name: "Add one to Ammo" }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fetcher).toHaveBeenCalledTimes(1);
    const first = new URLSearchParams(fetcher.mock.calls[0][1].body);
    expect(Object.fromEntries(first)).toMatchObject({
        action: "tally",
        assignment: "ammo-counter",
        change: "1",
        personal_activity: "hire-action",
    });
    expect(
        (screen.getByRole("radio", { name: /Armed/ }) as HTMLInputElement)
            .checked,
    ).toBe(true);
    await userEvent.click(
        screen.getByRole("button", { name: "Add one to Ammo" }),
    );
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    expect(fetcher.mock.calls[1][1].body.get("request_key")).not.toBe(
        first.get("request_key"),
    );
});

test("fighter equipment can move directly to the stash when another model is offered", async () => {
    const fetcher = vi.fn().mockImplementation(confirmFor({ ...page, model }));
    vi.stubGlobal("fetch", fetcher);
    render(
        <ModelScreens
            {...page}
            model={model}
            dialog={{
                ...sell,
                kind: "reassign",
                title: "Move Autogun",
                submit_label: "Move",
                submit_variant: "primary",
                models: [{ key: "rook", name: "Rook" }],
            }}
        />,
    );
    expect(
        (screen.getByRole("combobox", { name: "To" }) as HTMLSelectElement)
            .value,
    ).toBe("rook");
    const actions = within(screen.getByRole("dialog"));
    expect(
        actions.getAllByRole("button").map((button) => button.textContent),
    ).toEqual(["Cancel", "To the stash", "Move"]);
    expect(actions.getByRole("button", { name: "Move" }).className).toContain(
        "n26-button-primary",
    );
    await userEvent.click(
        actions.getByRole("button", { name: "To the stash" }),
    );
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    expect(Object.fromEntries(fetcher.mock.calls[0][1].body)).toMatchObject({
        action: "reassign",
        to: "stash",
        assignment: "gun-copy",
    });
});

test("hiding a choice keeps the search and payment through a failed card read", async () => {
    const next = {
        ...page,
        requestKey: "next",
        model: {
            ...model,
            card: { ...model.card, details: model.card.details.slice(0, 1) },
        },
    };
    const api = vi
        .fn()
        .mockImplementationOnce(async (_url: string, init: RequestInit) =>
            response({
                requestKey: (init.body as URLSearchParams).get("request_key"),
                cardKey: page.navigationKey + ":card:vex",
                notice: "Dismissed Skills.",
            }),
        )
        .mockResolvedValueOnce(
            response({ page: { ...next, model: rook.model } }),
        )
        .mockResolvedValueOnce(response({ page: next }));
    vi.stubGlobal("fetch", api);
    render(<ModelScreens {...page} model={model} />);
    await userEvent.type(screen.getByRole("searchbox"), "Harness");
    fireEvent.change(harnessPrice(), { target: { value: "17" } });
    await userEvent.click(screen.getByRole("radio", { name: /Armed/ }));
    await userEvent.click(
        screen.getByRole("button", { name: "Dismiss Skills" }),
    );
    const retry = await screen.findByRole("button", { name: "Retry load" });
    expect(
        screen.getByText(
            /Dismissed Skills\. The equipment details could not be loaded/,
        ),
    ).toBeTruthy();
    expect(harnessPrice().value).toBe("17");
    expect(
        screen
            .getByRole("button", { name: "Buy Harness" })
            .matches(":disabled"),
    ).toBe(true);
    expect(
        screen
            .getByRole("button", { name: "Add one to Ammo" })
            .matches(":disabled"),
    ).toBe(true);
    visitHistory("/rook/equip/");
    expect(location.pathname).toBe("/equip/");
    expect(api).toHaveBeenCalledTimes(2);
    await userEvent.click(retry);
    await waitFor(() =>
        expect(
            screen.queryByRole("button", { name: "Dismiss Skills" }),
        ).toBeNull(),
    );
    expect(
        api.mock.calls.map(
            ([url]) => new URL(String(url), location.origin).pathname,
        ),
    ).toEqual(["/dismiss/", "/equip/display/", "/equip/display/"]);
    expect(Object.fromEntries(api.mock.calls[0][1].body)).toMatchObject({
        source: "model",
        card_key: "equip:owner:family:card:vex",
        back: "/equip/",
    });
    expect(screen.getByRole<HTMLInputElement>("searchbox").value).toBe(
        "Harness",
    );
    expect(harnessPrice().value).toBe("17");
    expect(
        screen.getByRole<HTMLInputElement>("radio", { name: /Armed/ }).checked,
    ).toBe(true);
    expect(location.search).toBe("?list=house");
    expect(
        screen
            .getByRole("button", { name: "Buy Harness" })
            .matches(":disabled"),
    ).toBe(false);
});
