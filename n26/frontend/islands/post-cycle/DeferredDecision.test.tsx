import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { BeforeActions } from "./BeforeActions";
import type { Deferred } from "./DeferredDecision";

function show(
    deferred: Deferred = {
        kind: "secondment",
        targets: [
            { id: "candidate", name: "Rook", price: 75, items: ["Rifle"] },
        ],
        manual: "",
    },
) {
    const submit = vi.fn();
    const user = userEvent.setup();
    render(
        <BeforeActions
            checks={{
                pending: [
                    {
                        key: "command",
                        revision: "signed",
                        fighter: "The docks",
                        name: "Martial Pride",
                        dice: "",
                        optional: false,
                        deferred,
                    },
                ],
                resolved: [],
            }}
            pending={null}
            submit={submit}
        />,
    );
    return { user, submit };
}

test("recording Greim service requests XP for survivors only", async () => {
    const { user, submit } = show();
    await user.click(
        screen.getByRole("button", { name: "Record my draw and rolls" }),
    );
    await user.selectOptions(
        screen.getByLabelText("Fighter drawn"),
        "candidate",
    );
    await user.selectOptions(screen.getByLabelText("Tens"), "3");
    await user.selectOptions(screen.getByLabelText("Units"), "2");
    await user.selectOptions(screen.getByLabelText("XP (D6)"), "5");
    await user.selectOptions(screen.getByLabelText("Tens"), "6");
    expect(screen.queryByLabelText("XP (D6)")).toBeNull();
    expect(
        screen.getByText(
            /62 counts as 66\. Rook dies and the gang receives 75¢\./,
        ),
    ).toBeTruthy();
    expect(screen.getByText("Equipment lost · Rifle")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Apply result" }));
    expect(submit).toHaveBeenCalledWith("command", {
        command: "decide",
        key: "command",
        revision: "signed",
        mode: "record",
        target: "candidate",
        faces: "[6,2]",
    });
});

test("a generated draw reviews the fighter prices and equipment first", async () => {
    const { user, submit } = show();
    await user.click(screen.getByRole("button", { name: "Roll in Gyrinx" }));
    expect(submit).not.toHaveBeenCalled();
    expect(screen.getByText("Rook · 75¢ · Rifle")).toBeTruthy();
    await user.click(
        screen.getByRole("button", { name: "Draw, roll and apply" }),
    );
    expect(submit).toHaveBeenCalledWith(
        "command",
        expect.objectContaining({ mode: "roll", target: "", faces: "[]" }),
    );
});

test("a generic reminder can be resolved manually without dice", async () => {
    const { user, submit } = show({ kind: "reminder" });
    await user.click(screen.getByRole("button", { name: "Mark complete" }));
    expect(submit).toHaveBeenCalledWith(
        "command",
        expect.objectContaining({ mode: "done" }),
    );
});

test("arbitrators can count an earlier secondment without another draw", async () => {
    const { user, submit } = show({
        kind: "secondment",
        targets: [],
        manual: "No eligible fighters",
        multiple: true,
        coveredBy: "earlier",
    });
    await user.click(
        screen.getByRole("button", {
            name: "Count the earlier secondment for this loss",
        }),
    );
    expect(submit).toHaveBeenCalledWith(
        "command",
        expect.objectContaining({ mode: "covered", faces: "[]", target: "" }),
    );
});
