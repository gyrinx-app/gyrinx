import { answerBoth, cardChoice } from "../../test/cardChoice";
import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { page } from "../../test/equipment";
import { model } from "../../test/modelCard";
import { here, json, props, recoveryKey } from "./fixtures";
import { ModelScreens } from "./ModelScreens";
import type { FighterEditProps } from "./types";
import type { ModelOptionsProps } from "./ModelOptions";

const equip = "/n26/fighters/vex/equip/";
const other = "/n26/fighters/rook/edit/";
const equipment = {
    ...page,
    model: {
        ...model,
        tabs: props().tabs.map((tab) => ({
            ...tab,
            current: tab.href === equip,
        })),
    },
    action: equip,
    listingHref: equip + "?list=house",
    commandHref: equip + "command/",
    displayHref: equip + "display/",
    gangHref: props().gangHref,
    navigationKey: props().navigationKey,
    recoveryKey: "equip-fighter:player:vex",
};

beforeEach(() => {
    history.replaceState({}, "", here);
    sessionStorage.clear();
});
afterEach(() => {
    vi.unstubAllGlobals();
    history.replaceState({}, "", "/");
});

const button = (name: string) =>
    screen.getByRole<HTMLButtonElement>("button", { name });
const field = (name: string) =>
    screen.getByRole<HTMLInputElement>("textbox", { name });
const link = (name: string) => screen.getByRole("link", { name });
const change = (name: string, value: string) =>
    fireEvent.change(field(name), { target: { value } });
const display = (data: unknown) => json({ page: data });
const saved = (revision = "1") =>
    json({ outcome: "completed", revision, messages: [] });

function visit(href: string) {
    act(() => {
        history.replaceState({}, "", href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
}

async function visitEquipmentAndReturn() {
    await userEvent.click(link("Equip"));
    await screen.findByRole("searchbox");
    await userEvent.click(link("Edit"));
    await screen.findByRole("textbox", { name: "Notes" });
    expect(document.activeElement).toBe(
        screen.getByRole("heading", { level: 1 }),
    );
}

function responder(...responses: Response[]) {
    const mock = vi.fn((_url: string, _init: RequestInit) => {
        const next = responses.shift();
        if (!next) throw new Error("Unexpected fetch");
        return Promise.resolve(next);
    });
    vi.stubGlobal("fetch", mock);
    return mock;
}

function rook(): FighterEditProps {
    const base = props();
    return {
        ...base,
        id: "rook",
        here: other,
        name: "Rook",
        recoveryKey: "fighter-edit:player:rook",
        card: {
            ...base.card,
            name: "Rook",
            stored: { ...base.card.stored, id: "rook" },
        },
        tabs: base.tabs.map((tab) => ({
            ...tab,
            href: tab.href.replace("/vex/", "/rook/"),
        })),
        activity: {
            ...base.activity,
            commandHref: base.activity.commandHref.replace("/vex/", "/rook/"),
        },
    };
}

test("keeps both text drafts on the right model and saves with current credentials", async () => {
    const first = props();
    first.switcher.items = [{ label: "Rook", href: other }];
    const current = { ...first, csrfToken: "current-token" };
    const recorded = {
        ...current,
        notes: { ...current.notes, initialValue: "Scout" },
        lore: { ...current.lore, initialValue: "Underhive" },
    };
    const fetcher = responder(
        display(equipment),
        display(current),
        display(rook()),
        display(current),
        saved(),
        display({ ...recorded, lore: current.lore }),
        saved(),
        display(recorded),
    );
    render(<ModelScreens {...first} />);
    change("Notes", "Scout");
    change("Lore", "Underhive");
    await visitEquipmentAndReturn();
    expect(field("Notes").value).toBe("Scout");
    await userEvent.click(button("Other models"));
    await userEvent.click(
        await screen.findByRole("menuitem", { name: /Rook/ }),
    );
    await screen.findByRole("heading", { name: "Rook", level: 1 });
    expect(field("Notes").value).toBe("");
    expect(field("Lore").value).toBe("");
    change("Notes", "Rook only");
    visit(here);
    await screen.findByRole("heading", { name: "Vex", level: 1 });
    for (const [title, value, index] of [
        ["Notes", "Scout", 4],
        ["Lore", "Underhive", 6],
    ] as const) {
        expect(field(title).value).toBe(value);
        await userEvent.click(button("Save " + title.toLowerCase()));
        await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(index + 2));
        const [href, options] = fetcher.mock.calls[index];
        expect(href).toBe(here);
        expect(options.headers).toMatchObject({
            "X-CSRFToken": "current-token",
        });
        const act = title.toLowerCase();
        expect(Object.fromEntries(options.body as URLSearchParams)).toEqual({
            act,
            [act]: value,
            revision: "0",
            recovery_key: recoveryKey,
        });
    }
});

test("keeps a characteristic through a tab change and clears only the corrected error", async () => {
    const initial = props();
    initial.stats.push({
        ...initial.stats[0],
        name: "statline-wounds",
        description: "Wounds",
        label: "W",
    });
    const fetcher = responder(
        display(equipment),
        display(initial),
        json(
            {
                errors: {
                    movement: ["Check movement."],
                    wounds: ["Check wounds."],
                },
            },
            422,
        ),
        saved(),
        display(initial),
    );
    render(<ModelScreens {...initial} />);
    change("Movement", "?");
    change("Wounds", "W");
    await visitEquipmentAndReturn();
    expect(field("Movement").value).toBe("?");
    await userEvent.click(button("Save characteristics"));
    await screen.findByText("Please fix 2 issues in the form.");
    for (const name of ["Movement", "Wounds"]) {
        const node = field(name);
        expect(node.getAttribute("aria-invalid")).toBe("true");
        expect(
            document.getElementById(node.getAttribute("aria-describedby")!)
                ?.textContent,
        ).toContain("Check " + name.toLowerCase() + ".");
    }
    change("Movement", "5");
    expect(screen.queryByText("Check movement.")).toBeNull();
    expect(screen.getByText("Check wounds.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    change("Wounds", "2");
    expect(screen.queryByLabelText("Form issues")).toBeNull();
    await userEvent.click(button("Save characteristics"));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(5));
    expect(
        Object.fromEntries(fetcher.mock.calls[3][1].body as URLSearchParams),
    ).toMatchObject({
        act: "statline",
        "statline-movement": "5",
        "statline-wounds": "2",
        revision: "0",
    });
});

test("checks the submitted notes revision after an interrupted save", async () => {
    const original = props();
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("lost"))
        .mockResolvedValueOnce(json({ revision: "1", unchanged: true }))
        .mockResolvedValueOnce(display(original))
        .mockResolvedValueOnce(display(equipment))
        .mockResolvedValueOnce(display(original))
        .mockResolvedValueOnce(saved("2"))
        .mockResolvedValueOnce(display(original));
    vi.stubGlobal("fetch", fetcher);
    render(<ModelScreens {...original} />);
    change("Notes", "Keep this");
    await userEvent.click(button("Save notes"));
    const check = await screen.findByRole("button", {
        name: "Check saved model",
    });
    visit(equip);
    expect(location.pathname).toBe(here);
    await userEvent.click(link("Equip"));
    expect(fetcher).toHaveBeenCalledTimes(1);
    await userEvent.click(check);
    await waitFor(() => expect(check.isConnected).toBe(false));
    expect(Object.fromEntries(fetcher.mock.calls[1][1].body)).toMatchObject({
        act: "check-edit",
        field: "notes",
        revision: "0",
    });
    await visitEquipmentAndReturn();
    expect(field("Notes").value).toBe("Keep this");
    await userEvent.click(button("Save notes"));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(7));
    expect(fetcher.mock.calls[5][1].body.get("revision")).toBe("1");
});

function pick(name: string, label: string) {
    const option = {
        key: label.toLowerCase(),
        name: label,
        picked: false,
        detail: "",
        fixedBecause: "",
        grantedBy: "",
    };
    return {
        name,
        groups: [{ name: "", caption: "", options: [option] }],
        addable: [],
        addLabel: "",
        placeholder: "",
        grouped: false,
        addedLabel: "",
        save: "Save " + name,
        resetForm: name === "skills" ? "" : "reset-" + name,
    };
}

test("saves and resets model lists in place after switching tabs", async () => {
    const first = props();
    first.skills = {
        ...pick("skills", "Dodge"),
        tabs: [],
        tab: "own",
        empty: false,
    };
    first.subtypes = pick("subtypes", "Mounted");
    first.rules = pick("rules", "Grim");
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(display(equipment))
        .mockResolvedValueOnce(display(first));
    const current = structuredClone(first);
    for (const [i, name] of (
        ["skills", "subtypes", "rules", "rules"] as const
    ).entries()) {
        current[name]!.groups[0].options[0].picked = i !== 3;
        current.editRevisions.details = String(i + 1);
        fetcher
            .mockResolvedValueOnce(saved(String(i + 1)))
            .mockResolvedValueOnce(display(current));
    }
    vi.stubGlobal("fetch", fetcher);
    render(<ModelScreens {...first} />);
    for (const name of ["Dodge", "Mounted", "Grim"])
        await userEvent.click(screen.getByRole("checkbox", { name }));
    await visitEquipmentAndReturn();
    for (const [i, [name, option]] of [
        ["skills", "Dodge"],
        ["subtypes", "Mounted"],
        ["rules", "Grim"],
    ].entries()) {
        expect(
            screen.getByRole<HTMLInputElement>("checkbox", { name: option })
                .checked,
        ).toBe(true);
        await userEvent.click(button("Save " + name));
        await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(4 + 2 * i));
        expect(
            Object.fromEntries(fetcher.mock.calls[2 + 2 * i][1].body),
        ).toMatchObject({
            act: name,
            [name]: option.toLowerCase(),
            revision: String(i),
        });
    }
    await userEvent.click(
        screen
            .getAllByRole("button", { name: "Reset" })
            .find((node) => node.getAttribute("form") === "reset-rules")!,
    );
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(10));
    expect(Object.fromEntries(fetcher.mock.calls[8][1].body)).toMatchObject({
        act: "reset-edits",
        kind: "rule",
        revision: "3",
    });
    await waitFor(() =>
        expect(
            screen.getByRole<HTMLInputElement>("checkbox", { name: "Grim" })
                .checked,
        ).toBe(false),
    );
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: "Mounted" })
            .checked,
    ).toBe(true);
});

test("keeps an uncertain picture change on its model until checked", async () => {
    const initial = props();
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("lost"))
        .mockResolvedValueOnce(json({ revision: "2", unchanged: false }))
        .mockResolvedValueOnce(display(initial))
        .mockResolvedValueOnce(display(equipment));
    vi.stubGlobal("fetch", fetcher);
    render(
        <ModelScreens
            {...initial}
            picture={{ ...initial.picture, imageUrl: "/vex.png" }}
        />,
    );
    await userEvent.click(button("Remove picture"));
    const check = await screen.findByRole("button", {
        name: "Check saved picture",
    });
    expect(Object.fromEntries(fetcher.mock.calls[0][1].body)).toMatchObject({
        act: "picture",
        remove_image: "on",
        revision: "0",
        recovery_key: recoveryKey,
    });
    await userEvent.click(link("Equip"));
    visit(equip);
    expect(location.pathname).toBe(here);
    expect(fetcher).toHaveBeenCalledTimes(1);
    await userEvent.click(check);
    await waitFor(() => expect(check.isConnected).toBe(false));
    expect(screen.queryByAltText("Picture of Vex")).toBeNull();
    await userEvent.click(link("Equip"));
    await screen.findByRole("searchbox");
    expect(fetcher).toHaveBeenCalledTimes(4);
});

test("starts a missing progression counter and keeps the text draft", async () => {
    const base = props();
    const fetcher = responder(saved(), display(base));
    render(
        <ModelScreens
            {...base}
            activity={{
                ...base.activity,
                missingCounters: [{ id: "xp", name: "XP" }],
            }}
        />,
    );
    change("Notes", "Keep this");
    await userEvent.click(button("Track XP"));
    await waitFor(() =>
        expect(screen.queryByRole("button", { name: "Track XP" })).toBeNull(),
    );
    expect(
        Object.fromEntries(fetcher.mock.calls[0][1].body as URLSearchParams),
    ).toMatchObject({
        act: "track-progression",
        counter: "xp",
        revision: "0",
        recovery_key: recoveryKey,
    });
    expect(field("Notes").value).toBe("Keep this");
});

test("compares both versions and can keep the saved text without writing", async () => {
    const first = props();
    const changed = json(
        {
            errors: { __all__: ["The saved notes changed."] },
            revision: "2",
            savedText: {
                value: "<p>Report to Vex.</p>",
                content: ["Report to Vex."],
            },
        },
        409,
    );
    const fetcher = responder(changed);
    render(<ModelScreens {...first} />);
    change("Notes", "Escort Cole.");
    await userEvent.click(button("Save notes"));
    await screen.findByText("Report to Vex.");
    expect(field("Notes").value).toBe("Escort Cole.");
    expect(button("Replace saved notes")).toBeTruthy();
    await userEvent.click(button("Use saved notes"));
    expect(field("Notes").value).toBe("<p>Report to Vex.</p>");
    expect(button("Save notes")).toBeTruthy();
    expect(fetcher).toHaveBeenCalledTimes(1);
});

test("leaving a comparison cannot silently authorise replacing the saved text", async () => {
    const refused = () =>
        json(
            {
                errors: { __all__: ["The saved lore changed."] },
                revision: "2",
                savedText: {
                    value: "Earlier story",
                    content: ["Earlier story"],
                },
            },
            409,
        );
    const current = props();
    current.lore.initialValue = "Earlier story";
    current.editRevisions.lore = "2";
    const fetcher = responder(
        refused(),
        display(equipment),
        display(current),
        refused(),
        saved("3"),
        display(current),
    );
    render(<ModelScreens {...props()} />);
    change("Lore", "New story");
    await userEvent.click(button("Save lore"));
    await screen.findByText("Earlier story");
    await visitEquipmentAndReturn();
    await userEvent.click(button("Save lore"));
    await screen.findByText("Earlier story");
    expect(
        (fetcher.mock.calls[3][1].body as URLSearchParams).get("revision"),
    ).toBe("0");
    await userEvent.click(button("Replace saved lore"));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(6));
    expect(
        (fetcher.mock.calls[4][1].body as URLSearchParams).get("revision"),
    ).toBe("2");
    expect(button("Save lore")).toBeTruthy();
});

test("a draft cannot inherit a later revision from a return visit", async () => {
    const first = props();
    const later = props();
    later.notes.initialValue = "Saved elsewhere";
    later.editRevisions.notes = "2";
    later.editRevisions.details = "3";
    const fetcher = responder(
        display(equipment),
        display(later),
        json(
            {
                errors: { __all__: ["The saved notes changed."] },
                revision: "2",
            },
            409,
        ),
        json(
            {
                errors: { __all__: ["Check the current model."] },
                revision: "3",
            },
            409,
        ),
        display(later),
    );
    render(<ModelScreens {...first} />);
    change("Notes", "Mine");
    change("Movement", "4");
    await visitEquipmentAndReturn();
    await userEvent.click(button("Save notes"));
    await screen.findByText("The saved notes changed.");
    expect(field("Notes").value).toBe("Mine");
    await userEvent.click(button("Save characteristics"));
    await screen.findByText("Check the current model.");
    expect(field("Movement").value).toBe("4");
    for (const index of [2, 3])
        expect(
            (fetcher.mock.calls[index][1].body as URLSearchParams).get(
                "revision",
            ),
        ).toBe("0");
});

test("an unreadable history entry keeps the draft and offers a read-only retry", async () => {
    const base = props();
    const fetcher = responder(
        display({ ...equipment, navigationKey: "another-owner" }),
        display({
            ...equipment,
            model: {
                ...equipment.model,
                card: {
                    ...model.card,
                    stored: { ...model.card.stored, id: "rook" },
                },
            },
        }),
        display(equipment),
    );
    render(<ModelScreens {...base} />);
    change("Lore", "Vex only");
    visit(equip);
    for (let i = 0; i < 2; i++) {
        const retry = await screen.findByRole("button", { name: "Try again" });
        expect(location.pathname).toBe(here);
        expect(field("Lore").value).toBe("Vex only");
        await userEvent.click(retry);
    }
    await screen.findByRole("searchbox");
    expect(location.pathname).toBe(equip);
    expect(fetcher.mock.calls.map(([, init]) => init.method)).toEqual([
        undefined,
        undefined,
        undefined,
    ]);
});

test("a slow equipment read cannot replace a more recent history visit", async () => {
    let finish!: (value: Response) => void;
    const fetcher = vi
        .fn()
        .mockReturnValueOnce(
            new Promise<Response>((resolve) => {
                finish = resolve;
            }),
        )
        .mockResolvedValueOnce(display(rook()));
    vi.stubGlobal("fetch", fetcher);
    render(<ModelScreens {...props()} />);
    await userEvent.click(link("Edit"));
    expect(fetcher).not.toHaveBeenCalled();
    await userEvent.click(link("Equip"));
    expect(link("Equip").getAttribute("aria-busy")).toBe("true");
    visit(other);
    const heading = await screen.findByRole("heading", {
        level: 1,
        name: "Rook",
    });
    await act(async () => finish(display(equipment)));
    expect(fetcher.mock.calls[0][1].signal.aborted).toBe(true);
    expect(document.activeElement).toBe(heading);
    expect(location.pathname).toBe(other);
    expect(screen.queryByRole("searchbox")).toBeNull();
});

const optionsHref = "/n26/fighters/vex/options/";
const allTabs = [
    ...props().tabs,
    { label: "Options", href: optionsHref, current: false },
];
const allScreens = { ...props(), tabs: allTabs };
const allGear = {
    ...equipment,
    model: {
        ...equipment.model,
        tabs: allTabs.map((tab) => ({ ...tab, current: tab.href === equip })),
    },
};

function optionsPage(version: number, checked = false): ModelOptionsProps {
    const {
        id,
        name,
        role,
        owner,
        gangName,
        gangHref,
        navigationKey,
        figures,
        card,
    } = allScreens;
    return {
        modelKey: id,
        name,
        role,
        owner,
        gangName,
        gangHref,
        navigationKey,
        figures,
        card: { ...card, rating: checked ? 60 : 35 },
        tabs: allTabs.map((tab) => ({
            ...tab,
            current: tab.href === optionsHref,
        })),
        switcher: { ...model.switcher, current: optionsHref, items: [] },
        groups: [
            {
                key: "gear",
                visible: true,
                choose: "any",
                options: [
                    { key: "blade", name: "Chainsword", price: 25, checked },
                ],
            },
        ],
        values: {
            gang: "gang",
            selection: checked ? '["blade"]' : "[]",
            selection_label: checked ? "Chainsword" : "",
            snapshot: "snapshot-" + version,
            request_key: "request-" + version,
        },
        action: optionsHref,
        commandHref: optionsHref + "command/",
        back: here,
        recoveryHref: optionsHref + "?recover=1",
        recoveryKey: "model-options:player:gang:vex",
        signInHref: "/accounts/login/",
        csrfToken: "token-" + version,
        conflict: null,
        errors: {},
        messages: [],
    };
}

const blade = () =>
    screen.getByRole<HTMLInputElement>("checkbox", { name: /Chainsword/ });

test("keeps the current note and catalogue while saving options from Edit", async () => {
    const confirmation = {
        modelKey: "vex",
        gang: "gang",
        requestKey: "request-1",
        nextUrl: optionsHref,
        replayed: false,
        message: "Options saved. 25¢ charged.",
    };
    const fetcher = responder(
        json(optionsPage(1)),
        display(allGear),
        json(optionsPage(2)),
        json(confirmation),
        json(optionsPage(3, true)),
        display(allGear),
        display(allScreens),
    );
    render(<ModelScreens {...allScreens} />);
    change("Notes", "Stand by the gate.");
    await userEvent.click(link("Options"));
    await userEvent.click(
        await screen.findByRole("checkbox", { name: /Chainsword/ }),
    );
    await userEvent.click(link("Equip"));
    const search = await screen.findByRole("searchbox");
    fireEvent.change(search, { target: { value: "Autogun" } });
    await userEvent.click(link("Options"));
    await screen.findByText("Unsaved choices");
    expect(blade().checked).toBe(true);
    await userEvent.click(button("Save options"));
    await screen.findByText(confirmation.message);
    expect(blade().checked).toBe(true);
    expect(screen.getByText("60¢")).toBeTruthy();
    const writes = fetcher.mock.calls.filter(
        ([, init]) => init.method === "POST",
    );
    expect(writes).toHaveLength(1);
    expect(writes[0][0]).toBe(optionsHref + "command/?inline=1");
    expect(
        Object.fromEntries(writes[0][1].body as URLSearchParams),
    ).toMatchObject({
        snapshot: "snapshot-1",
        request_key: "request-1",
        csrfmiddlewaretoken: "token-2",
        selection: '["blade"]',
    });
    visit(equip);
    expect((await screen.findByRole<HTMLInputElement>("searchbox")).value).toBe(
        "Autogun",
    );
    await userEvent.click(link("Edit"));
    await screen.findByRole("textbox", { name: "Notes" });
    expect(field("Notes").value).toBe("Stand by the gate.");
    expect(location.pathname).toBe(here);
    expect(fetcher).toHaveBeenCalledTimes(7);
});

test("an Options visit rejects a different player, model or destination before displaying a form", async () => {
    const first = optionsPage(1);
    const fetcher = responder(
        json({ ...first, navigationKey: "equip:other:gang" }),
        json({ ...first, modelKey: "rook" }),
        json({ ...first, commandHref: "/n26/fighters/rook/options/command/" }),
        json(first),
    );
    render(<ModelScreens {...allScreens} />);
    change("Notes", "Keep this here.");
    await userEvent.click(link("Options"));
    for (let i = 0; i < 3; i++) {
        const retry = await screen.findByRole("button", { name: "Try again" });
        expect(location.pathname).toBe(here);
        expect(field("Notes").value).toBe("Keep this here.");
        expect(
            screen.queryByRole("button", { name: "Save options" }),
        ).toBeNull();
        await userEvent.click(retry);
    }
    await screen.findByRole("button", { name: "Save options" });
    expect(document.activeElement).toBe(
        screen.getByRole("heading", { level: 1 }),
    );
    expect(location.pathname).toBe(optionsHref);
    expect(fetcher.mock.calls.map(([, init]) => init.method)).toEqual([
        "GET",
        "GET",
        "GET",
        "GET",
    ]);
});

test("a pending Options read cannot overwrite the destination of Back from Equip", async () => {
    let finish!: (value: Response) => void;
    const fetcher = vi
        .fn()
        .mockReturnValueOnce(
            new Promise<Response>((resolve) => {
                finish = resolve;
            }),
        )
        .mockResolvedValueOnce(display(allScreens));
    vi.stubGlobal("fetch", fetcher);
    history.replaceState({}, "", equip);
    render(<ModelScreens {...allGear} />);
    await userEvent.click(link("Options"));
    expect(link("Options").getAttribute("aria-busy")).toBe("true");
    visit(here);
    await screen.findByRole("textbox", { name: "Notes" });
    await act(async () => finish(json(optionsPage(1))));
    expect(fetcher.mock.calls[0][1].signal.aborted).toBe(true);
    expect(location.pathname).toBe(here);
    expect(screen.queryByRole("button", { name: "Save options" })).toBeNull();
});

function skills(back: string) {
    return cardChoice(allScreens.gangHref, "player:gang", back);
}

test("keeps the notes draft and original revision through a choice and its follow-up question", async () => {
    const { card, picker, follow } = skills(here);
    const later = props();
    later.card = card;
    later.notes.initialValue = "Saved in another tab";
    later.editRevisions.notes = "2";
    later.editRevisions.details = "3";
    const fetcher = responder(
        picker,
        ...follow,
        display(later),
        json(
            {
                errors: { __all__: ["The saved notes changed."] },
                revision: "2",
            },
            409,
        ),
    );
    render(<ModelScreens {...allScreens} card={card} />);
    change("Notes", "Watch the gate.");
    change("Movement", "4");
    await answerBoth();
    expect(location.pathname).toBe(here);
    expect(field("Notes").value).toBe("Watch the gate.");
    expect(field("Movement").value).toBe("4");
    await userEvent.click(button("Save notes"));
    await screen.findByText("The saved notes changed.");
    expect(
        (fetcher.mock.calls[5][1].body as URLSearchParams).get("revision"),
    ).toBe("0");
});

test("keeps the catalogue filter and price through a choice and its follow-up question", async () => {
    const listing = equipment.listingHref;
    history.replaceState({}, "", listing);
    const { card, picker, follow } = skills(listing);
    const gear = { ...allGear, model: { ...allGear.model, card } };
    const fetcher = responder(
        picker,
        ...follow,
        display({ ...gear, requestKey: "refresh" }),
    );
    render(<ModelScreens {...gear} />);
    fireEvent.change(screen.getByRole("searchbox"), {
        target: { value: "Autogun" },
    });
    await userEvent.click(button("Show Autogun equipped (1)"));
    const price = () =>
        screen.getByRole<HTMLInputElement>("spinbutton", {
            name: "Price for Autogun",
        });
    fireEvent.change(price(), { target: { value: "37" } });
    await answerBoth();
    expect(location.pathname + location.search).toBe(listing + "&owned=gun");
    expect(screen.getByRole<HTMLInputElement>("searchbox").value).toBe(
        "Autogun",
    );
    expect(price().value).toBe("37");
    expect(String(fetcher.mock.calls[4][0])).toContain(
        "display/?list=house&owned=gun",
    );
});

test("keeps the original options quote through a choice and its follow-up question", async () => {
    history.replaceState({}, "", optionsHref);
    const { card, picker, follow } = skills(optionsHref);
    const fetcher = responder(
        picker,
        ...follow,
        json({ ...optionsPage(2), card }),
        json({ errors: { selection: ["Review this quote."] } }, 422),
    );
    render(<ModelScreens {...optionsPage(1)} card={card} />);
    await userEvent.click(blade());
    await answerBoth();
    expect(location.pathname).toBe(optionsHref);
    expect(blade().checked).toBe(true);
    await userEvent.click(button("Save options"));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(6));
    expect(
        Object.fromEntries(fetcher.mock.calls[5][1].body as URLSearchParams),
    ).toMatchObject({
        snapshot: "snapshot-1",
        request_key: "request-1",
        csrfmiddlewaretoken: "token-2",
        selection: '["blade"]',
    });
});

test("an injury opens Edit and confirms once without forgetting the Options draft", async () => {
    history.replaceState({}, "", optionsHref);
    const { card, picker } = skills(optionsHref);
    const toast = vi.fn();
    window.addEventListener("toast", toast, { once: true });
    const fetcher = responder(
        picker,
        json({
            nextUrl: here,
            notice: "Injury saved. Vex is now in recovery.",
        }),
        display(allScreens),
        json(optionsPage(2)),
    );
    render(<ModelScreens {...optionsPage(1)} card={card} />);
    await userEvent.click(blade());
    await userEvent.click(link("Choose skills"));
    await userEvent.click(
        await screen.findByRole("button", { name: "Add Extra armour" }),
    );
    await screen.findByRole("textbox", { name: "Notes" });
    expect(location.pathname).toBe(here);
    expect(
        (fetcher.mock.calls[1][1].body as URLSearchParams).getAll(
            "__choice_inline_return",
        ),
    ).toEqual([optionsHref, here]);
    expect(toast.mock.calls[0][0].detail.message).toBe(
        "Injury saved. Vex is now in recovery.",
    );
    visit(optionsHref);
    await screen.findByText("Unsaved choices");
    expect(blade().checked).toBe(true);
    expect(
        fetcher.mock.calls.filter(([, init]) => init.method === "POST"),
    ).toHaveLength(1);
});

test("retries only the read when the refreshed card belongs to a different account", async () => {
    const { card, picker } = skills(here);
    const wrong = {
        ...allScreens,
        name: "Someone else",
        navigationKey: "equip:other:gang",
    };
    const fetcher = responder(
        picker,
        json({ nextUrl: here, notice: "Choice saved." }),
        display(wrong),
        display({ ...allScreens, card }),
    );
    render(<ModelScreens {...allScreens} card={card} />);
    change("Notes", "Wait at the gate.");
    await userEvent.click(link("Choose skills"));
    await userEvent.click(
        await screen.findByRole("button", { name: "Add Extra armour" }),
    );
    const retry = await screen.findByRole("button", { name: "Try again" });
    expect(
        screen.getByRole("alert", { name: "Choices unavailable" }).textContent,
    ).toContain("Saved.");
    expect(screen.queryByText("Someone else")).toBeNull();
    expect(field("Notes").closest("[inert]")).toBeTruthy();
    visit(equip);
    expect(location.pathname).toBe(here);
    await userEvent.click(retry);
    await waitFor(() =>
        expect(document.activeElement).toBe(link("Choose skills")),
    );
    expect(field("Notes").value).toBe("Wait at the gate.");
    expect(
        fetcher.mock.calls.filter(([, init]) => init.method === "POST"),
    ).toHaveLength(1);
    expect(fetcher.mock.calls[3][0]).toBe(fetcher.mock.calls[2][0]);
});

test("a different account cannot open the picker or replace the draft", async () => {
    const { card } = skills(here);
    const other = cardChoice(allScreens.gangHref, "other:gang", here);
    const fetcher = responder(other.picker, json({}, 401));
    render(<ModelScreens {...allScreens} card={card} />);
    change("Notes", "Stand guard.");
    const choose = link("Choose skills");
    await userEvent.click(choose);
    await userEvent.click(
        await screen.findByRole("button", { name: "Try again" }),
    );
    await screen.findByRole("link", { name: "Sign in again" });
    expect(location.pathname).toBe(here);
    expect(
        screen.queryByRole("button", { name: "Add Extra armour" }),
    ).toBeNull();
    await userEvent.click(button("Stay here"));
    expect(field("Notes").value).toBe("Stand guard.");
    expect(document.activeElement).toBe(choose);
    expect(fetcher.mock.calls.every(([, init]) => init.method === "GET")).toBe(
        true,
    );
});

test("Back cannot reveal the draft or repeat a pending picker save", async () => {
    const { card, picker } = skills(here);
    let complete!: (result: Response) => void;
    const pending = new Promise<Response>((resolve) => {
        complete = resolve;
    });
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(picker)
        .mockReturnValueOnce(pending)
        .mockResolvedValueOnce(display({ ...allScreens, card }));
    vi.stubGlobal("fetch", fetcher);
    render(<ModelScreens {...allScreens} card={card} />);
    change("Notes", "Stand guard.");
    await userEvent.click(link("Choose skills"));
    const add = await screen.findByRole("button", { name: "Add Extra armour" });
    await userEvent.click(add);
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    const original = location.href;
    visit(here);
    expect(location.href).toBe(original);
    expect(screen.queryByRole("textbox", { name: "Notes" })).toBeNull();
    fireEvent.click(add);
    expect(fetcher).toHaveBeenCalledTimes(2);
    await act(async () => complete(json({ nextUrl: here })));
    expect(
        (
            await screen.findByRole<HTMLInputElement>("textbox", {
                name: "Notes",
            })
        ).value,
    ).toBe("Stand guard.");
    expect(fetcher).toHaveBeenCalledTimes(3);
});

test("Back supersedes a slow picker read and keeps focus on the current model", async () => {
    const { card, picker } = skills(here);
    let complete!: (result: Response) => void;
    const slow = new Promise<Response>((resolve) => {
        complete = resolve;
    });
    const fetcher = vi.fn().mockReturnValueOnce(slow);
    vi.stubGlobal("fetch", fetcher);
    render(<ModelScreens {...allScreens} card={card} />);
    change("Notes", "Keep this.");
    const choose = link("Choose skills");
    await userEvent.click(choose);
    expect(choose.getAttribute("aria-busy")).toBe("true");
    const signal = fetcher.mock.calls[0][1].signal;
    visit(here);
    expect(signal.aborted).toBe(true);
    await act(async () => complete(picker));
    expect(location.pathname).toBe(here);
    expect(document.activeElement).toBe(choose);
    expect(field("Notes").value).toBe("Keep this.");
});

test("switching fighters from the picker retains the first fighter's draft", async () => {
    const { card, picker } = skills(here);
    const { page } = await picker.json();
    page.switcher = {
        ...props().switcher,
        items: [{ label: "Rook", href: other }],
    };
    responder(display(page), display(rook()), display({ ...allScreens, card }));
    render(<ModelScreens {...allScreens} card={card} />);
    change("Notes", "Vex at the gate.");
    await userEvent.click(link("Choose skills"));
    await screen.findByRole("button", { name: "Add Extra armour" });
    await userEvent.click(button("Other models"));
    await userEvent.click(
        await screen.findByRole("menuitem", { name: /Rook/ }),
    );
    await screen.findByRole("heading", { level: 1, name: "Rook" });
    expect(location.pathname).toBe(other);
    expect(field("Notes").value).toBe("");
    visit(here);
    await screen.findByRole("heading", { level: 1, name: "Vex" });
    expect(field("Notes").value).toBe("Vex at the gate.");
});

test("rechecks the picker account after sign-in before retrying with fresh credentials", async () => {
    const { card, picker } = skills(here);
    const { page } = await picker.json();
    const fresh = {
        ...page,
        csrfToken: "refreshed",
        values: { ...page.values, request_key: "next" },
    };
    const wrong = {
        ...fresh,
        values: { ...fresh.values, __choice_scope: "different:gang" },
    };
    const fetcher = responder(
        display(page),
        json({}, 403),
        display(wrong),
        display(fresh),
        json({ nextUrl: here }),
        display({ ...allScreens, card }),
    );
    render(<ModelScreens {...allScreens} card={card} />);
    change("Notes", "Keep watch.");
    await userEvent.click(link("Choose skills"));
    const add = await screen.findByRole("button", { name: "Add Extra armour" });
    await userEvent.click(add);
    const login = await screen.findByRole("link", { name: "Sign in again" });
    expect(login.getAttribute("target")).toBe("_blank");
    expect(login.getAttribute("rel")).toContain("noopener");
    await userEvent.click(add);
    await screen.findByRole("link", { name: "Sign in again" });
    expect(fetcher).toHaveBeenCalledTimes(3);
    await userEvent.click(add);
    await waitFor(() =>
        expect(document.activeElement).toBe(link("Choose skills")),
    );
    const calls = fetcher.mock.calls;
    expect(calls.map(([, init]) => init.method)).toEqual([
        "GET",
        "POST",
        "GET",
        "GET",
        "POST",
        undefined,
    ]);
    const first = calls[1][1].body as URLSearchParams;
    const last = calls[4][1].body as URLSearchParams;
    expect(last.get("csrfmiddlewaretoken")).toBe("refreshed");
    expect(last.get("request_key")).toBe(first.get("request_key"));
    expect(last.get("thing")).toBe("armour");
    expect(field("Notes").value).toBe("Keep watch.");
});
