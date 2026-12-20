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
import { Equip } from "../../equipment/Equip";
import {
    confirmFor,
    harness,
    page,
    response,
    sell,
} from "../../test/equipment";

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

test("changing options and adding accessories submit to the holder on the page", async () => {
    const holder = stash;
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
