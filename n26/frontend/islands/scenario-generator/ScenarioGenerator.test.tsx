import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ScenarioGenerator, type ScenarioPage } from "./ScenarioGenerator";
import type { ScenarioDialogProps } from "./ScenarioDialog";
import type { SaveScenarioProps } from "../../scenarios/SaveScenario";

const base = "/n26/scenario/";
const fixed = "/n26/campaigns/ash/scenario/";
const campaign = {
    name: "Ash Hill",
    href: "/n26/campaigns/ash/",
    listHref: "/n26/campaigns/",
};
const page: ScenarioPage = {
    href: base + "?crew=3#scenario",
    generatorUrl: base,
    campaign: null,
    connection: {},
    picks: {
        tables: [
            {
                key: "crew",
                label: "Crew",
                choices: [
                    ["roll", "Roll a D6"],
                    ["leave", "Leave out"],
                    ["3", "3. Patrol"],
                ],
            },
        ],
        sideJobKeys: ["side_job", "side_job_2"],
        sideJobLimit: 2,
        sidePicks: [""],
        sideJobSets: [
            {
                key: "general",
                name: "General",
                label: "General side jobs",
                entries: [{ roll: 1, name: "Package" }],
            },
        ],
        errors: {},
    },
    queryKeys: ["crew_pick", "side_job_pick", "side_job_set", "side_jobs"],
    results: [
        {
            key: "crew",
            heading: "Crew",
            entry: {
                name: "Patrol",
                text: "Choose two",
                roll: 3,
                image: "/map.png",
                imageAlt: "Red zone",
                parts: [
                    ["Choose ", false],
                    ["two", true],
                ],
            },
            rerollUrl: "",
        },
    ],
    wrong: false,
    shareUrl: base + "?crew=3",
    printUrl: base + "print/?crew=3",
    connectUrl: base + "?crew=3&dialog=save#scenario",
    recordUrl: base + "?crew=3&dialog=record#scenario",
    saveUrl: "",
    dialog: null,
    reroll: null,
};
const inside: ScenarioPage = {
    ...page,
    generatorUrl: fixed,
    href: fixed + "?crew=3#scenario",
    campaign,
    saveUrl: fixed + "save/?crew=3",
    shareUrl: fixed + "?crew=3",
    printUrl: fixed + "print/?crew=3",
    connectUrl: fixed + "?crew=3&dialog=save#scenario",
    recordUrl: "/battle/add/?crew=3",
};
const battle = {
    value: "gate",
    label: "Gate fight",
    hasScenario: true,
    components: ["Ambush", "Package"],
    revision: 7,
};
const dialog: ScenarioDialogProps = {
    mode: "save",
    action: base + "save/",
    cancelUrl: page.href,
    selectionUrl: page.connectUrl,
    csrfToken: "token",
    requestKey: "first",
    recoveryKey: "scenario:user:rolls",
    rolls: { crew: 3 },
    campaigns: [
        { value: "ash", label: "Ash Hill" },
        { value: "dust", label: "Dust Falls" },
    ],
    fixedCampaign: false,
    campaign: "",
    battles: [],
    battle: "",
    revision: null,
    errors: {},
};
const chosen = {
    ...dialog,
    campaign: "ash",
    battles: [battle],
    requestKey: "second",
};
const connected = {
    requestKey: "second",
    battleUrl: "/battles/gate/",
    battleTitle: "Gate fight",
    message: "Scenario connected to the battle.",
};
const log: SaveScenarioProps = {
    action: fixed + "save/",
    cancelUrl: inside.href,
    csrfToken: "csrf",
    requestKey: "log",
    recoveryKey: "save-scenario:actor:rolls",
    reviewUrl: inside.saveUrl,
    title: "Save scenario",
    lead: "Save to the log.",
    submitLabel: "Save scenario",
    errors: [],
    name: {
        label: "Scenario name *",
        help: "Choose a name.",
        value: "",
        errors: [],
        maxLength: 200,
    },
    components: [{ name: "crew", value: "3" }],
    scenario: {
        tone: "ready",
        message: "",
        rows: [{ heading: "Crew", label: "Patrol" }],
    },
    breadcrumbs: [],
};
const fetcher = vi.fn();
const button = (name: string) => screen.getByRole("button", { name });
const link = (name: string) => screen.getByRole("link", { name });
const change = (name: string, value: string) =>
    fireEvent.change(screen.getByRole("combobox", { name }), {
        target: { value },
    });
const response = (data: unknown, status = 200) =>
    fetcher.mockResolvedValueOnce(Response.json(data, { status }));
const body = (index: number) =>
    fetcher.mock.calls[index][1].body as URLSearchParams;
const close = () =>
    waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
const open = async (name: string) => {
    fireEvent.click(link(name));
    return within(await screen.findByRole("dialog"));
};
const show = (
    props: ScenarioPage = page,
    onNavigate?: (href: string) => void,
) => {
    history.replaceState(null, "", props.href);
    return render(<ScenarioGenerator {...props} onNavigate={onNavigate} />);
};

beforeEach(() => {
    vi.stubGlobal("fetch", fetcher.mockReset());
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    HTMLElement.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
    sessionStorage.clear();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

test("loads battles for the chosen campaign and connects without leaving the result", async () => {
    response({ ...page, dialog });
    response({ ...page, dialog: { ...chosen, battles: [] } });
    response({ ...page, dialog: chosen });
    response(connected);
    show();
    const form = await open("Connect to battle");
    expect(form.queryByRole("textbox")).toBeNull();
    change("Campaign *", "dust");
    expect(
        await screen.findByText("No battles are available in this campaign."),
    ).toBeTruthy();
    expect(button("Connect scenario").matches(":disabled")).toBe(true);
    expect(location.search).toContain("crew=3&dialog=save&campaign=dust");
    change("Campaign *", "ash");
    await screen.findByRole("option", { name: "Gate fight" });
    change("Battle *", "gate");
    expect(
        screen.getByText(
            "This will replace the current scenario (Ambush, Package).",
        ),
    ).toBeTruthy();
    fireEvent.click(button("Connect scenario"));
    await close();
    expect(body(3).get("revision")).toBe("7");
    expect(body(3).get("request_key")).toBe("second");
    expect(body(3).get("crew")).toBe("3");
    expect(body(3).get("battle")).toBe("gate");
    expect(body(3).has("name")).toBe(false);
    expect(link("Gate fight").getAttribute("href")).toBe(connected.battleUrl);
    expect(location.pathname + location.search + location.hash).toBe(page.href);
    await waitFor(() =>
        expect(document.activeElement).toBe(link("Connect to battle")),
    );
});

test("uses the current campaign and reviews a changed battle before connecting", async () => {
    const current = {
        ...chosen,
        fixedCampaign: true,
        selectionUrl: inside.connectUrl,
        revision: 7,
        battle: "gate",
    };
    response({ ...inside, dialog: current });
    response(
        { errors: { __all__: ["This battle changed."] }, requestKey: "second" },
        409,
    );
    response({
        ...inside,
        dialog: {
            ...current,
            revision: 8,
            requestKey: "third",
            battles: [
                { ...battle, revision: 8, components: ["Changing guard"] },
            ],
        },
    });
    response({ ...connected, requestKey: "third" });
    show(inside);
    const form = await open("Connect to battle");
    expect(form.queryByRole("combobox", { name: "Campaign *" })).toBeNull();
    fireEvent.click(button("Connect scenario"));
    await screen.findByText("This battle changed.");
    expect(form.getByRole("combobox").matches(":disabled")).toBe(true);
    fireEvent.click(button("Review battles"));
    await screen.findByText(
        "This will replace the current scenario (Changing guard).",
    );
    expect(fetcher.mock.calls[2][0]).toContain("battle=gate");
    fireEvent.click(
        await screen.findByRole("button", { name: "Connect scenario" }),
    );
    await close();
    expect(body(1).get("campaign")).toBe("ash");
    expect(body(1).get("revision")).toBe("7");
    expect(body(3).get("revision")).toBe("8");
    expect(body(3).get("request_key")).toBe("third");
    expect(link("Gate fight")).toBeTruthy();
});

test("opens the battle editor only after validating the destination", async () => {
    const navigate = vi.fn();
    response({
        ...page,
        dialog: { ...dialog, action: base + "record/", mode: "record" },
    });
    response({ errors: { campaign: ["Select a campaign."] } }, 422);
    response({ nextUrl: inside.recordUrl });
    show(page, navigate);
    const form = await open("Create a battle");
    expect(form.getAllByRole("combobox")).toHaveLength(1);
    fireEvent.click(button("Continue"));
    await screen.findByText("Please fix 1 issue in the form.");
    expect(form.getByRole("combobox").getAttribute("aria-invalid")).toBe(
        "true",
    );
    expect(navigate).not.toHaveBeenCalled();
    change("Campaign *", "ash");
    fireEvent.click(button("Continue"));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith(inside.recordUrl),
    );
    expect(body(2).get("campaign")).toBe("ash");
    expect(body(2).get("crew")).toBe("3");
});

test("corrects a missing name and saves to the log without losing the rolls", async () => {
    response(log);
    response({ errors: { name: ["Enter a name."] } }, 422);
    response({ message: "Saved to log.", requestKey: "log" });
    show(inside);
    expect(
        link("Print").compareDocumentPosition(link("Save to log")) &
            Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    const form = await open("Save to log");
    expect(
        form
            .getByRole("textbox")
            .compareDocumentPosition(form.getByText("Patrol")) &
            Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    fireEvent.click(button("Save scenario"));
    await screen.findByText("Please fix 1 issue in the form.");
    expect(form.getByText("Enter a name.")).toBeTruthy();
    fireEvent.change(form.getByRole("textbox"), {
        target: { value: "Water run" },
    });
    expect(form.queryByText("Enter a name.")).toBeNull();
    fireEvent.click(button("Save scenario"));
    await close();
    expect(body(2).get("name")).toBe("Water run");
    expect(body(2).get("crew")).toBe("3");
    expect(body(2).get("request_key")).toBe("log");
    expect(fetcher.mock.calls[2][0]).toBe(log.action + "?dialog=1");
    expect(screen.getByText("Patrol")).toBeTruthy();
    expect(location.pathname + location.search + location.hash).toBe(
        inside.href,
    );
});

test("restores a failed connection with the original key and revision even if the battle changed", async () => {
    response({ ...page, dialog: chosen });
    fetcher.mockRejectedValueOnce(new TypeError("Disconnected"));
    response(connected);
    const root = show();
    await open("Connect to battle");
    change("Battle *", "gate");
    fireEvent.click(button("Connect scenario"));
    await screen.findByRole("button", { name: "Retry save" });
    root.unmount();
    show({
        ...page,
        dialog: {
            ...chosen,
            requestKey: "fresh",
            revision: 28,
            csrfToken: "new",
            battles: [{ ...battle, revision: 28 }],
        },
    });
    const retry = button("Retry save");
    fireEvent.click(retry);
    fireEvent.click(retry);
    await close();
    expect(fetcher).toHaveBeenCalledTimes(3);
    expect(body(2).get("csrfmiddlewaretoken")).toBe("new");
    expect(body(2).get("revision")).toBe("7");
    expect(body(2).get("battle")).toBe("gate");
    expect(body(2).get("request_key")).toBe("second");
    expect(sessionStorage.getItem(dialog.recoveryKey)).toBeNull();
});

test("generates a fixed result and renders emphasis and the deployment diagram", async () => {
    response({ errors: { crew_pick: ["Choose a crew."] } }, 422);
    response({ ...page, href: base + "?crew_pick=3&crew=3#scenario" });
    show({
        ...page,
        href: base,
        results: [],
        printUrl: "",
        saveUrl: "",
        connectUrl: "",
        recordUrl: "",
    });
    expect(screen.queryByRole("link", { name: "Share result" })).toBeNull();
    fireEvent.click(button("Generate scenario"));
    await screen.findByText("Choose a crew.");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    change("Crew", "3");
    fireEvent.click(button("Generate scenario"));
    await screen.findByRole("heading", { name: "Patrol" });
    expect(fetcher.mock.calls[1][0]).toContain("crew_pick=3");
    expect(fetcher.mock.calls[1][0]).toContain("generate=1");
    expect(location.search).toBe("?crew_pick=3&crew=3");
    expect(screen.getByText("two").tagName).toBe("STRONG");
    expect(
        screen.getByRole("img", { name: "Red zone" }).getAttribute("src"),
    ).toBe("/map.png");
    expect(link("Share result").getAttribute("href")).toContain("crew_pick=3");
    expect(link("Print").getAttribute("href")).toContain("crew_pick=3");
    change("Crew", "leave");
    await waitFor(() =>
        expect(link("Connect to battle").getAttribute("href")).toContain(
            "crew_pick=leave",
        ),
    );
});

test("Back and Forward restore the crew picker and battle link together", async () => {
    const first = { ...page, href: base + "?crew_pick=3&crew=3#scenario" };
    show(first);
    change("Crew", "leave");
    const changed = location.href;
    expect(link("Connect to battle").getAttribute("href")).toContain(
        "crew_pick=leave",
    );

    async function restore(href: string, pick: string) {
        response({ ...first, href });
        await act(async () => {
            history.replaceState(history.state, "", href);
            window.dispatchEvent(new PopStateEvent("popstate"));
        });
        expect(screen.getByRole("combobox", { name: "Crew" })).toHaveProperty(
            "value",
            pick,
        );
        expect(link("Connect to battle").getAttribute("href")).toContain(
            "crew_pick=" + pick,
        );
    }
    await restore(first.href, "3");
    await restore(changed, "leave");
});

test("rerolls only the selected side job and closes or restores its dialog", async () => {
    const side = {
        ...page.results[0],
        key: "side_job",
        heading: "Side job 1 (General)",
        set: "general",
        rerollUrl: base + "?crew=3&side_job=general-1&reroll=side_job#scenario",
        entry: { roll: 1, name: "Package", text: "A package", image: "" },
    };
    const start = {
        ...page,
        href: base + "?crew=3&side_job=general-1#scenario",
        results: [...page.results, side],
    };
    const opened = {
        ...start,
        reroll: {
            title: "Reroll side job 1",
            action: base,
            cancelUrl: start.href,
            fields: [
                ["crew", "3"],
                ["side_job", "general-1"],
                ["reroll", "side_job"],
            ],
            set: "general",
            sets: [
                { value: "general", label: "General" },
                { value: "escher", label: "Escher" },
            ],
        },
    };
    response(opened);
    response(opened);
    response({ errors: { reroll_set: ["Choose a different set."] } }, 422);
    response({
        ...start,
        href: base + "?crew=3&side_job=escher-2#scenario",
        results: [
            ...page.results,
            { ...side, entry: { ...side.entry, name: "Escort", roll: 2 } },
        ],
    });
    response(start);
    show(start);
    expect(screen.queryByRole("link", { name: "Reroll Crew" })).toBeNull();
    const label = "Reroll Side job 1 (General)";
    const form = await open(label);
    expect((form.getByRole("combobox") as HTMLSelectElement).value).toBe(
        "general",
    );
    fireEvent.click(button("Cancel"));
    await close();
    expect(location.pathname + location.search + location.hash).toBe(
        start.href,
    );
    const reroll = await open(label);
    fireEvent.click(button("Reroll"));
    await reroll.findByText("Choose a different set.");
    expect(reroll.getByRole("combobox").getAttribute("aria-invalid")).toBe(
        "true",
    );
    expect(reroll.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    fireEvent.change(reroll.getByRole("combobox"), {
        target: { value: "escher" },
    });
    expect(reroll.queryByText("Choose a different set.")).toBeNull();
    fireEvent.click(button("Reroll"));
    await screen.findByText("Escort");
    expect(fetcher.mock.calls[3][0]).toContain(
        "crew=3&side_job=general-1&reroll=side_job&reroll_set=escher",
    );
    expect(location.search).toBe("?crew=3&side_job=escher-2");
    expect(screen.getByText("Patrol")).toBeTruthy();
    act(() => {
        history.replaceState(null, "", start.href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await screen.findByText("Package");
    expect(fetcher.mock.calls[4][0]).toBe(base + "?crew=3&side_job=general-1");
});

test("history wins over an earlier roll that arrives late", async () => {
    let finish!: (response: Response) => void;
    fetcher.mockReturnValueOnce(
        new Promise<Response>((resolve) => {
            finish = resolve;
        }),
    );
    response({ ...page, results: [], href: base });
    show();
    fireEvent.click(button("Generate again"));
    act(() => {
        history.replaceState(null, "", base);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await screen.findByRole("button", { name: "Generate scenario" });
    expect(fetcher.mock.calls[0][1].signal.aborted).toBe(true);
    await act(async () => {
        finish(Response.json(page));
    });
    expect(screen.queryByText("Patrol")).toBeNull();
    expect(location.search).toBe("");
});
