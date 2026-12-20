import { card, model } from "../../test/modelCard";
import { page } from "../../test/equipment";
import type { ModelOptionsProps } from "./ModelOptions";
import type { FighterEditProps } from "./types";
export const here = "/n26/fighters/vex/edit/";
export const recoveryKey = "fighter-edit:player:vex";

export function props(): FighterEditProps {
    return {
        id: "vex",
        gangId: "gang",
        navigationKey: "equip:player:gang",
        name: "Vex",
        gangName: "The Ashen Choir",
        gangHref: "/n26/gangs/gang/",
        role: "Ganger",
        owner: { name: "Player", href: "/users/player/" },
        card,
        tabs: [
            { label: "Edit", href: here, current: true },
            {
                label: "Equip",
                href: "/n26/fighters/vex/equip/",
                current: false,
            },
        ],
        switcher: {
            heading: "Other models",
            menuLabel: "Other models",
            placeholder: "Search models",
            items: [],
        },
        menu: [],
        figures: {
            items: [],
            roster: { count: 1, rating: 35, groups: [], models: [] },
        },
        notes: {
            id: "notes",
            name: "notes",
            label: "Notes",
            initialValue: "",
            config: {},
        },
        lore: {
            id: "lore",
            name: "lore",
            label: "Lore",
            initialValue: "",
            config: {},
        },
        editRevisions: { notes: "0", lore: "0", picture: "0", details: "0" },
        picture: { imageUrl: "", ratio: "4:5", maxPx: 1600 },
        stats: [
            {
                name: "statline-movement",
                label: "M",
                description: "Movement",
                value: "",
                placeholder: '5"',
                highlighted: false,
                firstOfGroup: true,
                error: "",
            },
        ],
        skills: null,
        subtypes: null,
        rules: null,
        dismissed: [],
        activity: {
            gangId: "gang",
            commandHref: "/n26/fighters/vex/actions/command/",
            marks: [],
            hireTime: null,
            panels: [],
            missingCounters: [],
            rankSummaries: [],
            rankHistory: [],
            actionHistory: [],
            results: [],
        },
        renameDialog: null,
        ratingDialog: null,
        equipmentDialog: null,
        statusDialog: null,
        counterDialog: null,
        csrfToken: "fresh",
        here,
        recoveryKey,
        signInHref: "/accounts/login/",
    };
}

export function json(value: unknown, status = 200) {
    return new Response(JSON.stringify(value), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

export const equip = "/n26/fighters/vex/equip/";
export const equipment = {
    ...page,
    model: {
        ...model,
        tabs: props().tabs.map((tab) => ({
            ...tab,
            current: tab.href === equip,
        })),
    },
    action: equip,
    listingHref: equip + "?list=house",
    commandHref: equip + "command/",
    displayHref: equip + "display/",
    gangHref: props().gangHref,
    navigationKey: props().navigationKey,
    recoveryKey: "equip-fighter:player:vex",
};

export const optionsHref = "/n26/fighters/vex/options/";
const allTabs = [
    ...props().tabs,
    { label: "Options", href: optionsHref, current: false },
];
export const allScreens = { ...props(), tabs: allTabs };
export const allGear = {
    ...equipment,
    model: {
        ...equipment.model,
        tabs: allTabs.map((tab) => ({ ...tab, current: tab.href === equip })),
    },
};

export function optionsPage(
    version: number,
    checked = false,
): ModelOptionsProps {
    const {
        id,
        name,
        role,
        owner,
        gangName,
        gangHref,
        navigationKey,
        figures,
        card,
    } = allScreens;
    return {
        modelKey: id,
        name,
        role,
        owner,
        gangName,
        gangHref,
        navigationKey,
        figures,
        card: { ...card, rating: checked ? 60 : 35 },
        tabs: allTabs.map((tab) => ({
            ...tab,
            current: tab.href === optionsHref,
        })),
        switcher: { ...model.switcher, current: optionsHref, items: [] },
        groups: [
            {
                key: "gear",
                visible: true,
                choose: "any",
                options: [
                    { key: "blade", name: "Chainsword", price: 25, checked },
                ],
            },
        ],
        values: {
            gang: "gang",
            selection: checked ? '["blade"]' : "[]",
            selection_label: checked ? "Chainsword" : "",
            snapshot: "snapshot-" + version,
            request_key: "request-" + version,
        },
        action: optionsHref,
        commandHref: optionsHref + "command/",
        back: here,
        recoveryHref: optionsHref + "?recover=1",
        recoveryKey: "model-options:player:gang:vex",
        signInHref: "/accounts/login/",
        csrfToken: "token-" + version,
        conflict: null,
        errors: {},
        messages: [],
    };
}
