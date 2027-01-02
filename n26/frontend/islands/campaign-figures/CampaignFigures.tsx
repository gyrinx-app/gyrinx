import { Text, Tooltip } from "../../ui";

export type CampaignFiguresProps = {
    gangs: number;
    battles: number;
    gangsLabel: string;
    gangsFull: string;
    battlesLabel: string;
    battlesFull: string;
};

function Figure({
    short,
    full,
    value,
}: {
    short: string;
    full: string;
    value: number;
}) {
    return (
        <div className="flex flex-col items-center px-3">
            <dt>
                <Tooltip label={full} size="sm">
                    <Text as="span" variant="caption">
                        {short}
                    </Text>
                </Tooltip>
            </dt>
            <Text as="dd" variant="small">
                {value}
            </Text>
        </div>
    );
}

export function CampaignFigures(props: CampaignFiguresProps) {
    return (
        <div className="overflow-x-auto">
            <dl className="flex w-max items-stretch">
                <Figure
                    short={props.gangsLabel}
                    full={props.gangsFull}
                    value={props.gangs}
                />
                <Figure
                    short={props.battlesLabel}
                    full={props.battlesFull}
                    value={props.battles}
                />
            </dl>
        </div>
    );
}
