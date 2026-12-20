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

type PickerLink = {
    gangHref: string;
    scope: string;
    back: string;
    slot: string;
    href: string;
    title: string;
};

export function skillLink(gangHref: string, scope: string, back: string) {
    const slot = "skill-slot";
    return {
        gangHref,
        scope,
        back,
        slot,
        title: "Skills",
        href:
            gangHref +
            "choose/" +
            slot +
            "/?return=" +
            encodeURIComponent(back),
    };
}

export function pickerResponse(call: PickerLink, key: string, current = false) {
    const { gangHref, href, back, slot, scope } = call;
    const commandHref = gangHref + "choose/" + slot + "/command/";
    const offer = props.offer!;
    const group = offer.groups[0];
    return Response.json({
        page: {
            ...props,
            action: href,
            commandHref,
            back,
            gangHref,
            title: call.title,
            rollTable: null,
            offer: {
                ...offer,
                groups: [
                    {
                        ...group,
                        options: [
                            {
                                ...group.options[0],
                                current,
                                control: current ? "remove" : "choose",
                            },
                        ],
                    },
                ],
            },
            recoveryKey: "n26-choice:" + scope + ":" + slot,
            recoveryHref: href + "&recover=1",
            arrivalRecoveryKey: "n26-arrivals:" + scope,
            values: {
                ...props.values,
                request_key: key,
                returning: back,
                __choice_scope: scope,
                __choice_command: commandHref,
                __choice_revision: key,
            },
        },
    });
}

export function followUp({ back, scope, gangHref }: PickerLink) {
    const question = arrivalFixture(["Transport"], back);
    question.gangHref = gangHref;
    question.action = question.action.replace("/arrivals/", gangHref + "next/");
    question.commandHref = question.action.replace("next/", "next/command/");
    question.recoveryHref = question.action + "&recover=1";
    question.recoveryKey = "n26-arrivals:" + scope;
    question.back = back;
    Object.assign(question.values, {
        __choice_scope: scope,
        __choice_revision: JSON.stringify({ Transport: "first" }),
    });
    return question;
}
