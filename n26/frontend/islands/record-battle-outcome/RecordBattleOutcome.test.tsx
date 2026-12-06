import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    RecordBattleOutcome,
    type RecordBattleOutcomeProps,
} from "./RecordBattleOutcome";

const back = "/n26/campaigns/campaign/battles/battle/";
const page: RecordBattleOutcomeProps = {
    action: `${back}outcome/`,
    battleTitle: "Stand-off",
    breadcrumbs: [
        { label: "Stand-off", href: back },
        { label: "Record outcome" },
    ],
    cancelUrl: back,
    csrfToken: "csrf",
    revision: "4",
    result: {
        name: "result",
        id: "battle-result",
        label: "Outcome",
        value: "draw",
        errors: [],
        options: [
            { value: "draw", label: "Draw" },
            { value: "winners", label: "Winner or winners" },
        ],
    },
    winners: {
        name: "winners",
        label: "Winning gangs",
        errors: [],
        options: [
            { value: "choir", label: "Ashen Choir", checked: false },
            { value: "saints", label: "Rust Saints", checked: false },
        ],
    },
    errors: [],
};

it("submits the exact Django fields for one or more winners", () => {
    render(<RecordBattleOutcome {...page} />);
    fireEvent.change(screen.getByRole("combobox", { name: "Outcome *" }), {
        target: { value: "winners" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "Ashen Choir" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Rust Saints" }));
    const submit = screen.getByRole<HTMLButtonElement>("button", {
        name: "Record outcome",
    });
    const form = submit.form!;
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(page.action);
    expect([...new FormData(form)]).toEqual([
        ["csrfmiddlewaretoken", "csrf"],
        ["revision", "4"],
        ["result", "winners"],
        ["winners", "choir"],
        ["winners", "saints"],
    ]);
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(back);
    fireEvent.submit(form);
    expect(submit.disabled).toBe(true);
    expect(fireEvent.submit(form)).toBe(false);
});

it("shows the server error and retains submitted selections", () => {
    render(
        <RecordBattleOutcome
            {...page}
            winners={{
                ...page.winners,
                errors: ["A draw cannot have winners."],
                options: page.winners.options.map((option) => ({
                    ...option,
                    checked: option.value === "choir",
                })),
            }}
        />,
    );
    expect(screen.getByText("A draw cannot have winners.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: "Ashen Choir" })
            .checked,
    ).toBe(true);
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", { name: "Rust Saints" })
            .checked,
    ).toBe(false);
});
