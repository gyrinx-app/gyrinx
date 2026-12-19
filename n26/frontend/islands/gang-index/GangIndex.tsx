import {
    Artwork,
    ButtonLink,
    ColorSwatch,
    GangListFigures,
    Link,
    Text,
    type GangListFiguresData,
    type SvgNode,
} from "../../ui";
import { RecordIndex, type EmptyCopy } from "../../ui/RecordListing";
import type { RecordTableControlsProps } from "../../ui/RecordTableControls";
import type { PaginationData } from "../../ui/Pagination";

export type GangRow = GangListFiguresData & {
    id: string;
    name: string;
    type: string;
    artwork: SvgNode | null;
    colour: string;
    href: string;
    owner: string;
    campaignName: string;
    campaignHref: string;
};

export type GangIndexProps = {
    filters: RecordTableControlsProps;
    rows: GangRow[];
    total: number;
    pages: PaginationData | null;
    empty: EmptyCopy;
};

function GangRowView({ gang }: { gang: GangRow }) {
    return (
        <div className="n26-gang-row @2xl:grid-cols-[minmax(0,1fr)_17rem_9rem]">
            <div className="n26-gang-name">
                <Text as="div" variant="name">
                    <a
                        href={gang.href}
                        className="n26-row-link rounded-control focus-ring"
                    >
                        {gang.colour && <ColorSwatch color={gang.colour} />}
                        {gang.name}
                    </a>
                </Text>
                <Text variant="supporting">
                    <span className="inline-flex max-w-full items-center">
                        {gang.type}
                        {gang.artwork && (
                            <Artwork
                                node={gang.artwork}
                                className="ml-[0.25em] n26-icon-inline shrink-0 [--n26-icon-size:1em]"
                            />
                        )}
                    </span>
                    {gang.owner && <span> · {gang.owner}</span>}
                </Text>
                {gang.campaignHref && (
                    <Text variant="supporting" className="relative mt-1">
                        Campaign:{" "}
                        <Link href={gang.campaignHref}>
                            {gang.campaignName}
                        </Link>
                    </Text>
                )}
            </div>
            <div className="n26-gang-totals">
                <GangListFigures gang={gang} />
            </div>
            <div className="relative [grid-area:actions] flex shrink-0 flex-col items-stretch gap-2 justify-self-end @2xl:flex-row @2xl:items-center">
                <ButtonLink href={gang.href} size="sm" variant="default">
                    View gang
                </ButtonLink>
            </div>
        </div>
    );
}

export function GangIndex(props: GangIndexProps) {
    return (
        <RecordIndex
            {...props}
            rows={props.rows}
            renderRow={(gang) => <GangRowView gang={gang} />}
        />
    );
}
