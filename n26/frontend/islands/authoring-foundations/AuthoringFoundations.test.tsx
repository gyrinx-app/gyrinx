import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    AuthoringFoundations,
    type AuthoringFoundationsProps,
} from "./AuthoringFoundations";

const props: AuthoringFoundationsProps = {
    csrfToken: "token",
    action: "/n26/authoring/foundations/",
    indexUrl: "/n26/authoring/",
    recipesUrl:
        "/n26/authoring/docs/recipes/#stage-and-launch-fighter-progression",
    subtypeUrl: "/n26/authoring/subtype/",
    progression: {
        attached: 1,
        eligible: 4,
        excluded: 2,
        review: false,
        ready: true,
        token: "plan-token",
        liveUrl: "/n26/authoring/foundations/?progression=live",
        plan: [],
    },
    territoryBoons: null,
    entries: [
        {
            key: "model-characteristics",
            name: "Model characteristics",
            help: "The shared stats.",
            status: "missing",
            present: 0,
            total: 12,
        },
        {
            key: "gang-types",
            name: "Gang types",
            help: "The founding names.",
            status: "complete",
            present: 17,
            total: 17,
        },
    ],
    profileTypes: [
        {
            name: "Fighter",
            url: "/n26/authoring/profile-type/fighter/",
            statline: "Person",
            modifiers: "No modifiers",
        },
    ],
    kinds: [
        {
            name: "Stats",
            url: "/n26/authoring/stat/",
            summary: "A stat definition, shared across statline types.",
            count: 9,
        },
    ],
};

it("shows the setup actions and standard content rows", () => {
    render(<AuthoringFoundations {...props} />);
    expect(
        screen.getByRole("heading", { name: "Foundations", level: 1 }),
    ).toBeTruthy();
    expect(
        screen.getByRole("button", { name: "Prepare for testing" }),
    ).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Review live rollout" }),
    ).toHaveProperty("href", expect.stringContaining("progression=live"));
    expect(screen.getByText("Model characteristics")).toBeTruthy();
    expect(
        screen.getByRole("button", { name: "Create the missing rows" }),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Create again" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Fighter" })).toHaveProperty(
        "href",
        expect.stringContaining("/profile-type/fighter/"),
    );
    expect(
        screen.getByText(
            "Ask a site administrator to run Add territory income and standing boons, then Add territory boon choices in Maintenance.",
        ),
    ).toBeTruthy();
});

it("shows the live rollout review instead of the prepare actions", () => {
    render(
        <AuthoringFoundations
            {...props}
            progression={{
                ...props.progression,
                review: true,
                plan: [
                    {
                        target: "Ganger",
                        scope: "Models using this profile",
                        setup: "Add progression",
                    },
                ],
            }}
        />,
    );
    expect(
        screen.getByRole("button", { name: "Apply content setup" }),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Cancel" })).toBeTruthy();
    expect(screen.getByText("Ganger")).toBeTruthy();
    expect(
        screen.queryByRole("button", { name: "Prepare for testing" }),
    ).toBeNull();
    expect(screen.getByDisplayValue("plan-token")).toBeTruthy();
});

it("offers the administrator boon setup links", () => {
    render(
        <AuthoringFoundations
            {...props}
            territoryBoons={{
                income: "/admin/income/",
                choices: "/admin/choices/",
            }}
        />,
    );
    expect(
        screen.getByRole("link", { name: "Review income and standing boons" }),
    ).toHaveProperty("href", expect.stringContaining("/admin/income/"));
    expect(
        screen.getByRole("link", { name: "Review boon choices" }),
    ).toHaveProperty("href", expect.stringContaining("/admin/choices/"));
});
