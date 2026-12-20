import {
    cleanup,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { departure } from "../../test/departure";
import { card } from "../../test/modelCard";
import { Characteristics } from "./Fields";
import { FighterEdit } from "./FighterEdit";
import type { FighterEditProps } from "./types";

const here = "/n26/fighters/vex/edit/";
const recoveryKey = "fighter-edit:player:vex";
const onToast = vi.fn();

function expectToast(message: string) {
    return waitFor(() =>
        expect(onToast).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({
                detail: { message, variant: "success", duration: 4000 },
            }),
        ),
    );
}

function props(): FighterEditProps {
    return {
        id: "vex",
        gangId: "gang",
        name: "Vex",
        gangName: "The Ashen Choir",
        gangHref: "/n26/gangs/gang/",
        role: "Ganger",
        owner: { name: "Player", href: "/users/player/" },
        card,
        tabs: [
            { label: "Edit", href: here, current: true },
            {
                label: "Equip",
                href: "/n26/fighters/vex/equip/",
                current: false,
            },
        ],
        switcher: {
            heading: "Other models",
            menuLabel: "Other models",
            placeholder: "Search models",
            items: [],
        },
        menu: [],
        figures: {
            items: [],
            roster: { count: 1, rating: 35, groups: [], models: [] },
        },
        notes: {
            id: "notes",
            name: "notes",
            label: "Notes",
            initialValue: "",
            config: {},
        },
        lore: {
            id: "lore",
            name: "lore",
            label: "Lore",
            initialValue: "",
            config: {},
        },
        editRevisions: { notes: "0", lore: "0", picture: "0", details: "0" },
        picture: { imageUrl: "", ratio: "4:5", maxPx: 1600 },
        stats: [
            {
                name: "statline-movement",
                label: "M",
                description: "Movement",
                value: "",
                placeholder: '5"',
                highlighted: false,
                firstOfGroup: true,
                error: "",
            },
        ],
        skills: null,
        subtypes: null,
        rules: null,
        dismissed: [],
        activity: {
            gangId: "gang",
            commandHref: "/n26/fighters/vex/actions/command/",
            marks: [],
            hireTime: null,
            panels: [],
            missingCounters: [],
            rankSummaries: [],
            rankHistory: [],
            actionHistory: [],
            results: [],
        },
        renameDialog: null,
        ratingDialog: null,
        equipmentDialog: null,
        statusDialog: null,
        counterDialog: null,
        csrfToken: "fresh",
        here,
        recoveryKey,
        signInHref: "/accounts/login/",
    };
}

function json(value: unknown, status = 200) {
    return new Response(JSON.stringify(value), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

beforeEach(() => {
    window.addEventListener("toast", onToast);
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});

afterEach(() => {
    cleanup();
    window.removeEventListener("toast", onToast);
    onToast.mockClear();
    sessionStorage.clear();
    history.replaceState({}, "", "/");
    vi.unstubAllGlobals();
});

test.each([
    ["Notes", "notes", "Lore"],
    ["Lore", "lore", "Notes"],
] as const)(
    "saving %s toasts once and keeps the other draft mounted",
    async (title, section, other) => {
        const label = `Save ${section}`;
        const savedText = `New ${section}`;
        const confirmation = `${title} saved.`;
        history.replaceState({}, "", here);
        const initial = props();
        const submit = vi.fn((_url: string, request?: RequestInit) => {
            if (request?.method === "POST")
                return Promise.resolve(
                    json({
                        outcome: "completed",
                        revision: "1",
                        messages: [{ tone: "success", text: confirmation }],
                    }),
                );
            return Promise.resolve(
                json({
                    page: {
                        ...initial,
                        [section]: {
                            ...initial[section],
                            initialValue: savedText,
                        },
                    },
                }),
            );
        });
        vi.stubGlobal("fetch", submit);
        render(<FighterEdit {...initial} />);
        const user = userEvent.setup();
        const modelCard = screen.getByRole("region", {
            name: "Vex model card",
        });
        const tabs = screen.getByRole("navigation", {
            name: "This model's screens",
        });
        expect(
            modelCard.compareDocumentPosition(tabs) &
                Node.DOCUMENT_POSITION_FOLLOWING,
        ).toBeTruthy();
        const field = screen.getByRole("textbox", { name: title });
        const draft = screen.getByRole<HTMLTextAreaElement>("textbox", {
            name: other,
        });
        await user.type(field, savedText);
        await user.type(draft, "Unsaved draft");
        await user.click(screen.getByRole("button", { name: label }));
        await expectToast(confirmation);
        expect(screen.queryByText(confirmation)).toBeNull();
        await waitFor(() => expect(submit).toHaveBeenCalledTimes(2));
        const sent = submit.mock.calls[0][1]?.body as URLSearchParams;
        expect(Object.fromEntries(sent)).toEqual({
            act: section,
            [section]: savedText,
            revision: "0",
        });
        expect(screen.getByRole("textbox", { name: other })).toBe(draft);
        expect(draft.value).toBe("Unsaved draft");
    },
);

test("a lost counter response retains the exact request for retry after remount", async () => {
    history.replaceState({}, "", here);
    const initial = props();
    initial.counterDialog = {
        assignment: "ammo-counter",
        name: "Ammo",
        value: 3,
        recorded: 3,
        minimum: 0,
        maximum: 1000,
    };
    let body = "";
    const first = vi.fn((_url: string, request?: RequestInit) => {
        body = String(request?.body);
        const held = JSON.parse(sessionStorage.getItem(recoveryKey) ?? "{}");
        expect(held.retry.body).toBe(body);
        expect(new URL(location.href).searchParams.get("recover")).toBe(
            held.retry.key,
        );
        return Promise.reject(new TypeError("disconnected"));
    });
    vi.stubGlobal("fetch", first);
    const mounted = render(<FighterEdit {...initial} />);
    const user = userEvent.setup();
    await user.type(screen.getByRole("spinbutton", { name: "Change *" }), "1");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByRole("button", { name: "Retry the same change" });
    const signIn = screen.getByRole<HTMLAnchorElement>("link", {
        name: "Sign in again",
    });
    expect(new URL(signIn.href).searchParams.get("next")).toBe(
        location.pathname + location.search,
    );
    expect(
        (
            screen.getByRole("button", {
                name: "Save notes",
            }) as HTMLButtonElement
        ).disabled,
    ).toBe(true);
    mounted.unmount();

    const replay = vi.fn((_url: string, request?: RequestInit) =>
        Promise.resolve(
            request?.method === "POST"
                ? json({
                      outcome: "completed",
                      requestKey: new URLSearchParams(body).get("request_key"),
                      messages: [
                          {
                              tone: "success",
                              text: "The earlier change to Ammo was already saved.",
                          },
                      ],
                  })
                : json({ page: initial }),
        ),
    );
    vi.stubGlobal("fetch", replay);
    render(<FighterEdit {...initial} csrfToken="rotated" />);
    await userEvent.click(
        screen.getByRole("button", { name: "Retry the same change" }),
    );
    await expectToast("The earlier change to Ammo was already saved.");
    expect(String(replay.mock.calls[0][1]?.body)).toBe(body);
    expect(replay.mock.calls[0][1]?.headers).toMatchObject({
        "X-CSRFToken": "rotated",
    });
    expect(sessionStorage.getItem(recoveryKey)).toBeNull();
    expect(new URL(location.href).searchParams.has("recover")).toBe(false);
});

test("a conflicting Notes save keeps the draft and requires another click", async () => {
    history.replaceState({}, "", here);
    const initial = props();
    const sent: Record<string, string>[] = [];
    const fetcher = vi.fn((_url: string, request?: RequestInit) => {
        if (request?.method !== "POST")
            return Promise.resolve(json({ page: initial }));
        sent.push(Object.fromEntries(request.body as URLSearchParams));
        if (sent.length === 1)
            return Promise.resolve(
                new Response(
                    JSON.stringify({
                        errors: { __all__: ["The saved notes changed."] },
                        revision: "2",
                    }),
                    {
                        status: 409,
                        headers: { "Content-Type": "application/json" },
                    },
                ),
            );
        return Promise.resolve(
            json({
                outcome: "completed",
                revision: "3",
                messages: [{ tone: "success", text: "Notes saved." }],
            }),
        );
    });
    vi.stubGlobal("fetch", fetcher);
    render(<FighterEdit {...initial} />);
    const user = userEvent.setup();
    const notes = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Notes",
    });
    await user.type(notes, "My draft");
    await user.click(screen.getByRole("button", { name: "Save notes" }));
    await screen.findByText("The saved notes changed.");
    expect(notes.value).toBe("My draft");
    expect(sent).toEqual([{ act: "notes", notes: "My draft", revision: "0" }]);
    await user.click(screen.getByRole("button", { name: "Save notes" }));
    await expectToast("Notes saved.");
    expect(sent[1]).toEqual({ act: "notes", notes: "My draft", revision: "2" });
});

test("a terminal dismissal receipt can be checked without resubmitting it", async () => {
    history.replaceState({}, "", here);
    const initial = props();
    const key = "abd31bd4-55b4-4e3f-bcb8-377fad7a0b9e";
    const url = "/n26/gangs/gang/choices/choice/dismiss/";
    const body = new URLSearchParams({
        request_key: key,
        back: here,
    }).toString();
    sessionStorage.setItem(
        recoveryKey,
        JSON.stringify({ label: "Choice", retry: { url, body, key } }),
    );
    const terminal = "This choice was removed before the save was applied.";
    let tries = 0;
    const fetcher = vi.fn((_url: string, request?: RequestInit) =>
        Promise.resolve(
            request?.method === "POST"
                ? json(
                      {
                          code: "choice_unavailable",
                          terminal: true,
                          requestKey: ++tries === 1 ? "unrelated-key" : key,
                          errors: { __all__: [terminal] },
                      },
                      409,
                  )
                : json({ page: initial }),
        ),
    );
    vi.stubGlobal("fetch", fetcher);
    render(<FighterEdit {...initial} />);
    const user = userEvent.setup();
    const retry = screen.getByRole("button", { name: "Retry the same change" });
    await user.click(retry);
    await screen.findByText(terminal);
    expect(document.contains(retry)).toBe(true);
    expect(
        screen.queryByRole("button", { name: "Check saved model" }),
    ).toBeNull();
    await user.click(retry);
    const check = await screen.findByRole("button", {
        name: "Check saved model",
    });
    expect(
        screen.queryByRole("button", { name: "Retry the same change" }),
    ).toBeNull();
    expect(screen.getByText(terminal)).toBeTruthy();
    expect(
        JSON.parse(sessionStorage.getItem(recoveryKey) ?? "{}").retry,
    ).toBeUndefined();
    await user.click(check);
    await waitFor(() => expect(document.contains(check)).toBe(false));
    expect(
        fetcher.mock.calls.map(([path, request]) => [path, request?.method]),
    ).toEqual([
        [url, "POST"],
        [url, "POST"],
        [here, undefined],
    ]);
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Save notes" })
            .disabled,
    ).toBe(false);
    expect(sessionStorage.getItem(recoveryKey)).toBeNull();
});

test("a restored history entry takes recovery from the newer visit", async () => {
    history.replaceState({}, "", here);
    const initial = props();
    const key = "newer-command";
    const body = new URLSearchParams({
        request_key: key,
        change: "4",
    }).toString();
    const fetcher = vi.fn((_url: string, request?: RequestInit) =>
        Promise.resolve(
            request?.method === "POST"
                ? json({ outcome: "completed", requestKey: key, messages: [] })
                : json({ page: { ...initial, csrfToken: "newer-csrf" } }),
        ),
    );
    vi.stubGlobal("fetch", fetcher);
    render(<FighterEdit {...initial} />);
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Save notes" })
            .disabled,
    ).toBe(false);
    sessionStorage.setItem(
        recoveryKey,
        JSON.stringify({ label: "Ammo", retry: { url: here, body, key } }),
    );
    fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
    const retry = await screen.findByRole("button", {
        name: "Retry the same change",
    });
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Save notes" })
            .disabled,
    ).toBe(true);
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    await userEvent.click(retry);
    await waitFor(() => expect(document.contains(retry)).toBe(false));
    expect(String(fetcher.mock.calls[1][1]?.body)).toBe(body);
    expect(fetcher.mock.calls[1][1]?.headers).toMatchObject({
        "X-CSRFToken": "newer-csrf",
    });
    expect(sessionStorage.getItem(recoveryKey)).toBeNull();
});

test.each([
    {
        section: "notes",
        currentValue: "<p>Someone else's edit</p>",
        revision: "7",
        unchanged: false,
    },
    {
        section: "lore",
        currentValue: "<p>My submitted draft</p>",
        revision: "8",
        unchanged: false,
    },
    {
        section: "notes",
        currentValue: "<p>Original notes still saved</p>",
        revision: "8",
        unchanged: true,
    },
] as const)(
    "a lost $section save restores its submitted text and uses revision $revision after review",
    async ({ section, currentValue, revision, unchanged }) => {
        history.replaceState({}, "", here);
        const initial = props();
        const label = initial[section].label;
        initial.editRevisions[section] = "7";
        const first = vi.fn((_url: string, request?: RequestInit) => {
            const body = request?.body as URLSearchParams;
            expect(body.get("revision")).toBe("7");
            expect(
                JSON.parse(sessionStorage.getItem(recoveryKey) ?? "{}").draft,
            ).toEqual({
                section,
                value: "<p>My submitted draft</p>",
                revision: "7",
            });
            return Promise.reject(new TypeError("disconnected"));
        });
        vi.stubGlobal("fetch", first);
        const mounted = render(<FighterEdit {...initial} />);
        const user = userEvent.setup();
        await user.type(
            screen.getByRole("textbox", { name: label }),
            "<p>My submitted draft</p>",
        );
        await user.click(
            screen.getByRole("button", { name: `Save ${section}` }),
        );
        await screen.findByRole("button", { name: "Check saved model" });
        mounted.unmount();

        const current = {
            ...initial,
            [section]: {
                ...initial[section],
                initialValue: currentValue,
            },
            editRevisions: { ...initial.editRevisions, [section]: "8" },
            csrfToken: "after-sign-in",
        };
        const fetcher = vi.fn((_url: string, request?: RequestInit) =>
            Promise.resolve(
                request?.method !== "POST"
                    ? json({ page: current })
                    : (request.body as URLSearchParams).get("act") ===
                        "check-edit"
                      ? json({ revision: "8", unchanged })
                      : revision === "8"
                        ? json({
                              outcome: "completed",
                              revision: "8",
                              messages: [
                                  { tone: "success", text: "Draft saved." },
                              ],
                          })
                        : json(
                              {
                                  errors: {
                                      __all__: ["The saved text changed."],
                                  },
                                  revision: "8",
                              },
                              409,
                          ),
            ),
        );
        vi.stubGlobal("fetch", fetcher);
        render(<FighterEdit {...current} />);
        const draft = screen.getByRole<HTMLTextAreaElement>("textbox", {
            name: label,
        });
        expect(draft.value).toBe("<p>My submitted draft</p>");
        expect(
            screen.queryByRole("button", { name: "Retry the same change" }),
        ).toBeNull();
        const check = screen.getByRole("button", { name: "Check saved model" });
        await user.click(check);
        await waitFor(() => expect(document.contains(check)).toBe(false));
        expect(
            fetcher.mock.calls.map(([, request]) => request?.method),
        ).toEqual(["POST", undefined]);
        expect(
            Object.fromEntries(
                fetcher.mock.calls[0][1]?.body as URLSearchParams,
            ),
        ).toEqual({
            act: "check-edit",
            field: section,
            revision: "7",
        });
        expect(screen.getByRole("textbox", { name: label })).toBe(draft);
        expect(draft.value).toBe("<p>My submitted draft</p>");
        await user.click(
            screen.getByRole("button", { name: `Save ${section}` }),
        );
        if (revision === "8") {
            await expectToast("Draft saved.");
        } else {
            await screen.findByText("The saved text changed.");
            expect(onToast).not.toHaveBeenCalled();
        }
        expect(
            Object.fromEntries(
                fetcher.mock.calls[2][1]?.body as URLSearchParams,
            ),
        ).toEqual({
            act: section,
            [section]: "<p>My submitted draft</p>",
            revision,
        });
        expect(fetcher.mock.calls[2][1]?.headers).toMatchObject({
            "X-CSRFToken": "after-sign-in",
        });
    },
);

test("shows the owner's model cards link", () => {
    const initial = props();
    const href = "/n26/gangs/gang/models/vex/cards/";
    initial.card = {
        ...initial.card,
        stored: { ...initial.card.stored, modelCardsHref: href },
    };
    render(<FighterEdit {...initial} />);
    expect(
        screen.getByRole("link", { name: "Model cards" }).getAttribute("href"),
    ).toBe(href);
});

test("an expired session does not erase submitted Notes", async () => {
    history.replaceState({}, "", here);
    const initial = props();
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(new Response(null, { status: 401 })),
    );
    const mounted = render(<FighterEdit {...initial} />);
    const user = userEvent.setup();
    await user.type(
        screen.getByRole("textbox", { name: "Notes" }),
        "Unsent notes",
    );
    await user.click(screen.getByRole("button", { name: "Save notes" }));
    await screen.findByText("Sign in again to save this change.");
    mounted.unmount();

    render(<FighterEdit {...initial} csrfToken="after-sign-in" />);
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Notes" })
            .value,
    ).toBe("Unsent notes");
    expect(
        screen.getByRole("button", { name: "Check saved model" }),
    ).toBeTruthy();
});

test("a stale characteristics save refreshes untouched fields before retry", async () => {
    history.replaceState({}, "", here);
    const initial = props();
    initial.stats = [
        { ...initial.stats[0], value: "3" },
        {
            ...initial.stats[0],
            name: "statline-wounds",
            label: "W",
            description: "Wounds",
            value: "2",
        },
    ];
    const saved = {
        ...initial,
        stats: [{ ...initial.stats[0], value: "4" }, initial.stats[1]],
        editRevisions: { ...initial.editRevisions, details: "2" },
    };
    const sent: Array<Record<string, string>> = [];
    let reads = 0;
    vi.stubGlobal(
        "fetch",
        vi.fn(async (_url: string, request?: RequestInit) => {
            if (request?.method === "POST") {
                sent.push(Object.fromEntries(request.body as URLSearchParams));
                return sent.length === 1
                    ? json(
                          {
                              errors: { __all__: ["The model changed."] },
                              revision: "1",
                          },
                          409,
                      )
                    : json({
                          outcome: "completed",
                          revision: "3",
                          messages: [],
                      });
            }
            if (++reads === 1) throw new Error("offline");
            return json({ page: saved });
        }),
    );
    const user = userEvent.setup();
    render(<FighterEdit {...initial} />);
    const movement = screen.getByRole<HTMLInputElement>("textbox", {
        name: "Movement",
    });
    const wounds = screen.getByRole<HTMLInputElement>("textbox", {
        name: "Wounds",
    });
    const save = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save characteristics",
    });
    await user.clear(wounds);
    await user.type(wounds, "5");
    await user.click(save);
    const refresh = await screen.findByRole("button", {
        name: "Refresh details",
    });
    expect(save.disabled).toBe(true);
    expect(wounds.value).toBe("5");

    await user.click(refresh);
    await waitFor(() => expect(movement.value).toBe("4"));
    expect(wounds.value).toBe("5");
    await user.click(save);
    await waitFor(() =>
        expect(sent).toEqual([
            {
                act: "statline",
                revision: "0",
                "statline-movement": "3",
                "statline-wounds": "5",
            },
            {
                act: "statline",
                revision: "2",
                "statline-movement": "4",
                "statline-wounds": "5",
            },
        ]),
    );
});

test("refreshing characteristics preserves genuine edits and adopts untouched fields", async () => {
    const movement = { ...props().stats[0], value: "3" };
    const wounds = {
        ...movement,
        name: "statline-wounds",
        label: "W",
        description: "Wounds",
        value: "2",
    };
    const common = {
        here,
        csrfToken: "csrf",
        pending: "",
        blocked: false,
        errors: {},
        onSave: vi.fn(),
    };
    const { rerender } = render(
        <Characteristics {...common} stats={[movement, wounds]} />,
    );
    const user = userEvent.setup();
    const woundInput = screen.getByRole<HTMLInputElement>("textbox", {
        name: "Wounds",
    });
    await user.clear(woundInput);
    await user.type(woundInput, "5");
    rerender(
        <Characteristics
            {...common}
            stats={[{ ...movement, value: "4" }, wounds]}
        />,
    );
    expect(
        screen.getByRole<HTMLInputElement>("textbox", { name: "Movement" })
            .value,
    ).toBe("4");
    expect(woundInput.value).toBe("5");
});

function earned() {
    const initial = props();
    const item = {
        label: "Mark as applied",
        href: "/n26/fighters/vex/actions/advance/by-hand/?allowance=earned",
        tone: "default" as const,
        separatorBefore: false,
    };
    initial.activity.marks = [
        {
            href: item.href,
            name: "Advance",
            threshold: "4 XP",
            requestKey: "mark-earned",
            target: {
                target_kind: "by-hand",
                target_id: "advance",
                target_allowance: "earned",
                target_allowance_present: "1",
            },
        },
    ];
    initial.activity.panels = [
        {
            key: "advance",
            name: "Advance",
            timing: "After a cycle",
            flagged: true,
            menu: [item],
            startHref: "/n26/fighters/vex/actions/advance/start/",
            prices: [],
            availableUses: 1,
            thresholds: ["4 XP"],
            problem: "",
            drafts: [],
        },
    ];
    return initial;
}

function applied() {
    const after = props();
    after.activity.actionHistory = [
        {
            id: "advance",
            name: "Advance",
            results: [
                {
                    id: "made",
                    label: "Applied by hand",
                    href: "",
                    detail: "",
                    time: null,
                    threshold: "4 XP",
                    reportHref: "",
                    appliedByHand: true,
                    reopenHref: "/n26/reopen/",
                    commandKey: "undo-key",
                    revision: 2,
                    undoHref: "",
                },
            ],
        },
    ];
    return after;
}

async function openMark() {
    fireEvent.click(screen.getByRole("button", { name: "More for Advance" }));
    fireEvent.click(
        await screen.findByRole("menuitem", { name: "Mark as applied" }),
    );
    return screen.findByRole("button", { name: "Mark as applied" });
}

function activitySaved(requestKey: string) {
    return json({
        outcome: "completed",
        requestKey,
        recordId: "made",
        messages: [],
    });
}

test("marks an earned use and undoes it without resetting a draft", async () => {
    history.replaceState({}, "", here);
    const initial = earned();
    const submit = vi
        .fn()
        .mockResolvedValueOnce(activitySaved("mark-earned"))
        .mockResolvedValueOnce(json({ page: applied() }))
        .mockResolvedValueOnce(activitySaved("undo-key"))
        .mockResolvedValueOnce(json({ page: initial }));
    vi.stubGlobal("fetch", submit);
    render(<FighterEdit {...initial} />);
    const draft = screen.getByRole("textbox", { name: "Notes" });
    fireEvent.change(draft, {
        target: { value: "Waiting for our next battle" },
    });
    await openMark();
    expect(screen.getByText(/the use earned at 4 XP for Vex/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(submit).not.toHaveBeenCalled();
    const accept = await openMark();
    fireEvent.click(accept);
    fireEvent.click(accept);
    const recent = await waitFor(() => {
        const row = document.querySelector<HTMLButtonElement>(
            "#n26-recent-activity button",
        );
        expect(row).toBeTruthy();
        return row!;
    });
    expect(submit).toHaveBeenCalledTimes(2);
    expect(submit.mock.calls[0][0]).toBe(initial.activity.commandHref);
    expect(Object.fromEntries(submit.mock.calls[0][1].body)).toMatchObject({
        surface: "fighter-edit",
        request_key: "mark-earned",
        gang_id: "gang",
        target_kind: "by-hand",
        target_id: "advance",
        target_allowance: "earned",
    });
    fireEvent.click(recent);
    await screen.findByRole("button", { name: "More for Advance" });
    expect(Object.fromEntries(submit.mock.calls[2][1].body)).toMatchObject({
        target_kind: "flow",
        target_id: "made",
        target_step: "reopen",
        request_key: "undo-key",
        revision: "2",
    });
    expect(screen.getByRole("textbox", { name: "Notes" })).toBe(draft);
    expect((draft as HTMLTextAreaElement).value).toBe(
        "Waiting for our next battle",
    );
    expect(submit).toHaveBeenCalledTimes(4);
});

test("checks an uncertain Undo with the original revision after a reload", async () => {
    history.replaceState({}, "", here);
    const submit = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("lost"))
        .mockResolvedValueOnce(activitySaved("undo-key"))
        .mockResolvedValueOnce(json({ page: earned() }));
    vi.stubGlobal("fetch", submit);
    const first = render(<FighterEdit {...applied()} />);
    fireEvent.click(
        screen.getByRole("button", {
            name: "Undo marking Advance as applied by hand",
        }),
    );
    await screen.findByRole("button", { name: "Retry the same change" });
    first.unmount();
    render(<FighterEdit {...earned()} />);
    fireEvent.click(
        screen.getByRole("button", { name: "Retry the same change" }),
    );
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(3));
    expect(submit.mock.calls[1][1].body.toString()).toEqual(
        submit.mock.calls[0][1].body.toString(),
    );
    expect(sessionStorage.getItem(recoveryKey)).toBeNull();
});

test("shows a changed use at the confirmation and refreshes without marking another", async () => {
    history.replaceState({}, "", here);
    const submit = vi
        .fn()
        .mockResolvedValueOnce(
            json(
                {
                    requestKey: "mark-earned",
                    code: "activity_changed",
                    errors: { __all__: ["The use has already been taken."] },
                },
                409,
            ),
        )
        .mockResolvedValueOnce(json({ page: applied() }));
    vi.stubGlobal("fetch", submit);
    render(<FighterEdit {...earned()} />);
    fireEvent.click(await openMark());
    await screen.findByText("The use has already been taken.");
    fireEvent.click(screen.getByRole("button", { name: "Refresh actions" }));
    await screen.findByRole("button", {
        name: "Undo marking Advance as applied by hand",
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(submit).toHaveBeenCalledTimes(2);
    expect(submit.mock.calls[1][1].method).not.toBe("POST");
});

function personal(act: "start" | "finish" | "reopen", remaining = 1) {
    const page = props();
    page.activity.hireTime = {
        act,
        requestKey: remaining === 0 ? "depleted-key" : act + "-key",
        revision: "grant-" + act + "-" + remaining,
        activityId: act === "start" ? "" : "session-one",
        url: "/n26/fighters/vex/hire-time/",
        title: "Hire-time Trade Points",
        about: "Previous spending still counts.",
        label: {
            start: "Spend hire-time TP",
            finish: "Complete action",
            reopen: "Reopen for correction",
        }[act],
        facts: [
            {
                label: "Remaining",
                value: String(remaining),
                sub: "",
                strong: true,
                ruled: true,
            },
        ],
        remaining,
        equipHref: act === "finish" ? "/n26/fighters/vex/equip/" : "",
    };
    return page;
}

test("finishes the reviewed personal allowance without replacing a notes draft", async () => {
    history.replaceState({}, "", here);
    const initial = personal("start", 3);
    const submit = vi
        .fn()
        .mockResolvedValueOnce(activitySaved("start-key"))
        .mockResolvedValueOnce(json({ page: personal("finish") }))
        .mockResolvedValueOnce(activitySaved("finish-key"))
        .mockResolvedValueOnce(json({ page: personal("reopen") }))
        .mockResolvedValueOnce(activitySaved("reopen-key"))
        .mockResolvedValueOnce(json({ page: personal("finish") }));
    vi.stubGlobal("fetch", submit);
    render(<FighterEdit {...initial} />);
    const notes = screen.getByRole("textbox", { name: "Notes" });
    fireEvent.change(notes, { target: { value: "New draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Spend hire-time TP" }));
    await screen.findByRole("link", { name: "Equip model" });
    fireEvent.click(screen.getByRole("button", { name: "Complete action" }));
    expect(screen.getByText(/Vex has 1 unspent Trade Point\./)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(submit).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByRole("button", { name: "Complete action" }));
    fireEvent.submit(document.querySelector("dialog form")!);
    const reopen = await screen.findByRole("button", {
        name: "Reopen for correction",
    });
    expect(submit.mock.calls[2][0]).toBe(initial.activity.hireTime!.url);
    expect(Object.fromEntries(submit.mock.calls[2][1].body)).toMatchObject({
        request_key: "finish-key",
        act: "finish",
        activity: "session-one",
        revision: "grant-finish-1",
    });
    expect(screen.queryByRole("link", { name: "Equip model" })).toBeNull();
    fireEvent.click(reopen);
    await screen.findByRole("link", { name: "Equip model" });
    expect(submit).toHaveBeenCalledTimes(6);
    expect(screen.getByRole("textbox", { name: "Notes" })).toBe(notes);
    expect((notes as HTMLTextAreaElement).value).toBe("New draft");
});

test("checks the current personal balance before a new completion", async () => {
    const submit = vi
        .fn()
        .mockResolvedValueOnce(
            json(
                {
                    requestKey: "finish-key",
                    code: "activity_changed",
                    errors: { __all__: ["Review the current balance."] },
                },
                409,
            ),
        )
        .mockResolvedValueOnce(json({ page: personal("finish", 0) }));
    vi.stubGlobal("fetch", submit);
    render(<FighterEdit {...personal("finish")} />);
    fireEvent.click(screen.getByRole("button", { name: "Complete action" }));
    fireEvent.submit(document.querySelector("dialog form")!);
    await waitFor(() =>
        expect(document.querySelector("dialog")?.textContent).toContain(
            "Review the current balance.",
        ),
    );
    expect(screen.queryByText(/Vex has 1 unspent Trade Point/)).toBeNull();
    const refresh = within(screen.getByRole("dialog")).getByRole("button", {
        name: "Refresh actions",
    });
    await waitFor(() => expect(document.activeElement).toBe(refresh));
    fireEvent.click(refresh);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(submit).toHaveBeenCalledTimes(2);
    expect(screen.getByText("0")).toBeTruthy();
});

test.each(["account", "actions"])(
    "requires a fresh editor when the %s changes mid-save",
    async (reason) => {
        history.replaceState({}, "", here);
        const after = applied();
        const unreadable =
            reason === "account"
                ? { ...after, recoveryKey: "fighter-edit:different:vex" }
                : {
                      ...after,
                      activity: { ...after.activity, marks: undefined },
                  };
        const submit = vi
            .fn()
            .mockResolvedValueOnce(activitySaved("mark-earned"))
            .mockResolvedValueOnce(json({ page: unreadable }))
            .mockResolvedValueOnce(json({ page: after }));
        vi.stubGlobal("fetch", submit);
        render(<FighterEdit {...earned()} />);
        fireEvent.click(await openMark());
        const refresh = await screen.findByRole("button", {
            name: "Refresh details",
        });
        expect(
            screen.queryByRole("button", {
                name: "Undo marking Advance as applied by hand",
            }),
        ).toBeNull();
        fireEvent.click(refresh);
        await screen.findByRole("button", {
            name: "Undo marking Advance as applied by hand",
        });
        expect(
            submit.mock.calls.filter(
                ([, request]) => request.method === "POST",
            ),
        ).toHaveLength(1);
    },
);

test("opens a fresh refund without leaving the editor or losing a notes draft", async () => {
    const initial = props();
    history.replaceState({}, "", here);
    initial.menu = [
        {
            label: "Refund",
            href: initial.gangHref + "?refund=vex",
            tone: "default",
            separatorBefore: false,
        },
    ];
    const request = vi
        .fn()
        .mockResolvedValueOnce(
            json({ page: { ...initial, departureDialog: departure } }),
        )
        .mockResolvedValueOnce(
            json(
                {
                    outcome: "refused",
                    requestKey: "issued",
                    errors: { kit: ["Choose what to do with the equipment."] },
                    offer: { ...departure.offer, requestKey: "again" },
                },
                422,
            ),
        );
    vi.stubGlobal("fetch", request);
    render(<FighterEdit {...initial} />);
    const notes = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Notes",
    });
    fireEvent.change(notes, { target: { value: "Keep this draft." } });
    const menu = screen.getByRole("button", { name: "More actions" });
    fireEvent.click(menu);
    const item = await screen.findByRole("menuitem", { name: "Refund" });
    expect(item.getAttribute("href")).toBe("/n26/gangs/gang/?refund=vex");
    fireEvent.click(item);
    const dialog = await screen.findByRole("dialog", { name: "Refund Vex?" });
    expect(location.pathname + location.search).toBe(
        here + "?departure=refund",
    );
    expect(request.mock.calls[0][0]).toBe(here + "?departure=refund");
    expect(within(dialog).queryByRole("radio", { checked: true })).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Refund" }));
    expect(
        await within(dialog).findByText(
            "Choose what to do with the equipment.",
        ),
    ).toBeTruthy();
    expect(
        within(dialog).getByText("Please fix 1 issue in the form."),
    ).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(location.pathname + location.search).toBe(here);
    expect(screen.getByRole("textbox", { name: "Notes" })).toBe(notes);
    expect(notes.value).toBe("Keep this draft.");
    expect(document.activeElement).toBe(menu);
});
