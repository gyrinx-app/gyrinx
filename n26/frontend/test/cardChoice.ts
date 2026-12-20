import { expect } from "vitest";
import { screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { card } from "./modelCard";
import { followUp, pickerResponse, skillLink } from "./choiceWorkflow";

export function cardChoice(gang: string, scope: string, back: string) {
    const current = structuredClone(card);
    const part = current.details
        .flatMap((row) => row.parts)
        .find((p) => p.kind === "choice");
    if (!part || !part.control) throw new Error("No choice");
    const link = skillLink(gang, scope, back);
    part.control.href = link.href;
    part.control.back = back;
    const question = followUp(link);
    return {
        card: current,
        href: link.href,
        picker: pickerResponse(link, "pick"),
        follow: [
            Response.json({ nextUrl: question.action }),
            Response.json({ page: question }),
            Response.json({ nextUrl: back }),
        ],
    };
}

export async function answerBoth() {
    const user = userEvent.setup();
    await user.click(screen.getByRole("link", { name: "Choose skills" }));
    await user.click(
        await screen.findByRole("button", { name: "Add Extra armour" }),
    );
    const group = await screen.findByRole("group", {
        name: "Transport for Vex",
    });
    await user.click(within(group).getByRole("radio"));
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() =>
        expect(document.activeElement).toBe(
            screen.getByRole("link", { name: "Choose skills" }),
        ),
    );
}
