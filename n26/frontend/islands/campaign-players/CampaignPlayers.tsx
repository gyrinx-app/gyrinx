import type { ComponentProps } from "react";
import {
    Badge,
    Link,
    Stack,
    Table,
    Text,
    UserLink,
    type BadgeMark,
} from "../../ui";

type Person = Omit<
    ComponentProps<typeof UserLink>,
    "badge" | "wrap" | "tone"
> & {
    badge: string | null;
};

type Gang = { name: string; href: string };

type Player = {
    person: Person;
    gangs: Gang[];
    status: string;
    colour: "green" | "ink" | "orange";
    participation: string;
};

export type CampaignPlayersProps = {
    counts: string;
    players: Player[];
    empty: string;
    badges: Record<string, BadgeMark>;
    playerHeading: string;
    statusHeading: string;
};

export function CampaignPlayers(props: CampaignPlayersProps) {
    return (
        <Stack spacing="compact">
            <Text variant="supporting" data-player-counts="">
                {props.counts}
            </Text>
            {props.players.length > 0 ? (
                <Table>
                    <thead>
                        <tr>
                            <th scope="col">{props.playerHeading}</th>
                            <th scope="col" className="text-right">
                                {props.statusHeading}
                            </th>
                        </tr>
                    </thead>
                    <tbody>
                        {props.players.map((player) => (
                            <tr key={player.person.name}>
                                <td>
                                    <UserLink
                                        name={player.person.name}
                                        href={player.person.href}
                                        wrap
                                        badge={
                                            player.person.badge
                                                ? props.badges[
                                                      player.person.badge
                                                  ]
                                                : null
                                        }
                                    />
                                    {player.gangs.length > 0 && (
                                        <Stack as="ul" spacing="tight">
                                            {player.gangs.map((gang) => (
                                                <li key={gang.href}>
                                                    <Link href={gang.href}>
                                                        {gang.name}
                                                    </Link>
                                                </li>
                                            ))}
                                        </Stack>
                                    )}
                                </td>
                                <td className="text-right">
                                    <Badge color={player.colour}>
                                        {player.status}
                                    </Badge>
                                    {player.participation && (
                                        <Text variant="caption">
                                            {player.participation}
                                        </Text>
                                    )}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            ) : (
                <Text variant="supporting">{props.empty}</Text>
            )}
        </Stack>
    );
}
