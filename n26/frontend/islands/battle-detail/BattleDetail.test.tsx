import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { BattleDetail } from "./BattleDetail";
import type { BattlePage, Participant } from "./battle";

const href = "/n26/campaigns/dust/battles/gate/";
const person: Participant = {
    id: "ours",
    href: "/gang/ours/",
    name: "Ashen Choir",
    colour: "",
    gangType: "Escher",
    artwork: null,
    winner: false,
    crew: null,
    hasCrew: false,
    editCrew: href + "crew/",
    report: {
        href: href + "report/",
        label: "Record results",
        requestKey: "report-start",
    },
    reportLabel: "Not recorded",
};
const rival: Participant = {
    ...person,
    id: "theirs",
    name: "Rust Kings",
    href: "/gang/theirs/",
    editCrew: "",
    report: null,
};
const entry = {
    roll: 2,
    name: "Hold Nothing Back",
    text: "Choose your crew.",
    image: "",
};
const scenario = {
    rollUrl: "/generate/",
    rolls: { crew: "2" },
    tables: [
        {
            key: "crew",
            name: "Crew",
            entries: [entry, { ...entry, roll: 3, name: "Random selection" }],
        },
    ],
};
const page: BattlePage = {
    task: "",
    href,
    revision: 2,
    csrfToken: "token",
    requestKey: "first",
    recoveryKey: "battle:1:gate",
    editorKey: "",
    title: "Stand-off",
    date: "8 September 2026",
    campaign: "Dust Falls",
    breadcrumbs: [
        { label: "Dust Falls", href: "/dust/" },
        { label: "Stand-off" },
    ],
    cycle: null,
    archived: false,
    canRestore: false,
    archiveHref: "",
    editHref: "",
    outcome: {
        action: href + "outcome/",
        revision: "2",
        errors: [],
        result: {
            value: "",
            label: "Outcome",
            errors: [],
            options: [
                { value: "draw", label: "Draw" },
                { value: "winners", label: "Winner or winners" },
            ],
        },
        winners: {
            label: "Winning gangs",
            errors: [],
            options: [person, rival].map((g) => ({
                label: g.name,
                value: g.id,
            })),
        },
    },
    resultLabel: "Not recorded",
    stake: null,
    scenario,
    results: [],
    printUrl: "/print/?crew=2",
    viewUrl: "/generate/?crew=2",
    participants: [person, rival],
    recorded: null,
};
const saved = {
    ...page,
    requestKey: "second",
    revision: 3,
    resultLabel: "Draw",
    outcome: null,
    scenario: null,
    results: [{ key: "crew", heading: "Crew", entry }],
};
const owner = {
    ...page,
    archiveHref: href + "remove/",
    editHref: href + "edit/",
};
const archived = {
    ...owner,
    requestKey: "archive",
    revision: 3,
    archiveHref: "",
    editHref: "",
    archived: true,
    canRestore: true,
    scenario: null,
    outcome: null,
    participants: [{ ...person, editCrew: "", report: null }],
};

function reply(next: BattlePage, key = "first", notice = "Outcome recorded.") {
    return Response.json({
        recorded: true,
        requestKey: key,
        version: next.revision,
        page: next,
        notice,
    });
}
function refused(
    next: BattlePage,
    errors: Record<string, string[]>,
    status = 422,
) {
    return Response.json(
        { recorded: true, requestKey: "first", errors, page: next },
        { status },
    );
}
const fetcher = vi.fn();
const button = (name: string) => screen.getByRole("button", { name });
const click = (name: string) => fireEvent.click(button(name));
const radio = (name: string) =>
    fireEvent.click(screen.getByRole("radio", { name }));
const toggle = (name: string) =>
    fireEvent.click(screen.getByRole("checkbox", { name }));
const submit = (name: string) =>
    fireEvent.click(
        within(screen.getByRole("dialog")).getByRole("button", { name }),
    );
const body = (i = 0) => fetcher.mock.calls[i][1].body as URLSearchParams;

beforeEach(() => {
    history.replaceState(null, "", href);
    vi.spyOn(history, "back").mockImplementation(() => {});
    vi.stubGlobal("fetch", fetcher.mockReset());
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.open = true;
        },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.open = false;
        },
    });
});
afterEach(() => {
    sessionStorage.clear();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

test("records multiple winners and refreshes the battle without navigation", async () => {
    const won = {
        ...saved,
        resultLabel: "Won by Ashen Choir, Rust Kings",
        participants: page.participants.map((row) => ({
            ...row,
            winner: true,
        })),
    };
    fetcher.mockResolvedValueOnce(reply(won));
    const toast = vi.fn();
    window.addEventListener("toast", toast, { once: true });
    render(<BattleDetail {...page} />);
    click("Record outcome");
    expect(location.pathname).toBe(page.outcome!.action);
    radio("Winner or winners");
    toggle(person.name);
    toggle(rival.name);
    submit("Record outcome");
    expect(await screen.findByText(won.resultLabel)).toBeTruthy();
    expect(screen.getAllByText("Winner")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Generate again" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Record outcome" })).toBeNull();
    expect(button("Record results for Ashen Choir")).toBeTruthy();
    expect(fetcher.mock.calls[0][0]).toBe(href);
    expect(body().getAll("winners")).toEqual(["ours", "theirs"]);
    expect(body().get("request_key")).toBe("first");
    expect(body().get("revision")).toBe("2");
    expect(body().get("action")).toBe("outcome");
    expect(body().get("csrfmiddlewaretoken")).toBe("token");
    expect(location.pathname).toBe(href);
    await waitFor(() =>
        expect(document.activeElement?.id).toBe("battle-outcome"),
    );
    expect(toast).toHaveBeenCalledTimes(1);
});

test("uses the scenario revision when recording a draw", async () => {
    const scenarioPage = {
        ...page,
        requestKey: "second",
        revision: 3,
        scenario: { ...scenario, rolls: { crew: "3" } },
        outcome: { ...page.outcome!, revision: "3" },
    };
    fetcher
        .mockResolvedValueOnce(reply(scenarioPage, "first", "Scenario saved."))
        .mockResolvedValueOnce(
            reply({ ...saved, revision: 4, requestKey: "third" }, "second"),
        );
    render(<BattleDetail {...page} />);
    click("Change components");
    fireEvent.change(screen.getByLabelText("Crew"), { target: { value: "3" } });
    click("Generate again");
    await waitFor(() => expect(screen.queryByLabelText("Crew")).toBeNull());
    expect(screen.getByText("Random selection")).toBeTruthy();
    expect(body().get("crew_pick")).toBe("3");
    expect(body().get("action")).toBe("scenario");
    click("Record outcome");
    radio("Winner or winners");
    toggle(person.name);
    radio("Draw");
    submit("Record outcome");
    expect(await screen.findByText("Draw", { selector: "p" })).toBeTruthy();
    expect(body(1).get("revision")).toBe("3");
    expect(body(1).get("request_key")).toBe("second");
    expect(body(1).getAll("winners")).toEqual([]);
});
test("archives the reviewed battle and restores it without leaving the page", async () => {
    fetcher
        .mockResolvedValueOnce(reply(archived, "first", "Battle archived."))
        .mockResolvedValueOnce(
            reply(
                { ...owner, requestKey: "restored", revision: 4 },
                "archive",
                "Battle restored.",
            ),
        );
    render(<BattleDetail {...owner} />);
    click("Archive battle");
    expect(location.pathname).toBe(owner.archiveHref);
    expect(
        screen.getByText(/Applied rewards, injuries and stake transfers/),
    ).toBeTruthy();
    submit("Archive battle");
    expect(
        await screen.findByRole("button", { name: "Restore battle" }),
    ).toBeTruthy();
    await waitFor(() =>
        expect(document.activeElement?.id).toBe("battle-restore"),
    );
    expect(body().get("action")).toBe("archive");
    expect(screen.queryByRole("link", { name: "Edit battle" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Record results/ })).toBeNull();
    click("Restore battle");
    expect(
        await screen.findByRole("link", { name: "Edit battle" }),
    ).toBeTruthy();
    await waitFor(() => expect(document.activeElement?.id).toBe("battle-edit"));
    expect(body(1).get("request_key")).toBe("archive");
    expect(body(1).get("revision")).toBe("3");
    expect(body(1).get("action")).toBe("restore");
    expect(screen.getByRole("button", { name: "Record outcome" })).toBeTruthy();
    expect(location.pathname).toBe(href);
});

test("opens the saved report for the selected gang", async () => {
    const navigate = vi.fn();
    fetcher
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(
            Response.json({ outcome: "saved", nextUrl: "/reports/first/" }),
        );
    render(<BattleDetail {...page} onNavigate={navigate} />);
    click("Record results for Ashen Choir");
    fireEvent.click(
        await screen.findByRole("button", { name: "Retry for Ashen Choir" }),
    );
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/reports/first/"),
    );
    expect(fetcher.mock.calls[0][0]).toBe(href + "report/");
    expect(body().get("request_key")).toBe("report-start");
    expect(body(1).toString()).toBe(body().toString());
    expect(
        screen.queryByRole("button", { name: "Record results for Rust Kings" }),
    ).toBeNull();
});

test("shows a winner error with the field and submit button and keeps valid selections", async () => {
    history.replaceState(null, "", page.outcome!.action);
    fetcher
        .mockResolvedValueOnce(
            refused(
                { ...page, requestKey: "retry" },
                { winners: ["Choose a winning gang."] },
            ),
        )
        .mockResolvedValueOnce(
            reply({ ...saved, resultLabel: "Won by Rust Kings" }, "retry"),
        );
    render(<BattleDetail {...page} task="outcome" />);
    radio("Winner or winners");
    toggle(person.name);
    submit("Record outcome");
    expect(await screen.findByText("Choose a winning gang.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: person.name })
            .checked,
    ).toBe(true);
    expect(location.pathname).toBe(page.outcome!.action);
    toggle(person.name);
    toggle(rival.name);
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
    submit("Record outcome");
    expect(await screen.findByText("Won by Rust Kings")).toBeTruthy();
    expect(body(1).get("request_key")).toBe("retry");
    expect(history.back).not.toHaveBeenCalled();
    expect(location.pathname).toBe(href);
});

test("keeps a stale draft visible until the player reviews the latest outcome", async () => {
    fetcher.mockResolvedValueOnce(
        refused(saved, { __all__: ["This battle changed."] }, 409),
    );
    render(<BattleDetail {...page} />);
    click("Record outcome");
    radio("Winner or winners");
    toggle(person.name);
    submit("Record outcome");
    expect(await screen.findByText("This battle changed.")).toBeTruthy();
    expect(
        screen.getByText(/Stand-off · 8 September 2026 · Draw/),
    ).toBeTruthy();
    const ours = screen.getByRole<HTMLInputElement>("checkbox", {
        name: person.name,
    });
    expect(ours.checked && ours.disabled).toBe(true);
    submit("Review battle");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("Draw")).toBeTruthy();
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
});

test("recovers a lost outcome response after recording removed the original action", async () => {
    fetcher
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(reply({ ...saved, requestKey: "third" }));
    const original = render(<BattleDetail {...page} task="outcome" />);
    radio("Draw");
    submit("Record outcome");
    await screen.findByRole("button", { name: "Retry save" });
    original.unmount();
    render(<BattleDetail {...saved} />);
    expect(screen.queryByRole("dialog")).toBeNull();
    click("Retry save");
    await waitFor(() =>
        expect(sessionStorage.getItem(page.recoveryKey)).toBeNull(),
    );
    expect(body(1).toString()).toBe(body().toString());
    expect(fetcher.mock.calls[1][0]).toBe(href);
    expect(screen.queryByRole("button", { name: "Record outcome" })).toBeNull();
});

test("refuses unrecognised responses and retries the same scenario without another roll", async () => {
    const next = {
        ...page,
        revision: 3,
        requestKey: "second",
        scenario: { ...scenario, rolls: { crew: "3" } },
    };
    fetcher
        .mockResolvedValueOnce(reply({ ...next, href: "/another/battle/" }))
        .mockResolvedValueOnce(reply(next, "first", "Scenario saved."));
    render(<BattleDetail {...page} />);
    click("Generate again");
    await screen.findByRole("button", { name: "Retry save" });
    expect(screen.getByText(entry.name)).toBeTruthy();
    expect(button("Record outcome").matches(":disabled")).toBe(true);
    click("Retry save");
    expect(await screen.findByText("Random selection")).toBeTruthy();
    expect(body(1).toString()).toBe(body().toString());
    expect(button("Generate again").matches(":disabled")).toBe(false);
});

test("prevents a second save and keeps a pending outcome open during Back", async () => {
    let answer!: (r: Response) => void;
    fetcher.mockReturnValue(
        new Promise<Response>((resolve) => {
            answer = resolve;
        }),
    );
    render(<BattleDetail {...page} />);
    click("Record outcome");
    radio("Draw");
    const dialog = screen.getByRole("dialog");
    const element = dialog.querySelector("form")!;
    fireEvent.submit(element);
    fireEvent.submit(element);
    act(() => window.dispatchEvent(new PopStateEvent("popstate")));
    expect(screen.getByRole("dialog")).toBe(dialog);
    expect(fetcher).toHaveBeenCalledTimes(1);
    answer(reply(saved));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

test("keeps confirmed ratings, crew links and receipts while withholding all spectator controls", () => {
    const crew = {
        starting: 1,
        startingRating: 0,
        reserve: 1,
        reserveRating: 35,
        href: "/crew/",
    };
    render(
        <BattleDetail
            {...saved}
            participants={[
                {
                    ...rival,
                    crew,
                    hasCrew: true,
                    report: {
                        href: "/receipt/",
                        label: "View results",
                        requestKey: "",
                    },
                },
            ]}
            cycle={{ name: "Cycle 1", phase: "Occupation", href: "/cycle/" }}
            recorded={{
                actor: { name: "arb", href: "/arb/", badge: null },
                date: "8 September 2026",
            }}
            stake={{
                label: "Territory staked",
                name: "Ruins",
                outcome: "Unclaimed",
                note: "No transfer.",
            }}
        />,
    );
    expect(screen.getByText("Crew rating 0¢")).toBeTruthy();
    expect(screen.getByText("Reinforcements rating 35¢")).toBeTruthy();
    expect(
        screen
            .getByText("Territory staked")
            .closest("[data-battle-stake]")
            ?.querySelector("input,button,select"),
    ).toBeNull();
    for (const label of [
        "View crew",
        "View results for Rust Kings",
        "Cycle 1",
        "arb",
        "View scenario",
        "Share",
    ])
        expect(screen.getByRole("link", { name: label })).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByText(/Each player records their gang/)).toBeNull();
});

test("keeps a scenario error out of the outcome dialog and clears it on correction", async () => {
    const error = "Select at least one component to roll or include.";
    fetcher.mockResolvedValueOnce(
        refused({ ...page, requestKey: "other" }, { __all__: [error] }),
    );
    render(<BattleDetail {...page} />);
    click("Change components");
    fireEvent.change(screen.getByLabelText("Crew"), {
        target: { value: "leave" },
    });
    click("Generate again");
    expect(await screen.findByText(error)).toBeTruthy();
    const choices = location.search;
    expect(new URLSearchParams(choices).get("crew_pick")).toBe("leave");
    click("Record outcome");
    expect(location.search).toBe(choices);
    expect(within(screen.getByRole("dialog")).queryByText(error)).toBeNull();
    submit("Cancel");
    expect(location.search).toBe(choices);
    expect(screen.queryByText(error)).toBeNull();
    expect(screen.getByLabelText<HTMLSelectElement>("Crew").value).toBe(
        "leave",
    );
});

test("Back and Forward retain the winner selection while Cancel discards it", () => {
    render(<BattleDetail {...page} />);
    click("Record outcome");
    radio("Winner or winners");
    toggle(person.name);
    act(() => {
        history.replaceState(null, "", href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    act(() => {
        history.replaceState(null, "", page.outcome!.action);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: person.name })
            .checked,
    ).toBe(true);
    submit("Cancel");
    click("Record outcome");
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
});

test("shows a bound outcome error with the original choices on a direct link", () => {
    render(
        <BattleDetail
            {...page}
            task="outcome"
            outcome={{
                ...page.outcome!,
                result: { ...page.outcome!.result, value: "winners" },
                winners: {
                    ...page.outcome!.winners,
                    errors: ["Select a participant."],
                    options: [
                        { label: person.name, value: person.id, checked: true },
                    ],
                },
            }}
        />,
    );
    expect(screen.getByText("Select a participant.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: person.name })
            .checked,
    ).toBe(true);
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
});

test("reopens an interrupted archive on the detail URL and preserves the reviewed version", async () => {
    const data = {
        action: "archive",
        revision: "2",
        request_key: "first",
        result: "",
    };
    sessionStorage.setItem(
        page.recoveryKey,
        new URLSearchParams(data).toString(),
    );
    fetcher.mockResolvedValueOnce(
        reply(
            { ...archived, requestKey: "fresh" },
            "first",
            "Battle archived.",
        ),
    );
    render(<BattleDetail {...archived} />);
    expect(button("Restore battle").matches(":disabled")).toBe(true);
    click("Retry save");
    await waitFor(() =>
        expect(button("Restore battle").matches(":disabled")).toBe(false),
    );
    expect(body().get("revision")).toBe("2");
    expect(body().get("action")).toBe("archive");
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
});
