import type { PrintSetupProps, SavedSetup } from "./types";

export const setup: SavedSetup = {
    id: "1",
    name: "Night shift",
    href: "/setup/?config=1",
    printHref: "/print/?config=1",
    revision: "signed",
    count: 1,
    header: true,
    stash: false,
    notes: true,
    orientation: "portrait",
};

export function printPage(
    props: Partial<PrintSetupProps> = {},
): PrintSetupProps {
    return {
        gangName: "Sump Runners",
        gangHref: "/gang/",
        owner: null,
        here: "/setup/",
        printHref: "/print/",
        lead: "Choose what to print.",
        viewerKey: "n26-print:1:gang",
        csrfToken: "a",
        canSave: true,
        saved: [setup],
        config: "",
        revision: "",
        scratchRevision: "",
        errors: {},
        values: {
            setup_name: "",
            orientation: "portrait",
            include_header: true,
            include_stash: true,
            include_notes: true,
        },
        marker: "picker",
        slotBudget: 3,
        models: [],
        ...props,
    };
}
