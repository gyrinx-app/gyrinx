import { ActionBar, FilterMenu, RangeMenu, SearchBar, Toggle } from "../../ui";
import type { CampaignGangPickerProps } from "./CampaignGangPicker";
// Round up to a valid range step so the richest gang remains selectable.
const WEALTH_STEP = 50;

export type Filters = {
    query: string;
    people: string[] | null;
    min: number;
    max: number | null;
    hidePlaying: boolean;
};
export function readFilters(): Filters {
    const params = new URLSearchParams(location.search);
    function amount(field: string) {
        const value = Number(params.get(field));
        return Number.isSafeInteger(value) &&
            value >= 0 &&
            value % WEALTH_STEP === 0
            ? value
            : null;
    }
    return {
        query: params.get("q") ?? "",
        people: params.has("player")
            ? params.getAll("player").filter(Boolean)
            : null,
        min: amount("min") ?? 0,
        max: params.has("max") ? amount("max") : null,
        hidePlaying: params.get("show") !== "all",
    };
}

export function writeFilters(filters: Filters) {
    const url = new URL(location.href);
    const params = url.searchParams;
    for (const name of ["q", "player", "min", "max", "show"])
        params.delete(name);
    if (filters.query) params.set("q", filters.query);
    if (filters.people) {
        if (!filters.people.length) params.set("player", "");
        for (const owner of filters.people) params.append("player", owner);
    }
    if (filters.min) params.set("min", String(filters.min));
    if (filters.max !== null) params.set("max", String(filters.max));
    if (!filters.hidePlaying) params.set("show", "all");
    history.replaceState(history.state, "", url);
}

function range(props: CampaignGangPickerProps, filters: Filters) {
    const wealthTop =
        Math.ceil(props.wealthCeiling / WEALTH_STEP) * WEALTH_STEP;
    const upper = Math.min(wealthTop, filters.max ?? wealthTop);
    const wealth: [number, number] = [Math.min(filters.min, upper), upper];

    return { wealth, wealthTop };
}

export function matchingGangs(
    props: CampaignGangPickerProps,
    filters: Filters,
) {
    const { query, people, hidePlaying } = filters;
    const { wealth } = range(props, filters);
    const needle = query.trim().toLowerCase();
    return props.gangs.filter(
        (gang) =>
            !(hidePlaying && gang.playing) &&
            (people === null || people.includes(gang.owner)) &&
            gang.wealth >= wealth[0] &&
            gang.wealth <= wealth[1] &&
            (!needle || gang.search.includes(needle)),
    );
}

export function GangFilters({
    filters,
    reset,
    picker: props,
    onChange: filter,
}: {
    filters: Filters;
    reset: number;
    picker: CampaignGangPickerProps;
    onChange: (patch: Partial<Filters>) => void;
}) {
    const { query, people, hidePlaying } = filters;
    const { wealth, wealthTop } = range(props, filters);
    // Saved links can name the same player twice or one who has since left.
    const selected =
        people === null
            ? undefined
            : props.playerOptions
                  .map(({ value }) => value)
                  .filter((value) => people.includes(value));
    return (
        <>
            {" "}
            <SearchBar
                value={query}
                onChange={(query) => filter({ query })}
                label="Search gangs"
            />
            <ActionBar surface={false} spaced={false}>
                {props.playerOptions.length > 0 && (
                    <FilterMenu
                        label="Player"
                        options={props.playerOptions}
                        key={JSON.stringify([props.playerOptions, reset])}
                        selected={selected}
                        selectAll={people === null}
                        onApply={(ids) =>
                            filter({
                                people:
                                    ids.length === props.playerOptions.length
                                        ? null
                                        : ids,
                            })
                        }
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
                        onChange={([min, max]) =>
                            filter({
                                min,
                                max: max === wealthTop ? null : max,
                            })
                        }
                    />
                )}
                <Toggle
                    label="Hide gangs already in a campaign"
                    checked={hidePlaying}
                    onCheckedChange={(checked) =>
                        filter({ hidePlaying: checked })
                    }
                />
            </ActionBar>
        </>
    );
}
