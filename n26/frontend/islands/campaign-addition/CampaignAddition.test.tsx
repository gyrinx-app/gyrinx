import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi, afterEach } from "vitest";
import {
    AdditionWorkflow as CampaignAddition,
    type CampaignAdditionProps,
} from "./CampaignAddition";

const counter: CampaignAdditionProps = {
    kind: "counter",
    requestKey: "key",
    recoveryKey: "create-counter",
    title: "Add a counter",
    lead: "A value every gang in the campaign tracks, such as Reputation.",
    action: "/n26/campaigns/dust/counters/add/",
    csrfToken: "csrf",
    submitLabel: "Add counter",
    cancelUrl: "/n26/campaigns/dust/edit/?tab=counters-and-labels",
    sectionTitle: "The counter",
    errors: [],
    breadcrumbs: [
        {
            label: "",
            person: { name: "arbitrator", href: "/n26/users/@arbitrator/" },
        },
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        {
            label: "Counters and labels",
            href: "/n26/campaigns/dust/edit/?tab=counters-and-labels",
        },
        { label: "Add a counter" },
    ],
    name: {
        label: "Name",
        description: 'e.g. "Reputation".',
        errors: [],
        value: "",
        maxLength: 200,
    },
    opening: {
        label: "Starting value",
        description: "",
        errors: [],
        value: "0",
        min: 0,
    },
};

const label: CampaignAdditionProps = {
    kind: "label",
    title: "Add a label",
    lead: "An optional set of categories gangs can be placed into, such as factions.",
    action: "/n26/campaigns/dust/labels/add/",
    csrfToken: "csrf",
    submitLabel: "Add label",
    cancelUrl: counter.cancelUrl,
    sectionTitle: "The label",
    errors: [],
    breadcrumbs: [
        counter.breadcrumbs[0],
        counter.breadcrumbs[1],
        counter.breadcrumbs[2],
        counter.breadcrumbs[3],
        { label: "Add a label" },
    ],
    name: {
        label: "Name",
        description: 'What the choice is called, e.g. "Faction".',
        errors: [],
        value: "Alignment",
        maxLength: 200,
    },
    options: {
        label: "Options",
        description: 'One option per line, e.g. "Law Abiding" then "Outlaw".',
        errors: [],
        value: "Law Abiding\nOutlaw",
    },
};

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
