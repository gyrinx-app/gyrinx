import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    RecordCampaignRoll,
    type RecordCampaignRollProps,
} from "./RecordCampaignRoll";

const page: RecordCampaignRollProps = {
    title: "Log a dice roll",
    lead: "Generate a roll or record a result you already rolled. Add an outcome note after saving.",
    action: "/n26/campaigns/dust/rolls/new/",
    csrfToken: "token",
    submitLabel: "Record roll",
    cancelUrl: "/n26/campaigns/dust/",
    cancelLabel: "Cancel",
    breadcrumbs: [
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        { label: "Log a dice roll" },
    ],
    errors: [],
    requestKeyErrors: [],
    reason: { value: "Rare trade", errors: [] },
    dice: {
        value: "d6",
        errors: [],
        choices: [
            { value: "d6", label: "D6" },
            { value: "d66", label: "D66" },
        ],
    },
    source: {
        requestKey: "9db976dd-3e3e-4392-84ee-dfa3dd31a1bd",
        source: "generated",
        rolled: "",
        choices: [
            { value: "generated", label: "Generate a roll" },
            { value: "manual", label: "I already rolled" },
        ],
        sourceErrors: [],
        rolledErrors: [],
        count: "1",
        countErrors: [],
        maxDice: 20,
        modifier: "",
        modifierErrors: [],
        modifierApplication: "total",
        modifierApplicationErrors: [],
        modifierChoices: [
            { value: "total", label: "Total" },
            { value: "each", label: "Each die" },
        ],
    },
    attribution: {
        gang: "",
        miniature: "",
        gangErrors: [],
        miniatureErrors: [],
        gangs: [{ value: "gang", label: "Ashen Choir" }],
        models: [],
    },
    battle: {
        id: "roll-battle",
        name: "battle",
        label: "Battle",
        value: "",
        errors: [],
        options: [
            { value: "", label: "No related battle" },
            { value: "battle", label: "Stand-off" },
        ],
    },
};

it("keeps the roll and its related gang, model and battle in one form", () => {
    const { container } = render(<RecordCampaignRoll {...page} />);
    const form = container.querySelector("form");
    expect(form?.getAttribute("action")).toBe(page.action);
    expect(container.querySelectorAll("form")).toHaveLength(1);
    expect((screen.getByLabelText("Reason *") as HTMLInputElement).value).toBe(
        "Rare trade",
    );
    expect(
        (screen.getByRole("radio", { name: "D6" }) as HTMLInputElement).checked,
    ).toBe(true);
    const related = screen
        .getByRole("heading", { name: "Related to" })
        .closest("section");
    expect(related).toBeTruthy();
    expect(within(related as HTMLElement).getByLabelText("Gang")).toBeTruthy();
    expect(within(related as HTMLElement).getByLabelText("Model")).toBeTruthy();
    expect(
        within(related as HTMLElement).getByLabelText("Battle"),
    ).toBeTruthy();
    expect(
        screen.getByRole("button", { name: "Record roll" }).className,
    ).toContain("bg-green-700");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(page.cancelUrl);
});
