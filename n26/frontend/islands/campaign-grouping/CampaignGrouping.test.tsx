import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    CampaignGrouping,
    type CampaignGroupingProps,
} from "./CampaignGrouping";

const page: CampaignGroupingProps = {
    action: "/campaigns/campaign/grouping/",
    cancelUrl: "/campaigns/campaign/#gangs",
    csrfToken: "csrf",
    errors: [],
    grouping: {
        label: "Group gangs by",
        value: "faction",
        errors: [],
        options: [
            { value: "", label: "No grouping" },
            { value: "faction", label: "Faction" },
        ],
    },
    groups: [
        {
            id: "faction",
            label: "Faction",
            rows: [
                {
                    name: "colour_faction_ashes",
                    label: "Ashes",
                    value: "orange",
                    errors: [],
                },
                {
                    name: "colour_faction_ice",
                    label: "Ice",
                    value: "",
                    errors: ["Select a valid choice."],
                },
            ],
        },
    ],
    addLabelHref: "/campaigns/campaign/labels/add/",
};

it("retains per-option colours, binds errors and posts an explicit empty colour", () => {
    render(<CampaignGrouping {...page} />);
    const select = screen.getByRole("combobox", { name: "Group gangs by" });
    const ashes = within(screen.getByRole("group", { name: "Ashes" }));
    const ice = screen.getByRole("group", { name: "Ice" });
    expect(
        ashes.getByRole<HTMLInputElement>("radio", { name: "Orange" }).checked,
    ).toBe(true);
    expect(
        document.getElementById(ice.getAttribute("aria-describedby")!)
            ?.textContent,
    ).toBe("Select a valid choice.");
    fireEvent.click(ashes.getByRole("radio", { name: "No colour" }));
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save",
    }).form!;
    expect(form.getAttribute("action")).toBe(page.action);
    expect([...new FormData(form)]).toEqual([
        ["csrfmiddlewaretoken", "csrf"],
        ["grouping", "faction"],
        ["colour_faction_ashes", ""],
        ["colour_faction_ice", ""],
    ]);
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(page.cancelUrl);
    fireEvent.change(select, { target: { value: "" } });
    expect(new FormData(form).get("grouping")).toBe("");
});

it("links to adding a label when there are no groups", () => {
    render(<CampaignGrouping {...page} groups={[]} />);
    expect(
        screen.getByRole("link", { name: "Add label" }).getAttribute("href"),
    ).toBe(page.addLabelHref);
});
