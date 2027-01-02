import {
    ColorName,
    Icon,
    InlineGroup,
    Link,
    SplitRow,
    Stack,
    Text,
} from "../../ui";

type Gang = { name: string; colour: string; won: boolean };

type Battle = {
    href: string;
    title: string;
    date: string;
    dateIso: string;
    result: string;
    gangs: Gang[];
};

export type CampaignRecentBattlesProps = {
    lines: Battle[];
    empty: string;
    noGangs: string;
    showAll: string;
    showAllHref: string;
};

function BattleRow({ battle, noGangs }: { battle: Battle; noGangs: string }) {
    return (
        <li className="relative px-4 py-3 hover:bg-ink-500/5">
            <Stack spacing="tight">
                <SplitRow>
                    <Link href={battle.href} className="n26-row-link">
                        {battle.title}
                    </Link>
                    <InlineGroup>
                        <Text
                            as="time"
                            variant="caption"
                            dateTime={battle.dateIso}
                        >
                            {battle.date}
                        </Text>
                        <Text as="span" variant="caption">
                            {battle.result}
                        </Text>
                    </InlineGroup>
                </SplitRow>
                {battle.gangs.length > 0 ? (
                    <InlineGroup>
                        {battle.gangs.map((gang) => (
                            <Text
                                as="span"
                                variant="supporting"
                                key={gang.name}
                            >
                                <ColorName
                                    name={gang.name}
                                    color={gang.colour}
                                />
                                {gang.won && (
                                    <Icon
                                        name="trophy"
                                        label="Winner"
                                        strokeWidth={2}
                                        tone="accent"
                                        className="inline-block size-4 align-[-0.15em]"
                                    />
                                )}
                            </Text>
                        ))}
                    </InlineGroup>
                ) : (
                    <Text variant="supporting">{noGangs}</Text>
                )}
            </Stack>
        </li>
    );
}

export function CampaignRecentBattles(props: CampaignRecentBattlesProps) {
    if (props.lines.length === 0) {
        return (
            <Text variant="supporting" className="p-4">
                {props.empty}
            </Text>
        );
    }
    return (
        <>
            <ul className="divide-y divide-box-border">
                {props.lines.map((battle) => (
                    <BattleRow
                        key={battle.href}
                        battle={battle}
                        noGangs={props.noGangs}
                    />
                ))}
            </ul>
            <div className="border-t border-box-border px-4 py-3">
                <Link href={props.showAllHref}>{props.showAll}</Link>
            </div>
        </>
    );
}
