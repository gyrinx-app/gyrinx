import { useEffect, useState } from "react";
import {
    Tabs,
    Text,
    type BadgeMark,
    type RecordTableControlsProps,
} from "../../ui";
import {
    CampaignListRow,
    GangListRow,
    RecordIndex,
    type ListedCampaign,
    type ManagedGang,
} from "../../ui/RecordListing";
import {
    CampaignInvitations,
    type Invitation,
} from "../../ui/CampaignInvitations";

export type DashboardTabsProps = {
    selected: string;
    tabs: string[];
    query: string;
    gangFilters: RecordTableControlsProps;
    campaignFilters: RecordTableControlsProps;
    newGangHref: string;
    newCampaignHref: string;
    gangs: ManagedGang[];
    campaigns: ListedCampaign[];
    invitations: Invitation[];
    badges: Record<string, BadgeMark>;
    csrfToken: string;
    returnHref: string;
};

export function DashboardTabs(props: DashboardTabsProps) {
    const [invitations, setInvitations] = useState(props.invitations);
    const [selected, setSelected] = useState(props.selected);
    const [returnHref, setReturnHref] = useState(props.returnHref);

    useEffect(() => {
        function restore() {
            const url = new URL(window.location.href);
            const tab = url.searchParams.get("tab");
            setSelected(
                props.tabs.find((name) => name === tab) ?? props.tabs[0],
            );
            setReturnHref(url.pathname + url.search);
        }
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, [props.tabs]);

    function choose(tab: string) {
        const url = new URL(window.location.href);
        url.searchParams.set("tab", tab);
        window.history.replaceState(window.history.state, "", url);
        setSelected(tab);
        setReturnHref(url.pathname + url.search);
    }

    return (
        <Tabs
            label="Home sections"
            value={selected}
            onChange={choose}
            mobile={{
                visibleLimit: 3,
                heading: "Which tab",
                menuLabel: "Other tabs",
                placeholder: "Search tabs",
            }}
            tabs={[
                {
                    id: "Gangs",
                    label: "Gangs",
                    content: (
                        <RecordIndex
                            filters={props.gangFilters}
                            resetHref="?tab=Gangs"
                            rows={props.gangs}
                            renderRow={(gang) => (
                                <GangListRow layout="menu" gang={gang} />
                            )}
                            empty={{
                                matched: props.query
                                    ? "No gangs match that. Try a shorter search."
                                    : "No gangs match your filters.",
                                none: "No gangs yet — ",
                                action: "Create one",
                                href: props.newGangHref,
                            }}
                        />
                    ),
                },
                {
                    id: "Campaigns",
                    label: "Campaigns",
                    icon: invitations.length > 0 && (
                        <span className="inline-block size-2 rounded-full bg-accent align-middle" />
                    ),
                    content: (
                        <div className="flex flex-col gap-8">
                            <CampaignInvitations
                                {...props}
                                invitations={invitations}
                                returnHref={returnHref}
                                onDeclined={(id) =>
                                    setInvitations((rows) =>
                                        rows.filter((item) => item.id !== id),
                                    )
                                }
                            />
                            <RecordIndex
                                filters={props.campaignFilters}
                                rows={props.campaigns}
                                renderRow={(row) => (
                                    <CampaignListRow
                                        row={row}
                                        badges={props.badges}
                                    />
                                )}
                                empty={{
                                    matched: "No campaigns match your filters.",
                                    none: "No campaigns yet — ",
                                    action: "set one up",
                                    href: props.newCampaignHref,
                                }}
                            />
                        </div>
                    ),
                },
                {
                    id: "Content Packs",
                    label: "Content packs",
                    content: (
                        <div className="py-16 text-center">
                            <Text variant="name">Coming soon</Text>
                            <Text variant="muted" className="mt-1">
                                We're working hard on it.
                            </Text>
                        </div>
                    ),
                },
            ]}
        />
    );
}
