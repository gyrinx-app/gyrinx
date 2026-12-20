import type { ChoiceWorkflowProps } from "../choices/ChoiceWorkflow";

export const props: ChoiceWorkflowProps = {
    title: "Equipment results",
    lead: "Add results for Vex.",
    gangName: "Ashen Choir",
    gangHref: "/gang/",
    owner: { name: "agent", badge: null },
    back: "/edit/",
    switcher: null,
    offer: {
        label: "Results",
        takesSeveral: true,
        empty: false,
        groups: [
            {
                name: "Equipment",
                caption: "Primary",
                lifted: false,
                options: [
                    {
                        key: "armour",
                        name: "Extra armour",
                        band: "1–3",
                        current: true,
                        remark: "Already chosen elsewhere",
                        summary: "Armour summary.",
                        rating: 15,
                        removalRating: 10,
                        control: "both",
                    },
                ],
            },
        ],
    },
    rollTable: { dice: "D6", lowest: 1, highest: 6 },
    roll: null,
    values: {
        request_key: "original-key",
        act: "",
        thing: "",
        remove: "",
        roll: "",
        rolled: "",
        returning: "/edit/",
        summary: "",
    },
    errors: {},
    action: "/choices/",
    commandHref: "/choices/command/",
    csrfToken: "fresh-token",
    recoveryKey: "choice:actor:gang:slot",
    recoveryHref: "/choices/?recover=1",
    signInHref: "/login/?next=/choices/",
    recoveryOnly: false,
    terminal: false,
    dialog: false,
    messages: [],
};
export const json = (data: unknown, status = 200) => ({
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => data,
});

export function arrivalFixture(
    keys: string[],
    next = "/edit/",
): ChoiceWorkflowProps {
    const action = `/arrivals/?${new URLSearchParams([
        ...keys.map((key) => ["ask", key]),
        ["next", next],
    ])}`;
    return {
        ...props,
        action,
        recoveryKey: "arrivals:actor:gang",
        recoveryHref: `${action}&recover=1`,
        offer: null,
        rollTable: null,
        values: {
            request_key: `${keys.join("-")}-key`,
            asks: JSON.stringify(keys),
            next,
            selection: "{}",
            choice: "",
            act: "continue",
            thing: "",
            remove: "",
            summary: "",
        },
        blocks: [
            {
                heading: "Starting choices",
                description: "",
                skippable: false,
                questions: keys.map((key) => ({
                    key,
                    headingId: `question-${key}`,
                    label: key,
                    bearer: "Vex",
                    chosen: null,
                    settled: false,
                    rollHref: key === "B" ? "/roll-B/" : "",
                    offer: {
                        ...props.offer!,
                        takesSeveral: false,
                        groups: props.offer!.groups.map((group) => ({
                            ...group,
                            options: group.options.map((option) => ({
                                ...option,
                                current: false,
                            })),
                        })),
                    },
                })),
            },
        ],
    };
}
