import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import {
    SaveScenario,
    type SaveScenarioProps,
} from "../../scenarios/SaveScenario";

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

const page: SaveScenarioProps = {
    action: "/n26/campaigns/dust/scenario/save/?deployment_pick=3",
    cancelUrl: "/n26/campaigns/dust/scenario/?deployment=6&crew=2#scenario",
    csrfToken: "csrf",
    requestKey: "9db976dd-3e3e-4392-84ee-dfa3dd31a1bd",
    recoveryKey: "save-scenario:player:dust",
    reviewUrl:
        "/n26/campaigns/dust/scenario/save/?deployment_pick=3&deployment=6&crew=2",
    title: "Save scenario",
    lead: "Give this scenario a name and save it to the Dust Falls campaign log.",
    submitLabel: "Save scenario",
    errors: [],
    name: {
        label: "Scenario name *",
        help: "Use a name you and the other players will recognise.",
        value: "",
        errors: [],
        maxLength: 200,
    },
    components: [
        { name: "deployment", value: "6" },
        { name: "crew", value: "2" },
    ],
    scenario: {
        tone: "ready",
        message: "",
        rows: [
            { heading: "Deployment", label: "Chance Encounter" },
            { heading: "Crew", label: "Reinforcements" },
        ],
    },
    breadcrumbs: [
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        { label: "Save scenario" },
    ],
};

function sections() {
    return [...document.querySelectorAll("section")];
}

it("shows the scenario and posts the name with its components", () => {
    render(<SaveScenario {...page} />);
    expect(
        screen.getByRole("heading", { level: 1, name: "Save scenario" }),
    ).toBeTruthy();
    expect(screen.getByText("Chance Encounter")).toBeTruthy();
    expect(screen.getByText("Reinforcements")).toBeTruthy();
    const cards = sections().filter((section) =>
        section.className.includes("n26-form-section-card"),
    );
    expect(cards).toHaveLength(2);
    expect(cards[0].parentElement).toBe(cards[1].parentElement);
    expect(cards[0].parentElement?.className).toContain("space-y-8");
    expect(cards[0].querySelector("h2")?.textContent).toBe("Scenario");
    expect(
        screen.getByRole("heading", { level: 1 }).closest("section"),
    ).toBeNull();
    expect(
        screen
            .getByRole("button", { name: "Save scenario" })
            .closest("section"),
    ).toBeNull();
    fireEvent.change(screen.getByRole("textbox", { name: "Scenario name *" }), {
        target: { value: "The sump crossing" },
    });
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save scenario",
    }).form!;
    expect(form.getAttribute("action")).toBe(page.action);
    expect([...new FormData(form)]).toEqual([
        ["csrfmiddlewaretoken", "csrf"],
        ["request_key", page.requestKey],
        ["deployment", "6"],
        ["crew", "2"],
        ["name", "The sump crossing"],
    ]);
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(page.cancelUrl);
});

it("keeps the scenario name when Django rejects the save", async () => {
    const fetch = vi.fn().mockResolvedValue(
        Response.json(
            {
                errors: {
                    name: ["Enter a scenario name of up to 200 characters."],
                },
            },
            { status: 422 },
        ),
    );
    vi.stubGlobal("fetch", fetch);
    render(<SaveScenario {...page} />);
    const name = screen.getByRole<HTMLInputElement>("textbox", {
        name: "Scenario name *",
    });
    fireEvent.change(name, { target: { value: "Grudge" } });
    fireEvent.click(screen.getByRole("button", { name: "Save scenario" }));
    expect(
        await screen.findByText(
            "Enter a scenario name of up to 200 characters.",
        ),
    ).toBeTruthy();
    const described = name.getAttribute("aria-describedby")?.split(" ") ?? [];
    expect(
        described.some((id) =>
            document
                .getElementById(id)
                ?.textContent?.includes(
                    "Enter a scenario name of up to 200 characters.",
                ),
        ),
    ).toBe(true);
    expect(name.value).toBe("Grudge");
    expect(fetch.mock.calls[0][1].body.get("name")).toBe("Grudge");
    expect(fetch.mock.calls[0][1].body.get("deployment")).toBe("6");
    expect(fetch.mock.calls[0][1].body.get("request_key")).toBe(
        page.requestKey,
    );
});

it("retries a lost save with the same name and request key", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("Connection lost"))
        .mockResolvedValueOnce(
            Response.json({
                nextUrl:
                    "/n26/campaigns/dust/scenario/?deployment=6&crew=2#scenario",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const first = render(<SaveScenario {...page} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Scenario name *" }), {
        target: { value: "Dust-up at the sump" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save scenario" }));
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    render(
        <SaveScenario
            {...page}
            requestKey="11111111-1111-4111-8111-111111111111"
            csrfToken="fresh"
        />,
    );
    expect(
        screen.getByRole<HTMLInputElement>("textbox", {
            name: "Scenario name *",
        }).value,
    ).toBe("Dust-up at the sump");
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    const body = fetch.mock.calls[1][1].body;
    expect(body.get("request_key")).toBe(page.requestKey);
    expect(body.get("name")).toBe("Dust-up at the sump");
    expect(body.get("deployment")).toBe("6");
    expect(body.get("csrfmiddlewaretoken")).toBe("fresh");
});

it("does not apply an unconfirmed save to a different scenario", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockRejectedValue(new TypeError("Connection lost")),
    );
    const first = render(<SaveScenario {...page} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Scenario name *" }), {
        target: { value: "Dust-up at the sump" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save scenario" }));
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    render(
        <SaveScenario
            {...page}
            recoveryKey="save-scenario:other-scenario"
            components={[
                { name: "deployment", value: "1" },
                { name: "crew", value: "3" },
            ]}
            scenario={{
                tone: "ready",
                message: "",
                rows: [{ heading: "Deployment", label: "Face Off" }],
            }}
        />,
    );
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save scenario",
    }).form!;
    expect(new FormData(form).get("deployment")).toBe("1");
    expect(new FormData(form).get("name")).toBe("");
    expect(screen.getByText("Face Off")).toBeTruthy();
});

it("reviews the scenario that is on the page", async () => {
    const replace = vi.fn();
    const current = window.location;
    vi.stubGlobal("location", {
        href: current.href,
        origin: current.origin,
        replace,
        assign: vi.fn(),
    });
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            Response.json(
                {
                    errors: {
                        __all__: [
                            "These fields could not be matched to the earlier save. Review the current form.",
                        ],
                    },
                },
                { status: 409 },
            ),
        ),
    );
    render(<SaveScenario {...page} />);
    fireEvent.click(screen.getByRole("button", { name: "Save scenario" }));
    fireEvent.click(
        await screen.findByRole("button", { name: "Review current form" }),
    );
    expect(replace).toHaveBeenCalledWith(page.reviewUrl);
});
