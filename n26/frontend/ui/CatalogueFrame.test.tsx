import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { CatalogueFrame } from "./CatalogueFrame";

afterEach(() => window.history.replaceState(null, "", "/"));

const sampleSections = [
    {
        name: "Armour",
        categories: [
            {
                name: "Protective gear",
                entries: [
                    { key: "jacket", name: "Scope jacket", basePrice: 15 },
                    { key: "vest", name: "Mesh vest", basePrice: 20 },
                ],
            },
        ],
    },
    {
        name: "Field gear",
        categories: [
            {
                name: "Travel equipment",
                entries: [
                    { key: "beacon", name: "Scope beacon", basePrice: 15 },
                ],
            },
        ],
    },
    {
        name: "Uncategorised",
        categories: [
            {
                name: "",
                entries: [
                    { key: "straps", name: "Loose straps", basePrice: 5 },
                ],
            },
        ],
    },
    {
        name: "Tools",
        categories: [
            {
                name: "Workshop kit",
                entries: [
                    { key: "ratchet", name: "Ratchet set", basePrice: 20 },
                ],
            },
        ],
    },
];

function renderCatalogue({
    categoriesOpen = true,
    sections = sampleSections,
    filters = true,
} = {}) {
    render(
        <CatalogueFrame
            sections={sections}
            filters={filters}
            categoriesOpen={categoriesOpen}
            categories={["Protective gear", "Travel equipment", "Workshop kit"]}
            categoryOptions={[
                "Protective gear",
                "Travel equipment",
                "Workshop kit",
            ]}
            section="Armour"
            scopeLabel="Prospector stores"
            sectionLabel="Equipment sections"
            priceFloor={0}
            priceCeiling={30}
            noun="item"
            plural="items"
            empty="No equipment."
            renderEntry={(item) => <p>{item.name}</p>}
        />,
    );
}

it("keeps a single section heading with its filtered count and skips redundant tab stops", async () => {
    const user = userEvent.setup();
    renderCatalogue({ sections: [sampleSections[0]] });
    expect(screen.queryByRole("tablist")).toBeNull();
    expect(screen.queryByRole("tabpanel")).toBeNull();
    const heading = screen.getByRole("heading", { name: "Armour" });
    const count = screen.getByRole("status");
    expect(count.textContent).toBe("2 items");
    const search = screen.getByRole("searchbox");
    await user.type(search, "vest");
    expect(count.textContent).toBe("1 of 2 items");
    screen.getByRole("button", { name: "Collapse all" }).focus();
    await user.tab();
    const category = screen.getByRole("button", { name: "Protective gear" });
    expect(document.activeElement).toBe(category);
    await user.keyboard("{Enter}");
    expect(category.getAttribute("aria-expanded")).toBe("false");
    await user.type(search, "s");
    expect(count.textContent).toBe("0 items");
    expect(heading.isConnected).toBe(true);
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(count.textContent).toBe("2 items");
    expect(screen.getByText("Mesh vest").closest("[hidden]")).toBeNull();
});

it("keeps the count without repeating the scope when managing a single list", () => {
    renderCatalogue({
        sections: [{ ...sampleSections[2], name: "Prospector stores" }],
        filters: false,
    });
    expect(screen.queryByText("Prospector stores")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("1 item");
    expect(screen.getByText("Loose straps")).toBeTruthy();
});

it("updates the category count and results together on Apply filters", async () => {
    const user = userEvent.setup();
    renderCatalogue();
    const trigger = screen.getByRole("button", { name: "Category" });
    await user.click(trigger);
    await user.click(
        screen.getByRole("button", { name: "Select only: Travel equipment" }),
    );
    await user.keyboard("{Escape}");
    expect(trigger.textContent).toBe("Category");
    expect(screen.getByText("Mesh vest")).toBeTruthy();

    await user.click(trigger);
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(trigger.textContent).toBe("Category1");
    expect(screen.getByText("Scope beacon")).toBeTruthy();
    expect(screen.queryByText("Mesh vest")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(screen.getByRole("button", { name: "Category" })).toBeTruthy();
    expect(screen.getByText("Mesh vest")).toBeTruthy();
});

it("uses the live counted sections for keyboard focus, panel contents, and URL state", async () => {
    const user = userEvent.setup();
    renderCatalogue();
    const tabs = within(
        screen.getByRole("tablist", { name: "Equipment sections" }),
    );
    tabs.getByRole("tab", { name: "Armour 2" }).focus();
    await user.keyboard("{End}");
    expect(document.activeElement).toBe(
        tabs.getByRole("tab", { name: "Tools 1" }),
    );
    expect(
        within(screen.getByRole("tabpanel", { name: "Tools" })).getByText(
            "Ratchet set",
        ),
    ).toBeTruthy();
    expect(new URLSearchParams(window.location.search).get("section")).toBe(
        "Tools",
    );

    const search = screen.getByRole("searchbox", {
        name: "Search prospector stores",
    });
    await user.type(search, "Scope");
    expect(tabs.queryByRole("tab", { name: /Tools/ })).toBeNull();
    expect(
        tabs
            .getByRole("tab", { name: "Armour 1" })
            .getAttribute("aria-selected"),
    ).toBe("true");
    expect(
        within(screen.getByRole("tabpanel", { name: "Armour" })).queryByText(
            "Mesh vest",
        ),
    ).toBeNull();
    await user.clear(search);
    await user.type(search, "no matching equipment");
    expect(screen.getByText("Nothing matches those filters.")).toBeTruthy();
    expect(document.activeElement).toBe(search);
    expect(
        screen.getByRole("searchbox", { name: "Search prospector stores" }),
    ).toBe(search);
    await user.clear(search);
    expect(document.activeElement).toBe(search);
    expect(
        within(screen.getByRole("tablist", { name: "Equipment sections" }))
            .getByRole("tab", { name: "Tools 1" })
            .getAttribute("aria-selected"),
    ).toBe("true");
});

it("lets oversized filter controls scroll away so results stay reachable", () => {
    renderCatalogue();
    const bar = screen.getByRole("search").closest<HTMLElement>(".sticky")!;
    Object.defineProperty(bar, "offsetHeight", {
        value: window.innerHeight,
        configurable: true,
    });
    window.dispatchEvent(new Event("resize"));
    expect(bar.style.top).toBe("auto");
    Object.defineProperty(bar, "offsetHeight", { value: 100 });
    window.dispatchEvent(new Event("resize"));
    expect(bar.style.top).toContain("--n26-sticky-top");
});

it("allows keyboard disclosure during a search and reveals fresh matches", async () => {
    const user = userEvent.setup();
    renderCatalogue();
    const search = screen.getByRole("searchbox");
    const category = screen.getByRole("button", { name: "Protective gear" });

    await user.type(search, "scope");
    category.focus();
    await user.keyboard("{Enter}");
    expect(category.getAttribute("aria-expanded")).toBe("false");
    expect(within(category).getByText("Scope jacket")).toBeTruthy();
    expect(
        screen.getByText("Scope jacket", { selector: "p" }).closest("[hidden]"),
    ).not.toBeNull();
    expect(document.activeElement).toBe(category);

    await user.type(search, " ");
    expect(category.getAttribute("aria-expanded")).toBe("false");
    await user.type(search, "jacket");
    expect(category.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText("Scope jacket").closest("[hidden]")).toBeNull();
    await user.click(category);
    await user.click(screen.getByRole("button", { name: "Clear search" }));
    expect(category.getAttribute("aria-expanded")).toBe("true");
    expect(document.activeElement).toBe(search);
});

it("collapses matching categories across sections without overwriting the unfiltered choices", async () => {
    const user = userEvent.setup();
    renderCatalogue({ categoriesOpen: false });
    const gear = () => screen.getByRole("button", { name: "Protective gear" });
    const travel = () =>
        screen.getByRole("button", { name: "Travel equipment" });
    const search = screen.getByRole("searchbox");
    await user.type(search, " ");
    expect(gear().getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("button", { name: "Clear filters" })).toBeNull();
    await user.click(gear());
    await user.type(search, "Scope");
    await user.click(screen.getByRole("button", { name: "Collapse all" }));
    expect(gear().getAttribute("aria-expanded")).toBe("false");
    await user.click(screen.getByRole("tab", { name: "Field gear 1" }));
    expect(travel().getAttribute("aria-expanded")).toBe("false");
    await user.click(screen.getByRole("button", { name: "Expand all" }));
    expect(travel().getAttribute("aria-expanded")).toBe("true");

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(travel().getAttribute("aria-expanded")).toBe("false");
    await user.click(screen.getByRole("tab", { name: "Armour 2" }));
    expect(gear().getAttribute("aria-expanded")).toBe("true");
});

it("offers group actions only when the visible section has named results", async () => {
    const user = userEvent.setup();
    renderCatalogue();
    const actions = () =>
        screen.queryAllByRole("button", { name: /^(Expand|Collapse) all$/ });
    await user.click(screen.getByRole("tab", { name: "Uncategorised 1" }));
    expect(screen.getByText("Loose straps")).toBeTruthy();
    expect(actions()).toHaveLength(0);

    const search = screen.getByRole("searchbox");
    await user.type(search, "no matches");
    expect(actions()).toHaveLength(0);
    await user.clear(search);
    await user.type(search, "scope");
    expect(actions()).toHaveLength(2);
});

it("omits both group actions from an empty catalogue", () => {
    renderCatalogue({ sections: [], filters: false });
    expect(screen.getByText("No equipment.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Expand all" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Collapse all" })).toBeNull();
});
