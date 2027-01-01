import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Alliances } from "./Alliances";
import type { AllianceProps, MemberChoice, Question } from "./types";
import { choose, choiceNames } from "./workflow";

const guards = [1, 2].map((ordinal) => ({
    line: "guards",
    name: "Guard",
    ordinal,
    groups: [
        {
            choose: "one" as const,
            offersChoice: true,
            options: ["Rifle", "Pistol"].map((name, index) => ({
                name,
                key: name.toLowerCase(),
                default: index === 0,
                price: 0,
                totalPrice: 0,
            })),
        },
    ],
}));
const ally = {
    key: "harbour",
    displayRevision: "original-offer",
    name: "Harbour escort",
    tithe: 250,
    strong: true,
    benefits: [{ title: "Support", timing: "", summary: "Add two guards." }],
    drawbacks: [{ title: "Levy", timing: "Wrap-up", summary: "Pay a levy." }],
    fighters: guards,
};
const props: AllianceProps = {
    gangName: "Watch",
    gangHref: "/gang/",
    credits: 500,
    rating: 900,
    href: "/gang/alliances/",
    commandHref: "/gang/alliances/command/",
    csrfToken: "token",
    requestKey: "original-key",
    recoveryKey: "alliances:owner:gang",
    signInHref: "/login/",
    mode: "offer",
    canEdit: true,
    notice: "",
    allies: [ally],
    active: null,
};
const active = {
    id: "first-agreement",
    ally: ally.key,
    revision: "active-revision",
    canRecruit: true,
    canBreak: true,
    members: [],
    choices: ["Medallion"],
    consequences: ["Remove the medallion."],
};
const question: Question = {
    key: "relic",
    prompt: "Choose a relic",
    target_key: "",
    minimum: 1,
    maximum: 1,
    options: [{ key: "medallion", label: "Medallion", summary: "" }],
};

function json(data: unknown, status = 200) {
    return new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}
const saved = (destination = props.gangHref) =>
    json({ outcome: "saved", requestKey: props.requestKey, destination });
const post = vi.fn<() => Promise<Response>>();
function quote(
    url: URL,
    active = false,
    displayRevision = ally.displayRevision,
) {
    const choices = JSON.parse(url.searchParams.get("choices")!);
    const members: MemberChoice[] = JSON.parse(
        url.searchParams.get("members")!,
    );
    return json({
        displayRevision,
        questions: active ? [] : [question],
        complete: active || !!choices.relic,
        revision: "with-group",
        formationRevision: "terms",
        profiles: members.map(({ options }) => ({
            name: "Guard",
            rating: 0,
            profileName: "Guard",
            ownerLine: "",
            typeLine: "Fighter",
            xp: 0,
            xpTarget: "–",
            statGroups: [],
            typeSpan: 1,
            details: [
                {
                    label: "Lasting Injuries",
                    parts: [{ kind: "choice", chosen: null, prompt: "Add" }],
                },
                {
                    label: "Gear",
                    parts: [
                        { kind: "choice", chosen: null, prompt: "Pick gear" },
                    ],
                },
                {
                    label: "Skills",
                    parts: [{ kind: "choice", chosen: "Fearsome", prompt: "" }],
                },
            ],
            weaponColumns: [],
            weapons: options.map((name) => ({
                name: "Watch " + name,
                stats: [],
                traits: [],
                profiles: [],
                accessories: [],
                choices: [],
            })),
        })),
    });
}
const reads = vi.fn((url: URL) => quote(url));
const bodies: URLSearchParams[] = [];
const navigate = vi.fn();
const button = (name: string) => screen.getByRole("button", { name });
const click = async (name: string) => userEvent.click(button(name));
async function review() {
    await click("Review alliance");
    await userEvent.click(
        await screen.findByRole("radio", { name: "Medallion" }),
    );
    await waitFor(() =>
        expect(
            button("Pay 250¢ and form alliance").hasAttribute("disabled"),
        ).toBe(false),
    );
}

beforeEach(() => {
    sessionStorage.clear();
    history.replaceState(null, "", props.href);
    post.mockReset().mockImplementation(async () => saved());
    reads.mockClear();
    navigate.mockClear();
    bodies.length = 0;
    vi.stubGlobal(
        "fetch",
        vi.fn(async (address: string, options: RequestInit) => {
            if (options.method === "POST") {
                expect([
                    props.commandHref,
                    props.commandHref + "?recover=1",
                ]).toContain(address);
                bodies.push(new URLSearchParams(String(options.body)));
                return post();
            }
            return reads(new URL(address, location.href));
        }),
    );
});
afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
});

test("keeps one progress rail and puts navigation after the choices on each step", async () => {
    render(<Alliances {...props} />);
    const progress = () =>
        screen.getByRole("navigation", { name: "Alliance progress" });
    const stage = () =>
        progress().querySelector('[aria-current="step"]')?.textContent;
    const inFooter = (label: string) => {
        const controls = button(label)
            .closest("form")!
            .querySelector("fieldset");
        expect(
            controls!.compareDocumentPosition(button(label)) &
                Node.DOCUMENT_POSITION_FOLLOWING,
        ).toBeTruthy();
        expect(controls!.contains(button(label))).toBe(false);
    };
    expect(stage()).toBe("Choose alliance");
    expect(screen.queryByRole("link", { name: "Gang sheet" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
    inFooter("Review alliance");
    const rail = progress();
    const summary = (await screen.findByText("Fighter profiles")).closest(
        "summary",
    )!;
    await userEvent.click(summary);
    expect(summary.closest("details")?.open).toBe(true);
    expect(await screen.findAllByText("Watch rifle")).toHaveLength(2);
    expect(screen.queryByText("Lasting Injuries")).toBeNull();
    expect(screen.getAllByText("Gear")).toHaveLength(2);
    expect(screen.queryByText("Pick gear")).toBeNull();
    expect(screen.getAllByText("Fearsome")).toHaveLength(2);
    await review();
    expect(progress()).toBe(rail);
    expect(stage()).toBe("Alliance terms");
    expect(screen.queryByText("All allies")).toBeNull();
    for (const label of [
        "Back",
        "Cancel",
        "Customise 2 fighters",
        "Pay 250¢ and form alliance",
    ])
        inFooter(label);
    await click("Customise 2 fighters");
    expect(stage()).toBe("Guard 1");
    expect(screen.queryByText("Add")).toBeNull();
    expect(
        screen
            .getByRole("radio", { name: "Rifle" })
            .compareDocumentPosition(screen.getByText("Watch rifle")) &
            Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    for (const label of ["Back", "Cancel", "Next fighter"]) inFooter(label);
    await click("Next fighter");
    await click("Review fighters");
    expect(stage()).toBe("Review fighters");
    inFooter("Pay 250¢ and add fighters");
    await userEvent.click(
        screen.getByRole("link", { name: /Choose alliance/ }),
    );
    expect(stage()).toBe("Choose alliance");
    expect(bodies).toHaveLength(0);
});

test("skip fixed equipment without renumbering fighters or omitting them from the purchase", async () => {
    const fighters = [{ ...guards[0], groups: [] }, guards[1]];
    render(
        <Alliances
            {...props}
            allies={[{ ...ally, fighters }]}
            onNavigate={navigate}
        />,
    );
    await review();
    expect(screen.queryByRole("link", { name: /Guard 1/ })).toBeNull();
    await click("Customise 1 fighter");
    expect(location.search).toContain("step=fighter-2");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
        "Guard 2",
    );
    await click("Back");
    await click("Customise 1 fighter");
    await userEvent.click(screen.getByRole("radio", { name: "Pistol" }));
    await screen.findByText("Watch pistol");
    await click("Review fighters");
    expect(screen.queryByRole("button", { name: "Edit Guard 1" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Guard 1" })).toBeTruthy();
    await click("Edit Guard 2");
    expect(location.search).toContain("step=fighter-2");
    await click("Review fighters");
    await click("Pay 250¢ and add fighters");
    expect(JSON.parse(bodies[0].get("members")!)).toEqual([
        { line: "guards", ordinal: 1, options: [] },
        { line: "guards", ordinal: 2, options: ["pistol"] },
    ]);
});

const fixed = {
    ...ally,
    fighters: guards.map((guard) => ({
        ...guard,
        groups: guard.groups.map((group) => ({
            ...group,
            offersChoice: false,
            options: group.options.slice(0, 1),
        })),
    })),
};

test("a fixed delegation goes straight to review and adds all default equipment only on confirmation", async () => {
    render(<Alliances {...props} allies={[fixed]} onNavigate={navigate} />);
    await review();
    expect(screen.queryByRole("button", { name: /Customise/ })).toBeNull();
    await click("Review fighters");
    expect(screen.getAllByText("Watch rifle")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: /Edit Guard/ })).toBeNull();
    await click("Back");
    expect(location.search).toContain("step=form");
    await click("Review fighters");
    expect(bodies).toHaveLength(0);
    await click("Pay 250¢ and add fighters");
    expect(bodies[0].get("intent")).toBe("form_and_hire");
    expect(JSON.parse(bodies[0].get("members")!)).toEqual(
        guards.map((g) => ({
            line: g.line,
            ordinal: g.ordinal,
            options: ["rifle"],
        })),
    );
});

test("deferred recruitment skips fixed fighters and Back returns to management", async () => {
    reads.mockImplementationOnce((url) => quote(url, true));
    render(
        <Alliances
            {...props}
            allies={[fixed]}
            mode="active"
            active={active}
            onNavigate={navigate}
        />,
    );
    await click("Add delegation");
    await screen.findByRole("button", { name: "Add 2 fighters" });
    await click("Back");
    expect(button("Add delegation")).toBeTruthy();
    expect(bodies).toHaveLength(0);
});

test("an old link to a fixed fighter continues at the next choice", async () => {
    history.replaceState(null, "", props.href + "?ally=harbour&step=fighter-1");
    render(
        <Alliances
            {...props}
            allies={[{ ...ally, fighters: [fixed.fighters[0], guards[1]] }]}
        />,
    );
    await screen.findByRole("radio", { name: "Rifle" });
    expect(location.search).toContain("step=fighter-2");
});

test("a link to the last fixed fighter opens review and Back goes to the last choice", async () => {
    history.replaceState(null, "", props.href + "?ally=harbour&step=fighter-2");
    render(
        <Alliances
            {...props}
            allies={[{ ...ally, fighters: [guards[0], fixed.fighters[1]] }]}
        />,
    );
    await screen.findByRole("heading", { name: "Guard 2" });
    expect(location.search).toContain("step=review");
    expect(button("Pay 250¢ and add fighters").hasAttribute("disabled")).toBe(
        true,
    );
    await click("Back");
    expect(location.search).toContain("step=fighter-1");
    expect(bodies).toHaveLength(0);
});

test("search hides unrelated terms and keeps the filter when selecting another offer", async () => {
    const allies = ["Harbour", "Wharf", "Docks", "Depot"].map((name) => ({
        ...ally,
        name,
        key: name.toLowerCase(),
    }));
    render(<Alliances {...props} allies={allies} />);
    const search = () => screen.getByRole("searchbox") as HTMLInputElement;
    await userEvent.type(search(), "doc");
    expect(screen.queryByText("Review alliance")).toBeNull();
    expect(screen.queryByText("Add two guards.")).toBeNull();
    expect(screen.queryByRole("link", { name: "Alliance terms" })).toBeNull();
    const docks = screen.getByRole("radio", { name: /Docks/ });
    await userEvent.click(docks);
    expect(document.activeElement).toBe(docks);
    expect(search().value).toBe("doc");
    await userEvent.type(search(), "{Enter}");
    expect(location.search).toContain("step=offer");
    expect(screen.getByText("Review alliance")).toBeTruthy();
    expect(screen.getByText("Add two guards.")).toBeTruthy();
    await userEvent.type(search(), "z");
    expect(screen.getByText(/No allies match/)).toBeTruthy();
    expect(screen.queryByText("Review alliance")).toBeNull();
});

test("invalid starting equipment never blocks formation or choosing different kit", async () => {
    reads.mockImplementation((url) =>
        url.searchParams.get("members")?.includes("rifle")
            ? json({ errors: { __all__: ["Choose different kit."] } }, 422)
            : quote(url),
    );
    try {
        render(<Alliances {...props} />);
        await review();
        await click("Customise 2 fighters");
        await userEvent.click(
            await screen.findByRole("radio", { name: "Pistol" }),
        );
        await waitFor(() =>
            expect(button("Next fighter").hasAttribute("disabled")).toBe(false),
        );
        await click("Next fighter");
        await userEvent.click(
            await screen.findByRole("radio", { name: "Pistol" }),
        );
        await waitFor(() =>
            expect(button("Review fighters").hasAttribute("disabled")).toBe(
                false,
            ),
        );
        await click("Review fighters");
        expect(screen.getAllByText("Watch pistol")).toHaveLength(2);
    } finally {
        reads.mockImplementation((url) => quote(url));
    }
});

test("Back and Forward restore each fighter’s position without changing browser settings", async () => {
    const move = vi.fn();
    vi.stubGlobal("scrollTo", move);
    const restoration = history.scrollRestoration;
    render(<Alliances {...props} />);
    await review();
    await click("Customise 2 fighters");
    vi.stubGlobal("scrollY", 345);
    await click("Next fighter");
    vi.stubGlobal("scrollY", 220);
    window.dispatchEvent(new Event("scroll"));
    vi.stubGlobal("scrollY", 0);
    await act(async () => history.back());
    await waitFor(() => expect(location.search).toContain("step=fighter-1"));
    await waitFor(() => expect(move).toHaveBeenCalledWith(0, 345));
    await act(async () => history.forward());
    await waitFor(() => expect(move).toHaveBeenCalledWith(0, 220));
    expect(history.scrollRestoration).toBe(restoration);
});

test("repeatable formation slots keep each copy on review and payment", async () => {
    const repeated = { ...question, maximum: 2, minimum: 2, repeats: true };
    reads.mockImplementation((url) => {
        const choices = JSON.parse(url.searchParams.get("choices")!);
        return json({
            displayRevision: ally.displayRevision,
            questions: [repeated],
            complete: choices.relic?.length === 2,
            revision: "with-group",
            formationRevision: "terms",
            profiles: [],
        });
    });
    try {
        render(
            <Alliances
                {...props}
                allies={[{ ...ally, fighters: [] }]}
                onNavigate={navigate}
            />,
        );
        await click("Review alliance");
        const add = await screen.findByRole("button", {
            name: "Add Medallion",
        });
        await userEvent.click(add);
        await userEvent.click(add);
        expect(add.hasAttribute("disabled")).toBe(true);
        await click("Remove Medallion");
        expect(screen.getByText(/1 selected/)).toBeTruthy();
        await userEvent.click(add);
        await waitFor(() =>
            expect(
                button("Pay 250¢ and form alliance").hasAttribute("disabled"),
            ).toBe(false),
        );
        await click("Pay 250¢ and form alliance");
        const picks = JSON.parse(bodies[0].get("choices")!);
        expect(picks.relic).toEqual(["medallion", "medallion"]);
        expect(choiceNames([repeated], picks)).toEqual(["2 × Medallion"]);
    } finally {
        reads.mockImplementation((url) => quote(url));
    }
});

test("collects formation choices before either route and can defer recruitment", async () => {
    post.mockImplementationOnce(async () => saved(props.href));
    render(<Alliances {...props} onNavigate={navigate} />);
    await click("Review alliance");
    expect(button("Customise 2 fighters").hasAttribute("disabled")).toBe(true);
    expect(button("Pay 250¢ and form alliance").hasAttribute("disabled")).toBe(
        true,
    );
    expect(screen.getByText("500¢ → 250¢")).toBeTruthy();
    expect(screen.getByText("900¢ → 1,150¢")).toBeTruthy();
    expect(screen.getByText("Wrap-up")).toBeTruthy();
    await userEvent.click(
        await screen.findByRole("radio", { name: "Medallion" }),
    );
    await click("Pay 250¢ and form alliance");
    expect(navigate).toHaveBeenCalledWith(props.href);
    expect(Object.fromEntries(bodies[0])).toEqual({
        request_key: "original-key",
        ally: "harbour",
        intent: "form",
        choices: '{"relic":["medallion"]}',
        members: "[]",
        revision: "terms",
        csrfmiddlewaretoken: "token",
    });
});

test("shows each preview, retains independent kit through Back and reload, and pays once", async () => {
    const first = render(<Alliances {...props} onNavigate={navigate} />);
    await review();
    await click("Customise 2 fighters");
    expect(location.search).toContain("step=fighter-1");
    expect(
        screen.getByRole("navigation", { name: "Alliance progress" }),
    ).toBeTruthy();
    expect(screen.queryByRole("combobox", { name: "Go to step" })).toBeNull();
    expect(await screen.findByText("Watch rifle")).toBeTruthy();
    await userEvent.click(screen.getByRole("radio", { name: "Pistol" }));
    expect(await screen.findByText("Watch pistol")).toBeTruthy();
    await click("Next fighter");
    expect(location.search).toContain("step=fighter-2");
    expect(screen.getByText("Watch rifle")).toBeTruthy();
    await act(async () => {
        history.back();
    });
    await waitFor(() => expect(location.search).toContain("step=fighter-1"));
    expect(
        (screen.getByRole("radio", { name: "Pistol" }) as HTMLInputElement)
            .checked,
    ).toBe(true);
    first.unmount();
    render(<Alliances {...props} onNavigate={navigate} />);
    expect(await screen.findByText("Watch pistol")).toBeTruthy();
    await click("Next fighter");
    await click("Review fighters");
    expect(screen.getByText("Watch rifle")).toBeTruthy();
    expect(screen.getByText("Watch pistol")).toBeTruthy();
    expect(bodies).toHaveLength(0);
    await click("Pay 250¢ and add fighters");
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
    expect(bodies[0].get("intent")).toBe("form_and_hire");
    expect(bodies[0].get("revision")).toBe("with-group");
    expect(JSON.parse(bodies[0].get("members")!)).toEqual([
        { line: "guards", ordinal: 1, options: ["pistol"] },
        { line: "guards", ordinal: 2, options: ["rifle"] },
    ]);
});

test("search matches apostrophes in ally and fighter names", async () => {
    const allies = ["Harbour", "House Ko’iron", "Docks", "Depot"].map(
        (name, i) => ({
            ...ally,
            name,
            key: String(i),
            fighters: [{ ...guards[0], name: "King's guard" }],
        }),
    );
    render(<Alliances {...props} allies={allies} />);
    const search = screen.getByRole("searchbox");
    for (const filter of ["ko'iron", "koiron", "kings guard"]) {
        await userEvent.clear(search);
        await userEvent.type(search, filter);
        expect(screen.getByRole("radio", { name: /Ko’iron/ })).toBeTruthy();
    }
});

test("leaving a rejected offer clears its errors and Cancel discards all the drafts", async () => {
    const allies = [ally, { ...ally, key: "docks", name: "Docks" }];
    post.mockResolvedValueOnce(
        json({ errors: { __all__: ["Choose again."] } }, 422),
    );
    render(<Alliances {...props} allies={allies} onNavigate={navigate} />);
    await review();
    await click("Pay 250¢ and form alliance");
    await screen.findByText("Choose again.");
    await userEvent.click(
        screen.getByRole("link", { name: /Choose alliance/ }),
    );
    await userEvent.click(screen.getByRole("radio", { name: /Docks/ }));
    expect(screen.queryByText("Choose again.")).toBeNull();
    expect(sessionStorage.length).toBe(1);
    await click("Cancel");
    expect(sessionStorage.length).toBe(0);
});

test("a bookmarked fighter step explains an unaffordable tithe", async () => {
    history.replaceState(null, "", props.href + "?ally=harbour&step=fighter-1");
    render(<Alliances {...props} credits={80} />);
    await screen.findByText("Watch rifle");
    expect(
        screen.getByText("You need 170¢ more to form this alliance."),
    ).toBeTruthy();
    expect(button("Next fighter").hasAttribute("disabled")).toBe(true);
});

test("an expired preview links back to this step after signing in", async () => {
    history.replaceState(null, "", props.href + "?ally=harbour&step=form");
    reads.mockImplementationOnce(() =>
        json({ error: "Session expired." }, 401),
    );
    render(<Alliances {...props} />);
    await screen.findByText("Session expired.");
    const link = screen.getByRole("link", {
        name: "Sign in again",
    }) as HTMLAnchorElement;
    expect(new URL(link.href).searchParams.get("next")).toBe(
        location.pathname + location.search,
    );
    expect(screen.queryByText("Reset choices")).toBeNull();
});

test("a payment refused for an expired session offers reload instead of paying again", async () => {
    post.mockResolvedValueOnce(json({}, 403));
    render(<Alliances {...props} onNavigate={navigate} />);
    await review();
    await click("Pay 250¢ and form alliance");
    const reload = await screen.findByRole("button", { name: "Reload form" });
    expect(screen.queryByRole("button", { name: /Pay 250/ })).toBeNull();
    expect(
        screen.queryByRole("button", { name: "Customise 2 fighters" }),
    ).toBeNull();
    expect(
        reload.closest("form")?.querySelector('button[type="submit"]'),
    ).toBeNull();
    await userEvent.click(reload);
    expect(navigate).toHaveBeenCalledWith(location.pathname + location.search);
    expect(post).toHaveBeenCalledTimes(1);
});

test("a retry after sign-out can reload the saved submission", async () => {
    post.mockRejectedValueOnce(new Error("lost")).mockResolvedValueOnce(
        json({}, 401),
    );
    render(<Alliances {...props} onNavigate={navigate} />);
    await review();
    await click("Pay 250¢ and form alliance");
    await click("Retry save");
    await screen.findByRole("button", { name: "Reload form" });
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    await click("Reload form");
    expect(navigate).toHaveBeenCalledWith(location.pathname + location.search);
    expect(sessionStorage.getItem(props.recoveryKey)).toContain("original-key");
});

test("only a final refusal for the lost payment lets the player review changes", async () => {
    const refusal = {
        errors: { __all__: ["The terms have changed."] },
        terminal: true,
    };
    post.mockRejectedValueOnce(new Error("lost response"))
        .mockResolvedValueOnce(json({ ...refusal, requestKey: "another" }, 409))
        .mockResolvedValueOnce(
            json(
                { ...refusal, terminal: false, requestKey: props.requestKey },
                409,
            ),
        )
        .mockResolvedValueOnce(
            json({ ...refusal, requestKey: props.requestKey }, 409),
        );
    const first = render(<Alliances {...props} onNavigate={navigate} />);
    await review();
    await click("Pay 250¢ and form alliance");
    first.unmount();
    render(<Alliances {...props} requestKey="new-key" onNavigate={navigate} />);
    for (let attempt = 0; attempt < 3; attempt++) {
        await click("Retry save");
        expect(bodies.at(-1)?.toString()).toBe(bodies[0].toString());
        expect(sessionStorage.getItem(props.recoveryKey)).toContain(
            "original-key",
        );
    }
    expect(vi.mocked(fetch).mock.calls.at(-1)?.[0]).toBe(
        props.commandHref + "?recover=1",
    );
    await click("Review changes");
    expect(bodies).toHaveLength(4);
    expect(navigate).toHaveBeenCalledWith(props.href);
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("blocks both routes on a shortfall and cancels without saving", async () => {
    render(<Alliances {...props} credits={249} onNavigate={navigate} />);
    expect(screen.getByText("250¢ · 1¢ short")).toBeTruthy();
    await click("Review alliance");
    await userEvent.click(
        await screen.findByRole("radio", { name: "Medallion" }),
    );
    expect(
        screen.getByText("You need 1¢ more to form this alliance."),
    ).toBeTruthy();
    expect(screen.queryByText(/249¢ →/)).toBeNull();
    expect(button("Pay 250¢ and form alliance").hasAttribute("disabled")).toBe(
        true,
    );
    expect(button("Customise 2 fighters").hasAttribute("disabled")).toBe(true);
    await click("Cancel");
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
    expect(sessionStorage.length).toBe(0);
    expect(bodies).toHaveLength(0);
});

test("an interrupted formation retains its original identity and labels after reload", async () => {
    post.mockRejectedValueOnce(new Error("lost response"));
    const first = render(<Alliances {...props} onNavigate={navigate} />);
    await review();
    await click("Pay 250¢ and form alliance");
    expect(
        await screen.findByText("Form alliance with Harbour escort for 250¢"),
    ).toBeTruthy();
    expect(sessionStorage.getItem(props.recoveryKey)).not.toContain("token");
    first.unmount();
    render(
        <Alliances
            {...props}
            mode="active"
            active={active}
            requestKey="new-key"
            csrfToken="renewed"
            onNavigate={navigate}
        />,
    );
    expect(screen.getByText("Medallion")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Add delegation" })).toBeNull();
    await click("Retry save");
    expect(Object.fromEntries(bodies[1])).toEqual({
        ...Object.fromEntries(bodies[0]),
        csrfmiddlewaretoken: "renewed",
    });
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
    expect(sessionStorage.length).toBe(0);
});

test("changing choices cannot authorise a tithe that was never displayed", async () => {
    render(<Alliances {...props} onNavigate={navigate} />);
    await click("Review alliance");
    const relic = await screen.findByRole("radio", { name: "Medallion" });
    reads.mockImplementationOnce((url) => quote(url, false, "higher-tithe"));
    await userEvent.click(relic);
    await screen.findByRole("button", { name: "Review changes" });
    expect(document.activeElement).toBe(
        screen.getByRole("heading", { name: "Review alliance changes" }),
    );
    expect(screen.queryByRole("button", { name: /Pay 250/ })).toBeNull();
    await click("Review changes");
    expect(navigate).toHaveBeenCalledWith(
        props.href + "?ally=harbour&step=form",
    );
    expect(bodies).toHaveLength(0);
});

test("a stale quote returns to the current alliance without trying to pay again", async () => {
    post.mockResolvedValueOnce(
        json({ errors: { __all__: ["The terms have changed."] } }, 409),
    );
    render(<Alliances {...props} onNavigate={navigate} />);
    await review();
    await click("Pay 250¢ and form alliance");
    expect(await screen.findByText("The terms have changed.")).toBeTruthy();
    await click("Review changes");
    expect(navigate).toHaveBeenCalledWith(props.href);
    expect(bodies).toHaveLength(1);
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("deferred recruitment adds the whole group without a second tithe", async () => {
    reads.mockImplementationOnce((url) => quote(url, true));
    render(
        <Alliances
            {...props}
            mode="active"
            active={active}
            onNavigate={navigate}
        />,
    );
    const rules = screen.getByText("Alliance rules").closest("details");
    expect(rules?.open).toBe(false);
    expect(screen.getByText("Medallion").closest("details")).toBeNull();
    expect(
        screen.getByRole("link", { name: "Done" }).getAttribute("href"),
    ).toBe(props.gangHref);
    await click("Add delegation");
    await waitFor(() =>
        expect(button("Next fighter").hasAttribute("disabled")).toBe(false),
    );
    await click("Next fighter");
    await click("Review fighters");
    await click("Add 2 fighters");
    expect(bodies[0].get("intent")).toBe("hire");
    expect(bodies[0].get("choices")).toBe("{}");
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
});

test("a deferred kit survives a new balance but never crosses agreements", async () => {
    const current = { ...props, mode: "active" as const, active };
    const first = render(<Alliances {...current} onNavigate={navigate} />);
    await click("Add delegation");
    await screen.findByText("Watch rifle");
    reads.mockImplementationOnce((url) => quote(url, true, "changed-balance"));
    await userEvent.click(screen.getByRole("radio", { name: "Pistol" }));
    await screen.findByRole("button", { name: "Review changes" });
    await click("Review changes");
    first.unmount();
    const updated = {
        ...current,
        credits: 600,
        active: { ...active, revision: "new-payment-revision" },
        allies: [{ ...ally, displayRevision: "changed-balance" }],
    };
    reads.mockImplementationOnce((url) => quote(url, true, "changed-balance"));
    const second = render(<Alliances {...updated} />);
    expect(await screen.findByText("Watch pistol")).toBeTruthy();
    second.unmount();
    render(
        <Alliances
            {...current}
            active={{ ...active, id: "second-agreement" }}
        />,
    );
    expect(await screen.findByText("Watch rifle")).toBeTruthy();
    expect(bodies).toHaveLength(0);
});

test("breaking requires a second confirmation on the agreed terms", async () => {
    render(
        <Alliances
            {...props}
            mode="active"
            active={{ ...active, members: ["Silk"], canRecruit: false }}
            onNavigate={navigate}
        />,
    );
    await click("Break alliance (250¢)");
    expect(bodies).toHaveLength(0);
    expect(screen.getByText("Silk")).toBeTruthy();
    expect(screen.getByText("Remove the medallion.")).toBeTruthy();
    expect(screen.getByText("900¢ → 650¢")).toBeTruthy();
    await click("Pay 250¢ and break alliance");
    expect(bodies[0].get("revision")).toBe(active.revision);
    expect(bodies[0].get("intent")).toBe("break");
    expect(navigate).toHaveBeenCalledWith(props.gangHref);
});

test("readers can see the agreement without being offered owner controls", () => {
    render(
        <Alliances {...props} mode="active" active={active} canEdit={false} />,
    );
    expect(screen.getByText("Harbour escort")).toBeTruthy();
    expect(screen.getByText("Medallion")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Add delegation" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Break alliance/ })).toBeNull();
    expect(reads).not.toHaveBeenCalled();
});

test("a non-repeatable power cannot be chosen again in another set", async () => {
    const groups = [1, 2].map((number) => ({
        choose: "one" as const,
        offersChoice: true,
        options: ["Echo", "Spark", "Cloud"].map((name, index) => ({
            name,
            key: name + number,
            price: 0,
            totalPrice: 0,
            default: index + 1 === number,
            exclusivePickKeys: [name],
        })),
    }));
    const fighters = [{ ...guards[0], groups }];
    render(<Alliances {...props} allies={[{ ...ally, fighters }]} />);
    await review();
    await click("Customise 1 fighter");
    const options = (name: string) =>
        screen.getAllByRole("radio", {
            name: new RegExp(name),
        }) as HTMLInputElement[];
    expect(options("Echo")[0].checked).toBe(true);
    expect(options("Echo")[1].disabled).toBe(true);
    expect(options("Spark")[0].disabled).toBe(true);
    await userEvent.click(options("Cloud")[0]);
    expect(options("Echo")[1].disabled).toBe(false);
    expect(options("Cloud")[1].disabled).toBe(true);
});

test("previous injuries remain reachable after losing the last delegate", () => {
    render(
        <Alliances
            {...props}
            mode="closed"
            active={null}
            canEdit={false}
            allies={[]}
            history={[{ name: "Guard 2 · Rifle", href: "/injury/" }]}
            permissionHref="/permission/"
        />,
    );
    const injury = screen.getByRole("link", {
        name: "View injury for Guard 2 · Rifle",
    });
    expect(injury.getAttribute("href")).toBe("/injury/");
    expect(injury.textContent).toBe("View injury");
    expect(screen.getByText("Guard 2 · Rifle")).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Allow a new alliance" })
            .getAttribute("href"),
    ).toBe("/permission/");
    expect(
        screen.queryByRole("button", { name: "Review alliance" }),
    ).toBeNull();
});

test("a new recipient clears dependent selections without resetting unrelated picks", () => {
    const values = { fighter: ["A"], power: ["Echo"], relic: ["medallion"] };
    const power = { ...question, key: "power", target_key: "fighter" };
    expect(choose([question, power], values, "fighter", ["B"])).toEqual({
        fighter: ["B"],
        relic: ["medallion"],
    });
});
