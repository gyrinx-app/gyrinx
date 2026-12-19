import type { CampaignAdditionProps } from "../campaign-settings/CampaignAddition";
import type { EditAssetTypeProps } from "../campaign-settings/EditAssetType";

export const counter: Extract<CampaignAdditionProps, { kind: "counter" }> = {
    kind: "counter",
    requestKey: "key",
    recoveryKey: "create-counter",
    title: "Add a counter",
    lead: "A value every gang in the campaign tracks, such as Reputation.",
    action: "/n26/campaigns/dust/counters/add/",
    csrfToken: "csrf",
    submitLabel: "Add counter",
    cancelUrl: "/n26/campaigns/dust/edit/?tab=counters-and-labels",
    sectionTitle: "The counter",
    errors: [],
    breadcrumbs: [
        {
            label: "",
            person: { name: "arbitrator", href: "/n26/users/@arbitrator/" },
        },
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        {
            label: "Counters and labels",
            href: "/n26/campaigns/dust/edit/?tab=counters-and-labels",
        },
        { label: "Add a counter" },
    ],
    name: {
        label: "Name",
        description: 'e.g. "Reputation".',
        errors: [],
        value: "",
        maxLength: 200,
    },
    opening: {
        label: "Starting value",
        description: "",
        errors: [],
        value: "0",
        min: 0,
    },
};

export const label: Extract<CampaignAdditionProps, { kind: "label" }> = {
    kind: "label",
    requestKey: "label-key",
    recoveryKey: "create-label",
    title: "Add a label",
    lead: "An optional set of categories gangs can be placed into, such as factions.",
    action: "/n26/campaigns/dust/labels/add/",
    csrfToken: "csrf",
    submitLabel: "Add label",
    cancelUrl: counter.cancelUrl,
    sectionTitle: "The label",
    errors: [],
    breadcrumbs: [
        counter.breadcrumbs[0],
        counter.breadcrumbs[1],
        counter.breadcrumbs[2],
        counter.breadcrumbs[3],
        { label: "Add a label" },
    ],
    name: {
        label: "Name",
        description: 'What the choice is called, e.g. "Faction".',
        errors: [],
        value: "Alignment",
        maxLength: 200,
    },
    options: {
        label: "Options",
        description: 'One option per line, e.g. "Law Abiding" then "Outlaw".',
        errors: [],
        value: "Law Abiding\nOutlaw",
    },
};

export const assetType: EditAssetTypeProps = {
    heading: "Edit Rakit",
    campaignName: "Dust Falls",
    campaignHref: "/campaign/",
    campaignsHref: "/campaigns/",
    owner: { name: "arbitrator", href: "/owner/" },
    back: "/settings/?tab=asset-types",
    action: "/type/edit/",
    commandHref: "/type/edit/change/",
    csrfToken: "csrf",
    recoveryKey: "type:actor:subject",
    values: {
        label_singular: "Rakit",
        label_plural: "Rakits",
        display_group: "",
        ownership: "pooled",
        snapshot: "signed-original",
    },
    fields: {
        label_singular: { label: "Label", help: "The name for one asset." },
        label_plural: {
            label: "Plural label",
            help: "Leave blank to add an s.",
        },
        display_group: {
            label: "Display group",
            help: "Leave blank for a separate line.",
        },
        ownership: { label: "Ownership", help: "" },
    },
    ownershipNote: "",
    ownerships: [
        {
            value: "pooled",
            label: "Transferable",
            description: "One gang holds it at a time.",
        },
        {
            value: "held-one-each",
            label: "Inherent",
            description: "Each gang has its own.",
        },
    ],
    errors: {},
    conflict: null,
};
