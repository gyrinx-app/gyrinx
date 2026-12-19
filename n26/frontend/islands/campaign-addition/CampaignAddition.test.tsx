import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi, afterEach } from "vitest";
import { AdditionWorkflow as CampaignAddition } from "../../campaign-settings/CampaignAddition";
import { counter, label } from "../../test/campaignSettings";

function submitted(name: string) {
    const form = screen.getByRole<HTMLButtonElement>("button", { name }).form!;
    return { form, data: new FormData(form) };
}

it("keeps the counter fields in a section card", () => {
    render(<CampaignAddition {...counter} />);
    const card = screen
        .getByRole("heading", { name: "The counter", level: 2 })
        .closest("section");
    expect(card?.className).toContain("n26-form-section-card");
    expect(
        card?.contains(
            screen.getByRole("heading", { name: "Add a counter", level: 1 }),
        ),
    ).toBe(false);
    expect(
        card?.contains(screen.getByRole("button", { name: "Add counter" })),
    ).toBe(false);
    expect(card?.contains(screen.getByRole("link", { name: "Cancel" }))).toBe(
        false,
    );
});

it("keeps the label fields in a section card", () => {
    render(<CampaignAddition {...label} />);
    const card = screen
        .getByRole("heading", { name: "The label", level: 2 })
        .closest("section");
    expect(card?.className).toContain("n26-form-section-card");
    expect(
        card?.contains(
            screen.getByRole("heading", { name: "Add a label", level: 1 }),
        ),
    ).toBe(false);
    expect(
        card?.contains(screen.getByRole("button", { name: "Add label" })),
    ).toBe(false);
});

it("posts a counter name and its starting value", () => {
    render(<CampaignAddition {...counter} />);
    const { form, data } = submitted("Add counter");
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(counter.action);
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(data.get("name")).toBe("");
    expect(data.get("opening")).toBe("0");
    expect(data.has("options")).toBe(false);
    const opening = screen.getByRole<HTMLInputElement>("spinbutton", {
        name: "Starting value *",
    });
    expect(opening.min).toBe("0");
    expect(opening.id).toBe("counter-opening");
    expect(
        screen.getByRole<HTMLInputElement>("textbox", { name: "Name *" })
            .maxLength,
    ).toBe(200);
    expect(screen.getByText('e.g. "Reputation".')).toBeTruthy();
    expect(screen.queryByText("Starting value *")).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(counter.cancelUrl);
    expect(
        screen.getByRole("link", { name: "arbitrator" }).getAttribute("href"),
    ).toBe("/n26/users/@arbitrator/");
    expect(
        screen
            .getByRole("link", { name: "Counters and labels" })
            .getAttribute("href"),
    ).toBe(counter.cancelUrl);
});

it("posts a label name and one option per line", () => {
    render(<CampaignAddition {...label} />);
    const { data } = submitted("Add label");
    expect(data.get("name")).toBe("Alignment");
    expect(data.get("options")).toBe("Law Abiding\nOutlaw");
    expect(data.has("opening")).toBe(false);
    const options = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Options *",
    });
    expect(options.name).toBe("options");
    expect(options.rows).toBe(4);
    expect(options.id).toBe("label-options");
    expect(
        screen.getByText(
            'One option per line, e.g. "Law Abiding" then "Outlaw".',
        ),
    ).toBeTruthy();
});

it("shows a refusal and the field the reader can correct", () => {
    render(
        <CampaignAddition
            {...counter}
            errors={["Dust Falls already has a counter called Meat."]}
            name={{
                ...counter.name,
                value: "Meat",
                errors: ["This field is required."],
            }}
            opening={{
                ...counter.opening,
                value: "",
                errors: ["Enter a whole number."],
            }}
        />,
    );
    expect(
        screen.getByText("Dust Falls already has a counter called Meat."),
    ).toBeTruthy();
    expect(screen.getByText("This field is required.")).toBeTruthy();
    expect(screen.getByText("Enter a whole number.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLInputElement>("spinbutton", {
            name: "Starting value *",
        }).value,
    ).toBe("");
});

it("shows a repeated option on the options field", () => {
    render(
        <CampaignAddition
            {...label}
            options={{
                ...label.options,
                value: "Outlaw\noutlaw",
                errors: ["outlaw is listed twice."],
            }}
        />,
    );
    expect(screen.getByText("outlaw is listed twice.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Options *" })
            .value,
    ).toBe("Outlaw\noutlaw");
});

it("keeps the submit control busy after the form is sent", () => {
    render(<CampaignAddition {...counter} />);
    const { form } = submitted("Add counter");
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Add counter" })
            .disabled,
    ).toBe(true);
});

afterEach(() => {
    history.replaceState(null, "", "/");
    sessionStorage.clear();
    vi.unstubAllGlobals();
});
it("keeps the starting value when a counter name is taken", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValue(
                Response.json(
                    { errors: { name: ["Name taken."] } },
                    { status: 422 },
                ),
            ),
    );
    render(<CampaignAddition {...counter} />);
    fireEvent.change(screen.getByRole("spinbutton"), {
        target: { value: "9" },
    });
    fireEvent.submit(submitted("Add counter").form);
    expect(await screen.findByText("Name taken.")).toBeTruthy();
    expect(screen.getByRole("spinbutton")).toHaveProperty("value", "9");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
});

it("shows errors beside options and keeps the label name", async () => {
    const request = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { errors: { options: ["Outlaw is listed twice."] } },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", request);
    render(<CampaignAddition {...label} />);
    fireEvent.submit(submitted("Add label").form);
    expect(await screen.findByText("Outlaw is listed twice.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(screen.getByLabelText("Name *")).toHaveProperty(
        "value",
        "Alignment",
    );
    const options = screen.getByLabelText("Options *");
    expect(options.getAttribute("aria-invalid")).toBe("true");
    fireEvent.change(options, { target: { value: "Outlaw" } });
    expect(screen.queryByText("Outlaw is listed twice.")).toBeNull();
    expect(request.mock.calls[0][0]).toBe(label.action);
});
