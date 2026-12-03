import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { card } from "../../test/modelCard";
import { FighterEdit } from "./FighterEdit";
import type { FighterEditProps } from "./types";

const here = "/n26/fighters/vex/edit/";
const recoveryKey = "fighter-edit:player:vex";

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
        editRevisions: { notes: "0", lore: "0", picture: "0" },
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

function json(value: unknown) {
    return new Response(JSON.stringify(value), {
        headers: { "Content-Type": "application/json" },
    });
}

beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});

afterEach(() => {
    cleanup();
    sessionStorage.clear();
    history.replaceState({}, "", "/");
    vi.unstubAllGlobals();
});

test("saving Notes keeps the model editor and the unsaved Lore draft mounted", async () => {
    history.replaceState({}, "", here);
    const initial = props();
    const submit = vi.fn((_url: string, request?: RequestInit) => {
        if (request?.method === "POST")
            return Promise.resolve(
                json({
                    outcome: "completed",
                    revision: "1",
                    messages: [{ tone: "success", text: "Notes saved." }],
                }),
            );
        return Promise.resolve(
            json({
                page: {
                    ...initial,
                    notes: { ...initial.notes, initialValue: "New notes" },
                },
            }),
        );
    });
    vi.stubGlobal("fetch", submit);
    render(<FighterEdit {...initial} />);
    const user = userEvent.setup();
    const modelCard = screen.getByRole("region", { name: "Vex model card" });
    const tabs = screen.getByRole("navigation", {
        name: "This model's screens",
    });
    expect(
        modelCard.compareDocumentPosition(tabs) &
            Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    const notes = screen.getByRole("textbox", { name: "Notes" });
    const lore = screen.getByRole("textbox", { name: "Lore" });
    await user.type(notes, "New notes");
    await user.type(lore, "Unsaved lore");
    await user.click(screen.getByRole("button", { name: "Save notes" }));
    await screen.findByText("Notes saved.");
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(2));
    const sent = submit.mock.calls[0][1]?.body as URLSearchParams;
    expect(Object.fromEntries(sent)).toEqual({
        act: "notes",
        notes: "New notes",
        revision: "0",
    });
    expect(screen.getByRole("textbox", { name: "Lore" })).toBe(lore);
    expect((lore as HTMLTextAreaElement).value).toBe("Unsaved lore");
});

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
        return Promise.reject(new TypeError("disconnected"));
    });
    vi.stubGlobal("fetch", first);
    const mounted = render(<FighterEdit {...initial} />);
    const user = userEvent.setup();
    await user.type(screen.getByRole("spinbutton", { name: "Change *" }), "1");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByRole("button", { name: "Retry the same change" });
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
                      messages: [{ tone: "success", text: "Ammo is now 4." }],
                  })
                : json({ page: initial }),
        ),
    );
    vi.stubGlobal("fetch", replay);
    render(<FighterEdit {...initial} csrfToken="rotated" />);
    await userEvent.click(
        screen.getByRole("button", { name: "Retry the same change" }),
    );
    await screen.findByText("Ammo is now 4.");
    expect(String(replay.mock.calls[0][1]?.body)).toBe(body);
    expect(replay.mock.calls[0][1]?.headers).toMatchObject({
        "X-CSRFToken": "rotated",
    });
    expect(sessionStorage.getItem(recoveryKey)).toBeNull();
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
    await screen.findByText("Notes saved.");
    expect(sent[1]).toEqual({ act: "notes", notes: "My draft", revision: "2" });
});
