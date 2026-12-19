import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { captureSuccessToasts } from "../../test/toasts";
import { card } from "../../test/modelCard";
import { ModelCards } from "./ModelCards";
import type { CardsPage, EquipmentCard } from "./cards";

const display = {
    ...card,
    details: [],
    stored: {
        ...card.stored,
        id: "",
        renameHref: "",
        statusHref: "",
        modelCardsHref: "",
        foundingBudget: false,
    },
};
const href = "/model/cards/";
const all: EquipmentCard = {
    id: "",
    name: "All equipment",
    selected: ["gun", "sight"],
    card: display,
    warning: null,
    revision: "",
    editHref: "",
    removeHref: "",
};
const named: EquipmentCard = {
    ...all,
    id: "choice",
    name: "Scout",
    revision: "first",
    selected: ["gun"],
    card: { ...display, rating: 27 },
    editHref: href + "choice/edit/",
    removeHref: href + "choice/remove/",
};
function page(requestKey: string, ...cards: EquipmentCard[]): CardsPage {
    return {
        href,
        createHref: href + "new/",
        viewer: "me",
        csrfToken: "csrf",
        requestKey,
        recoveryKey: "cards:me:vex",
        gangName: "Spiders",
        gangHref: "/gang/",
        modelName: "Vex",
        modelHref: "/model/",
        equipmentRevision: "current",
        equipment: [
            { id: "gun", name: "Autogun" },
            { id: "sight", name: "Scope" },
        ],
        cards: [all, ...cards],
        current: "",
        action: "",
        draft: null,
    };
}
function edit() {
    history.replaceState({}, "", named.editHref);
    return {
        ...page("one", named),
        action: "edit" as const,
        current: named.id,
    };
}
function json(data: unknown, status = 200) {
    return {
        status,
        ok: status === 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => data,
    };
}
function success(requestKey: string, page: CardsPage) {
    return json({
        page,
        requestKey,
        recorded: true,
        notice: "Saved.",
        card: named.id,
        revision: page.cards[1]?.revision,
    });
}
function mockRequests() {
    const requests = vi.fn();
    vi.stubGlobal("fetch", requests);
    return requests;
}
const link = (name: string) => screen.getByRole("link", { name });
const button = (name: string) => screen.getByRole("button", { name });
const input = () => screen.getByRole("textbox", { name: "Card name *" });
const gun = () => screen.getByRole("checkbox", { name: "Autogun" });
const scope = () => screen.getByRole("checkbox", { name: "Scope" });
function go(path: string) {
    act(() => {
        history.replaceState({}, "", path);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
}
beforeEach(() => {
    history.replaceState({}, "", href);
    // Complete traversal in this test. jsdom can otherwise deliver a queued Back
    // to a different document mounted by the next test.
    vi.spyOn(history, "back").mockImplementation(() => {
        history.replaceState({}, "", href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
});
afterEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

test("adds, edits and removes named cards in place", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    const renamed = { ...named, name: "Rider", revision: "second" };
    requests
        .mockResolvedValueOnce(success("one", page("two", named)))
        .mockResolvedValueOnce(success("two", page("three", renamed)))
        .mockResolvedValueOnce(success("three", page("four")));
    const notices = captureSuccessToasts();
    render(<ModelCards {...page("one")} />);
    await user.click(link("Add model card"));
    expect(location.pathname).toBe(href + "new/");
    expect(gun().matches(":checked")).toBe(true);
    expect(scope().matches(":checked")).toBe(true);
    await user.type(input(), "Scout");
    await user.click(scope());
    await user.click(button("Save model card"));
    expect(await screen.findByRole("link", { name: "Edit Scout" })).toBe(
        document.activeElement,
    );
    expect(location.pathname).toBe(href);
    await user.click(link("Edit Scout"));
    expect((input() as HTMLInputElement).value).toBe("Scout");
    expect(scope().matches(":checked")).toBe(false);
    expect(location.pathname).toBe(named.editHref);
    await user.clear(input());
    await user.type(input(), "Rider");
    await user.click(button("Save model card"));
    await user.click(await screen.findByRole("link", { name: "Remove Rider" }));
    expect(location.pathname).toBe(named.removeHref);
    expect(
        screen.getByText("Only the All equipment card will remain."),
    ).toBeTruthy();
    await user.click(button("Remove model card"));
    expect(await screen.findByRole("link", { name: "Add model card" })).toBe(
        document.activeElement,
    );
    expect(screen.queryByText("Rider")).toBeNull();
    expect(requests).toHaveBeenCalledTimes(3);
    expect(
        requests.mock.calls.map(([url, options]) => [
            url,
            options.method,
            options.body.get("action"),
            options.body.get("request_key"),
            options.body.get("revision"),
        ]),
    ).toEqual([
        [href, "POST", "create", "one", ""],
        [href, "POST", "edit", "two", "first"],
        [href, "POST", "remove", "three", "second"],
    ]);
    expect(requests.mock.calls[0][1].body.getAll("assignments")).toEqual([
        "gun",
    ]);
    expect(requests.mock.calls[2][1].body.get("last")).toBe("1");
    expect(notices).toEqual(["Saved.", "Saved.", "Saved."]);
});

test("keeps field errors beside the name and choices and updates the count on correction", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    requests
        .mockResolvedValueOnce(
            json(
                {
                    page: page("two", named),
                    recorded: true,
                    requestKey: "one",
                    errors: {
                        name: ["Duplicate name."],
                        assignments: ["Choose available equipment."],
                    },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(success("two", page("three", named)));
    render(<ModelCards {...edit()} />);
    await user.click(button("Save model card"));
    expect(await screen.findByText("Please fix 2 issues in the form.")).toBe(
        document.activeElement,
    );
    expect(screen.getByRole("textbox", { description: /Duplicate name/ })).toBe(
        input(),
    );
    expect(
        screen.getByRole("checkbox", {
            name: "Autogun",
            description: /Choose available equipment/,
        }),
    ).toBe(gun());
    expect((input() as HTMLInputElement).value).toBe(named.name);
    expect(location.pathname).toBe(named.editHref);
    await user.type(input(), "s");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(screen.queryByText("Duplicate name.")).toBeNull();
    await user.click(button("Select all"));
    expect(screen.queryByLabelText("Form issues")).toBeNull();
    await user.click(button("Save model card"));
    expect(
        await screen.findByRole("link", { name: "Edit Scout" }),
    ).toBeTruthy();
    expect(requests.mock.calls[1][1].body.get("request_key")).toBe("two");
});

test("a stale preview cannot replace a more recent selection", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    let finish!: (value: unknown) => void;
    requests.mockImplementationOnce(
        () =>
            new Promise((resolve) => {
                finish = resolve;
            }),
    );
    const preview = { href, viewer: "me", equipmentRevision: "current" };
    requests.mockResolvedValueOnce(
        json({
            ...preview,
            selected: ["sight"],
            card: { ...display, rating: 23 },
        }),
    );
    render(<ModelCards {...edit()} />);
    await user.click(button("Clear"));
    await waitFor(() => expect(requests).toHaveBeenCalledTimes(1));
    await user.click(scope());
    expect(await screen.findByText(/Card rating · 23¢/)).toBeTruthy();
    expect(requests.mock.calls[0][1].signal.aborted).toBe(true);
    await act(async () =>
        finish(
            json({
                ...preview,
                selected: [],
                card: { ...display, rating: 12 },
            }),
        ),
    );
    expect(screen.getByText(/Card rating · 23¢/)).toBeTruthy();
    expect(requests.mock.calls[1][0]).toContain("assignments=sight");
    expect(requests.mock.calls[1][0]).not.toContain("Scout");
});

test("a failed or mismatched preview can be retried without resetting the fields", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    const result = {
        href,
        viewer: "me",
        equipmentRevision: "current",
        selected: [],
        card: { ...display, rating: 12 },
    };
    requests
        .mockResolvedValueOnce(json({ ...result, viewer: "someone else" }))
        .mockResolvedValueOnce(json(result));
    render(<ModelCards {...edit()} />);
    await user.click(gun());
    await user.click(
        await screen.findByRole("button", { name: "Retry preview" }),
    );
    expect(await screen.findByText(/Card rating · 12¢/)).toBeTruthy();
    expect((input() as HTMLInputElement).value).toBe("Scout");
    expect(gun().matches(":checked")).toBe(false);
});

test("Back and Forward restore an unsaved draft, and Cancel discards it", async () => {
    const user = userEvent.setup();
    render(<ModelCards {...page("one", named)} />);
    await user.click(link("Edit Scout"));
    await user.type(input(), "s");
    await user.click(scope());
    go(href);
    expect(link("Edit Scout")).toBe(document.activeElement);
    go(named.editHref);
    expect((input() as HTMLInputElement).value).toBe("Scouts");
    expect(scope().matches(":checked")).toBe(true);
    await user.click(button("Cancel"));
    await user.click(link("Edit Scout"));
    expect((input() as HTMLInputElement).value).toBe("Scout");
    expect(scope().matches(":checked")).toBe(false);
});

test("restores a dropped removal reply on the list and retries with the original key and fresh credentials", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    requests
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(json({}, 403))
        .mockResolvedValueOnce(success("one", page("three")));
    const view = render(<ModelCards {...page("one", named)} />);
    await user.click(link("Remove Scout"));
    await user.click(button("Remove model card"));
    await screen.findByRole("button", { name: "Retry save" });
    expect(location.pathname).toBe(href);
    expect(sessionStorage.getItem("cards:me:vex")).not.toContain("csrf");
    view.unmount();
    render(<ModelCards {...page("two")} csrfToken="rotated" />);
    expect(screen.getByText(/Scout · Autogun/)).toBeTruthy();
    await user.click(button("Retry save"));
    expect(
        await screen.findByText(/session could not be verified/),
    ).toBeTruthy();
    expect(button("Retry save").matches(":enabled")).toBe(true);
    expect(screen.queryByRole("link", { name: "Add model card" })).toBeNull();
    await user.click(button("Retry save"));
    await screen.findByRole("link", { name: "Add model card" });
    const original = new URLSearchParams(requests.mock.calls[0][1].body);
    original.set("csrfmiddlewaretoken", "rotated");
    expect(requests.mock.calls[2][1].body.toString()).toBe(original.toString());
    expect(sessionStorage.getItem("cards:me:vex")).toBeNull();
});

test("a recorded conflict preserves the draft until the owner reviews the latest selection", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    const saved = {
        ...named,
        name: "Other tab",
        revision: "second",
        selected: [],
    };
    const fresh = {
        ...page("two", saved),
        equipmentRevision: "changed",
        equipment: [{ id: "sight", name: "Scope" }],
        cards: [{ ...all, selected: ["sight"] }, saved],
    };
    requests
        .mockResolvedValueOnce(
            json(
                {
                    page: fresh,
                    requestKey: "one",
                    recorded: true,
                    code: "cards_changed",
                    errors: { __all__: ["This card changed."] },
                },
                409,
            ),
        )
        .mockResolvedValueOnce(success("two", page("three", named)));
    render(<ModelCards {...edit()} />);
    await user.type(input(), "s");
    await user.click(button("Save model card"));
    expect(await screen.findByText(/Saved card · Other tab/)).toBeTruthy();
    expect(input().matches(":disabled")).toBe(true);
    expect(screen.getByText(/Scouts · Autogun/)).toBeTruthy();
    await user.click(button("Review changes"));
    expect((input() as HTMLInputElement).value).toBe("Scouts");
    expect(screen.queryByRole("checkbox", { name: "Autogun" })).toBeNull();
    await user.click(button("Save model card"));
    const body = requests.mock.calls[1][1].body;
    expect(body.get("revision")).toBe("second");
    expect(body.get("equipment_revision")).toBe("changed");
    expect(body.getAll("assignments")).toEqual([]);
});

test("a consumed key and a mismatched page cannot release an uncertain command", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    requests
        .mockResolvedValueOnce(
            success("one", { ...page("two", named), viewer: "elsewhere" }),
        )
        .mockResolvedValueOnce(
            json(
                {
                    page: page("three", named),
                    requestKey: "one",
                    code: "key_used",
                    errors: { __all__: ["Reused."] },
                },
                409,
            ),
        )
        .mockResolvedValueOnce(
            json(
                {
                    page: page("four", named),
                    requestKey: "one",
                    recorded: true,
                    errors: { name: ["Duplicate."] },
                },
                422,
            ),
        );
    render(<ModelCards {...edit()} />);
    await user.click(button("Save model card"));
    expect(input().matches(":disabled")).toBe(true);
    await user.click(await screen.findByRole("button", { name: "Retry save" }));
    expect(input().matches(":disabled")).toBe(true);
    await user.click(button("Retry save"));
    await user.click(
        await screen.findByRole("button", { name: "Review changes" }),
    );
    expect(input().matches(":enabled")).toBe(true);
    expect(
        requests.mock.calls.map(([, options]) =>
            options.body.get("request_key"),
        ),
    ).toEqual(["one", "one", "one"]);
});

test("a pending command survives same-document Back and duplicate submission", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    let finish!: (value: unknown) => void;
    requests.mockImplementationOnce(
        () =>
            new Promise((resolve) => {
                finish = resolve;
            }),
    );
    render(<ModelCards {...page("one", named)} />);
    await user.click(link("Edit Scout"));
    const element = input().closest("form")!;
    fireEvent.submit(element);
    fireEvent.submit(element);
    go(href);
    expect(input().matches(":disabled")).toBe(true);
    expect(requests).toHaveBeenCalledTimes(1);
    await act(async () => finish(success("one", page("two", named))));
    expect(await screen.findByRole("link", { name: "Edit Scout" })).toBe(
        document.activeElement,
    );
});

test("the updated list owns Back before the browser can restore the previous cards", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    const namesAtReturn: string[] = [];
    vi.mocked(history.back).mockImplementation(() => {
        namesAtReturn.push(document.querySelector("h1")?.textContent ?? "");
        history.replaceState({}, "", href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    requests.mockResolvedValueOnce(success("one", page("two", named)));
    render(<ModelCards {...page("one")} />);
    await user.click(link("Add model card"));
    await user.type(input(), "Scout");
    await user.click(button("Save model card"));
    expect(await screen.findByRole("link", { name: "Edit Scout" })).toBe(
        document.activeElement,
    );
    expect(namesAtReturn).toEqual(["Model cards"]);
});

test("a purchase during a preview lets the player review the changed equipment before saving", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    const gear = [...page("one").equipment, { id: "coat", name: "Armour" }];
    const changed = {
        ...page("fresh"),
        equipment: gear,
        equipmentRevision: "after",
        cards: [{ ...all, selected: gear.map((item) => item.id) }, named],
    };
    requests.mockResolvedValueOnce(
        json({ error: "This model’s equipment changed.", page: changed }, 409),
    );
    render(<ModelCards {...edit()} />);
    await user.click(gun());
    const review = await screen.findByRole("button", {
        name: "Review changes",
    });
    expect(
        screen.getByText(/Available now · Autogun, Scope, Armour/),
    ).toBeTruthy();
    expect(input().matches(":disabled")).toBe(true);
    fireEvent.submit(input().closest("form")!);
    expect(requests).toHaveBeenCalledTimes(1);
    await user.click(review);
    expect(
        screen.getByRole("checkbox", { name: "Armour" }).matches(":checked"),
    ).toBe(false);
    expect(gun().matches(":checked")).toBe(false);
    expect(input().matches(":disabled")).toBe(false);
});

test("a removal needs fresh confirmation when this becomes the last named card", async () => {
    const user = userEvent.setup();
    const other = {
        ...named,
        id: "two",
        name: "Long range",
        editHref: href + "two/edit/",
        removeHref: href + "two/remove/",
    };
    const requests = mockRequests();
    requests
        .mockResolvedValueOnce(
            json(
                {
                    page: page("two", named),
                    requestKey: "one",
                    recorded: true,
                    code: "cards_changed",
                    errors: { __all__: ["Check what will remain."] },
                },
                409,
            ),
        )
        .mockResolvedValueOnce(success("two", page("three")));
    render(<ModelCards {...page("one", named, other)} />);
    await user.click(link("Remove Scout"));
    expect(screen.queryByText(/Only the All equipment/)).toBeNull();
    await user.click(button("Remove model card"));
    await user.click(
        await screen.findByRole("button", { name: "Review changes" }),
    );
    expect(screen.getByText(/Only the All equipment/)).toBeTruthy();
    expect(requests).toHaveBeenCalledTimes(1);
    await user.click(button("Remove model card"));
    expect(await screen.findByRole("link", { name: "Add model card" })).toBe(
        document.activeElement,
    );
    expect(requests.mock.calls.map(([, o]) => o.body.get("last"))).toEqual([
        "0",
        "1",
    ]);
});

test("a card removed in another tab cannot be resaved from this draft", async () => {
    const user = userEvent.setup();
    const requests = mockRequests();
    requests.mockResolvedValueOnce(
        json(
            {
                page: page("two"),
                requestKey: "one",
                recorded: true,
                code: "cards_changed",
                errors: { __all__: ["Return to model cards."] },
            },
            409,
        ),
    );
    render(<ModelCards {...edit()} />);
    await user.click(button("Save model card"));
    await user.click(
        await screen.findByRole("button", { name: "Back to model cards" }),
    );
    expect(link("Add model card")).toBe(document.activeElement);
    expect(screen.queryByRole("link", { name: "Edit Scout" })).toBeNull();
    expect(requests).toHaveBeenCalledTimes(1);
});
