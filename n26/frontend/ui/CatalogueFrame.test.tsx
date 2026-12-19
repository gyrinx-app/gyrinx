import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { CatalogueFrame } from "./CatalogueFrame";

afterEach(() => window.history.replaceState(null, "", "/"));

const sections = [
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

function renderCatalogue() {
    render(
        <CatalogueFrame
            sections={sections}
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
