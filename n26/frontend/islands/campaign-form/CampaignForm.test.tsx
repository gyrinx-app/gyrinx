import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { CampaignForm, type CampaignFormProps } from "./CampaignForm";

const fields = { description: "", errors: [] };
const props: CampaignFormProps = {
    action: "/n26/campaigns/new/",
    csrfToken: "csrf",
    cancelHref: "/n26/campaigns/",
    submitLabel: "Set up campaign",
    errors: [],
    name: { ...fields, label: "Campaign name", value: "Dust Falls" },
    budget: { ...fields, label: "Gang budget", value: "1000" },
    summary: {
        id: "summary",
        name: "summary",
        initialValue: "<p>Summary</p>",
        label: "Summary",
        config: {},
    },
    campaignType: {
        ...fields,
        label: "Campaign type",
        options: [
            {
                pk: "territories",
                name: "Territories",
                description: "Hold and transfer territories.",
                details: ["Each territory has one holder."],
                checked: true,
            },
            {
                pk: "reputation",
                name: "Reputation",
                description: "Record reputation.",
                details: ["Each gang starts with reputation."],
                checked: false,
            },
        ],
    },
};

it("posts the chosen campaign type, a deliberate zero and the summary directly", () => {
    render(<CampaignForm {...props} />);
    fireEvent.click(screen.getByRole("radio", { name: /Reputation/ }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "Gang budget" }), {
        target: { value: "0" },
    });
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Set up campaign",
    }).form!;
    const data = new FormData(form);
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(props.action);
    expect(data.get("campaign_type")).toBe("reputation");
    expect(data.get("budget")).toBe("0");
    expect(data.get("summary")).toBe("<p>Summary</p>");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
});

it("selects a campaign type when its grant details are clicked", () => {
    render(<CampaignForm {...props} />);
    fireEvent.click(screen.getByText("Each gang starts with reputation."));
    const selected = screen.getByRole<HTMLInputElement>("radio", {
        name: /Reputation.*Each gang starts with reputation/,
    });
    expect(selected.checked).toBe(true);
    expect(new FormData(selected.form!).get("campaign_type")).toBe(
        "reputation",
    );
});

it("posts the settings fields with an empty budget and unchecked territories", () => {
    render(
        <CampaignForm
            {...props}
            action="/n26/campaigns/1/edit/"
            submitLabel="Save campaign"
            campaignType={undefined}
            budget={{ ...props.budget, value: "" }}
            status={{
                ...fields,
                label: "Status",
                value: "in_progress",
                options: [["in_progress", "In progress"]],
            }}
            startingFromPool={{
                ...fields,
                label: "Allocate starting territories from the existing pool",
                checked: false,
            }}
        />,
    );
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save campaign",
    }).form!;
    const data = new FormData(form);
    expect(form.method).toBe("post");
    expect(data.get("campaign_type")).toBeNull();
    expect(data.get("status")).toBe("in_progress");
    expect(data.get("starting_from_pool")).toBeNull();
    expect(data.get("budget")).toBe("");
    const checkbox = screen.getByRole("checkbox", {
        name: "Allocate starting territories from the existing pool",
    });
    fireEvent.click(checkbox);
    expect(new FormData(form).get("starting_from_pool")).toBe("on");
});
