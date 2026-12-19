import type { ConfirmActionProps } from "../ui/Confirmation";
import type { EditHoldingProps } from "../ui/EditHolding";

export function mountHoldingDialogs() {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
}

export function holdingForm(
    detail = false,
): EditHoldingProps & { kind: "edit" } {
    return {
        kind: "edit",
        heading: "Edit Workshop",
        holdingName: "Workshop",
        campaignName: "Dust Falls",
        campaignHref: "/campaign/",
        campaignsHref: "/campaigns/",
        detailHref: "/asset/c/",
        catalogueName: "Workshop",
        catalogueIncome: 30,
        values: { name: "", income: "", snapshot: "original" },
        fields: {
            name: { label: "Name", help: "" },
            income: { label: "Income", help: "" },
        },
        errors: {},
        conflict: null,
        back: "/campaign/",
        action: "/asset/c/edit/",
        commandHref: "/asset/c/edit/change/" + (detail ? "?from=detail" : ""),
        csrfToken: "csrf",
        recoveryKey: "holding:actor:c",
    };
}

export function removeForm(fromDetail = false): ConfirmActionProps & {
    kind: "remove";
    campaignHref: string;
    fromDetail: boolean;
    command: NonNullable<ConfirmActionProps["command"]>;
} {
    return {
        kind: "remove",
        campaignHref: "/campaign/#assets",
        fromDetail,
        title: "Remove Foundry?",
        lead: "",
        action: "/asset/c/remove/" + (fromDetail ? "?from=detail" : ""),
        csrfToken: "csrf",
        submitLabel: "Remove",
        submitVariant: "danger",
        cancelUrl: "/campaign/#assets",
        cancelLabel: "Cancel",
        breadcrumbs: [],
        command: {
            requestKey: "remove",
            revision: "checked",
            viewer: "arbitrator",
        },
        alerts: [
            {
                tone: "warning",
                title: "You cannot undo this",
                body: "The catalogue entry stays in place.",
                aside: null,
            },
        ],
        facts: [],
        checkbox: null,
        hidden: [],
        notes: [],
        sections: [],
        empty: "",
        bullets: [],
        choice: null,
        errors: [],
    };
}
