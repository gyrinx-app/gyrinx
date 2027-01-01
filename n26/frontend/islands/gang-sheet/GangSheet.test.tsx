import { answerBoth, cardChoice } from "../../test/cardChoice";
import {
    act,
    cleanup,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { card } from "../../test/modelCard";
import { GangSheet } from "./GangSheet";
import type {
    Sheet,
    Member,
    Campaign,
    SheetCounter,
    SheetChoice,
} from "./sheet";

const here = "/n26/gangs/ash/";
const statusUrl = here + "?status=vex";
const ransomUrl = here + "?ransom=vex";
const name = "Ash Street";
const button = (name: string) => screen.getByRole("button", { name });
const link = (name: string) => screen.getByRole("link", { name });
const gangTabs = () =>
    within(screen.getByRole("tablist", { name: "Gang sections" }));
const gangTab = (name: string) => gangTabs().getByRole("tab", { name });
const dialogButton = (name: string) =>
    within(screen.getByRole("dialog")).getByRole("button", { name });
const member = (name: string) =>
    within(screen.getByRole("region", { name: name + " model card" }));
const people = (
    status: string,
    label: string,
    id = "vex",
    name = "Vex",
): Member => ({
    card: {
        ...card,
        name,
        details: [],
        stored: {
            ...card.stored,
            id,
            renameHref: "",
            personalAction: "",
            status,
            statusLabel: label,
            statusHref:
                here +
                "?" +
                (status === "ransomed" ? "ransom" : "status") +
                "=" +
                id,
        },
    },
    ownerHref: "",
    ownedBy: "",
    editHref: "/edit/",
    equipHref: "/equip/",
    menu: null,
    actions: [],
    lore: { written: true, content: ["Born in the Reach"] },
    notes: { written: false, content: [] },
});
function sheet(...members: Member[]): Sheet {
    return {
        gangId: "ash",
        href: here,
        readHref: here + "sheet/",
        signInHref: "/login/",
        viewer: "owner",
        csrfToken: "sheet-token",
        name,
        colour: "",
        gangType: "Venators",
        artwork: null,
        owner: null,
        switcher: null,
        links: {
            edit: "/settings/",
            hire: "/hire/",
            equip: "/equip/",
            print: "/print/",
            notes: "/notes/",
            lore: "/lore/",
            tactics: "",
            credits: "",
            trade: "/trade/",
        },
        menu: null,
        details: [],
        budget: null,
        tactics: "",
        campaign: null,
        activities: {
            historyHref: "/history/",
            visit: null,
            founding: null,
            startFounding: "",
            steps: [],
            recovery: null,
        },
        foundingBlocksVisit: false,
        credits: null,
        stashRating: 0,
        stash: [],
        members: members.length ? members : [people("active", "")],
        figures: {
            items: [],
            roster: { count: 1, rating: 35, groups: [], models: [] },
        },
        commands: {
            budget: "/budget/",
            clean: "/clean/",
            stash: "/stash/?display=sheet",
            founding: "/founding/",
        },
        confirmation: null,
        stashConfirmation: null,
        renameDialog: null,
    };
}

it("links the campaign next to the gang type in the heading", () => {
    render(<GangSheet initial={withCampaign(counter(3))} />);
    const lead = screen.getByText("Venators").closest("p")!;
    expect(lead.textContent).toBe("Venators · Embers");
    expect(
        within(lead).getByRole("link", { name: "Embers" }).getAttribute("href"),
    ).toBe("/campaign/");
});

it("keeps the campaign name as text when the reader has no link", () => {
    const initial = withCampaign(counter(3));
    initial.campaign!.href = "";
    render(<GangSheet initial={initial} />);
    const lead = screen.getByText("Venators").closest("p")!;
    expect(lead.textContent).toBe("Venators · Embers");
    expect(within(lead).queryByRole("link")).toBeNull();
});

it("shows just the gang type without a campaign", () => {
    render(<GangSheet initial={sheet()} />);
    expect(screen.getByText("Venators").closest("p")?.textContent).toBe(
        "Venators",
    );
});

it("draws the gang type in body colour", () => {
    render(<GangSheet initial={sheet()} />);
    const type = screen.getByText("Venators");
    expect(type.className).toContain("text-ink-800");
    expect(type.className).toContain("dark:text-ink-200");
});

it("puts the gang colour after the title", () => {
    const initial = sheet();
    initial.colour = "var(--color-violet-500)";
    render(<GangSheet initial={initial} />);
    const heading = screen.getByRole("heading", { level: 1 });
    const mark = heading.querySelector("[aria-hidden='true']");

    expect(heading.textContent).toBe("Ash Street\u2060");
    expect(mark?.parentElement?.className).toBe("ml-[0.4em] [&>span]:mr-0");
});

it("switches between available gang cards in the saved order and keeps fighter panels mounted", async () => {
    const user = userEvent.setup();
    const initial = withCampaign(counter(1));
    initial.layout = {
        ...oneCardGroup().layout!,
        panels: ["campaign", "actions", "stash"],
    };
    initial.details = [{ label: "Archetype", grouped: false, parts: [] }];
    const { rerender } = render(<GangSheet initial={initial} />);
    const labels = () =>
        gangTabs()
            .getAllByRole("tab")
            .map((el) => el.textContent);
    expect(labels()).toEqual([
        "Roster",
        "Info",
        "Campaign",
        "Actions",
        "Stash",
    ]);
    expect(gangTab("Roster").getAttribute("aria-selected")).toBe("true");
    expect(screen.queryByRole("region", { name: "Stash" })).toBeNull();
    const lore = member("Vex").getByRole("tab", { name: "Lore" });
    await user.click(lore);
    await user.click(gangTab("Info"));
    expect(location.hash).toBe("#info");
    expect(screen.getByRole("region", { name: "Gang info" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Roster" })).toBeNull();
    await user.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(gangTab("Campaign"));
    expect(screen.getByRole("tabpanel", { name: "Campaign" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Gang info" })).toBeNull();
    await user.keyboard("{Home}");
    expect(member("Vex").getByRole("tab", { name: "Lore" })).toBe(lore);
    expect(lore.getAttribute("aria-selected")).toBe("true");
    expect(request).not.toHaveBeenCalled();
    history.replaceState({}, "", here + "#roster-activities");
    rerender(
        <GangSheet
            key="reader"
            initial={{
                ...initial,
                activities: null,
                campaign: null,
                details: [],
                links: { ...initial.links, hire: "", edit: "" },
            }}
        />,
    );
    expect(labels()).toEqual(["Roster", "Stash"]);
    expect(gangTab("Roster").getAttribute("aria-selected")).toBe("true");
    expect(screen.queryByRole("link", { name: "Hire Fighters" })).toBeNull();
});

it("keeps the first hire inside the empty roster and respects a reader’s permissions", () => {
    const initial = { ...sheet(), members: [] };
    const { rerender } = render(<GangSheet initial={initial} />);
    const roster = screen.getByRole("region", { name: "Roster" });
    expect(roster.textContent).toContain("No models yet");
    expect(roster.contains(link("Hire Fighters"))).toBe(true);
    rerender(
        <GangSheet
            key="reader"
            initial={{
                ...initial,
                activities: null,
                links: { ...initial.links, hire: "", edit: "" },
            }}
        />,
    );
    expect(screen.getByText("No models yet")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Hire Fighters" })).toBeNull();
});

it("keeps the post-cycle sequence in Campaign without a header shortcut", async () => {
    const initial = withCampaign(counter(2));
    initial.campaign!.sequence = {
        name: "Embers",
        href: "/cycle/",
        cycle: "Cycle 2",
        visit_action: null,
        collected: false,
        unlimited: false,
        started: null,
        started_count: 0,
        available_count: 1,
        award: null,
        receipt: null,
        receipt_href: "",
        pending: false,
    };
    render(<GangSheet initial={initial} />);
    expect(
        screen.queryByRole("link", { name: "Post-cycle sequence" }),
    ).toBeNull();
    await userEvent.click(gangTab("Campaign"));
    expect(link("View sequence").getAttribute("href")).toBe("/cycle/");
});

it("keeps an open visit in Actions without repeating it above the roster", async () => {
    const initial = sheet();
    initial.activities!.visit = { trade_points_left: 3, href: "/visit/" };
    render(<GangSheet initial={initial} />);
    expect(screen.queryByText("Manage Trading Post visit")).toBeNull();
    expect(screen.queryByRole("link", { name: "Manage visit" })).toBeNull();
    await userEvent.click(gangTab("Actions"));
    expect(link("Manage visit").getAttribute("href")).toBe("/visit/");
});

it("opens the addressed card on entry and follows history without losing the query", async () => {
    history.replaceState({}, "", here + "?back=/edit/#post-cycle");
    render(<GangSheet initial={withCampaign(counter(1))} />);
    expect(gangTab("Campaign").getAttribute("aria-selected")).toBe("true");
    await userEvent.click(gangTab("Stash"));
    expect(new URL(location.href).searchParams.get("back")).toBe("/edit/");
    expect(location.hash).toBe("#stash");
    act(() => {
        history.replaceState({}, "", here + "#roster-activities");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(screen.getByRole("region", { name: "Actions" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Stash" })).toBeNull();
    expect(document.activeElement).toBe(gangTab("Actions"));
    await userEvent.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(gangTab("Campaign"));
});

it("uses subtle choice buttons in Gang info and returns there after dismissal", async () => {
    const user = userEvent.setup();
    const open: SheetChoice = {
        kind: "choice",
        value: "",
        holding: "",
        dismissed: false,
        control: {
            key: "variant",
            label: "Variant",
            href: "/variant/",
            dismissHref: "/dismiss/",
            restoreHref: "",
            back: here,
            resolved: false,
            full: false,
            several: false,
            followsStatus: false,
        },
    };
    const held = {
        ...open,
        value: "Brawler",
        control: {
            ...open.control,
            key: "archetype",
            label: "Archetype",
            href: "/archetype/",
            dismissHref: "",
            resolved: true,
            full: true,
        },
    };
    const readOnly = {
        ...held,
        value: "Guild",
        control: {
            ...held.control,
            key: "side",
            label: "Allegiance",
            href: "",
        },
    };
    function withDetails(...choices: SheetChoice[]): Sheet {
        return {
            ...sheet(),
            details: choices.map((part) => ({
                label: part.control.label,
                parts: [part],
                grouped: false,
            })),
        };
    }
    request
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(withDetails(held, readOnly)));
    render(<GangSheet initial={withDetails(open, held, readOnly)} />);
    await user.click(gangTab("Info"));
    const dismiss = button("Dismiss Variant");
    for (const control of [link("Brawler"), link("Choose"), dismiss]) {
        expect(control.classList.contains("bg-current/8")).toBe(true);
        expect(control.classList.contains("n26-inline-choice")).toBe(true);
    }
    expect(screen.getByText("Guild").closest("a, button")).toBeNull();
    expect(link("Choose").closest("[role=group]")?.contains(dismiss)).toBe(
        true,
    );
    await user.click(dismiss);
    await waitFor(() => expect(screen.queryByText("Variant")).toBeNull());
    expect(request.mock.calls[0][0]).toBe("/dismiss/");
    expect(payload(0).get("source")).toBe("sheet");
    expect(gangTab("Info").getAttribute("aria-selected")).toBe("true");
    expect(location.hash).toBe("#info");
    expect(link("Brawler").getAttribute("href")).toBe("/archetype/");
});

function recovery() {
    const state = sheet(
        people("recovery", "In Recovery"),
        people("recovery", "In Recovery", "ash", "Ash"),
    );
    state.activities!.steps = [
        {
            verb: "Clean House",
            told: "Two models In Recovery",
            href: "",
            post: "/clean/",
        },
    ];
    state.activities!.recovery = { names: ["Vex", "Ash"], revision: "before" };
    return state;
}
function withBudget() {
    const state = sheet();
    state.budget = {
        title: "Unlimited credits",
        lead: "Use a budget.",
        amount: 400,
        remaining: 365,
        variant: "info",
        revision: "old-budget",
        signature: "budget-v1",
        useHref: "/budget/",
        customHref: "/custom/",
        dismissHref: "/hide/",
    };
    return state;
}
function withCampaign(part: SheetCounter | SheetChoice): Sheet {
    const campaign: Campaign = {
        name: "Embers",
        href: "/campaign/",
        cycle: null,
        rows: [
            {
                label: part.kind === "choice" ? part.control.label : part.name,
                grouped: false,
                parts: [part],
            },
        ],
        boons: [],
        sequence: null,
    };
    return { ...sheet(), campaign };
}
const counter = (value: number): SheetCounter => ({
    kind: "counter",
    value,
    tallied: value,
    name: "Reputation",
    assignment: "rep",
    back: here,
    href: "/counter/",
    adjustHref: "/counter/?back=/n26/gangs/ash/",
    income: null,
});
const mark = {
    data: {
        kind: "status" as const,
        title: "Mark Vex",
        lead: "Choose a status.",
        action: "/mark/",
        revision: "reviewed",
        current: "active",
        kitDefault: "stash",
        statuses: [
            { value: "active", label: "Active" },
            { value: "dead", label: "Dead" },
        ],
    },
    csrfToken: "fresh-token",
};
const ransom = {
    data: {
        kind: "ransom" as const,
        title: "Pay the ransom",
        lead: "Choose an amount.",
        action: "/pay/",
        revision: "price",
        amounts: [10, 20],
        payees: [{ label: "Hounds", value: "rival" }],
    },
    csrfToken: "fresh-token",
};
const message = "Saved changes.";
const request = vi.fn<typeof fetch>();
function respond(data: unknown, status = 200) {
    return Response.json(data, { status });
}
function payload(i: number) {
    return request.mock.calls[i][1]!.body as URLSearchParams;
}
async function saved(_url: RequestInfo | URL, options?: RequestInit) {
    const body = options?.body as URLSearchParams;
    return respond({
        requestKey: body.get("request_key"),
        message,
        notice: message,
    });
}
const toast = vi.fn();
beforeEach(() => {
    vi.stubGlobal("fetch", request);
    vi.spyOn(window, "scrollBy").mockImplementation(() => {});
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    window.addEventListener("toast", toast);
    history.replaceState({}, "", here);
});
afterEach(() => {
    cleanup();
    window.removeEventListener("toast", toast);
    history.replaceState({}, "", "/");
    sessionStorage.clear();
    localStorage.clear();
    request.mockReset();
    toast.mockClear();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

async function openManager(user: ReturnType<typeof userEvent.setup>) {
    await user.click(button("Roster view"));
    await user.click(screen.getByRole("menuitem", { name: "Manage cards" }));
}

function gangMenu() {
    const initial = oneCardGroup();
    initial.menu = {
        label: "More actions",
        items: [
            {
                label: "Notes",
                href: "/notes/",
                tone: "default",
                separatorBefore: false,
            },
        ],
    };
    return initial;
}

it.each(["Roster view", "More actions"])(
    "opens Manage cards from %s and returns focus there",
    async (label) => {
        const user = userEvent.setup();
        render(<GangSheet initial={gangMenu()} />);
        expect(
            screen.queryByRole("button", { name: "Manage cards" }),
        ).toBeNull();
        const trigger = button(label);
        trigger.focus();
        await user.keyboard("{Enter}");
        const first = screen.getByRole("menuitem", { name: "Manage cards" });
        expect(document.activeElement).toBe(first);
        if (label === "More actions") {
            expect(first.getAttribute("href")).toBe(here + "?sheet=cards");
            expect(
                screen
                    .getByRole("menuitem", { name: "Notes" })
                    .getAttribute("href"),
            ).toBe("/notes/");
        }
        await user.keyboard("{Enter}");
        expect(location.search).toBe("?sheet=cards");
        expect(screen.queryByRole("menu")).toBeNull();
        await user.click(dialogButton("Cancel"));
        expect(document.activeElement).toBe(trigger);
        expect(request).not.toHaveBeenCalled();
    },
);

it("keeps personal view options available to readers without either manager entry", async () => {
    const user = userEvent.setup();
    const initial = gangMenu();
    initial.layout!.href = "";
    initial.commands = null;
    initial.links.edit = "";
    initial.links.hire = "";
    render(<GangSheet initial={initial} />);
    await user.click(button("Roster view"));
    expect(screen.getByRole("menuitemradio", { name: "Grid" })).toBeTruthy();
    expect(screen.queryByRole("menuitem", { name: "Manage cards" })).toBeNull();
    await user.keyboard("{Escape}");
    await user.click(button("More actions"));
    expect(screen.getByRole("menuitem", { name: "Notes" })).toBeTruthy();
    expect(screen.queryByRole("menuitem", { name: "Manage cards" })).toBeNull();
});

it("remembers Show groups for this gang and viewer until a grouping change", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.layout!.groupVersion = 3;
    const toggle = (checked: boolean) =>
        screen.getByRole("menuitemcheckbox", { name: "Show groups", checked });
    const first = render(<GangSheet initial={initial} />);
    await user.click(button("Roster view"));
    await user.click(toggle(true));
    expect(screen.queryByRole("region", { name: "Crew" })).toBeNull();
    expect(member("Ash")).toBeTruthy();
    await openManager(user);
    expect(dialogButton("Edit Crew")).toBeTruthy();
    await user.click(dialogButton("Cancel"));
    first.unmount();
    const other = render(
        <GangSheet initial={{ ...initial, viewer: "reader" }} />,
    );
    expect(screen.getByRole("region", { name: "Crew" })).toBeTruthy();
    other.unmount();
    initial.layout!.revision = "unrelated";
    const second = render(<GangSheet initial={initial} />);
    await user.click(button("Roster view"));
    expect(toggle(false)).toBeTruthy();
    await user.click(screen.getByRole("menuitemradio", { name: "Large" }));
    expect(screen.queryByRole("region", { name: "Crew" })).toBeNull();
    second.unmount();
    initial.layout!.groupVersion = 4;
    render(<GangSheet initial={initial} />);
    expect(screen.getByRole("region", { name: "Crew" })).toBeTruthy();
    await user.click(button("Roster view"));
    expect(toggle(true)).toBeTruthy();
    expect(
        screen.getByRole("menuitemradio", { name: "Large", checked: true }),
    ).toBeTruthy();
    expect(request).not.toHaveBeenCalled();
});

it("disables Show groups for a reader with one ungrouped card", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.members = initial.members.slice(0, 1);
    initial.layout = {
        ...initial.layout!,
        href: "",
        order: ["vex"],
        groups: [],
    };
    render(<GangSheet initial={initial} />);
    await user.click(button("Roster view"));
    const toggle = screen.getByRole("menuitemcheckbox", {
        name: "Show groups",
        checked: false,
    });
    expect(toggle.getAttribute("aria-disabled")).toBe("true");
    toggle.focus();
    await user.keyboard("{Enter} ");
    await user.click(toggle);
    expect(toggle.isConnected).toBe(true);
    expect(toggle.getAttribute("aria-checked")).toBe("false");
    expect(screen.getByRole("menuitemradio", { name: "Grid" })).toBeTruthy();
    expect(
        screen.getByRole("menuitemradio", { name: "Standard" }),
    ).toBeTruthy();
    expect(request).not.toHaveBeenCalled();
});

it("moves selected cards and reloads the saved order", async () => {
    const user = userEvent.setup();
    const initial = sheet(
        people("active", ""),
        people("active", "", "ash", "Ash"),
        people("active", "", "jo", "Jo"),
    );
    initial.layout = {
        order: ["vex", "ash", "jo"],
        default: ["vex", "ash", "jo"],
        roots: { vex: "vex", ash: "ash", jo: "jo" },
        custom: false,
        revision: "r",
        href: "/arrange/",
    };
    const next = {
        ...initial,
        members: [initial.members[1], initial.members[2], initial.members[0]],
        layout: {
            ...initial.layout,
            custom: true,
            order: ["ash", "jo", "vex"],
        },
    };
    request.mockImplementationOnce(saved).mockResolvedValueOnce(respond(next));
    render(<GangSheet initial={initial} />);
    await openManager(user);
    expect(location.search).toBe("?sheet=cards");
    await user.click(screen.getByRole("checkbox", { name: "Ash" }));
    await user.click(screen.getByRole("checkbox", { name: "Jo" }));
    await user.click(dialogButton("Move up"));
    await user.click(dialogButton("Cancel"));
    await user.click(dialogButton("Keep editing"));
    expect(request).not.toHaveBeenCalled();
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
    expect(JSON.parse(payload(0).get("layout")!).order).toEqual(
        next.layout.order,
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(location.search).toBe("");
});

function oneCardGroup() {
    const initial = sheet(
        people("active", ""),
        people("active", "", "ash", "Ash"),
    );
    initial.layout = {
        order: ["vex", "ash"],
        default: ["vex", "ash"],
        roots: { vex: "vex", ash: "ash" },
        custom: true,
        revision: "r",
        href: "/arrange/",
        groups: [
            {
                ids: ["ash"],
                name: "Crew",
                colour: "teal",
                outline: false,
                hidden: false,
                pin: "",
            },
        ],
    };
    return initial;
}

it("drops a fighter into the next group from the keyboard and saves the shared order", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    request
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(initial));
    render(<GangSheet initial={initial} />);
    await openManager(user);
    const previous = HTMLElement.prototype.scrollIntoView;
    HTMLElement.prototype.scrollIntoView = vi.fn();
    try {
        dialogButton("Move Vex").focus();
        await user.keyboard(" {ArrowDown} ");
    } finally {
        HTMLElement.prototype.scrollIntoView = previous;
    }
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
    expect(JSON.parse(payload(0).get("layout")!).groups).toMatchObject([
        { name: "Crew", ids: ["vex", "ash"], colour: "teal", outline: false },
    ]);
});

it("updates available card actions for mixed selections and resets only the draft", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    const group = initial.layout!.groups![0];
    group.hidden = true;
    group.pin = "bottom";
    render(<GangSheet initial={initial} />);
    await openManager(user);
    const menu = () => user.click(dialogButton("More card actions"));
    const action = (name: string) => screen.getByRole("menuitem", { name });
    const available = (name: string) =>
        action(name).getAttribute("aria-disabled") !== "true";
    const check = (name: string) =>
        user.click(screen.getByRole("checkbox", { name }));
    await check("Vex");
    await menu();
    expect(available("Unpin")).toBe(false);
    expect(available("Show selected")).toBe(false);
    expect(available("Hide selected")).toBe(true);
    expect(available("Default order")).toBe(false);
    await user.click(action("Unpin"));
    expect(screen.queryByRole("menuitem", { name: "Reset layout" })).toBeNull();
    await user.keyboard("{Escape}");
    await check("Crew");
    await menu();
    expect(available("Show selected")).toBe(true);
    expect(available("Hide selected")).toBe(true);
    expect(available("Unpin")).toBe(true);
    await user.click(action("Pin to bottom"));
    await menu();
    expect(available("Pin to bottom")).toBe(false);
    expect(available("Pin to top")).toBe(true);
    await user.click(action("Hide selected"));
    await menu();
    expect(available("Hide selected")).toBe(false);
    await user.click(action("Show selected"));
    await menu();
    expect(available("Show selected")).toBe(false);
    await user.keyboard("{Escape}");
    await user.click(dialogButton("Reset layout"));
    expect(screen.queryByRole("checkbox", { name: "Crew" })).toBeNull();
    expect(
        screen.getByRole("checkbox", { name: "Vex", checked: false }),
    ).toBeTruthy();
    expect(dialogButton("Reset layout").matches(":disabled")).toBe(true);
    await menu();
    await user.click(action("Group by profile"));
    await menu();
    expect(available("Group by profile")).toBe(false);
    expect(request).not.toHaveBeenCalled();
});

it("moves a dead pet under Dead/Destroyed", () => {
    const initial = oneCardGroup();
    initial.members.push(people("dead", "Dead", "pet", "Fang"));
    initial.layout!.roots.pet = "pet";
    render(<GangSheet initial={initial} />);
    expect(
        screen
            .getAllByRole("region")
            .map((row) => row.getAttribute("aria-label"))
            .filter((label) => label?.endsWith(" model card")),
    ).toEqual(["Vex model card", "Ash model card", "Fang model card"]);
    const heading = screen.getByRole("heading", { name: "Dead/Destroyed" });
    const fang = screen.getByRole("region", { name: "Fang model card" });
    expect(
        heading.compareDocumentPosition(fang) &
            Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
        screen
            .getByRole("region", { name: "Ash model card" })
            .compareDocumentPosition(heading) &
            Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
});

it("keeps a pet beside its owner on the roster and out of Manage cards", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.members.push(people("active", "", "pet", "Fang"));
    initial.layout!.roots.pet = "ash";
    render(<GangSheet initial={initial} />);
    const crew = within(screen.getByRole("region", { name: "Crew" }));
    expect(
        crew
            .getAllByRole("region")
            .map((row) => row.getAttribute("aria-label"))
            .filter((label) => label?.endsWith(" model card")),
    ).toEqual(["Ash model card", "Fang model card"]);
    await openManager(user);
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.queryByText(/Fang/)).toBeNull();
    expect(dialog.queryByRole("checkbox", { name: "Fang" })).toBeNull();
});

it("groups cards by profile name across subtypes and waits for Save", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    const [vex, ash] = initial.members;
    vex.card.profileName = "Huntress";
    ash.card.profileName = "Wyld Runner";
    vex.card.typeLine = "Fighter (Ganger)";
    ash.card.typeLine = "Fighter (Ganger)";
    const runner = people("active", "", "runner", "Wyld Runner");
    runner.card.profileName = "";
    runner.card.typeLine = "Fighter (Specialist)";
    initial.members.push(runner);
    initial.layout!.order.push("runner");
    initial.layout!.default.push("runner");
    initial.layout!.roots.runner = "runner";
    request
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(initial));
    render(<GangSheet initial={initial} />);
    await openManager(user);
    await user.click(dialogButton("More card actions"));
    await user.click(
        screen.getByRole("menuitem", { name: "Group by profile" }),
    );
    const confirm = dialogButton("Group by profile");
    await user.click(confirm);
    expect(request).not.toHaveBeenCalled();
    // Chrome submits the form if the clicked button becomes Save during the click.
    expect(dialogButton("Save")).not.toBe(confirm);
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
    expect(JSON.parse(payload(0).get("layout")!).groups).toMatchObject([
        { name: "Huntress", ids: ["vex"] },
        { name: "Wyld Runner", ids: ["ash", "runner"] },
    ]);
});

it("keeps roster layout and card width options when only one card is visible", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.layout!.masked = ["vex"];
    render(<GangSheet initial={initial} />);
    await user.click(button("Roster view"));
    expect(screen.getByRole("menuitemradio", { name: "Grid" })).toBeTruthy();
    await user.click(screen.getByRole("menuitemradio", { name: "Large" }));
    expect(
        document
            .querySelector(".n26-sheet-layout")
            ?.getAttribute("data-card-width"),
    ).toBe("large");
    await user.click(button("Roster view"));
    await user.click(screen.getByRole("menuitemradio", { name: "Small" }));
    expect(
        document
            .querySelector(".n26-sheet-layout")
            ?.getAttribute("data-card-width"),
    ).toBe("small");
});

it("moves checked panels with shared arrows without touching the fighter selection", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.campaign = withCampaign(counter(1)).campaign;
    request
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(initial));
    render(<GangSheet initial={initial} />);
    await openManager(user);
    const dialog = within(screen.getByRole("dialog"));
    const up = dialogButton("Move panels up") as HTMLButtonElement;
    const down = dialogButton("Move panels down") as HTMLButtonElement;
    const check = (name: string) =>
        dialog.getByRole("checkbox", { name }) as HTMLInputElement;
    await user.click(check("Ash"));
    expect(up.disabled && down.disabled).toBe(true);
    await user.click(check("Actions"));
    await user.click(check("Campaign"));
    expect(down.disabled).toBe(true);
    await user.click(up);
    expect(up.disabled).toBe(true);
    expect(check("Ash").checked).toBe(true);
    await user.click(down);
    expect((dialogButton("Save") as HTMLButtonElement).disabled).toBe(true);
    await user.click(up);
    expect(request).not.toHaveBeenCalled();
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
    expect(JSON.parse(payload(0).get("layout")!)).toMatchObject({
        panels: ["actions", "campaign", "stash"],
        order: initial.layout!.order,
        groups: initial.layout!.groups,
    });
});

it("reorders visible gang panels without moving cards or an unavailable campaign", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.layout!.panels = ["stash", "campaign", "actions"];
    request
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(initial));
    render(<GangSheet initial={initial} />);
    await openManager(user);
    const dialog = within(screen.getByRole("dialog"));
    const handle = dialogButton("Move Actions");
    expect(
        dialog.getByRole("heading", { name: "Gang panels", level: 3 }),
    ).toBeTruthy();
    expect(dialog.queryByRole("button", { name: "Move Campaign" })).toBeNull();
    await user.click(dialog.getByRole("checkbox", { name: "Vex" }));
    const previous = HTMLElement.prototype.scrollIntoView;
    HTMLElement.prototype.scrollIntoView = vi.fn();
    try {
        handle.focus();
        await user.keyboard(" {ArrowUp}{Escape}");
        expect((dialogButton("Save") as HTMLButtonElement).disabled).toBe(true);
        await user.keyboard(" {ArrowUp} ");
    } finally {
        HTMLElement.prototype.scrollIntoView = previous;
    }
    expect(document.activeElement).toBe(handle);
    expect(
        dialog.getAllByRole("button", { name: /^Move (Actions|Stash)/ }),
    ).toEqual([handle, dialogButton("Move Stash")]);
    expect(request).not.toHaveBeenCalled();
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
    expect(JSON.parse(payload(0).get("layout")!)).toMatchObject({
        panels: ["actions", "campaign", "stash"],
        order: initial.layout!.order,
        groups: initial.layout!.groups,
    });
});

it("moves a single-card group to the first position with Home", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    render(<GangSheet initial={initial} />);
    await openManager(user);
    const handle = dialogButton("Move Crew");
    const previous = HTMLElement.prototype.scrollIntoView;
    HTMLElement.prototype.scrollIntoView = vi.fn();
    handle.focus();
    fireEvent.keyDown(handle, { key: " " });
    fireEvent.keyDown(handle, { key: "Home" });
    fireEvent.keyDown(handle, { key: " " });
    HTMLElement.prototype.scrollIntoView = previous;
    const list = within(screen.getByRole("dialog")).getAllByRole("checkbox");
    expect(list[1].getAttribute("aria-label")).toBe("Crew");
});

it("shows a group's colour on its label even without an outline", () => {
    render(<GangSheet initial={oneCardGroup()} />);
    expect(
        button("Edit Crew").querySelector("[style]")?.getAttribute("style"),
    ).toContain("--color-teal-500");
});

it("keeps arrangement available for a selection with a protected fighter", async () => {
    const user = userEvent.setup();
    const initial = sheet(
        people("active", ""),
        people("active", "", "ash", "Ash"),
    );
    initial.layout = {
        order: ["vex", "ash"],
        default: ["vex", "ash"],
        roots: { vex: "vex", ash: "ash" },
        custom: false,
        revision: "r",
        href: "/arrange/",
        previewHref: "/review/",
        refundable: ["vex"],
        protected: ["ash"],
    };
    render(<GangSheet initial={initial} />);
    await openManager(user);
    for (const name of ["Vex", "Ash"]) {
        await user.click(screen.getByRole("checkbox", { name }));
    }
    await user.click(dialogButton("More card actions"));
    expect(
        screen.getByRole("menuitem", { name: "Hide selected" }),
    ).toBeTruthy();
    expect(
        screen.queryByRole("menuitem", { name: "Refund selected" }),
    ).toBeNull();
    expect(
        screen.queryByRole("menuitem", { name: "Delete selected" }),
    ).toBeNull();
});

it.each([false, true])(
    "reviews staged removals and chosen equipment with interrupted save %s",
    async (interrupted) => {
        const user = userEvent.setup();
        const initial = sheet(
            people("active", ""),
            people("active", "", "ash", "Ash"),
        );
        initial.layout = {
            order: ["vex", "ash"],
            default: ["vex", "ash"],
            roots: { vex: "vex", ash: "ash" },
            custom: false,
            revision: "r",
            href: "/arrange/",
            previewHref: "/review/",
            refundable: ["vex", "ash"],
        };
        const row = {
            fixed: [],
            staying: [],
            purchase: "",
            retained: [],
            gear: [],
            returned: [0, 0],
            withStash: [0, 0],
        };
        const preview = {
            confirmation: "signed",
            rows: [
                {
                    ...row,
                    id: "vex",
                    kind: "refund",
                    models: ["Vex"],
                    leaving: ["Vex"],
                    gear: ["Lasgun"],
                    returned: [55, 0],
                    withStash: [40, 0],
                },
                {
                    ...row,
                    id: "ash",
                    kind: "delete",
                    models: ["Ash"],
                    leaving: ["Ash"],
                },
            ],
        };
        const after = {
            ...initial,
            members: [],
            layout: { ...initial.layout, order: [], default: [], roots: {} },
        };
        request.mockResolvedValueOnce(respond(preview));
        if (interrupted) request.mockRejectedValueOnce(new Error("Offline"));
        request
            .mockImplementationOnce(saved)
            .mockResolvedValueOnce(respond(after));
        const first = render(<GangSheet initial={initial} />);
        await openManager(user);
        async function stage(name: string, action: string) {
            await user.click(screen.getByRole("checkbox", { name }));
            await user.click(dialogButton("More card actions"));
            await user.click(
                screen.getByRole("menuitem", { name: action + " selected" }),
            );
        }
        expect(dialogButton("Reset layout").matches(":disabled")).toBe(true);
        await user.click(dialogButton("Hide Vex"));
        await stage("Vex", "Delete");
        await user.click(dialogButton("Undo Vex"));
        await stage("Vex", "Refund");
        await stage("Ash", "Delete");
        await user.click(dialogButton("Reset layout"));
        expect(request).not.toHaveBeenCalled();
        await user.click(dialogButton("Review changes"));
        await screen.findByText("Total refund");
        function checkReceipt(amount: string) {
            const total = screen
                .getByText("Total refund")
                .closest<HTMLElement>('[role="status"]')!;
            expect(within(total).getByText(amount)).toBeTruthy();
            expect(
                within(screen.getByText("Refund Vex").parentElement!).getByText(
                    amount,
                ),
            ).toBeTruthy();
            expect(
                within(screen.getByText("Delete Ash").parentElement!).getByText(
                    "No refund",
                ),
            ).toBeTruthy();
        }
        checkReceipt("55¢");
        expect(request).toHaveBeenCalledTimes(1);
        expect(request.mock.calls[0][0]).toBe("/review/?refund=vex&delete=ash");
        await user.click(
            screen.getByRole("checkbox", { name: "Move Lasgun to the stash" }),
        );
        checkReceipt("40¢");
        await user.click(dialogButton("Refund and delete"));
        if (interrupted) {
            await screen.findByRole("button", { name: "Retry save" });
            first.unmount();
            history.replaceState({}, "", here);
            render(<GangSheet initial={after} />);
            expect(screen.getByText("Refund Vex")).toBeTruthy();
            expect(screen.getByText("Delete Ash")).toBeTruthy();
            checkReceipt("40¢");
            const keep = screen.getByRole("checkbox", {
                name: "Move Lasgun to the stash",
                checked: true,
            });
            expect(keep.matches(":disabled")).toBe(true);
            await user.click(dialogButton("Retry save"));
            expect(payload(2).toString()).toBe(payload(1).toString());
        }
        await waitFor(() =>
            expect(request).toHaveBeenCalledTimes(interrupted ? 4 : 3),
        );
        expect(Object.fromEntries(payload(1))).toMatchObject({
            refund: "vex",
            delete: "ash",
            stash: "vex",
            confirmation: "signed",
            revision: "r",
        });
        await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
        expect(screen.getByText("No models yet")).toBeTruthy();
    },
);

it("keeps the active manager address and draft when going back", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    history.replaceState({}, "", here + "?back=/campaign/");
    render(<GangSheet initial={initial} />);
    await openManager(user);
    const address = location.href;
    await user.click(dialogButton("Hide Vex"));
    act(() => {
        history.replaceState({}, "", here);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(location.href).toBe(address);
    await user.click(dialogButton("Keep editing"));
    expect(dialogButton("Show Vex")).toBeTruthy();
    expect(request).not.toHaveBeenCalled();
});

it("uses Escape to close the card menu before its dialog", async () => {
    const user = userEvent.setup();
    const initial = sheet();
    initial.layout = {
        order: ["vex"],
        default: ["vex"],
        roots: { vex: "vex" },
        custom: false,
        revision: "r",
        href: "/arrange/",
    };
    render(<GangSheet initial={initial} />);
    await openManager(user);
    await user.click(dialogButton("More card actions"));
    expect(fireEvent.keyDown(document.activeElement!, { key: "Escape" })).toBe(
        false,
    );
    expect(screen.queryByRole("menu")).toBeNull();
    expect(dialogButton("More card actions")).toBe(document.activeElement);
});

it("keeps hidden models available to the manager and opens a group from its label", async () => {
    const user = userEvent.setup();
    const initial = sheet(
        people("active", ""),
        people("active", "", "ash", "Ash"),
    );
    initial.layout = {
        order: ["vex", "ash"],
        default: ["vex", "ash"],
        roots: { vex: "vex", ash: "ash" },
        custom: true,
        revision: "r",
        href: "/arrange/",
        groups: [
            {
                ids: ["vex", "ash"],
                name: "Scouts",
                colour: "teal",
                outline: true,
                hidden: false,
                pin: "",
            },
        ],
        hidden: ["ash"],
        masked: ["ash"],
    };
    render(<GangSheet initial={initial} />);
    expect(screen.queryByRole("region", { name: "Ash model card" })).toBeNull();
    await user.click(button("Edit Scouts"));
    expect(screen.getByDisplayValue("Scouts")).toBeTruthy();
    await user.click(dialogButton("Done"));
    await user.click(dialogButton("Show Ash"));
    await user.click(dialogButton("Cancel"));
    await user.click(dialogButton("Discard"));
    expect(request).not.toHaveBeenCalled();
    expect(location.search).toBe("");
});

it("copies the gang link without carrying over the selected model or closing its Lore", async () => {
    const user = userEvent.setup();
    history.replaceState({}, "", here + "?back=/edit/#vex");
    render(<GangSheet initial={sheet()} />);
    await user.click(member("Vex").getByRole("tab", { name: "Lore" }));
    await user.click(link("Share"));

    expect(await navigator.clipboard.readText()).toBe(location.origin + here);
    expect(
        member("Vex").getByRole("tabpanel", { name: "Lore" }).textContent,
    ).toContain("Born in the Reach");
});

it("links the gang owner to the alliance workflow from its tab", async () => {
    const initial = sheet();
    initial.alliance = {
        title: "Alliance",
        description: "Choose an ally and review its terms.",
        action: "Form an alliance",
        href: here + "alliances/",
        benefits: [],
        drawbacks: [],
    };
    render(<GangSheet initial={initial} />);
    await userEvent.click(gangTab("Alliance"));
    expect(location.hash).toBe("#alliance");
    expect(link("Form an alliance").getAttribute("href")).toBe(
        here + "alliances/",
    );
    expect(screen.queryByText("Alliance rules")).toBeNull();
});

it("keeps the alliance terms visible to visitors without management controls", async () => {
    const initial = sheet();
    initial.alliance = {
        title: "Harbour guild",
        description: "Alliance · 250¢",
        action: "",
        href: "",
        benefits: [{ title: "Escort", timing: "", summary: "Add two guards." }],
        drawbacks: [
            { title: "Levy", timing: "Post-battle", summary: "Pay the levy." },
        ],
    };
    render(<GangSheet initial={initial} />);
    await userEvent.click(gangTab("Alliance"));
    const panel = within(screen.getByRole("region", { name: "Alliance" }));
    expect(panel.queryByRole("link")).toBeNull();
    const toggle = panel.getByText("Alliance rules").closest("summary")!;
    expect(toggle.classList.contains("text-sm")).toBe(true);
    await userEvent.click(toggle);
    expect(toggle.closest("details")?.open).toBe(true);
    expect(panel.getByText("Add two guards.").closest(".text-xs")).toBeTruthy();
    expect(panel.getByText("Post-battle")).toBeTruthy();
    expect(panel.getByText("Pay the levy.")).toBeTruthy();
});

it("keeps departed models together under a separate heading with read-only cards", () => {
    function departed(id: string, name: string) {
        const former = people("left", "Left gang", id, name);
        former.card.stored.statusHref = "";
        former.card.stored.modelCardsHref = "";
        former.editHref = "";
        former.equipHref = "";
        return former;
    }
    render(
        <GangSheet
            initial={sheet(
                people("active", ""),
                people("dead", "Dead", "ash", "Ash"),
                departed("vale", "Vale"),
                departed("silk", "Silk"),
            )}
        />,
    );
    const roster = screen.getByRole("region", { name: "Roster" });
    const dead = within(roster).getByRole("heading", {
        name: "Dead/Destroyed",
    });
    const left = within(roster).getByRole("heading", { name: "Left gang" });
    expect(
        dead.compareDocumentPosition(left) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    for (const name of ["Vale", "Silk"]) {
        const card = member(name);
        expect(card.getByText("Left gang")).toBeTruthy();
        expect(card.queryByRole("link")).toBeNull();
        expect(card.getByRole("tab", { name: "Lore" })).toBeTruthy();
    }
});

it("keeps the selected panel when a model moves to the dead group", async () => {
    const user = userEvent.setup();
    const next = sheet(
        people("active", "", "ash", "Ash"),
        people("dead", "Dead"),
    );
    request
        .mockResolvedValueOnce(respond(mark))
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(next));
    render(
        <GangSheet
            initial={sheet(
                people("active", ""),
                people("active", "", "ash", "Ash"),
            )}
        />,
    );
    await user.click(member("Vex").getByRole("tab", { name: "Lore" }));
    await user.click(member("Vex").getByRole("link", { name: "Active" }));
    const dialog = within(await screen.findByRole("dialog"));
    expect(location.search).toBe("?status=vex");
    expect(dialog.queryByRole("radio", { name: /Stays with/ })).toBeNull();
    await user.click(dialog.getByRole("radio", { name: "Dead" }));
    await user.click(dialog.getByRole("radio", { name: /Stays with/ }));
    await user.click(dialogButton("Save"));
    await screen.findByRole("heading", { name: "Dead/Destroyed" });
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        statusUrl,
        "/mark/",
        next.readHref,
    ]);
    expect(Object.fromEntries(payload(1))).toMatchObject({
        status: "dead",
        sheet: "ash",
        kit: "",
        revision: "reviewed",
        csrfmiddlewaretoken: "fresh-token",
    });
    expect(
        member("Vex").getByRole("tabpanel", { name: "Lore" }).textContent,
    ).toContain("Born in the Reach");
    expect(member("Vex").getByRole("link", { name: "Dead" })).toBe(
        document.activeElement,
    );
    expect(location.search).toBe("");
    expect(toast).toHaveBeenCalledTimes(1);
});

it("keeps the payee after a rejected amount and refreshes credits in place", async () => {
    const user = userEvent.setup();
    const next = sheet(people("recovery", "In Recovery"));
    next.credits = 80;
    request
        .mockResolvedValueOnce(respond(ransom))
        .mockResolvedValueOnce(
            respond({ error: "Choose the ransom.", field: "credits" }, 422),
        )
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(next));
    render(<GangSheet initial={sheet(people("ransomed", "Ransomed"))} />);
    await user.click(link("Ransomed"));
    await user.click(await screen.findByRole("radio", { name: "Hounds" }));
    await user.click(dialogButton("Pay"));
    expect(
        await screen.findByText("Please fix 1 issue in the form."),
    ).toBeTruthy();
    expect(screen.getByText("Choose the ransom.")).toBeTruthy();
    expect(
        (screen.getByRole("radio", { name: "Hounds" }) as HTMLInputElement)
            .checked,
    ).toBe(true);
    await user.click(screen.getByRole("radio", { name: "20¢" }));
    expect(screen.queryByText("Choose the ransom.")).toBeNull();
    await user.click(dialogButton("Pay"));
    expect(await screen.findByText("80¢")).toBeTruthy();
    expect(Object.fromEntries(payload(2))).toMatchObject({
        outcome: "paid",
        credits: "20",
        to: "rival",
        sheet: "ash",
        revision: "price",
    });
    expect(link("In Recovery")).toBeTruthy();
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        ransomUrl,
        "/pay/",
        "/pay/",
        next.readHref,
    ]);
});

it("confirms the affected models and refreshes all their cards once", async () => {
    const user = userEvent.setup();
    const next = sheet(
        people("active", ""),
        people("active", "", "ash", "Ash"),
    );
    request.mockImplementationOnce(saved).mockResolvedValueOnce(respond(next));
    render(<GangSheet initial={recovery()} />);
    await user.click(gangTab("Actions"));
    await user.click(button("Clean House"));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText("Vex")).toBeTruthy();
    expect(dialog.getByText("Ash")).toBeTruthy();
    const go = dialogButton("Clean House");
    await user.dblClick(go);
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await user.click(gangTab("Roster"));
    await waitFor(() =>
        expect(screen.getAllByRole("link", { name: "Active" })).toHaveLength(2),
    );
    expect(screen.queryByText("Clean House")).toBeNull();
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        "/clean/",
        next.readHref,
    ]);
    expect(payload(0).get("revision")).toBe("before");
    expect(toast).toHaveBeenCalledTimes(1);
});

it("explains when a model can spend their own Trade Points", async () => {
    const user = userEvent.setup();
    const vex = people("active", "");
    Object.assign(vex.card.stored!, {
        foundingBudget: 5,
        tradePointsLeft: 2,
        personalAction: "Spend founding TP",
    });
    render(<GangSheet initial={sheet(vex)} />);
    await user.hover(button("2 TP"));
    expect(
        await screen.findByText(
            "This model can spend these Trade Points at the Trading Post while the Spend founding TP action is open.",
        ),
    ).toBeTruthy();
});

it("reviews the remaining credits and removes the saved budget prompt", async () => {
    const user = userEvent.setup();
    const next = { ...sheet(), credits: 365 };
    request.mockImplementationOnce(saved).mockResolvedValueOnce(respond(next));
    render(<GangSheet initial={withBudget()} />);
    await user.click(button("Use campaign budget — 400¢"));
    expect(screen.getByText("Available credits 365¢")).toBeTruthy();
    await user.click(dialogButton("Use campaign budget"));
    expect(await screen.findByText("365¢")).toBeTruthy();
    expect(screen.queryByText("Unlimited credits")).toBeNull();
    expect(payload(0).get("revision")).toBe("old-budget");
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        "/budget/",
        next.readHref,
    ]);
});

it("dismisses only the reviewed notice after the session confirms it", async () => {
    const user = userEvent.setup();
    request
        .mockRejectedValueOnce(new Error("Offline"))
        .mockResolvedValueOnce(respond({ message: "Dismissed." }));
    render(<GangSheet initial={withBudget()} />);
    await user.click(button("Dismiss budget notice"));
    expect(await screen.findByText(/The save may have completed/)).toBeTruthy();
    expect(screen.getByText("Unlimited credits")).toBeTruthy();
    await user.click(button("Dismiss budget notice"));
    await waitFor(() =>
        expect(screen.queryByText("Unlimited credits")).toBeNull(),
    );
    expect(payload(1).get("notice_signature")).toBe("budget-v1");
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        "/hide/",
        "/hide/",
    ]);
});

it("reviews current allowances before starting and completing founding", async () => {
    const user = userEvent.setup();
    const start = sheet(),
        open = sheet(),
        done = sheet();
    start.activities!.startFounding = "/founding/";
    open.activities!.founding = {
        title: "Spend founding TP",
        action: "",
        about: "Use your Trade Points.",
        help: "Unspent Trade Points become unavailable.",
        button_label: "Complete",
        activity_id: "first",
    };
    open.foundingBlocksVisit = true;
    const allowances = [{ name: "Vex", remaining: 4 }];
    request
        .mockResolvedValueOnce(
            respond({
                act: "start",
                activity: "",
                revision: "offer",
                allowances,
            }),
        )
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(open))
        .mockResolvedValueOnce(
            respond({
                act: "finish",
                activity: "first",
                revision: "active",
                allowances,
            }),
        )
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(done));
    render(<GangSheet initial={start} />);
    await user.click(gangTab("Actions"));
    await user.click(button("Spend founding TP"));
    expect(await screen.findByText("Vex · 4 TP left")).toBeTruthy();
    await user.click(dialogButton("Start action"));
    await screen.findByRole("button", { name: "Complete" });
    expect(
        screen.queryByRole("link", { name: "Spend founding TP" }),
    ).toBeNull();
    expect(gangTab("Actions").getAttribute("aria-selected")).toBe("true");
    await user.click(gangTab("Stash"));
    expect(
        (button("Set up Trading Post visit →") as HTMLButtonElement).disabled,
    ).toBe(true);
    expect(screen.queryByText("Use your Trade Points.")).toBeNull();
    await user.click(gangTab("Actions"));
    const help = button("About Spend founding TP");
    await user.click(help);
    const panel = within(
        screen.getByRole("dialog", { name: "About Spend founding TP" }),
    );
    expect(panel.getByText("Use your Trade Points.")).toBeTruthy();
    expect(
        panel.getByText("Unspent Trade Points become unavailable."),
    ).toBeTruthy();
    await user.keyboard("{Escape}");
    expect(document.activeElement).toBe(help);
    await user.click(button("Complete"));
    await screen.findByRole("dialog");
    await user.click(dialogButton("Complete action"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await user.click(gangTab("Stash"));
    await screen.findByRole("link", { name: "Set up Trading Post visit →" });
    expect(Object.fromEntries(payload(1))).toMatchObject({
        act: "start",
        source: "sheet",
        revision: "offer",
    });
    expect(Object.fromEntries(payload(4))).toMatchObject({
        act: "finish",
        activity: "first",
        source: "sheet",
        revision: "active",
    });
    expect(payload(1).get("request_key")).not.toBe(
        payload(4).get("request_key"),
    );
});

it("edits a campaign label in its panel and keeps the selected fighter tab", async () => {
    const user = userEvent.setup();
    const choice: SheetChoice = {
        kind: "choice",
        value: "",
        holding: "",
        dismissed: false,
        control: {
            key: "side",
            label: "Allegiance",
            href: "/choose/?dialog=campaign",
            dismissHref: "",
            restoreHref: "",
            back: here,
            resolved: false,
            full: false,
            several: false,
            followsStatus: false,
        },
    };
    const page = {
        title: "Allegiance",
        gangName: name,
        back: here + "#campaign",
        requestKey: "abc",
        csrfToken: "new",
        revision: "label",
        action: "/label/",
        commandHref: "/save-label/",
        recoveryKey: "owner:side",
        offer: {
            takesSeveral: false,
            groups: [
                {
                    options: [
                        {
                            key: "guild",
                            name: "Guild",
                            current: false,
                            control: "choose",
                            remark: "",
                            summary: "",
                        },
                    ],
                },
            ],
        },
    };
    request
        .mockResolvedValueOnce(respond(page))
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(
            respond(withCampaign({ ...choice, value: "Guild" })),
        );
    render(<GangSheet initial={withCampaign(choice)} />);
    await user.click(screen.getByRole("tab", { name: "Lore" }));
    await user.click(gangTab("Campaign"));
    expect(link("Edit Allegiance").classList.contains("bg-current/8")).toBe(
        true,
    );
    await user.click(link("Edit Allegiance"));
    await user.click(await screen.findByRole("radio", { name: "Guild" }));
    expect(location.search).toBe("?label=side");
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByText("Guild")).toBeTruthy();
    expect(screen.getByText("Born in the Reach")).toBeTruthy();
    expect(location.search).toBe("");
    expect(payload(1).get("thing")).toBe("guild");
    expect(request.mock.calls[0][0]).toBe(
        "/choose/?dialog=campaign&display=sheet",
    );
    expect(link("Edit Allegiance")).toBe(document.activeElement);
});

it("dismisses a choice on the card without submitting a native form", async () => {
    const user = userEvent.setup();
    const before = sheet();
    before.members[0].card.details = card.details.filter(
        (row) => row.key === "skill",
    );
    request
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(sheet()));
    render(<GangSheet initial={before} />);
    await user.click(button("Dismiss Skills"));
    await waitFor(() =>
        expect(
            screen.queryByRole("button", { name: "Dismiss Skills" }),
        ).toBeNull(),
    );
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        "/dismiss/",
        before.readHref,
    ]);
    expect(payload(0).get("source")).toBe("sheet");
});

it("adjusts the campaign counter from its current reading", async () => {
    const user = userEvent.setup();
    const data = {
        value: 2,
        recorded: 2,
        change: "",
        errors: [],
        maximum: 1000,
        minimum: 0,
        isIncome: false,
        page: {
            requestKey: "adjust",
            action: "/counter/",
            title: "Edit Reputation",
            back: here,
            cancelUrl: here,
            csrfToken: "adjust",
            submitLabel: "Save",
            recoveryKey: "rep",
            breadcrumbs: [],
        },
    };
    request
        .mockResolvedValueOnce(respond(data))
        .mockResolvedValueOnce(
            respond({
                value: 5,
                recorded: 5,
                notice: message,
                requestKey: "adjust",
            }),
        )
        .mockResolvedValueOnce(respond(withCampaign(counter(5))));
    render(<GangSheet initial={withCampaign(counter(2))} />);
    await user.click(gangTab("Campaign"));
    await user.click(link("Edit Reputation"));
    const dialog = await screen.findByRole("dialog");
    const input = dialog.querySelector<HTMLInputElement>("input[name=change]")!;
    fireEvent.change(input, { target: { value: "3" } });
    await user.click(dialogButton("Save"));
    await waitFor(() =>
        expect(
            document.querySelector("[data-counter-value]")?.textContent,
        ).toBe("5"),
    );
    expect(Object.fromEntries(payload(1))).toMatchObject({
        change: "3",
        baseline: "2:2",
        adjust: "1",
        back: here,
    });
    expect(payload(1).has("table")).toBe(false);
    expect(toast).toHaveBeenCalledTimes(1);
});

it("serialises rapid counter steps and reads the sheet once", async () => {
    const user = userEvent.setup();
    let accept!: () => void;
    const before = withCampaign(counter(2));
    let recorded = 2;
    request.mockImplementation(async (url, options) => {
        if (url === before.readHref)
            return respond(withCampaign(counter(recorded)));
        if (recorded === 2)
            await new Promise<void>((resolve) => {
                accept = resolve;
            });
        const body = options?.body as URLSearchParams;
        recorded += Number(body.get("change"));
        return respond({
            requestKey: body.get("request_key"),
            notice: message,
            value: recorded,
            recorded,
        });
    });
    render(<GangSheet initial={before} />);
    await user.click(gangTab("Campaign"));
    await user.dblClick(button("Add one to Reputation"));
    await user.click(button("Take one off Reputation"));
    expect(request).toHaveBeenCalledTimes(1);
    expect(
        screen.getByRole("status", { name: "Saving 3 changes to Reputation" }),
    ).toBeTruthy();
    await act(async () => accept());
    await waitFor(() =>
        expect(
            document.querySelector("[data-counter-value]")?.textContent,
        ).toBe("3"),
    );
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        "/counter/",
        "/counter/",
        "/counter/",
        before.readHref,
    ]);
    expect([0, 1, 2].map((i) => payload(i).get("baseline"))).toEqual([
        "2:2",
        "3:3",
        "4:4",
    ]);
    expect(
        new Set([0, 1, 2].map((i) => payload(i).get("request_key"))).size,
    ).toBe(3);
    expect(toast).toHaveBeenCalledTimes(1);
});

it("after a lost reply resends the exact reviewed model and key with fresh credentials", async () => {
    const user = userEvent.setup();
    const first = { ...sheet(), confirmation: { ...mark, cancelUrl: here } };
    history.replaceState({}, "", statusUrl);
    request
        .mockRejectedValueOnce(new Error("Offline"))
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(sheet(people("dead", "Dead"))));
    const initial = render(<GangSheet initial={first} />);
    await user.click(screen.getByRole("radio", { name: "Dead" }));
    await user.click(dialogButton("Save"));
    await screen.findByRole("button", { name: "Retry save" });
    const prior = Object.fromEntries(payload(0));
    const stored = sessionStorage.getItem("n26:gang-sheet:owner:ash")!;
    expect(stored).not.toContain("fresh-token");
    initial.unmount();
    history.replaceState({}, "", here);
    render(<GangSheet initial={{ ...sheet(), csrfToken: "rotated" }} />);
    const radio = screen.getByRole("radio", {
        name: "Dead",
    }) as HTMLInputElement;
    expect(radio.checked).toBe(true);
    expect(radio.disabled).toBe(true);
    expect((dialogButton("Cancel") as HTMLButtonElement).disabled).toBe(true);
    await user.click(dialogButton("Retry save"));
    await screen.findByRole("heading", { name: "Dead/Destroyed" });
    expect(Object.fromEntries(payload(1))).toEqual({
        ...prior,
        csrfmiddlewaretoken: "rotated",
    });
    expect(request.mock.calls[1][0]).toBe("/mark/");
    expect(sessionStorage.getItem("n26:gang-sheet:owner:ash")).toBeNull();
});
it("leaves the sheet usable when the bookmarked ransom has already been settled", async () => {
    const user = userEvent.setup();
    history.replaceState({}, "", ransomUrl);
    render(
        <GangSheet
            initial={{
                ...recovery(),
                confirmation: {
                    ...ransom,
                    cancelUrl: here,
                    data: { ...ransom.data, recoveryOnly: true },
                },
            }}
        />,
    );
    expect(screen.queryByRole("dialog")).toBeNull();
    await user.click(gangTab("Actions"));
    await user.click(button("Clean House"));
    expect(
        await screen.findByRole("dialog", { name: "Clean House?" }),
    ).toBeTruthy();
    expect(location.search).toBe("?sheet=clean");
    expect(request).not.toHaveBeenCalled();
});

it("keeps the original interrupted standalone confirmation during the rollout", async () => {
    const user = userEvent.setup();
    history.replaceState({}, "", ransomUrl);
    sessionStorage.setItem(
        "n26:status-command:/pay/",
        "request_key=original&credits=20&to=rival&outcome=paid",
    );
    request.mockRejectedValueOnce(new Error("Offline"));
    render(
        <GangSheet
            initial={{
                ...sheet(),
                confirmation: {
                    ...ransom,
                    cancelUrl: here,
                    data: { ...ransom.data, recoveryOnly: true },
                },
            }}
        />,
    );
    await user.click(dialogButton("Retry save"));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
    expect(Object.fromEntries(payload(0))).toEqual({
        request_key: "original",
        credits: "20",
        to: "rival",
        outcome: "paid",
        csrfmiddlewaretoken: "fresh-token",
    });
});

it("does not reuse an unreadable interrupted confirmation for another command", async () => {
    const user = userEvent.setup();
    const key = "n26:gang-sheet:owner:ash";
    sessionStorage.setItem(
        key,
        "request_key=broken&__workflow_labels=status%3Dcorrupt",
    );
    request
        .mockResolvedValueOnce(respond(recovery()))
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(respond(sheet()));
    render(<GangSheet initial={recovery()} />);
    expect(screen.getByText(/could not be read/)).toBeTruthy();
    await user.click(dialogButton("Clear and review"));
    await waitFor(() => expect(sessionStorage.getItem(key)).toBeNull());
    await user.click(gangTab("Actions"));
    await user.click(button("Clean House"));
    await user.click(dialogButton("Clean House"));
    await user.click(gangTab("Roster"));
    await screen.findByRole("link", { name: "Active" });
    expect(payload(1).get("request_key")).not.toBe("broken");
    expect(request.mock.calls.map((call) => call[0])).toEqual([
        here + "sheet/",
        "/clean/",
        here + "sheet/",
    ]);
});

it("offers only a custom budget when the gang exceeds the limit, even with a saved link", async () => {
    const before = withBudget();
    before.budget = { ...before.budget!, useHref: "", remaining: -20 };
    history.replaceState({}, "", here + "?sheet=budget");
    render(<GangSheet initial={before} />);
    await screen.findByText(/This action has changed/);
    expect(
        screen.queryByRole("button", { name: /Use campaign budget/ }),
    ).toBeNull();
    expect(link("Use a custom budget").getAttribute("href")).toBe("/custom/");
    expect(request).not.toHaveBeenCalled();
});

it.each([
    ["a different person", { ...sheet(), viewer: "someone-else" }],
    ["a missing command", { ...sheet(), commands: null }],
    [
        "an unexpected action",
        { ...sheet(), commands: { ...sheet().commands, clean: "/different/" } },
    ],
    ["a damaged model", { ...sheet(), members: [{ card: null }] }],
    [
        "a broken campaign row",
        {
            ...withCampaign(counter(3)),
            campaign: {
                ...withCampaign(counter(3)).campaign,
                rows: [{ label: "Reputation", parts: [null] }],
            },
        },
    ],
    [
        "a damaged menu",
        {
            ...sheet(),
            menu: {
                items: [{ label: "Delete", href: "https://invalid.example/" }],
            },
        },
    ],
])(
    "retries only the read if a saved change returns a roster with %s",
    async (_case, broken) => {
        const user = userEvent.setup();
        request
            .mockImplementationOnce(saved)
            .mockResolvedValueOnce(respond(broken))
            .mockResolvedValueOnce(respond(sheet()));
        render(<GangSheet initial={recovery()} />);
        await user.click(gangTab("Actions"));
        await user.click(button("Clean House"));
        await user.click(dialogButton("Clean House"));
        await screen.findByRole("button", { name: "Retry loading" });
        expect(screen.getByText("Saved. Roster unavailable")).toBeTruthy();
        await user.click(dialogButton("Retry loading"));
        await user.click(gangTab("Roster"));
        await screen.findByRole("link", { name: "Active" });
        expect(request.mock.calls.map(([url]) => url)).toEqual([
            "/clean/",
            here + "sheet/",
            here + "sheet/",
        ]);
        expect(toast).toHaveBeenCalledTimes(1);
    },
);
it("requires a fresh review after another player changes the campaign budget", async () => {
    const user = userEvent.setup();
    request
        .mockResolvedValueOnce(
            respond(
                { code: "sheet_changed", error: "Review the current budget." },
                409,
            ),
        )
        .mockResolvedValueOnce(respond(sheet()));
    render(<GangSheet initial={withBudget()} />);
    await user.click(button("Use campaign budget — 400¢"));
    await user.click(dialogButton("Use campaign budget"));
    expect(await screen.findByText("Review the current budget.")).toBeTruthy();
    await user.click(dialogButton("Review roster"));
    await waitFor(() =>
        expect(screen.queryByText("Unlimited credits")).toBeNull(),
    );
    expect(request.mock.calls.map(([url]) => url)).toEqual([
        "/budget/",
        here + "sheet/",
    ]);
    expect(toast).not.toHaveBeenCalled();
});
it("reloads a restored owner sheet after browser back navigation", () => {
    const onReload = vi.fn();
    render(<GangSheet initial={sheet()} onReload={onReload} />);
    fireEvent(
        window,
        new PageTransitionEvent("pageshow", { persisted: false }),
    );
    expect(onReload).not.toHaveBeenCalled();
    fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
    expect(onReload).toHaveBeenCalledTimes(1);
});
it("leaves a rejected command cancellable when the browser cannot retain its key", async () => {
    const user = userEvent.setup();
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
        throw new Error("Unavailable");
    });
    render(<GangSheet initial={recovery()} />);
    await user.click(gangTab("Actions"));
    await user.click(button("Clean House"));
    await user.click(dialogButton("Clean House"));
    await screen.findByText(/could not keep this save/);
    await user.click(dialogButton("Cancel"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(request).not.toHaveBeenCalled();
});

type Stash = NonNullable<Sheet["stashConfirmation"]>;
const itemHref = (kind: Stash["kind"]) => here + "?" + kind + "=boltgun";
const labels = {
    reassign: "Reassign",
    remove: "Delete",
    refund: "Refund",
    sell: "Sell",
};
function stocked(...ids: string[]): Sheet {
    return {
        ...sheet(),
        credits: 80,
        stashRating: 55,
        stash: [
            {
                kind: "Weapon",
                lines: (ids.length ? ids : ["Boltgun"]).map((text) => ({
                    id: text.toLowerCase(),
                    text,
                    explanation: "",
                    rating: 55,
                    menu: {
                        label: "Actions for " + text,
                        items: (
                            Object.keys(labels) as Array<Stash["kind"]>
                        ).map((kind) => ({
                            href: itemHref(kind).replace(
                                "boltgun",
                                text.toLowerCase(),
                            ),
                            label: labels[kind],
                            tone: "default",
                            separatorBefore: false,
                        })),
                    },
                })),
            },
        ],
    };
}
function confirmation(
    kind: Stash["kind"],
    overrides: Partial<Stash> = {},
): Stash {
    return {
        kind,
        assignment: "boltgun",
        title: labels[kind] + " Boltgun",
        lead: "Includes the fitted equipment.",
        submit: kind === "reassign" ? "Move" : labels[kind],
        revision: "reviewed-price",
        requestKey: "same-copy",
        attached: [],
        destination: kind === "reassign" ? "model" : "",
        sale: null,
        choices:
            kind === "reassign"
                ? [
                      { pk: "vex", label: "Vex", status: "", dead: false },
                      { pk: "red", label: "Red", status: "Dead", dead: true },
                  ]
                : [],
        ...overrides,
    };
}
function readStash(data: Stash) {
    return respond({ stashConfirmation: data, csrfToken: "confirm-token" });
}
function showStashPage(kind: Stash["kind"], overrides: Partial<Stash> = {}) {
    history.replaceState({}, "", itemHref(kind));
    return render(
        <GangSheet
            initial={{
                ...stocked(),
                stashConfirmation: confirmation(kind, overrides),
            }}
        />,
    );
}
async function pickStashAction(
    user: ReturnType<typeof userEvent.setup>,
    kind: Stash["kind"],
) {
    await user.click(gangTab("Stash"));
    await user.click(button("Actions for Boltgun"));
    await user.click(screen.getByRole("menuitem", { name: labels[kind] }));
    await screen.findByRole("dialog");
}
const savedStash = () =>
    respond({
        requestKey: "same-copy",
        message: "Saved equipment.",
        replay: false,
    });
const storage = "n26:gang-sheet:owner:ash";

it("moves an item in place and keeps the selected model tab", async () => {
    const user = userEvent.setup();
    const next = stocked("Stub gun");
    request
        .mockResolvedValueOnce(readStash(confirmation("reassign")))
        .mockResolvedValueOnce(
            respond(
                { errors: { miniature: ["Choose a model from the roster."] } },
                422,
            ),
        )
        .mockResolvedValueOnce(savedStash())
        .mockResolvedValueOnce(respond(next));
    render(<GangSheet initial={stocked("Boltgun", "Stub gun")} />);
    await user.click(member("Vex").getByRole("tab", { name: "Lore" }));
    await pickStashAction(user, "reassign");
    expect(location.search).toBe("?reassign=boltgun");
    expect(location.hash).toBe("#stash");
    const recipient = screen.getByRole("combobox", { name: "Model" });
    expect((recipient as HTMLSelectElement).value).toBe("");
    await user.click(dialogButton("Move"));
    await screen.findByText("Please fix 1 issue in the form.");
    expect(
        document.getElementById(recipient.getAttribute("aria-describedby")!)
            ?.textContent,
    ).toBe("Choose a model from the roster.");
    await user.selectOptions(recipient, "red");
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
    expect(screen.getByText(/does not count towards/)).toBeTruthy();
    await user.selectOptions(recipient, "vex");
    await user.click(dialogButton("Move"));
    await waitFor(() =>
        expect(
            screen.queryByRole("button", { name: "Actions for Boltgun" }),
        ).toBeNull(),
    );
    expect(request.mock.calls.map((c) => c[0])).toEqual([
        itemHref("reassign"),
        next.commands!.stash,
        next.commands!.stash,
        next.readHref,
    ]);
    expect(Object.fromEntries(payload(2))).toMatchObject({
        action: "reassign",
        assignment: "boltgun",
        revision: "reviewed-price",
        to: "model",
        miniature: "vex",
        csrfmiddlewaretoken: "confirm-token",
    });
    expect(document.activeElement).toBe(button("Actions for Stub gun"));
    expect(gangTab("Stash").getAttribute("aria-selected")).toBe("true");
    await user.click(gangTab("Roster"));
    expect(member("Vex").getByRole("tabpanel", { name: "Lore" })).toBeTruthy();
    expect(location.search).toBe("");
    expect(toast).toHaveBeenCalledTimes(1);
});

it("sells from the stash and keeps accessories without leaving the sheet", async () => {
    const user = userEvent.setup();
    const next = stocked("Infra-sight");
    request
        .mockResolvedValueOnce(savedStash())
        .mockResolvedValueOnce(respond(next));
    showStashPage("sell", {
        attached: ["Infra-sight"],
        sale: {
            keepable: "Infra-sight",
            keep_label: "Stash the accessory",
            sell_all_label: "Sell the accessory too",
            keep_detail: "28¢ for the gun alone.",
            sell_all_detail: "33¢ together.",
        },
    });
    const keep = screen.getByRole("radio", { name: /Stash the accessory/ });
    expect((keep as HTMLInputElement).checked).toBe(true);
    await user.click(dialogButton("Sell"));
    await screen.findByRole("button", { name: "Actions for Infra-sight" });
    expect(Object.fromEntries(payload(0))).toMatchObject({
        action: "sell",
        assignment: "boltgun",
        accessories: "stash",
    });
    expect(request.mock.calls[1][0]).toBe(next.readHref);
    expect(location.search).toBe("");
    expect(location.hash).toBe("#stash");
});

it("refunds a stashed weapon and refreshes the credits", async () => {
    const user = userEvent.setup();
    request
        .mockResolvedValueOnce(readStash(confirmation("refund")))
        .mockResolvedValueOnce(savedStash())
        .mockResolvedValueOnce(respond({ ...sheet(), credits: 135 }));
    render(<GangSheet initial={stocked()} />);
    await pickStashAction(user, "refund");
    await user.click(dialogButton("Refund"));
    const stash = within(screen.getByRole("region", { name: "Stash" }));
    expect(await stash.findByText("135¢")).toBeTruthy();
    expect(stash.getByText("Nothing in the stash yet.")).toBeTruthy();
    expect(payload(1).get("action")).toBe("refund");
    expect(sessionStorage.getItem(storage)).toBeNull();
});

it("deletes the last item and restores focus to the empty stash", async () => {
    const user = userEvent.setup();
    request
        .mockResolvedValueOnce(savedStash())
        .mockResolvedValueOnce(respond(sheet()));
    showStashPage("remove");
    await user.click(dialogButton("Delete"));
    await screen.findByText("Nothing in the stash yet.");
    expect(payload(0).get("action")).toBe("remove");
    expect(document.activeElement).toBe(
        screen.getByRole("region", { name: "Stash" }),
    );
    expect(location.search).toBe("");
});

it("recovers the exact selected weapon after the accessory has left the stash", async () => {
    const user = userEvent.setup();
    request
        .mockRejectedValueOnce(new Error("lost reply"))
        .mockResolvedValueOnce(
            respond({
                requestKey: "same-copy",
                message: "Fitted.",
                replay: true,
            }),
        )
        .mockResolvedValueOnce(respond({ ...sheet(), csrfToken: "updated" }));
    const loaded = showStashPage("reassign", {
        title: "Fit Sight",
        submit: "Fit",
        destination: "weapon",
        choices: [
            { pk: "rifle", label: "Lasgun (Vex)", status: "", dead: false },
        ],
    });
    await user.selectOptions(
        screen.getByRole("combobox", { name: "Weapon" }),
        "rifle",
    );
    await user.click(dialogButton("Fit"));
    await screen.findByRole("button", { name: "Retry save" });
    const first = Object.fromEntries(payload(0));
    expect(first).toMatchObject({
        action: "reassign",
        weapon: "rifle",
        to: "weapon",
    });
    expect(sessionStorage.getItem(storage)).not.toContain("sheet-token");
    loaded.unmount();
    render(<GangSheet initial={{ ...sheet(), csrfToken: "updated" }} />);
    const weapon = screen.getByRole("combobox", {
        name: "Weapon",
    }) as HTMLSelectElement;
    expect(weapon.value).toBe("rifle");
    expect(weapon.disabled).toBe(true);
    await user.click(dialogButton("Retry save"));
    await waitFor(() => expect(request).toHaveBeenCalledTimes(3));
    expect(Object.fromEntries(payload(1))).toEqual({
        ...first,
        csrfmiddlewaretoken: "updated",
    });
    expect(sessionStorage.getItem(storage)).toBeNull();
    expect(toast).toHaveBeenCalledTimes(1);
});

it("keeps an interrupted sale intact if retry needs sign-in", async () => {
    const user = userEvent.setup();
    request
        .mockRejectedValueOnce(new Error("Offline"))
        .mockResolvedValueOnce(respond({}, 401));
    showStashPage("sell");
    await user.click(dialogButton("Sell"));
    const retry = await screen.findByRole("button", { name: "Retry save" });
    const retained = sessionStorage.getItem(storage);
    expect(retained).toBeTruthy();
    await user.click(retry);
    await screen.findByText("Sign in again to save this change.");
    expect(sessionStorage.getItem(storage)).toEqual(retained);
    expect((dialogButton("Cancel") as HTMLButtonElement).disabled).toBe(true);
    expect(dialogButton("Sign in again")).toBeTruthy();
    expect(Object.fromEntries(payload(1))).toEqual(
        Object.fromEntries(payload(0)),
    );
});

it("resolves a stale stash review without applying a new price", async () => {
    const user = userEvent.setup();
    request
        .mockResolvedValueOnce(
            respond(
                { code: "sheet_changed", error: "This item has changed." },
                409,
            ),
        )
        .mockResolvedValueOnce(respond(sheet()));
    showStashPage("refund");
    await user.click(dialogButton("Refund"));
    await screen.findByText("This item has changed.");
    await user.click(dialogButton("Review roster"));
    await screen.findByText("Nothing in the stash yet.");
    expect(sessionStorage.getItem(storage)).toBeNull();
    expect(request.mock.calls.map(([href]) => href)).toEqual([
        sheet().commands!.stash,
        sheet().readHref,
    ]);
    expect(toast).not.toHaveBeenCalled();
});

it("retries only the sheet read after a confirmed sale", async () => {
    const user = userEvent.setup();
    request
        .mockResolvedValueOnce(savedStash())
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValueOnce(respond(sheet()));
    showStashPage("sell");
    await user.click(dialogButton("Sell"));
    await screen.findByText("Saved. Roster unavailable");
    await user.click(dialogButton("Retry loading"));
    await screen.findByText("Nothing in the stash yet.");
    expect(request.mock.calls.map(([href]) => href)).toEqual([
        sheet().commands!.stash,
        sheet().readHref,
        sheet().readHref,
    ]);
    expect(toast).toHaveBeenCalledTimes(1);
});

it("closes a move with no destinations without submitting", async () => {
    const user = userEvent.setup();
    showStashPage("reassign", {
        choices: [],
        submit: "",
        lead: "There is no model to move this equipment to.",
    });
    expect(screen.queryByRole("combobox")).toBeNull();
    await user.click(dialogButton("Close"));
    expect(location.search).toBe("");
    expect(request).not.toHaveBeenCalled();
});

it("refuses to present a different stash copy than the link named", async () => {
    const user = userEvent.setup();
    request.mockResolvedValueOnce(
        readStash(confirmation("sell", { assignment: "other" })),
    );
    render(<GangSheet initial={stocked()} />);
    await pickStashAction(user, "sell");
    expect(screen.getByText(/could not be loaded/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Sell" })).toBeNull();
    expect(request).toHaveBeenCalledTimes(1);
});

it("discards an earlier stash read when the owner opens a different item", async () => {
    const user = userEvent.setup();
    let finish: (data: Response) => void = () => {};
    const slow = new Promise<Response>((resolve) => {
        finish = resolve;
    });
    request
        .mockReturnValueOnce(slow)
        .mockResolvedValueOnce(
            readStash(confirmation("refund", { assignment: "stub" })),
        );
    render(<GangSheet initial={stocked("Boltgun", "Stub")} />);
    await user.click(gangTab("Stash"));
    await user.click(button("Actions for Boltgun"));
    await user.click(screen.getByRole("menuitem", { name: "Sell" }));
    expect(button("Actions for Boltgun").getAttribute("aria-busy")).toBe(
        "true",
    );
    await user.click(button("Actions for Stub"));
    await user.click(screen.getByRole("menuitem", { name: "Refund" }));
    await screen.findByRole("dialog");
    await act(async () => {
        finish(readStash(confirmation("sell")));
        await slow;
    });
    expect(location.search).toBe("?refund=stub");
    expect(dialogButton("Refund")).toBeTruthy();
    await user.click(dialogButton("Cancel"));
    expect(document.activeElement).toBe(button("Actions for Stub"));
});

it("offers recovery in Equip for an older interrupted stash command, even after the item left", async () => {
    const user = userEvent.setup();
    const old = "equip-stash:owner:ash";
    const draft = "request_key=prior&action=sell&assignment=boltgun";
    sessionStorage.setItem(old, draft);
    history.replaceState({}, "", itemHref("sell"));
    render(<GangSheet initial={sheet()} />);
    expect(dialogButton("Review in Equip")).toBeTruthy();
    await user.click(dialogButton("Cancel"));
    expect(sessionStorage.getItem(old)).toBe(draft);
    expect(location.search).toBe("");
    expect(request).not.toHaveBeenCalled();
});

it("answers a model choice and a follow-up question without losing the selected roster panel", async () => {
    const { card, picker, follow, href } = cardChoice(here, "owner:ash", here);
    function roster(rating: number) {
        const data = sheet(
            people("active", ""),
            people("active", "", "ash", "Ash"),
        );
        data.members[0].card = { ...card, rating };
        return data;
    }
    request.mockResolvedValueOnce(picker);
    for (const result of follow) request.mockResolvedValueOnce(result);
    request.mockResolvedValueOnce(respond(roster(55)));
    render(<GangSheet initial={roster(35)} />);
    await userEvent.click(member("Ash").getByRole("tab", { name: "Lore" }));
    await answerBoth();
    expect(document.activeElement?.getAttribute("href")).toBe(href);
    expect(location.pathname).toBe(here);
    expect(member("Vex").getByText("55¢")).toBeTruthy();
    expect(
        member("Ash")
            .getByRole("tab", { name: "Lore" })
            .getAttribute("aria-selected"),
    ).toBe("true");
    expect(payload(1).get("__choice_inline_return")).toBe(here);
    expect(payload(3).get("__choice_inline_return")).toBe(here);
    expect(request.mock.calls[4][0]).toBe(here + "sheet/");
});

it("links the name to Edit without wrapping the pet owner or status links", () => {
    const vex = people("active", "");
    vex.ownerHref = "#model-echo";
    vex.ownedBy = "Echo";
    render(<GangSheet initial={sheet(vex)} />);
    const roster = member("Vex");
    const edit = roster.getByRole("link", { name: "Edit Vex" });
    expect(edit.getAttribute("href")).toBe(vex.editHref);
    expect(edit.textContent).toBe("Vex");
    expect(edit.querySelector("a, button")).toBeNull();
    expect(
        roster
            .getByRole("link", { name: "Owned by Echo" })
            .getAttribute("href"),
    ).toBe(vex.ownerHref);
    expect(
        roster.getByRole("link", { name: "Active" }).getAttribute("href"),
    ).toBe(statusUrl);
});

it("leaves the fighter name as text without an edit destination", () => {
    const vex = people("active", "");
    vex.editHref = "";
    render(<GangSheet initial={sheet(vex)} />);
    expect(member("Vex").queryByRole("link", { name: "Edit Vex" })).toBeNull();
    expect(member("Vex").getByText("Vex").closest("a")).toBeNull();
});

it("keeps roster tools beside the selected panel without adding extra tabs", async () => {
    const user = userEvent.setup();
    const vex = people("active", "");
    vex.card.stored.imageHref = "/portrait.jpg";
    vex.card.stored.modelCardsHref = "/cards/";
    vex.menu = {
        label: "More actions for Vex",
        trigger: "inline-ellipsis",
        items: [
            {
                label: "Delete",
                href: "?delete=vex",
                tone: "danger",
                separatorBefore: false,
            },
        ],
    };
    render(<GangSheet initial={sheet(vex)} />);
    const roster = member("Vex");
    await user.click(roster.getByRole("tab", { name: "Lore" }));
    const list = roster.getByRole("tablist");
    expect(within(list).getAllByRole("tab")).toHaveLength(3);
    const row = within(list.parentElement!);
    expect(row.getByRole("link", { name: "Equip" }).getAttribute("href")).toBe(
        "/equip/",
    );
    expect(row.getByRole("link", { name: "Edit" }).getAttribute("href")).toBe(
        "/edit/",
    );
    expect(
        row.getByRole("link", { name: "Model cards" }).getAttribute("href"),
    ).toBe("/cards/");
    await user.click(
        row.getByRole("button", { name: "Show this model's picture" }),
    );
    expect(screen.getByRole("dialog", { name: "Model picture" })).toBeTruthy();
    await user.keyboard("{Escape}");
    await user.click(row.getByRole("button", { name: "More actions for Vex" }));
    expect(
        screen.getByRole("menuitem", { name: "Delete" }).getAttribute("href"),
    ).toBe("?delete=vex");
    await user.keyboard("{Escape}");
    expect(roster.getByRole("tabpanel", { name: "Lore" })).toBeTruthy();
});

it("manages destroyed cards without offering departures", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.members[1] = people("dead", "Destroyed", "ash", "Ash");
    initial.layout!.groups = [];
    initial.layout!.previewHref = "/preview/";
    const next = {
        ...initial,
        layout: { ...initial.layout!, order: ["ash", "vex"], masked: ["ash"] },
    };
    request.mockImplementationOnce(saved).mockResolvedValueOnce(respond(next));
    render(<GangSheet initial={initial} />);
    await openManager(user);
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText(/Destroyed/)).toBeTruthy();
    await user.click(dialog.getByRole("checkbox", { name: "Ash" }));
    await user.click(dialogButton("More card actions"));
    expect(screen.queryByText("Delete selected")).toBeNull();
    await user.keyboard("{Escape}");
    await user.click(dialogButton("Move up"));
    await user.click(dialogButton("Hide Ash"));
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(JSON.parse(payload(0).get("layout")!)).toMatchObject({
        order: ["ash", "vex"],
        hidden: ["ash"],
    });
    expect(screen.queryByRole("region", { name: "Ash model card" })).toBeNull();
    expect(screen.queryByText("Dead/Destroyed")).toBeNull();
});

it("previews the pinned casualty group on reset and saves it with visibility edits", async () => {
    const user = userEvent.setup();
    const initial = oneCardGroup();
    initial.members[1] = people("dead", "Destroyed", "ash", "Ash");
    const group = {
        ...initial.layout!.groups![0],
        casualties: true as const,
        name: "Dead/Destroyed",
        pin: "bottom" as const,
    };
    initial.layout!.defaultGroups = [group];
    initial.layout!.deadStart = "";
    const next = {
        ...initial,
        layout: {
            ...initial.layout!,
            groups: [{ ...group, hidden: true }],
            masked: ["ash"],
        },
    };
    request.mockImplementationOnce(saved).mockResolvedValueOnce(respond(next));
    render(<GangSheet initial={initial} />);
    await openManager(user);
    await user.click(dialogButton("Reset layout"));
    await user.click(dialogButton("Hide Dead/Destroyed"));
    await user.click(dialogButton("Save"));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(JSON.parse(payload(0).get("layout")!).reset).toBe(true);
    expect(JSON.parse(payload(0).get("layout")!).groups).toEqual(
        next.layout.groups,
    );
    expect(screen.queryByRole("region", { name: "Ash model card" })).toBeNull();
    await openManager(user);
    await user.click(dialogButton("Show Dead/Destroyed"));
    expect(dialogButton("Hide Dead/Destroyed")).toBeTruthy();
});

const renameUrl = here + "?rename=vex";
const renameDialog = {
    name: "Vex",
    value: "Vex",
    errors: [] as string[],
    actionUrl: "/fighters/vex/rename/",
    review: "reviewed-name",
    cancelUrl: here,
    csrfToken: "rename-token",
};

it("opens the rename dialog from the sheet URL and saves the new name in place", async () => {
    const user = userEvent.setup();
    history.replaceState({}, "", renameUrl);
    request
        .mockImplementationOnce(async (_url, options) => {
            const body = options?.body as URLSearchParams;
            return respond({
                outcome: "completed",
                requestKey: body.get("request_key"),
                revision: "named",
                messages: [{ text: "Renamed Vex to Karn.", tone: "success" }],
            });
        })
        .mockResolvedValueOnce(
            respond(sheet(people("active", "", "vex", "Karn"))),
        );
    render(
        <GangSheet
            initial={{
                ...sheet(),
                renameDialog,
            }}
        />,
    );
    const dialog = await screen.findByRole("dialog", { name: "Rename Vex" });
    const input = within(dialog).getByRole("textbox", { name: "Name" });
    expect((input as HTMLInputElement).value).toBe("Vex");
    await user.clear(input);
    await user.type(input, "Karn");
    await user.click(dialogButton("Rename"));
    await waitFor(() =>
        expect(
            screen.getByRole("region", { name: "Karn model card" }),
        ).toBeTruthy(),
    );
    expect(request.mock.calls[0][0]).toBe(renameDialog.actionUrl);
    expect(Object.fromEntries(payload(0))).toMatchObject({
        name: "Karn",
        review: "reviewed-name",
    });
    expect(payload(0).get("request_key")).toBeTruthy();
    expect(toast).toHaveBeenCalledTimes(1);
    expect(location.search).toBe("");
});

it("keeps a refused rename draft on the sheet", async () => {
    const user = userEvent.setup();
    history.replaceState({}, "", renameUrl);
    request.mockResolvedValueOnce(
        respond({ errors: { name: ["A model needs a name."] } }, 422),
    );
    render(<GangSheet initial={{ ...sheet(), renameDialog }} />);
    const input = await screen.findByRole("textbox", { name: "Name" });
    await user.clear(input);
    await user.type(input, " ");
    await user.click(dialogButton("Rename"));
    expect(await screen.findByText("A model needs a name.")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "Rename Vex" })).toBeTruthy();
    expect(request).toHaveBeenCalledTimes(1);
});

it("ignores a second rename submit while the first save is still in flight", async () => {
    const user = userEvent.setup();
    history.replaceState({}, "", renameUrl);
    let finish!: (value: Response) => void;
    request
        .mockImplementationOnce(
            () =>
                new Promise<Response>((resolve) => {
                    finish = resolve;
                }),
        )
        .mockResolvedValueOnce(
            respond(sheet(people("active", "", "vex", "Karn"))),
        );
    render(<GangSheet initial={{ ...sheet(), renameDialog }} />);
    const dialog = await screen.findByRole("dialog", { name: "Rename Vex" });
    const input = within(dialog).getByRole("textbox", { name: "Name" });
    await user.clear(input);
    await user.type(input, "Karn");
    await user.click(dialogButton("Rename"));
    fireEvent.submit(dialog.querySelector("form")!);
    expect(request).toHaveBeenCalledTimes(1);
    const firstKey = payload(0).get("request_key");
    finish(
        respond({
            outcome: "completed",
            requestKey: firstKey,
            revision: "named",
            messages: [{ text: "Renamed Vex to Karn.", tone: "success" }],
        }),
    );
    await waitFor(() =>
        expect(
            screen.getByRole("region", { name: "Karn model card" }),
        ).toBeTruthy(),
    );
    expect(toast).toHaveBeenCalledTimes(1);
});

it("cancels rename without writing and restores the sheet URL", async () => {
    const user = userEvent.setup();
    history.replaceState({}, "", renameUrl);
    render(<GangSheet initial={{ ...sheet(), renameDialog }} />);
    await user.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(request).not.toHaveBeenCalled();
    expect(location.pathname + location.search).toBe(here);
});
