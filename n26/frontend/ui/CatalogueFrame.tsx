import {
    Fragment,
    useEffect,
    useEffectEvent,
    useId,
    useMemo,
    useState,
    type ReactNode,
} from "react";
import cotton from "../generated/cotton.json";
import {
    FilterMenu,
    Icon,
    RangeMenu,
    SearchBar,
    SectionHeading,
    Tabs,
    Text,
} from "./index";

export type CatalogueEntry = {
    key: string;
    name: string;
    keywords?: string;
    basePrice: number;
    tradePoints?: number | null;
    exclusive?: boolean;
};
export type CatalogueSection<T> = {
    name: string;
    categories: Array<{ name: string; entries: T[] }>;
};
export type CatalogueFilters = {
    query: string;
    categories?: string[];
    range?: [number, number];
    maxPoints?: number;
    openCategories?: Record<string, boolean>;
    searchCategories?: Record<string, boolean>;
};
export type CatalogueFrameProps<T extends CatalogueEntry> = {
    initialFilters?: CatalogueFilters;
    onFiltersChange?: (filters: CatalogueFilters) => void;
    scopeLabel: string;
    section: string;
    onSectionChange?: (name: string) => void;
    priceFloor: number;
    priceCeiling: number;
    categories: string[];
    categoryOptions: string[];
    sections: CatalogueSection<T>[];
    tradePointsCeiling?: number;
    hasTradePoints?: boolean;
    filters?: boolean;
    noun: string;
    plural: string;
    sectionLabel: string;
    empty: string;
    categoriesOpen?: boolean;
    /** Omit when credits alone do not describe the purchase. */
    listedPrice?: (entry: T) => number | undefined;
    navigation?: ReactNode;
    renderEntry: (entry: T) => ReactNode;
};
const recipe = cotton.hireCatalogue;
const categoryKey = (section: string, category: string) =>
    JSON.stringify([section, category]);

// At large text sizes or in landscape the controls can hide the results.
function fitControls(bar: HTMLDivElement | null) {
    if (!bar) return;
    const resize = () => {
        bar.style.top =
            bar.offsetHeight > window.innerHeight / 3
                ? "auto"
                : "var(--n26-sticky-top, 0px)";
    };
    resize();
    const observer =
        typeof ResizeObserver === "undefined"
            ? null
            : new ResizeObserver(resize);
    observer?.observe(bar);
    window.addEventListener("resize", resize);
    return () => {
        observer?.disconnect();
        window.removeEventListener("resize", resize);
    };
}

function priceRange<T>(entries: T[], price: (entry: T) => number | undefined) {
    let low = Infinity;
    let high = -Infinity;
    for (const entry of entries) {
        const value = price(entry);
        if (value === undefined) return null;
        low = Math.min(low, value);
        high = Math.max(high, value);
    }
    return low === high ? `${low}¢` : `${low}–${high}¢`;
}

export function CatalogueFrame<T extends CatalogueEntry>(
    props: CatalogueFrameProps<T>,
) {
    const catalogueId = useId();
    const previous = props.initialFilters;
    const [query, setQuery] = useState(previous?.query ?? "");
    const [categories, setCategories] = useState(
        () =>
            previous?.categories?.filter((name) =>
                props.categoryOptions.includes(name),
            ) ?? props.categories,
    );
    const [range, setRange] = useState<[number, number]>(() => {
        const [low, high] = previous?.range ?? [
            props.priceFloor,
            props.priceCeiling,
        ];
        return low >= props.priceFloor && high <= props.priceCeiling
            ? [low, high]
            : [props.priceFloor, props.priceCeiling];
    });
    const [maxPoints, setMaxPoints] = useState(
        Math.min(
            previous?.maxPoints ?? Infinity,
            props.tradePointsCeiling ?? 0,
        ),
    );
    const [openCategories, setOpenCategories] = useState<
        Record<string, boolean>
    >(previous?.openCategories ?? {});
    // Search disclosure belongs to one query, separate from the unfiltered list.
    const [searchCategories, setSearchCategories] = useState<
        Record<string, boolean>
    >(previous?.searchCategories ?? {});
    const reportFilters = useEffectEvent(() => {
        props.onFiltersChange?.({
            query,
            openCategories,
            searchCategories,
            categories:
                categories.length === props.categories.length
                    ? undefined
                    : categories,
            range:
                range[0] === props.priceFloor && range[1] === props.priceCeiling
                    ? undefined
                    : range,
            maxPoints:
                maxPoints === props.tradePointsCeiling ? undefined : maxPoints,
        });
    });
    useEffect(
        () => reportFilters(),
        [query, categories, range, maxPoints, openCategories, searchCategories],
    );
    const [chosen, setChosen] = useState(props.section);
    const [reset, setReset] = useState(0);
    const term = query.trim().toLowerCase();
    const setDisclosure = term ? setSearchCategories : setOpenCategories;
    const allSections = useMemo(
        () =>
            props.sections
                .map((section, sectionIndex) => ({
                    ...section,
                    sectionIndex,
                    total: section.categories.reduce(
                        (sum, category) => sum + category.entries.length,
                        0,
                    ),
                    categories: section.categories.map(
                        (category, categoryIndex) => ({
                            ...category,
                            categoryIndex,
                            matches: category.entries.filter(
                                (entry) =>
                                    (!term ||
                                        [
                                            entry.name,
                                            entry.keywords,
                                            category.name,
                                            section.name,
                                        ]
                                            .filter(Boolean)
                                            .join(" ")
                                            .toLowerCase()
                                            .includes(term)) &&
                                    entry.basePrice >= range[0] &&
                                    entry.basePrice <= range[1] &&
                                    (!!entry.exclusive ||
                                        (entry.tradePoints ?? 0) <= maxPoints),
                            ),
                            selected:
                                props.filters === false ||
                                !category.name ||
                                categories.includes(category.name),
                        }),
                    ),
                }))
                .map((section) => ({
                    ...section,
                    count: section.categories.reduce(
                        (sum, category) =>
                            sum +
                            (category.selected ? category.matches.length : 0),
                        0,
                    ),
                })),
        [props.sections, props.filters, term, categories, range, maxPoints],
    );
    // Filtering down to one match must not replace the section navigation.
    const onlySection = allSections.length === 1 ? allSections[0] : null;
    const live = allSections.filter((section) => section.count > 0);
    const selectedSection = props.onSectionChange ? props.section : chosen;
    const active =
        live.find((section) => section.name === selectedSection) ?? live[0];
    const visibleCategories =
        active?.categories.filter(
            (category) => category.selected && category.matches.length > 0,
        ) ?? [];
    const filtering =
        props.filters !== false &&
        (!!term ||
            categories.length !== props.categories.length ||
            range[0] > props.priceFloor ||
            range[1] < props.priceCeiling ||
            maxPoints < (props.tradePointsCeiling ?? 0));
    const categoryOptions = useMemo(
        () =>
            props.categoryOptions.map((name) => ({ value: name, label: name })),
        [props.categoryOptions],
    );
    function changeQuery(value: string) {
        if (value.trim().toLowerCase() !== term) setSearchCategories({});
        setQuery(value);
    }
    function clear() {
        changeQuery("");
        setCategories(props.categories);
        setRange([props.priceFloor, props.priceCeiling]);
        setMaxPoints(props.tradePointsCeiling ?? 0);
        setReset((value) => value + 1);
    }
    function toggleAll(open: boolean) {
        setDisclosure(
            Object.fromEntries(
                props.sections.flatMap((section) =>
                    section.categories.map((category) => [
                        categoryKey(section.name, category.name),
                        open,
                    ]),
                ),
            ),
        );
    }
    function chooseSection(name: string) {
        if (props.onSectionChange) props.onSectionChange(name);
        else setChosen(name);
        const url = new URL(window.location.href);
        url.searchParams.set("section", name);
        window.history.replaceState(window.history.state, "", url);
    }
    useEffect(() => {
        // A controlled catalogue restores its section with the page.
        if (props.onSectionChange) return;
        const restore = () =>
            setChosen(
                new URLSearchParams(window.location.search).get("section") ||
                    props.section,
            );
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, [props.section, props.onSectionChange]);
    function stickyControls(strip: ReactNode) {
        return (
            <div className={recipe.sticky} ref={fitControls}>
                {props.filters !== false && (
                    <div className="flex flex-wrap items-center gap-2 [&>[role=search]]:min-w-0 [&>[role=search]]:flex-[1_1_17rem]">
                        <SearchBar
                            value={query}
                            onChange={changeQuery}
                            label={`Search ${props.scopeLabel.toLowerCase()}`}
                        />
                        {(categoryOptions.length > 0 ||
                            props.priceCeiling > props.priceFloor ||
                            props.hasTradePoints) && (
                            <div className="flex flex-wrap items-center gap-2">
                                {categoryOptions.length > 0 && (
                                    <FilterMenu
                                        key={reset}
                                        label="Category"
                                        options={categoryOptions}
                                        selected={
                                            props.initialFilters
                                                ? categories
                                                : undefined
                                        }
                                        onApply={setCategories}
                                    />
                                )}
                                {props.priceCeiling > props.priceFloor && (
                                    <RangeMenu
                                        label="Price"
                                        min={props.priceFloor}
                                        max={props.priceCeiling}
                                        step={
                                            (props.priceCeiling -
                                                props.priceFloor) %
                                                5 ===
                                            0
                                                ? 5
                                                : 1
                                        }
                                        suffix="¢"
                                        atMaxLabel="Any"
                                        value={range}
                                        onChange={setRange}
                                    />
                                )}
                                {props.hasTradePoints && (
                                    <RangeMenu
                                        label="Trade points"
                                        min={0}
                                        max={props.tradePointsCeiling ?? 0}
                                        step={1}
                                        prefix="≤ "
                                        atMinLabel="Freely available"
                                        atMaxLabel="Any"
                                        maximumOnly
                                        value={[0, maxPoints]}
                                        onChange={([, maximum]) =>
                                            setMaxPoints(maximum)
                                        }
                                    />
                                )}
                            </div>
                        )}
                    </div>
                )}
                <div className={recipe.summary}>
                    {onlySection &&
                        onlySection.name !== "Uncategorised" &&
                        onlySection.name.toLowerCase() !==
                            props.scopeLabel.toLowerCase() && (
                            <SectionHeading
                                level={2}
                                variant="compact"
                                className="wrap-anywhere"
                            >
                                {onlySection.name}
                            </SectionHeading>
                        )}
                    <span role="status" aria-live="polite" aria-atomic="true">
                        <span className={recipe.summaryCount}>
                            {active?.count ?? 0}
                        </span>
                        {active && active.count !== active.total ? (
                            <> of {active.total}</>
                        ) : null}{" "}
                        {(active?.total ?? 0) === 1 ? props.noun : props.plural}
                    </span>
                    {filtering && (
                        <button
                            type="button"
                            className={recipe.filterButton}
                            onClick={clear}
                        >
                            Clear filters
                        </button>
                    )}
                    {visibleCategories.some((category) => category.name) && (
                        <span className={recipe.summaryActions}>
                            <button
                                type="button"
                                className={recipe.filterButton}
                                onClick={() => toggleAll(true)}
                            >
                                Expand all
                            </button>
                            <button
                                type="button"
                                className={recipe.filterButton}
                                onClick={() => toggleAll(false)}
                            >
                                Collapse all
                            </button>
                        </span>
                    )}
                </div>
                {strip}
            </div>
        );
    }

    const activePanel = active && (
        <>
            {visibleCategories.map((category) => {
                const key = categoryKey(active.name, category.name);
                const open = term
                    ? (searchCategories[key] ?? true)
                    : (openCategories[key] ?? props.categoriesOpen !== false);
                const id = `${catalogueId}-${active.sectionIndex}-${category.categoryIndex}`;
                const count = category.matches.length;
                const preview = open
                    ? ""
                    : category.matches
                          .slice(0, 2)
                          .map((entry) => entry.name)
                          .join(", ");
                const price =
                    !open && props.listedPrice
                        ? priceRange(category.matches, props.listedPrice)
                        : null;
                return (
                    <div key={key}>
                        {category.name && (
                            <button
                                type="button"
                                className={`${recipe.category} border-t border-box-border py-2 aria-expanded:bg-ink-500/5`}
                                aria-expanded={open}
                                aria-describedby={id}
                                onClick={() =>
                                    setDisclosure((previous) => ({
                                        ...previous,
                                        [key]: !open,
                                    }))
                                }
                            >
                                <span
                                    className={`${recipe.gutter} ${open ? "rotate-180" : ""}`}
                                >
                                    <Icon name="chevron-down" strokeWidth={2} />
                                </span>
                                <span className="min-w-0 flex-1">
                                    <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                                        <Text
                                            as="span"
                                            variant="compact"
                                            className="min-w-0 wrap-anywhere"
                                        >
                                            {category.name}
                                        </Text>
                                        <span
                                            aria-hidden="true"
                                            className={`${recipe.tabCount} shrink-0`}
                                        >
                                            {count}
                                        </span>
                                    </span>
                                    {!open && (
                                        <Text
                                            as="span"
                                            variant="fine"
                                            aria-hidden="true"
                                            className="mt-0.5 flex items-baseline gap-2 text-ink-600 dark:text-ink-300"
                                        >
                                            <span className="min-w-0 flex-1 truncate">
                                                {preview}
                                            </span>
                                            {price && (
                                                <span className="max-w-1/2 text-right tabular-nums wrap-anywhere">
                                                    {price}
                                                </span>
                                            )}
                                        </Text>
                                    )}
                                </span>
                                <span id={id} hidden>
                                    {`${count} ${count === 1 ? props.noun : props.plural}.`}
                                    {preview && ` ${preview}.`}
                                    {price && ` Listed price ${price}.`}
                                </span>
                            </button>
                        )}
                        <div hidden={!!category.name && !open}>
                            {category.matches.map((entry) => (
                                <Fragment key={entry.key}>
                                    {props.renderEntry(entry)}
                                </Fragment>
                            ))}
                        </div>
                    </div>
                );
            })}
        </>
    );

    const results = onlySection ? (
        <>
            {stickyControls(null)}
            {activePanel}
        </>
    ) : (
        <Tabs
            label={props.sectionLabel}
            value={active?.name ?? ""}
            onChange={chooseSection}
            variant="catalogue"
            mobile={{
                visibleLimit: 2,
                heading: "Which section",
                menuLabel: "Other sections",
                placeholder: "Search sections",
            }}
            wrapStrip={stickyControls}
            tabs={live.map((section) => ({
                id: section.name,
                label: section.name,
                suffix: (
                    <span className={recipe.tabCount}>{section.count}</span>
                ),
                content: section === active ? activePanel : null,
            }))}
        />
    );

    return (
        <div className="min-w-0">
            {props.navigation}
            {results}
            {!active && (
                <div className={recipe.empty}>
                    {filtering ? (
                        <>
                            Nothing matches those filters.{" "}
                            <button
                                type="button"
                                className={recipe.filterButton}
                                onClick={clear}
                            >
                                Clear them
                            </button>
                        </>
                    ) : (
                        props.empty
                    )}
                </div>
            )}
        </div>
    );
}
