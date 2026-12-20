import type {
    BadgeMark,
    PaginationData,
    RecordTableControlsProps,
} from "../../ui";
import {
    CampaignListRow,
    RecordIndex,
    type EmptyCopy,
    type ListedCampaign,
} from "../../ui/RecordListing";

export type CampaignRow = ListedCampaign;

export type CampaignIndexProps = {
    filters: RecordTableControlsProps;
    rows: CampaignRow[];
    badges: Record<string, BadgeMark>;
    total: number;
    pages: PaginationData | null;
    empty: EmptyCopy;
};

export function CampaignIndex(props: CampaignIndexProps) {
    return (
        <RecordIndex
            filters={props.filters}
            total={props.total}
            pages={props.pages}
            empty={props.empty}
            rows={props.rows}
            renderRow={(row) => (
                <CampaignListRow row={row} badges={props.badges} />
            )}
        />
    );
}
