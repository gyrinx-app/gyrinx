import {
    CampaignListRow,
    RecordIndex,
    type ListedCampaign,
} from "../../../ui/RecordListing";

const common = {
    type: "Territory campaign",
    owner: { name: "kesh", href: "#", badge: null },
    href: "#",
};

const campaigns: ListedCampaign[] = [
    {
        ...common,
        id: "dust",
        name: "Dust Falls",
        status: "Pre-campaign",
        gangs: 6,
        battles: 0,
    },
    {
        ...common,
        id: "sump",
        name: "Sump Wars",
        status: "In progress",
        gangs: 8,
        battles: 12,
    },
    {
        ...common,
        id: "ash",
        name: "The Ash Wastes",
        status: "Post-campaign",
        gangs: 4,
        battles: 20,
    },
];

export default function Example() {
    return (
        <RecordIndex
            filters={{
                action: "",
                query: "",
                noun: "campaigns",
                singular: "campaign",
                typeOptions: [],
            }}
            rows={campaigns}
            renderRow={(row) => <CampaignListRow row={row} badges={{}} />}
            empty={{
                matched: "No campaigns match that. Try a shorter search.",
                none: "No campaigns yet — ",
                action: "set one up",
                href: "#",
            }}
        />
    );
}
