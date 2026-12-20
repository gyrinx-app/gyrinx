import type { PaginationData, RecordTableControlsProps } from "../../ui";
import {
    GangListRow,
    RecordIndex,
    type DirectoryGang,
    type EmptyCopy,
} from "../../ui/RecordListing";

export type GangRow = DirectoryGang;

export type GangIndexProps = {
    filters: RecordTableControlsProps;
    rows: GangRow[];
    total: number;
    pages: PaginationData | null;
    empty: EmptyCopy;
};

export function GangIndex(props: GangIndexProps) {
    return (
        <RecordIndex
            {...props}
            renderRow={(gang) => <GangListRow layout="view" gang={gang} />}
        />
    );
}
