import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi, afterEach } from "vitest";
import { PhaseCredits, type PhaseCreditsProps } from "./PhaseCredits";

const props: PhaseCreditsProps = {
    gang: "Ash Choir",
    campaign: "Cinder Road",
    campaignHref: "/campaign/",
    action: "/phase-credits/",
    recoveryKey: "phase-credits:arbitrator:campaign:gang",
    csrfToken: "csrf",
    arbitrator: true,
    payments: [{ id: "adjustment", label: "250¢ · Downtime" }],
    awards: [
        {
            entry: "entry",
            name: "Downtime",
            cycle: "Cycle 4",
            terms: "250¢",
            eligible: false,
            receipt: null,
        },
    ],
};
afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});
test("an arbitrator links a previous adjustment with a note", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(
            Response.json(
                { error: "Select an unused credit adjustment." },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", fetch);
    const user = userEvent.setup();
    render(<PhaseCredits {...props} />);
    expect(
        screen.getByRole("button", { name: "Grant Downtime credits" }),
    ).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Already paid?" }));
    await user.click(screen.getByRole("radio", { name: "250¢ · Downtime" }));
    expect(screen.getByLabelText("Reason")).toHaveProperty("value", "");
    await user.type(screen.getByLabelText("Reason"), "Paid at the table");
    await user.click(
        screen.getByRole("button", { name: "Mark as already paid" }),
    );
    expect((await screen.findByRole("alert")).textContent).toContain(
        "Select an unused credit adjustment",
    );
    expect(Object.fromEntries(fetch.mock.calls[0]![1].body)).toMatchObject({
        entry: "entry",
        method: "paid",
        payment: "adjustment",
        note: "Paid at the table",
    });
});

test("each grant starts with its own cycle name and submits the edited reason", async () => {
    const user = userEvent.setup();
    const fetch = vi
        .fn()
        .mockResolvedValue(
            Response.json({ error: "Try again" }, { status: 422 }),
        );
    vi.stubGlobal("fetch", fetch);
    render(
        <PhaseCredits
            {...props}
            awards={[
                props.awards[0],
                {
                    ...props.awards[0],
                    entry: "previous-entry",
                    cycle: "Market week",
                },
            ]}
        />,
    );
    const [first, second] = screen.getAllByLabelText("Reason");
    expect(first).toHaveProperty("value", "Downtime credits for Cycle 4");
    expect(second).toHaveProperty("value", "Downtime credits for Market week");
    await user.clear(first);
    await user.type(first, "Late claim for Cycle 4");
    await user.click(
        screen.getAllByRole("button", { name: "Already paid?" })[0],
    );
    expect(screen.getAllByLabelText("Reason")[0]).toHaveProperty("value", "");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(first).toHaveProperty("value", "Late claim for Cycle 4");
    await user.click(
        screen.getAllByRole("button", { name: "Grant Downtime credits" })[0],
    );
    expect(Object.fromEntries(fetch.mock.calls[0][1].body)).toMatchObject({
        entry: "entry",
        method: "grant",
        note: "Late claim for Cycle 4",
    });
});
test("an eligible collection still starts with an empty note", () => {
    render(
        <PhaseCredits
            {...props}
            awards={[{ ...props.awards[0], eligible: true }]}
        />,
    );
    expect(screen.getByLabelText("Note")).toHaveProperty("value", "");
});
test.each(["", "Reason saved earlier"])(
    "restores the exact grant reason from a previous attempt",
    (note) => {
        sessionStorage.setItem(
            props.recoveryKey + ":entry",
            new URLSearchParams({
                entry: "entry",
                method: "grant",
                payment: "",
                note,
            }).toString(),
        );
        render(<PhaseCredits {...props} />);
        expect(screen.getByLabelText("Reason")).toHaveProperty("value", note);
        expect(screen.getByRole("button", { name: "Retry save" })).toBeTruthy();
    },
);

test.each([
    ["Downtime", "Cycle 2.1", "Downtime credits for Cycle 2.1"],
    ["Takeover", "", "Takeover credits"],
    ["A".repeat(200), "B".repeat(200), `Credits for ${"B".repeat(200)}`],
])("prefills a valid grant reason for %s", (name, cycle, expected) => {
    render(
        <PhaseCredits
            {...props}
            awards={[{ ...props.awards[0], name, cycle }]}
        />,
    );
    expect(screen.getByLabelText("Reason")).toHaveProperty("value", expected);
});

test("settling an award preserves the other draft and leaves the empty awards box", async () => {
    const user = userEvent.setup();
    const grant = { ...props.awards[0], entry: "grant", name: "Occupation" };
    const receipt = {
        amount: 250,
        method: "paid",
        actor: "arbitrator",
        paymentId: "adjustment",
        rolls: [],
        adjustment: "Downtime payment",
        note: "Linked",
    };
    const toast = vi.fn();
    window.addEventListener("toast", toast, { once: true });
    const response = (entry: string, savedReceipt = receipt) =>
        Response.json({
            saved: true,
            message:
                savedReceipt.method === "paid"
                    ? "Linked the 250¢ payment."
                    : "Granted 250¢ in phase credits.",
            entry,
            cycle: "Cycle 4",
            receipt: savedReceipt,
            payments: [],
        });
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("Connection lost"))
        .mockResolvedValueOnce(response("entry"))
        .mockResolvedValueOnce(
            response("grant", {
                ...receipt,
                method: "grant",
                paymentId: "grant-payment",
                adjustment: "",
                note: "Occupation credits for Cycle 4",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<PhaseCredits {...props} awards={[props.awards[0], grant]} />);
    for (const toggle of screen.getAllByRole("button", {
        name: "Already paid?",
    }))
        await user.click(toggle);
    for (const radio of screen.getAllByRole("radio")) await user.click(radio);
    const [first, second] = screen.getAllByLabelText("Reason");
    await user.type(first, "Linked");
    await user.type(second, "Already paid at the table");
    await user.click(
        screen.getAllByRole("button", { name: "Mark as already paid" })[0],
    );
    await user.click(await screen.findByRole("button", { name: "Retry save" }));
    expect(fetch.mock.calls[1][1].body.toString()).toBe(
        fetch.mock.calls[0][1].body.toString(),
    );
    expect(
        await screen.findByText("Payment linked by arbitrator"),
    ).toBeTruthy();
    expect(toast.mock.calls[0][0].detail.message).toBe(
        "Linked the 250¢ payment.",
    );
    expect(screen.getByText("No unused payments are available.")).toBeTruthy();
    expect(screen.getByLabelText("Reason")).toBe(second);
    expect(second).toHaveProperty("value", "Already paid at the table");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(
        screen.getByRole("button", { name: "Grant Occupation credits" }),
    );
    expect(await screen.findByText("No open awards.")).toBeTruthy();
    expect(
        screen.getByRole("heading", { name: "Open awards" }).closest("section")
            ?.textContent,
    ).toContain("No open awards.");
});
test("keeps the explanation inside Open awards for a gang with no awards", () => {
    render(<PhaseCredits {...props} awards={[]} />);
    expect(
        screen.getByRole("heading", { name: "Open awards" }).closest("section")
            ?.textContent,
    ).toContain("Phase awards appear here when Ash Choir");
    expect(screen.queryByRole("heading", { name: "Receipts" })).toBeNull();
});
