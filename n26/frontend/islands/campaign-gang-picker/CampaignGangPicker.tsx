import { useState } from "react";
import {
    ActionBar,
    Badge,
    Button,
    FilterMenu,
    Link,
    RangeMenu,
    SearchBar,
    Text,
    Toggle,
    UserLink,
    type BadgeMark,
    type FilterOption,
} from "../../ui";

type Gang = {
    pk: string;
    name: string;
    href: string;
    unlimited: boolean;
    budgetHref: string;
    /** The owner's username, which the player filter matches. */
    owner: string;
    /** Owner label used in arbitrator views; absent for player views. */
    ownerLink: { name: string; href: string; badge: string | null } | null;
    wealth: number;
    /** Lower-case name and owner, which the search matches. */
    search: string;
    playing: boolean;
};

export type CampaignGangPickerProps = {
    gangs: Gang[];
    badges: Record<string, BadgeMark>;
    playerOptions: FilterOption[];
    /** The richest gang's wealth: the top of the wealth range. */
    wealthCeiling: number;
};

// Round up to a valid range step so the richest gang remains selectable.
const WEALTH_STEP = 50;

/**
 * Filter eligible campaign gangs by name, player, wealth and membership. Each
 * Add button submits the surrounding form.
 */
export function CampaignGangPicker(props: CampaignGangPickerProps) {
    const wealthTop =
        Math.ceil(props.wealthCeiling / WEALTH_STEP) * WEALTH_STEP;
    const [query, setQuery] = useState("");
    const [people, setPeople] = useState<string[] | null>(null);
    const [wealth, setWealth] = useState<[number, number]>([0, wealthTop]);
    const [hidePlaying, setHidePlaying] = useState(true);
    const needle = query.trim().toLowerCase();
    const shown = props.gangs.filter(
        (gang) =>
            !(hidePlaying && gang.playing) &&
            (people === null || people.includes(gang.owner)) &&
            gang.wealth >= wealth[0] &&
            gang.wealth <= wealth[1] &&
            (!needle || gang.search.includes(needle)),
    );
    const total = props.gangs.length;

    return (
        <>
            <SearchBar value={query} onChange={setQuery} label="Search gangs" />
            <ActionBar surface={false} spaced={false}>
                {props.playerOptions.length > 0 && (
                    <FilterMenu
                        label="Player"
                        options={props.playerOptions}
                        onApply={setPeople}
                    />
                )}
                {props.wealthCeiling > 0 && (
                    <RangeMenu
                        label="Wealth"
                        min={0}
                        max={wealthTop}
                        step={WEALTH_STEP}
                        suffix="¢"
                        atMaxLabel="Any"
                        value={wealth}
                        onChange={setWealth}
                    />
                )}
                <Toggle
                    label="Hide gangs already in a campaign"
                    checked={hidePlaying}
                    onCheckedChange={setHidePlaying}
                />
            </ActionBar>
            <Text variant="supporting">
                <span className="font-semibold text-ink-900 tabular-nums dark:text-ink-100">
                    {shown.length}
                </span>{" "}
                of {total} gang{total === 1 ? "" : "s"}
            </Text>
            <ul className="flex flex-col">
                {shown.map((gang) => (
                    <li
                        key={gang.pk}
                        className="flex items-center gap-3 border-b border-box-border/50 py-2 last:border-b-0"
                    >
                        <div className="min-w-0 flex-1">
                            <Link
                                href={gang.href}
                                tone="current"
                                className="text-base font-semibold"
                            >
                                {gang.name}
                            </Link>
                            {gang.ownerLink && (
                                <span className="ml-1">
                                    <Text as="span" variant="supporting">
                                        <UserLink
                                            name={gang.ownerLink.name}
                                            href={gang.ownerLink.href}
                                            badge={
                                                gang.ownerLink.badge
                                                    ? props.badges[
                                                          gang.ownerLink.badge
                                                      ]
                                                    : null
                                            }
                                        />
                                    </Text>
                                </span>
                            )}
                            {gang.unlimited && (
                                <>
                                    <div className="mt-1">
                                        <Text variant="supporting">
                                            Unlimited credits: credit balances
                                            are not tracked.
                                        </Text>
                                    </div>
                                    {gang.budgetHref && (
                                        <Text as="span" variant="small">
                                            <Link href={gang.budgetHref}>
                                                Review credits budget
                                            </Link>
                                        </Text>
                                    )}
                                </>
                            )}
                        </div>
                        {gang.playing && (
                            <span className="shrink-0">
                                <Badge color="ink">In a campaign</Badge>
                            </span>
                        )}
                        <span className="shrink-0 text-sm tabular-nums text-muted">
                            {gang.wealth}¢
                        </span>
                        {!gang.playing && (
                            <Button
                                type="submit"
                                name="gang"
                                value={gang.pk}
                                size="sm"
                                variant="success"
                                className="shrink-0"
                            >
                                Add
                            </Button>
                        )}
                    </li>
                ))}
            </ul>
            {shown.length === 0 && (
                <div className="py-6 text-center">
                    <Text variant="supporting">No gangs match that.</Text>
                </div>
            )}
        </>
    );
}
