import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { ManageTables } from "./ManageTables";

const page = {
    breadcrumbs: [],
    createHref: "/tables/new/",
    tablesHref: "/tables/",
};

test("opens the editor for the chosen table", () => {
    render(
        <ManageTables
            {...page}
            tables={[
                {
                    name: "Ash Wastes",
                    detail: "D6 · 6 territories",
                    href: "/tables/ash/",
                },
                {
                    name: "Dust Falls",
                    detail: "D3 · 3 territories",
                    href: "/tables/dust/",
                },
            ]}
        />,
    );
    expect(
        screen
            .getByRole("link", { name: "Edit Dust Falls" })
            .getAttribute("href"),
    ).toBe("/tables/dust/");
});

test("offers creation and a route back when there are no campaign tables", () => {
    render(<ManageTables {...page} tables={[]} />);
    expect(
        screen.getByRole("link", { name: "Create table" }).getAttribute("href"),
    ).toBe(page.createHref);
    expect(
        screen
            .getByRole("link", { name: "Back to available tables" })
            .getAttribute("href"),
    ).toBe(page.tablesHref);
});
