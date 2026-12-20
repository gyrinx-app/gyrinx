import type { CrewWorkflowProps } from "../islands/crew-workflow/CrewWorkflow";
import type { CrewModel } from "../islands/crew-workflow/CrewPicker";

export function model(id: string, name: string, role = "out"): CrewModel {
    return {
        id,
        name,
        profile: "Gunner",
        fullRating: 120,
        savedSource: "",
        search: `${name} gunner`.toLowerCase(),
        warning: "",
        mayOverride: false,
        available: true,
        role: {
            name: `role_${id}`,
            id: `id_role_${id}`,
            value: role,
            errors: [],
            choices: [
                { value: "out", label: "Not selected" },
                { value: "starting", label: "Starting crew" },
                { value: "reserve", label: "Reinforcements" },
            ],
        },
        card: {
            name: `card_${id}`,
            id: `id_card_${id}`,
            value: "long",
            errors: [],
            choices: [
                { value: "long", label: "Long range" },
                { value: "short", label: "Close range" },
            ],
        },
        override: {
            name: `override_${id}`,
            id: `id_override_${id}`,
            value: false,
            errors: [],
        },
    };
}
export function props(
    models = [model("a", "Mara", "reserve"), model("b", "Nell")],
): CrewWorkflowProps {
    return {
        campaignName: "Sump Road",
        campaignUrl: "/campaign/",
        battleName: "Toll bridge",
        battleUrl: "/battle/",
        gangName: "Iron Hounds",
        revision: 2,
        models,
        values: {
            revision: "2",
            request_key: "key",
            random_count: "1",
            random_role: "starting",
            action: "save",
            submitted_snapshot: "[]",
            ...Object.fromEntries(
                models.flatMap((m) => [
                    [m.role.name, m.role.value ?? "out"],
                    [m.card.name, m.card.value ?? ""],
                    [m.override.name, m.override.value ? "on" : ""],
                ]),
            ),
        },
        errors: {},
        crewHelp: {
            label: "More about crew selection",
            paragraphs: ["Pets join their owners."],
        },
        drawHelp: {
            label: "More about the random draw",
            paragraphs: ["The draw saves the draft."],
        },
        action: "/crew/",
        commandHref: "/crew/command/",
        displayHref: "/crew/display/",
        csrfToken: "csrf",
        recoveryKey: "crew:actor:battle:gang",
        signInHref: "/accounts/login/?next=/crew/?recover=1",
        initialConflict: false,
        readOnly: false,
        current: { revision: 2, selections: [] },
        acknowledgement: null,
    };
}
