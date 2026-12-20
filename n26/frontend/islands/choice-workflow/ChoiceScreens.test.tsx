import { act, render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ChoiceScreens } from "../../choices/ChoiceScreens";
import type { ChoiceWorkflowProps as Page } from "../../choices/ChoiceWorkflow";
import { arrivalFixture, json, props } from "../../test/choiceWorkflow";

const scope = "actor:gang";
const base = "/gang/next/";
const href = base + "?ask=A&ask=B&next=%2Fedit%2F";
const pickerPath = "/gang/choose/B/";
const pickerHref = pickerPath + "?return=" + encodeURIComponent(href);
const rolledHref = pickerHref + "&roll=event";
function questions(key: string, picked = false): Page {
    const page = arrivalFixture(["A", "B"]);
    page.title = "Starting choices for Vex";
    page.action = href;
    page.commandHref = href.replace(base, base + "command/");
    page.recoveryHref = href + "&recover=1";
    page.recoveryKey = "n26-arrivals:" + scope;
    Object.assign(page.values, {
        request_key: key,
        __choice_scope: scope,
        __choice_revision: JSON.stringify({
            A: "old",
            B: picked ? "changed" : "original",
        }),
    });
    const question = page.blocks![0].questions[1];
    question.rollHref = pickerHref;
    question.settled = picked;
    question.chosen = picked ? "Extra armour" : null;
    question.offer.takesSeveral = true;
    const option = question.offer.groups[0].options[0];
    option.current = picked;
    option.control = picked ? "both" : "choose";
    return page;
}
function picker(key: string, rolled = false): Page {
    const commandHref = pickerPath + "command/";
    return {
        ...props,
        back: href,
        action: pickerHref,
        commandHref,
        recoveryKey: "n26-choice:" + scope + ":B",
        recoveryHref: (rolled ? rolledHref : pickerHref) + "&recover=1",
        arrivalRecoveryKey: "n26-arrivals:" + scope,
        roll: rolled
            ? {
                  key: "event",
                  total: 3,
                  faces: [3],
                  entered: true,
                  threshold: false,
                  dice: "D6",
                  landed: ["Extra armour"],
                  applied: "",
                  add: { name: "Extra armour", key: "armour" },
              }
            : null,
        rollTable: rolled ? null : props.rollTable,
        values: {
            ...props.values,
            request_key: key,
            roll: rolled ? "event" : "",
            returning: href,
            __choice_scope: scope,
            __choice_command: commandHref,
            __choice_revision: "first",
        },
    };
}
function start(page: Page) {
    history.replaceState(null, "", page.action);
    return render(<ChoiceScreens {...page} />);
}
const button = (name: string) => screen.getByRole("button", { name });
const answer = () =>
    within(screen.getByRole("group", { name: "A for Vex" })).getByRole(
        "radio",
    ) as HTMLInputElement;
const link = () => screen.getByRole("link", { name: "Roll for this choice" });
const token = () =>
    document.querySelector<HTMLInputElement>("[name=request_key]")!.value;
afterEach(() => {
    history.replaceState(null, "", "/");
    sessionStorage.clear();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

test("keeps unanswered questions while adding and removing supplies", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(json({ nextUrl: href }))
        .mockResolvedValueOnce(json({ page: questions("second", true) }))
        .mockResolvedValueOnce(json({ nextUrl: href }))
        .mockResolvedValueOnce(json({ page: questions("third") }));
    vi.stubGlobal("fetch", fetch);
    start(questions("first"));
    const radio = answer();
    await userEvent.click(radio);
    expect(screen.getByText("Choose B to continue.")).toBeTruthy();
    await userEvent.click(button("Add Extra armour"));
    await waitFor(() => expect(token()).toBe("second"));
    expect(answer()).toBe(radio);
    expect(radio.checked).toBe(true);
    expect((button("Continue") as HTMLButtonElement).disabled).toBe(false);
    await userEvent.click(button("Remove Extra armour"));
    await waitFor(() => expect(token()).toBe("third"));
    expect(answer()).toBe(radio);
    expect(radio.checked).toBe(true);
    expect((button("Continue") as HTMLButtonElement).disabled).toBe(true);
    expect(fetch.mock.calls.map(([, options]) => options.method)).toEqual([
        "POST",
        "GET",
        "POST",
        "GET",
    ]);
    const remove = fetch.mock.calls[2][1].body as URLSearchParams;
    expect(remove.get("choice")).toBe("B");
    expect(remove.get("remove")).toBe("armour");
    expect(remove.get("request_key")).toBe("second");
    expect(JSON.parse(remove.get("selection")!)).toEqual({ A: "armour" });
});

test("records a roll and applies it without replacing the picker", async () => {
    const updated = picker("applied");
    updated.messages = [{ tone: "success", text: "Added extra armour." }];
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(json({ nextUrl: rolledHref }))
        .mockResolvedValueOnce(json({ page: picker("rolled", true) }))
        .mockResolvedValueOnce(json({ nextUrl: pickerHref }))
        .mockResolvedValueOnce(json({ page: updated }));
    vi.stubGlobal("fetch", fetch);
    start(picker("first"));
    const done = screen.getByRole("link", { name: "Done" });
    await userEvent.type(screen.getByRole("spinbutton"), "3{Enter}");
    await waitFor(() => expect(token()).toBe("rolled"));
    expect(location.search).toContain("roll=event");
    expect(screen.getByRole("link", { name: "Done" })).toBe(done);
    await userEvent.click(button("Add Extra armour"));
    expect(await screen.findByText("Added extra armour.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Done" })).toBe(done);
    expect(token()).toBe("applied");
    expect(location.search).not.toContain("roll=event");
    const body = fetch.mock.calls[2][1].body as URLSearchParams;
    expect(body.get("request_key")).toBe("rolled");
    expect(body.get("roll")).toBe("event");
    expect(body.get("thing")).toBe("armour");
});

test("a failed read after a confirmed roll retries only the read", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(json({ nextUrl: rolledHref }))
        .mockResolvedValueOnce(json({}, 503))
        .mockResolvedValueOnce(json({ page: picker("ready", true) }));
    vi.stubGlobal("fetch", fetch);
    const page = picker("first");
    start(page);
    await userEvent.click(button("Roll a D6"));
    const retry = await screen.findByRole("button", { name: "Try again" });
    expect(location.search).toContain("roll=event");
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
    expect(screen.queryByText("Retry save")).toBeNull();
    expect(document.querySelector("form")?.closest("[inert]")).toBeTruthy();
    await userEvent.click(retry);
    await waitFor(() => expect(token()).toBe("ready"));
    expect(fetch.mock.calls.map(([, options]) => options.method)).toEqual([
        "POST",
        "GET",
        "GET",
    ]);
    expect(fetch.mock.calls[1][0]).toBe(fetch.mock.calls[2][0]);
    expect(fetch.mock.calls[2][1]).toMatchObject({
        credentials: "same-origin",
        redirect: "manual",
        cache: "no-store",
        headers: { Accept: "application/json" },
    });
});

test("the roll link and Back restore only compatible answers", async () => {
    vi.stubGlobal("scrollTo", vi.fn());
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(json({ page: picker("picker") }))
        .mockResolvedValueOnce(json({ page: questions("returned") }));
    vi.stubGlobal("fetch", fetch);
    start(questions("first"));
    await userEvent.click(answer());
    await userEvent.click(link());
    await waitFor(() => expect(token()).toBe("picker"));
    expect(location.pathname).toBe(pickerPath);
    act(() => {
        history.back();
    });
    await waitFor(() => expect(token()).toBe("returned"));
    expect(answer().checked).toBe(true);
    expect(
        fetch.mock.calls.every(([, options]) => options.method === "GET"),
    ).toBe(true);
});

test.each(["changed", "unavailable"])(
    "drops an answer when its choice is %s",
    async (reason) => {
        const next = questions("fresh");
        if (reason === "changed")
            next.values.__choice_revision = JSON.stringify({
                A: "new",
                B: "original",
            });
        else
            next.blocks![0].questions[0].offer.groups[0].options[0].key =
                "another";
        vi.stubGlobal(
            "fetch",
            vi
                .fn()
                .mockResolvedValueOnce(json({ page: picker("picker") }))
                .mockResolvedValueOnce(json({ page: next })),
        );
        start(questions("first"));
        await userEvent.click(answer());
        await userEvent.click(link());
        await waitFor(() => expect(token()).toBe("picker"));
        await userEvent.click(screen.getByRole("link", { name: "Done" }));
        await waitFor(() => expect(token()).toBe("fresh"));
        expect(answer().checked).toBe(false);
    },
);

test.each(["actor", "wrong roll", "old key", "wrong command", "bad offer"])(
    "a response with %s cannot replace the displayed choices",
    async (reason) => {
        const broken = picker("picker");
        if (reason === "actor") broken.values.__choice_scope = "other:gang";
        if (reason === "wrong roll") broken.roll = picker("picker", true).roll;
        if (reason === "old key") broken.values.request_key = "first";
        if (reason === "wrong command") broken.commandHref = "/other/command/";
        if (reason === "bad offer")
            broken.offer = { ...broken.offer!, groups: null! };
        vi.stubGlobal(
            "fetch",
            vi.fn().mockResolvedValueOnce(json({ page: broken })),
        );
        start(questions("first"));
        await userEvent.click(answer());
        await userEvent.click(link());
        await userEvent.click(
            await screen.findByRole("button", { name: "Stay here" }),
        );
        expect(token()).toBe("first");
        expect(answer().checked).toBe(true);
        expect(location.pathname).toBe(base);
    },
);

test("points to each invalid control and clears its message on edit", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValueOnce(
                json(
                    { errors: { rolled: ["You cannot roll 8 on a D6."] } },
                    422,
                ),
            ),
    );
    start(picker("first"));
    const field = screen.getByRole("spinbutton");
    await userEvent.type(field, "8{Enter}");
    expect(
        await screen.findByText("Please fix 1 issue in the form."),
    ).toBeTruthy();
    expect(field.getAttribute("aria-invalid")).toBe("true");
    expect(document.activeElement).toBe(field);
    expect(
        document.getElementById(field.getAttribute("aria-describedby")!)
            ?.textContent,
    ).toBe("You cannot roll 8 on a D6.");
    await userEvent.clear(field);
    expect(field.hasAttribute("aria-invalid")).toBe(false);
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
});

test("signing in after a confirmed roll returns to the recorded event", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValueOnce(json({ nextUrl: rolledHref }))
            .mockResolvedValueOnce(json({}, 401)),
    );
    start(picker("first"));
    await userEvent.click(button("Roll a D6"));
    const login = await screen.findByRole("link", { name: "Sign in" });
    expect(
        new URL((login as HTMLAnchorElement).href).searchParams.get("next"),
    ).toBe(rolledHref);
    expect(screen.queryByText("Retry save")).toBeNull();
});

test("a question refusal labels its group until its answer changes", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValueOnce(
                json(
                    { errors: { "selection:A": ["Choose a current option."] } },
                    422,
                ),
            ),
    );
    const page = questions("first", true);
    const group = page.blocks![0].questions[0].offer.groups[0];
    group.options.push({ ...group.options[0], key: "other", name: "Spare" });
    start(page);
    const area = screen.getByRole("group", { name: "A for Vex" });
    await userEvent.click(
        within(area).getByRole("radio", { name: /Extra armour/ }),
    );
    await userEvent.click(button("Continue"));
    expect(
        await within(area).findByText("Choose a current option."),
    ).toBeTruthy();
    expect(area.getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    await userEvent.click(within(area).getByRole("radio", { name: /Spare/ }));
    expect(screen.queryByText("Choose a current option.")).toBeNull();
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
});

test("reviewing a conflict loads the saved pick and keeps a different answer", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            json(
                {
                    code: "choice_unavailable",
                    errors: { __all__: ["A choice has changed."] },
                },
                409,
            ),
        )
        .mockResolvedValueOnce(json({ page: questions("latest", true) }));
    vi.stubGlobal("fetch", fetch);
    start(questions("first"));
    await userEvent.click(answer());
    await userEvent.click(button("Add Extra armour"));
    await userEvent.click(
        await screen.findByRole("button", { name: "Review choices" }),
    );
    await waitFor(() => expect(token()).toBe("latest"));
    expect(screen.getByText("Chosen: Extra armour")).toBeTruthy();
    expect(answer().checked).toBe(true);
    expect((button("Continue") as HTMLButtonElement).disabled).toBe(false);
    expect(fetch.mock.calls.map(([, options]) => options.method)).toEqual([
        "POST",
        "GET",
    ]);
});
test("continues through an empty batch by reading the next screen", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(json({ nextUrl: base + "?ask=gone" }))
        .mockResolvedValueOnce(json({ nextUrl: href }))
        .mockResolvedValueOnce(json({ page: questions("next") }));
    vi.stubGlobal("fetch", fetch);
    start(picker("first"));
    await userEvent.click(button("Add Extra armour again"));
    await waitFor(() => expect(token()).toBe("next"));
    expect(location.pathname).toBe(base);
    expect(fetch.mock.calls.map(([, options]) => options.method)).toEqual([
        "POST",
        "GET",
        "GET",
    ]);
});
