import {
    Fragment,
    useEffect,
    useEffectEvent,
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
    navigation?: ReactNode;
    renderEntry: (entry: T) => ReactNode;
};
const recipe = cotton.hireCatalogue;

export function CatalogueFrame<T extends CatalogueEntry>(
    props: CatalogueFrameProps<T>,
) {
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
    const reportFilters = useEffectEvent(() => {
        props.onFiltersChange?.({
            query,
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
    useEffect(() => reportFilters(), [query, categories, range, maxPoints]);
    const [chosen, setChosen] = useState(props.section);
    const [reset, setReset] = useState(0);
    const [openCategories, setOpenCategories] = useState<
        Record<string, boolean>
    >({});
    // A search reveals its matches without changing how the player left the catalogue.
    const [searchCategories, setSearchCategories] = useState<
        Record<string, boolean>
    >({});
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
                props.sections.flatMap((section, sectionIndex) =>
                    section.categories.map((_, categoryIndex) => [
                        `${sectionIndex}:${categoryIndex}`,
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
            <div
                className={recipe.sticky}
                style={{ top: "var(--n26-sticky-top, 0px)" }}
            >
                {props.filters !== false && (
                    <>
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
                    </>
                )}
                <div className={recipe.summary}>
                    {onlySection &&
                        onlySection.name !== "Uncategorised" &&
                        onlySection.name !== props.scopeLabel && (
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
                const key = `${active.sectionIndex}:${category.categoryIndex}`;
                const open = term
                    ? (searchCategories[key] ?? true)
                    : (openCategories[key] ?? props.categoriesOpen !== false);
                return (
                    <div key={key}>
                        {category.name && (
                            <button
                                type="button"
                                className={recipe.category}
                                aria-expanded={open}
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
                                <span className={recipe.categoryName}>
                                    {category.name}
                                </span>
                                <span
                                    className={recipe.categoryCount}
                                    aria-hidden="true"
                                >
                                    {category.matches.length}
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
        <div>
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
