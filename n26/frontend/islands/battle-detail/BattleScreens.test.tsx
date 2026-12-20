import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { Profiler } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { BattleScreens } from "./BattleScreens";
import type { BattlePage } from "./battle";
import type { BattleEditorProps } from "./BattleEditor";

const campaign = "/n26/campaigns/iron/";
const href = campaign + "battles/gate/";
const action = href + "edit/";
const gangs = [
    { value: "a", label: "Ironwatch" },
    { value: "b", label: "Canal Ward" },
];
const page: BattlePage = {
    href,
    editorKey: "editor",
    task: "",
    recoveryKey: "record",
    requestKey: "read-one",
    revision: 1,
    title: "The Gate",
    date: "18 December 2026",
    campaign: "Ash Road",
    breadcrumbs: [],
    cycle: null,
    archived: false,
    canRestore: false,
    archiveHref: href + "remove/",
    editHref: action,
    outcome: null,
    resultLabel: "Not recorded",
    stake: null,
    scenario: null,
    results: [],
    participants: [],
    recorded: null,
    csrfToken: "token",
    printUrl: "",
    viewUrl: "",
};
const create: BattleEditorProps = {
    pageTitle: "Record a battle",
    detailKey: "",
    campaignName: "Ash Road",
    campaignHref: campaign,
    heading: "Record a battle",
    editing: false,
    action: campaign + "battles/new/",
    commandHref: campaign + "battles/new/save/",
    back: campaign,
    csrfToken: "create-token",
    values: {
        request_key: "new",
        scenario: "The Gate",
        date: "2026-12-18",
        gangs: "[]",
    },
    choices: { gangs },
    labels: {},
    errors: {},
    initialConflict: false,
    current: null,
    recoveryKey: "creation",
    cycles: null,
    cycleOptionsHref: "",
    scenario: null,
};
const edit: BattleEditorProps = {
    ...create,
    action,
    pageTitle: "Edit The Gate",
    heading: "Edit battle",
    editing: true,
    archived: false,
    detailKey: page.recoveryKey,
    commandHref: action + "save/",
    back: href,
    recoveryKey: page.editorKey,
    csrfToken: "edit-token",
    values: {
        ...create.values,
        request_key: "change",
        revision: "1",
        gangs: '["a"]',
        result: "not_recorded",
        winners: "[]",
    },
    choices: {
        gangs,
        winners: gangs,
        result: [
            { value: "not_recorded", label: "Not recorded" },
            { value: "winners", label: "Winner or winners" },
        ],
    },
    labels: { result: "Outcome" },
};
const recorded = {
    nextUrl: href,
    requestKey: "new",
    editorKey: create.recoveryKey,
    detailKey: page.recoveryKey,
    version: 1,
    message: "Battle saved.",
    replayed: false,
};
const changed = {
    ...recorded,
    requestKey: "change",
    editorKey: edit.recoveryKey,
    version: 2,
};
const updated = {
    ...page,
    title: "After dark",
    revision: 2,
    requestKey: "read-two",
};
const request = vi.fn();
const json = (data: unknown, status = 200) => Response.json(data, { status });
function button(name: string) {
    return screen.getByRole("button", { name });
}
function form() {
    return screen.getByRole("textbox", { name: "Name" }).closest("form")!;
}
function link() {
    return screen.getByRole("link", { name: "Edit battle" });
}
function expectHeader(title: string) {
    return waitFor(() =>
        expect(document.activeElement).toBe(
            screen.getByRole("heading", { name: title, level: 1 }),
        ),
    );
}
function visit(url: string) {
    act(() => {
        history.replaceState({ htmx: false }, "", url);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
}
beforeEach(() => {
    history.replaceState({}, "", href);
    vi.stubGlobal("fetch", request);
});
afterEach(() => {
    request.mockReset();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    history.replaceState(null, "", "/");
    sessionStorage.clear();
});

test("opens a newly recorded battle without leaving a creation form in history", async () => {
    history.replaceState(null, "", create.action + "?crew=2");
    const push = vi.spyOn(history, "pushState");
    request
        .mockResolvedValueOnce(json(recorded))
        .mockResolvedValueOnce(json({ ...page, editHref: "", editorKey: "" }));
    render(<BattleScreens {...create} />);
    fireEvent.click(screen.getByLabelText("Ironwatch"));
    fireEvent.submit(form());
    fireEvent.submit(form());
    await expectHeader(page.title);
    expect(request).toHaveBeenCalledTimes(2);
    expect(request.mock.calls[0][0]).toBe(create.commandHref + "?inline=1");
    expect(request.mock.calls[0][1].body.get("gangs")).toBe('["a"]');
    expect(request.mock.calls[1][0]).toBe(href);
    expect(request.mock.calls[1][1]).toMatchObject({
        headers: { Accept: "application/json" },
        cache: "no-store",
    });
    expect(location.pathname + location.search).toBe(href);
    expect(push).not.toHaveBeenCalled();
    expect(screen.queryByText("Edit battle")).toBeNull();
    expect(sessionStorage.getItem(create.recoveryKey)).toBeNull();
});

test("saves an edited battle and reads its latest details in place", async () => {
    const back = vi.spyOn(history, "back").mockImplementation(() => {});
    request
        .mockResolvedValueOnce(json(edit))
        .mockResolvedValueOnce(json(changed))
        .mockResolvedValueOnce(json(updated));
    render(<BattleScreens {...page} />);
    fireEvent.click(link());
    await expectHeader("Edit battle");
    expect(location.pathname).toBe(action);
    fireEvent.change(screen.getByLabelText("Name"), {
        target: { value: updated.title },
    });
    fireEvent.click(button("Save changes"));
    await expectHeader(updated.title);
    expect(back).toHaveBeenCalledTimes(1);
    expect(request.mock.calls.map(([url]) => url)).toEqual([
        action,
        edit.commandHref + "?inline=1",
        href,
    ]);
    const body = request.mock.calls[1][1].body;
    expect(body.get("scenario")).toBe(updated.title);
    expect(body.get("revision")).toBe("1");
    expect(body.get("request_key")).toBe("change");
    expect(document.title).toBe("After dark | Gyrinx");
});

test("an interrupted read after a confirmed save only retries the read", async () => {
    history.replaceState(null, "", action);
    request
        .mockResolvedValueOnce(json(changed))
        .mockResolvedValueOnce(json(page))
        .mockResolvedValueOnce(json(updated));
    render(<BattleScreens {...edit} />);
    fireEvent.click(button("Save changes"));
    await expectHeader("Battle saved");
    expect(location.pathname).toBe(href);
    expect(sessionStorage.getItem(edit.recoveryKey)).toBeNull();
    expect(screen.queryByText("Save changes")).toBeNull();
    fireEvent.click(button("Try again"));
    expect(screen.getByText(/battle was saved/)).toBeTruthy();
    expect(screen.queryByText("Save changes")).toBeNull();
    expect(button("Try again").matches(":disabled")).toBe(true);
    await expectHeader(updated.title);
    expect(
        request.mock.calls.filter(([, init]) => init.method === "POST"),
    ).toHaveLength(1);
    expect(request.mock.calls.map(([url]) => url)).toEqual([
        edit.commandHref + "?inline=1",
        href,
        href,
    ]);
});

test("a receipt for another command keeps the exact original choices for retry", async () => {
    history.replaceState(null, "", create.action);
    request
        .mockResolvedValueOnce(json({ ...recorded, requestKey: "other" }))
        .mockResolvedValueOnce(json({ ...recorded, replayed: true }))
        .mockResolvedValueOnce(json(page));
    const mounted = render(<BattleScreens {...create} />);
    fireEvent.click(screen.getByLabelText("Canal Ward"));
    fireEvent.click(button("Record battle"));
    await screen.findByText(/could not be confirmed/);
    mounted.unmount();
    render(
        <BattleScreens
            {...create}
            csrfToken="fresh"
            values={{ ...create.values, request_key: "later" }}
        />,
    );
    fireEvent.click(button("Retry save"));
    await expectHeader(page.title);
    const before = new URLSearchParams(request.mock.calls[0][1].body);
    before.set("csrfmiddlewaretoken", "fresh");
    expect(request.mock.calls[1][1].body.toString()).toBe(before.toString());
    expect(before.get("gangs")).toBe('["b"]');
});

test("a stale edit keeps the draft until review and uses new signed values", async () => {
    history.replaceState(null, "", action);
    const latest = {
        ...edit,
        values: {
            ...edit.values,
            scenario: updated.title,
            request_key: "another",
            revision: "2",
        },
    };
    request
        .mockResolvedValueOnce(
            json(
                {
                    code: "revision_conflict",
                    errors: { __all__: ["Battle changed."] },
                    reviewUrl: action,
                    current: {
                        scenario: updated.title,
                        date: "2026-12-18",
                        revision: 2,
                    },
                },
                409,
            ),
        )
        .mockResolvedValueOnce(json(latest));
    render(<BattleScreens {...edit} />);
    fireEvent.change(screen.getByLabelText("Name"), {
        target: { value: "My draft" },
    });
    fireEvent.submit(form());
    await screen.findByText(/After dark ·/);
    expect(screen.getByDisplayValue("My draft").matches(":disabled")).toBe(
        true,
    );
    fireEvent.click(button("Review current battle"));
    await screen.findByDisplayValue(updated.title);
    expect(new FormData(form()).get("request_key")).toBe("another");
    expect(sessionStorage.getItem(edit.recoveryKey)).toBeNull();
});

test.each(["Back", "Forward"])(
    "%s works as soon as the destination heading has focus",
    async (direction) => {
        const back = direction === "Back";
        history.replaceState({}, "", back ? href : action);
        request.mockImplementation(async (url) =>
            json(url === href ? page : edit),
        );
        let moved = false;
        render(
            <Profiler
                id="battle"
                onRender={() => {
                    const heading = document.activeElement;
                    if (
                        moved ||
                        heading?.tagName !== "H1" ||
                        heading.textContent !==
                            (back ? "Edit battle" : page.title)
                    )
                        return;
                    // Browser navigation is available as soon as the new screen is visible.
                    moved = true;
                    history.replaceState(
                        { htmx: false },
                        "",
                        back ? href : action,
                    );
                    window.dispatchEvent(new PopStateEvent("popstate"));
                }}
            >
                <BattleScreens {...(back ? page : edit)} />
            </Profiler>,
        );
        if (back) fireEvent.click(link());
        else visit(href);
        await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
        expect(moved).toBe(true);
        await expectHeader(back ? page.title : "Edit battle");
        expect(location.pathname).toBe(back ? href : action);
        expect(request.mock.calls.map(([url]) => url)).toEqual(
            back ? [action, href] : [href, action],
        );
    },
);

test("Back keeps the draft for Forward and Cancel clears it", async () => {
    request.mockImplementation(async (url) => json(url === href ? page : edit));
    const back = vi.spyOn(history, "back").mockImplementation(() => {});
    render(<BattleScreens {...page} />);
    fireEvent.click(link());
    await expectHeader("Edit battle");
    fireEvent.change(screen.getByLabelText("Name"), {
        target: { value: "My draft" },
    });
    visit(href);
    await expectHeader(page.title);
    visit(action);
    await screen.findByDisplayValue("My draft");
    fireEvent.click(button("Cancel"));
    await expectHeader(page.title);
    visit(action);
    await screen.findByDisplayValue(page.title);
    expect(request.mock.calls.every(([, init]) => init.method !== "POST")).toBe(
        true,
    );
    back.mockRestore();
});

test("Forward keeps changed drafts for review when another player has saved", async () => {
    const later = {
        ...edit,
        values: {
            ...edit.values,
            scenario: updated.title,
            revision: "2",
            request_key: "later",
        },
    };
    request
        .mockResolvedValueOnce(json(edit))
        .mockResolvedValueOnce(json(updated))
        .mockResolvedValueOnce(json(later))
        .mockResolvedValueOnce(
            json({
                ...later,
                values: { ...later.values, request_key: "fresh" },
            }),
        );
    render(<BattleScreens {...page} />);
    fireEvent.click(link());
    await expectHeader("Edit battle");
    fireEvent.change(screen.getByLabelText("Name"), {
        target: { value: "My draft" },
    });
    visit(href);
    await expectHeader(updated.title);
    visit(action);
    await screen.findByText(/After dark ·/);
    expect(screen.getByDisplayValue("My draft").matches(":disabled")).toBe(
        true,
    );
    fireEvent.click(button("Review current battle"));
    await screen.findByDisplayValue(updated.title);
    expect(request.mock.calls.every(([, init]) => init.method !== "POST")).toBe(
        true,
    );
});

test("a late response cannot replace a newer screen", async () => {
    let finish!: (value: Response) => void;
    request
        .mockReturnValueOnce(
            new Promise<Response>((resolve) => {
                finish = resolve;
            }),
        )
        .mockResolvedValueOnce(json(updated));
    render(<BattleScreens {...page} />);
    fireEvent.click(link());
    visit(href);
    await expectHeader(updated.title);
    await act(async () => finish(json(edit)));
    expect(screen.queryByText("Save changes")).toBeNull();
    expect(location.pathname).toBe(href);
});

test.each([
    { detailKey: "other" },
    { choices: { ...edit.choices, gangs: [null] } },
    { commandHref: "/wrong-battle/" },
])(
    "unrelated or incomplete editor data stays out of the form: %j",
    async (invalid) => {
        request.mockResolvedValueOnce(json({ ...edit, ...invalid }));
        render(<BattleScreens {...page} />);
        fireEvent.click(link());
        await screen.findByText(/battle could not be loaded/);
        expect(screen.queryByDisplayValue(page.title)).toBeNull();
    },
);

test("only participants can receive a stake and a removed selection stays visible", () => {
    const withStake = {
        ...edit,
        values: { ...edit.values, stake_awarded_to: "a", stake: "mine" },
        labels: {
            ...edit.labels,
            stake: "Territory",
            stake_awarded_to: "Territory goes to",
        },
        choices: {
            ...edit.choices,
            stake: [{ value: "mine", label: "The mine" }],
            stake_awarded_to: [{ value: "", label: "Not awarded" }, ...gangs],
        },
    };
    render(<BattleScreens {...withStake} />);
    const award = screen.getByLabelText("Territory goes to");
    expect(within(award).queryByText("Canal Ward")).toBeNull();
    const participants = within(
        screen.getByRole("group", { name: "Participants" }),
    );
    fireEvent.click(participants.getByLabelText("Canal Ward"));
    fireEvent.click(participants.getByLabelText("Ironwatch"));
    expect(
        within(award).getByText("Ironwatch (no longer participating)"),
    ).toBeTruthy();
    expect(new FormData(form()).get("stake_awarded_to")).toBe("a");
    fireEvent.change(award, { target: { value: "b" } });
    expect(within(award).queryByText(/Ironwatch/)).toBeNull();
    expect(new FormData(form()).get("stake_awarded_to")).toBe("b");
});

test("field errors guide the player to winning participants and count beside Save", async () => {
    const message = "Select at least one winning gang.";
    request.mockResolvedValueOnce(
        json({ errors: { winners: [message] } }, 422),
    );
    render(<BattleScreens {...edit} />);
    fireEvent.change(screen.getByLabelText("Outcome"), {
        target: { value: "winners" },
    });
    fireEvent.submit(form());
    const group = within(screen.getByRole("group", { name: "Winning gangs" }));
    await group.findByText(message);
    await waitFor(() =>
        expect(document.activeElement).toBe(group.getByRole("alert")),
    );
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(group.queryByLabelText("Canal Ward")).toBeNull();
    fireEvent.click(group.getByLabelText("Ironwatch"));
    expect(screen.queryByText(message)).toBeNull();
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
});
