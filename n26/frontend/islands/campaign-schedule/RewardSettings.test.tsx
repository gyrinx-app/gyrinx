import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test } from "vitest";
import { RewardSettings } from "./RewardSettings";
import type { Rewards } from "./types";

function settings(): Rewards {
    const reward = () => ({
        credits: { fixed: 0, dice: null },
        reputation: 0,
    });
    return {
        win: {
            credits: {
                fixed: 100,
                dice: { count: 2, sides: 6, multiplier: 10 },
            },
            reputation: 1,
        },
        draw: reward(),
        loss: reward(),
        entry_credits: { fixed: 250, dice: null },
    };
}

function Editor({ initial = settings() }: { initial?: unknown }) {
    const [value, setValue] = useState(JSON.stringify(initial));
    return (
        <>
            <RewardSettings value={value} onChange={setValue} />
            <output aria-label="Saved reward settings">{value}</output>
        </>
    );
}

function saved(): Rewards {
    return JSON.parse(
        screen.getByLabelText("Saved reward settings").textContent!,
    );
}

test("distinguishes die type, count and multiplier", () => {
    render(<Editor />);
    expect(
        (screen.getByLabelText("Win die type") as HTMLSelectElement).value,
    ).toBe("6");
    expect(
        (screen.getByLabelText("Win dice count") as HTMLInputElement).value,
    ).toBe("2");
    const multiplier = screen.getByLabelText("Win multiplier");
    expect((multiplier as HTMLInputElement).value).toBe("10");
    expect(screen.getByLabelText("Win credit expression").textContent).toBe(
        "100 + (2D6 × 10)¢",
    );
});

test("edits each dice component without changing fixed credits or other rewards", async () => {
    const user = userEvent.setup();
    render(<Editor />);
    await user.selectOptions(screen.getByLabelText("Win die type"), "3");
    await user.clear(screen.getByLabelText("Win dice count"));
    await user.type(screen.getByLabelText("Win dice count"), "4");
    await user.clear(screen.getByLabelText("Win multiplier"));
    await user.type(screen.getByLabelText("Win multiplier"), "20");
    expect(saved()).toEqual({
        ...settings(),
        win: {
            credits: {
                fixed: 100,
                dice: { count: 4, sides: 3, multiplier: 20 },
            },
            reputation: 1,
        },
    });
});

test("removing dice retains the fixed phase entry credits", async () => {
    const user = userEvent.setup();
    render(<Editor />);
    const controls = within(screen.getByLabelText("Phase entry credits"));
    await user.click(
        controls.getByRole("button", { name: "Add dice × multiplier reward" }),
    );
    expect(saved().entry_credits).toEqual({
        fixed: 250,
        dice: { count: 1, sides: 6, multiplier: 1 },
    });
    await user.click(
        controls.getByRole("button", { name: "Remove dice reward" }),
    );
    expect(screen.queryByLabelText("Phase entry multiplier")).toBeNull();
    expect(saved().entry_credits).toEqual({ fixed: 250, dice: null });
});

test("editing another amount preserves sparse win and entry dice with their defaults", async () => {
    render(
        <Editor
            initial={{
                win: { credits: { dice: { sides: 3 } } },
                entry_credits: { dice: { count: 2, multiplier: 10 } },
            }}
        />,
    );
    expect(screen.getByLabelText("Win die type")).toHaveProperty("value", "3");
    expect(screen.getByLabelText("Win dice count")).toHaveProperty(
        "value",
        "1",
    );
    expect(screen.getByLabelText("Win multiplier")).toHaveProperty(
        "value",
        "1",
    );
    expect(screen.getByLabelText("Phase entry die type")).toHaveProperty(
        "value",
        "6",
    );
    await userEvent.clear(screen.getByLabelText("Draw reputation"));
    await userEvent.type(screen.getByLabelText("Draw reputation"), "2");
    expect(saved().win.credits).toEqual({
        fixed: 0,
        dice: { count: 1, sides: 3, multiplier: 1 },
    });
    expect(saved().entry_credits).toEqual({
        fixed: 0,
        dice: { count: 2, sides: 6, multiplier: 10 },
    });
});

test("credit expression updates fixed, dice and multiplier together without an extra save", async () => {
    render(<Editor />);
    await userEvent.clear(screen.getByLabelText("Win fixed credits"));
    await userEvent.type(screen.getByLabelText("Win fixed credits"), "25");
    await userEvent.selectOptions(screen.getByLabelText("Win die type"), "3");
    await userEvent.clear(screen.getByLabelText("Win dice count"));
    await userEvent.type(screen.getByLabelText("Win dice count"), "4");
    await userEvent.clear(screen.getByLabelText("Win multiplier"));
    await userEvent.type(screen.getByLabelText("Win multiplier"), "5");
    expect(screen.getByLabelText("Win credit expression").textContent).toBe(
        "25 + (4D3 × 5)¢",
    );
    expect(saved().win.credits).toEqual({
        fixed: 25,
        dice: { count: 4, sides: 3, multiplier: 5 },
    });
    expect(saved().draw).toEqual(settings().draw);
    expect(saved().loss).toEqual(settings().loss);
    expect(saved().entry_credits).toEqual(settings().entry_credits);
});

test("credit controls follow expression order and associate each visible label with its input", async () => {
    render(<Editor />);
    const inputs = [
        "Win fixed credits",
        "Win dice count",
        "Win die type",
        "Win multiplier",
    ].map((label) => screen.getByLabelText(label));
    for (const [index, control] of inputs.entries()) {
        expect(
            document.querySelector(`label[for="${control.id}"]`),
        ).toBeTruthy();
        if (index > 0)
            expect(
                inputs[index - 1].compareDocumentPosition(control) &
                    Node.DOCUMENT_POSITION_FOLLOWING,
            ).toBeTruthy();
    }
    const controls = within(screen.getByLabelText("Win credits"));
    await userEvent.click(
        controls.getByRole("button", { name: "Remove dice reward" }),
    );
    expect(screen.queryByLabelText("Win dice count")).toBeNull();
    expect(screen.queryByLabelText("Win multiplier")).toBeNull();
    expect(screen.getByLabelText("Win credit expression").textContent).toBe(
        "100¢",
    );
    await userEvent.click(
        controls.getByRole("button", { name: "Add dice × multiplier reward" }),
    );
    expect(screen.getByLabelText("Win credit expression").textContent).toBe(
        "100 + (1D6 × 1)¢",
    );
});

test("adds each draw reward independently and rejects fractional dice amounts", async () => {
    const user = userEvent.setup();
    render(<Editor />);
    const controls = within(screen.getByLabelText("Draw credits"));
    expect(controls.queryByLabelText("Draw fixed credits")).toBeNull();
    await user.click(
        controls.getByRole("button", { name: "Add dice × multiplier reward" }),
    );
    const multiplier = controls.getByLabelText("Draw multiplier");
    await user.clear(multiplier);
    expect(multiplier).toHaveProperty("value", "");
    await user.paste("0.5");
    expect(multiplier).toHaveProperty("value", "0.5");
    expect((multiplier as HTMLInputElement).checkValidity()).toBe(false);
    expect(saved().draw.credits.dice?.multiplier).toBe(1);
    await user.clear(multiplier);
    await user.type(multiplier, "12.5");
    expect(multiplier).toHaveProperty("value", "12.5");
    expect(saved().draw.credits.dice?.multiplier).toBe(1);
    await user.clear(multiplier);
    await user.type(multiplier, "05");
    expect(multiplier).toHaveProperty("value", "5");
    expect(controls.getByLabelText("Draw credit expression").textContent).toBe(
        "1D6 × 5¢",
    );
    await user.click(
        controls.getByRole("button", { name: "Add fixed reward" }),
    );
    await user.click(
        controls.getByRole("button", { name: "Remove fixed reward" }),
    );
    expect(saved().draw.credits).toEqual({
        fixed: 0,
        dice: { count: 1, sides: 6, multiplier: 5 },
    });
    const reputation = screen.getByLabelText("Draw reputation");
    await user.click(reputation);
    await user.keyboard("{Home}-2");
    expect(saved().draw.reputation).toBe(-2);
    await user.clear(reputation);
    await user.type(reputation, "0");
    await user.keyboard("{End}-3");
    expect(saved().draw.reputation).toBe(-3);
});
