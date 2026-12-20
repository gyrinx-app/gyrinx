import type { DepartureData } from "../departure/DepartureDialog";

export const departure = {
    commandHref: "/n26/fighters/vex/departure/command/",
    sheetHref: "/n26/gangs/gang/",
    recoveryKey: "departure:player:gang:vex",
    csrfToken: "initial-token",
    signInHref: "/accounts/login/?next=/edit/",
    reason: "",
    offer: {
        requestKey: "issued",
        kind: "refund",
        name: "Vex",
        purchase: "",
        models: ["Vex"],
        gear: ["Autogun"],
        leaving: ["Vex"],
        staying: [],
        fixed: ["Knife"],
        retained: [],
        full: "85¢",
        partial: "55¢",
    },
} satisfies DepartureData;
