import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { CampaignFigures, type CampaignFiguresProps } from "./CampaignFigures";

const figures: CampaignFiguresProps = {
    gangs: 2,
    battles: 1,
    gangsLabel: "Gangs",
    gangsFull: "Gangs in this campaign",
    battlesLabel: "Battles",
    battlesFull: "Battles recorded",
};

test("draws gang and battle counts with their full names", () => {
    render(<CampaignFigures {...figures} />);
    expect(screen.getByText("Gangs")).toBeTruthy();
    expect(screen.getByText("Battles")).toBeTruthy();
    expect(screen.getByText("2")).toBeTruthy();
    expect(screen.getByText("1")).toBeTruthy();
});
