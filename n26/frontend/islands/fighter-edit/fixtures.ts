import { card } from "../../test/modelCard";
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
