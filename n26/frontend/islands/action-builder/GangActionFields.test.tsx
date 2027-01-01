import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { GangActionFields, type GangActionProps } from "./GangActionFields";

const props: GangActionProps = {
    subject: "gang",
    draft: {},
    version: "",
    cancelUrl: "/actions/",
    roles: [{ value: "r", label: "Escort" }],
    conditions: [
        { value: "always", label: "Always" },
        { value: "won", label: "The gang won" },
    ],
    timings: [
        { value: "rewards", label: "Battle rewards" },
        {
            value: "before_post_cycle_actions",
            label: "Before post-cycle actions",
        },
    ],
    targets: [
        { value: "gang", label: "The gang" },
        { value: "recovering", label: "Each fighter in Recovery" },
    ],
    changes: [
        { value: "credits", label: "Add credits to the stash" },
        { value: "pay", label: "Pay from battle earnings" },
        { value: "recover", label: "Clear Recovery" },
    ],
    rolls: [
        { value: "d3", label: "D3", low: 1, high: 3 },
        { value: "d6", label: "D6", low: 1, high: 6 },
    ],
};

describe("gang action builder", () => {
    it("shows withdrawn roles only on the restriction where each is already saved", () => {
        render(
            <GangActionFields
                {...props}
                draft={{
                    participantRole: "pilot",
                    target: "participant",
                    targetRole: "marshal",
                }}
                targets={[
                    ...props.targets,
                    { value: "participant", label: "One participant" },
                ]}
                roles={[
                    ...props.roles,
                    {
                        value: "pilot",
                        label: "Pilot",
                        onlyFor: "participantRole",
                    },
                    {
                        value: "marshal",
                        label: "Marshal",
                        onlyFor: "targetRole",
                    },
                ]}
            />,
        );
        const participants = screen.getByLabelText("Required participant role");
        const targets = screen.getByLabelText("Restrict targets by role");
        expect(
            within(participants).queryByRole("option", { name: "Marshal" }),
        ).toBeNull();
        expect(
            within(targets).queryByRole("option", { name: "Pilot" }),
        ).toBeNull();
        expect(
            within(participants).getByRole("option", {
                name: "Pilot",
                selected: true,
            }),
        ).toBeTruthy();
        expect(
            within(targets).getByRole("option", {
                name: "Marshal",
                selected: true,
            }),
        ).toBeTruthy();
        for (const field of [participants, targets]) {
            expect(
                within(field).getByRole("option", { name: "Escort" }),
            ).toBeTruthy();
        }
    });

    it("keeps the roll, role and rate together without a fighter allowance", async () => {
        const user = userEvent.setup();
        const { container } = render(<GangActionFields {...props} />);
        const select = (label: string, value: string) =>
            user.selectOptions(screen.getByLabelText(label), value);
        await user.type(screen.getByLabelText("Action name"), "Toll");
        await select("Battle condition", "won");
        await select("Required participant role", "r");
        await select("Result", "d3");
        await select("Change", "pay");
        const amount = screen.getByLabelText("Credits per point rolled");
        await user.clear(amount);
        await user.type(amount, "5");
        expect(
            screen.getByText(/D3 · 1–3 · Pay from battle earnings · roll × 5¢/),
        ).toBeTruthy();
        const draft = () =>
            JSON.parse(
                container.querySelector<HTMLInputElement>(
                    'input[name="draft"]',
                )!.value,
            );
        expect(draft()).toMatchObject({
            name: "Toll",
            subject: "gang",
            amount: "5",
            change: "pay",
            dice: "d3",
            timing: "rewards",
            condition: "won",
            participantRole: "r",
        });
        expect(draft()).not.toHaveProperty("useMode");
        await select("When to resolve the action", "before_post_cycle_actions");
        expect(screen.queryByLabelText("Battle condition")).toBeNull();
        expect(screen.queryByLabelText("Required participant role")).toBeNull();
        expect(
            screen.queryByRole("option", { name: "Pay from battle earnings" }),
        ).toBeNull();
        await select("Result", "d6");
        await select("Minimum roll", "6");
        await user.click(screen.getByLabelText("Allow the player to skip"));
        expect(screen.getByText("1–5 · No change")).toBeTruthy();
        expect(draft()).toMatchObject({
            target: "recovering",
            change: "recover",
            optional: true,
            amount: 0,
            dice: "d6",
            minimum: "6",
            condition: "always",
            participantRole: "",
        });
    });

    it("restores an optional result and lets an author change the outcome", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <GangActionFields
                {...props}
                version="v1"
                draft={{
                    name: "Water",
                    timing: "before_post_cycle_actions",
                    target: "recovering",
                    dice: "d6",
                    minimum: 6,
                    optional: true,
                    change: "recover",
                    amount: 0,
                }}
            />,
        );
        expect(screen.getByText("1–5 · No change")).toBeTruthy();
        await user.selectOptions(
            screen.getByLabelText("Restrict targets by role"),
            "r",
        );
        await user.selectOptions(screen.getByLabelText("Minimum roll"), "4");
        await user.selectOptions(screen.getByLabelText("Change"), "credits");
        expect(screen.getByText("1–3 · No change")).toBeTruthy();
        expect(
            screen.getByRole("button", { name: "Save changes" }),
        ).toBeTruthy();
        expect(
            container.querySelector<HTMLInputElement>('input[name="version"]')!
                .value,
        ).toEqual("v1");
    });
});
