import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { PrintGang, type PrintGangProps } from "./PrintGang";

const sheet: PrintGangProps = {
    page: "a4",
    orientation: "landscape",
    margin: "6mm",
    gridColumns: 3,
    toolbar: {
        label: "Crew print controls",
        backHref: "/n26/crew/",
        backLabel: "Back to crew",
    },
    header: {
        title: "Ashen crew",
        subtitle: "Toll bridge · 3 March 2026",
        badge: "",
        columns: [
            [{ label: "Starting crew", value: "1 · 0¢" }],
            [
                { label: "Reinforcements", value: "1 · 5¢" },
                { label: "Crew", value: "Draft" },
            ],
        ],
    },
    campaign: {
        title: "Dust Falls",
        columns: [
            [
                {
                    label: "Territories",
                    text: "Settlement",
                    parts: [
                        {
                            kind: "names",
                            label: "Territories",
                            names: ["Settlement", "Shop (x2)"],
                        },
                    ],
                },
            ],
        ],
    },
    notes: [{ tag: "p", attributes: {}, children: ["Meet at the sump gate."] }],
    stash: {
        badge: "15¢",
        rows: [{ name: "Stub gun", kind: "Weapon", rating: "5¢" }],
    },
    models: [
        {
            title: "Vex",
            subtitle: "Active · Ganger",
            badge: "70¢",
            absent: "",
            statline: [
                [
                    {
                        shortName: "M",
                        value: "5",
                        highlighted: false,
                        modified: false,
                    },
                    {
                        shortName: "T",
                        value: "12",
                        highlighted: true,
                        modified: true,
                    },
                ],
            ],
            typeLine: "Fighter (Ganger)",
            xp: "0/–",
            weapons: {
                columns: [
                    {
                        shortName: "SR",
                        fullName: "Short Range",
                        firstOfGroup: false,
                    },
                    {
                        shortName: "Str",
                        fullName: "Strength",
                        firstOfGroup: true,
                    },
                ],
                rows: [
                    {
                        name: "Combi-weapon",
                        subname: "",
                        stats: null,
                        traits: [],
                        profiles: [
                            {
                                name: "meltagun",
                                stats: [
                                    { value: "6", firstOfGroup: false },
                                    { value: "8", firstOfGroup: true },
                                ],
                                traits: ["Blaze"],
                            },
                        ],
                    },
                ],
            },
            columns: [],
            missing: "",
            override: "",
            foot: {
                notes: [
                    {
                        tag: "p",
                        attributes: {},
                        children: ["Remember the toxin reroll."],
                    },
                ],
                writeInLabel: "",
                imageUrl: "/media/vex.png",
                imageAlt: "A picture of Vex",
            },
        },
        {
            title: "Sull",
            subtitle: "Active · Ganger",
            badge: "50¢",
            absent: "",
            statline: [],
            typeLine: "",
            xp: "",
            weapons: null,
            columns: [],
            missing:
                "Some saved equipment is no longer on this model. It is not shown on the card.",
            override: "",
            foot: {
                notes: [],
                writeInLabel: "Notes",
                imageUrl: "",
                imageAlt: "",
            },
        },
        {
            title: "Mara",
            subtitle: "Starting crew · Long range",
            badge: "",
            absent: "This model is no longer on the roster.",
            statline: null,
            typeLine: "",
            xp: "",
            weapons: null,
            columns: [],
            missing: "",
            override: "",
            foot: null,
        },
    ],
};

it("sizes the paper, hides the toolbar when printing, and keeps one campaign column", () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    const { container } = render(<PrintGang {...sheet} />);
    const paper = container.querySelector(".n26-print-sheet");
    expect(paper?.getAttribute("data-page")).toBe("a4");
    expect(paper?.getAttribute("data-orientation")).toBe("landscape");
    expect(
        container
            .querySelector(".n26-print-grid")
            ?.getAttribute("data-print-cols"),
    ).toBe("3");
    expect(container.querySelector("style")?.textContent).toContain(
        "@page { size: a4 landscape; margin: 6mm; }",
    );
    const toolbar = screen.getByRole("navigation", {
        name: "Crew print controls",
    });
    expect(toolbar.className).toContain("print:hidden");
    expect(
        screen.getByRole("link", { name: "Back to crew" }).getAttribute("href"),
    ).toBe("/n26/crew/");
    fireEvent.click(screen.getByRole("button", { name: "Print" }));
    expect(print).toHaveBeenCalledTimes(1);
    const campaign = screen.getByText("Dust Falls").closest(".n26-print-card");
    expect(campaign?.querySelectorAll(".n26-print-column")).toHaveLength(1);
    expect(
        screen.getByRole("list", { name: "Territories" }).textContent,
    ).toContain("Shop (x2)");
    print.mockRestore();
});

it("keeps weapon headings when the first weapon has no stats, and lines a value under its stat", () => {
    const { container } = render(<PrintGang {...sheet} />);
    expect(
        container.querySelector('th[title="Short Range"]')?.textContent,
    ).toBe("SR");
    expect(container.querySelector('th[title="Strength"]')).not.toBeNull();
    const toughness = screen.getByRole("columnheader", { name: "T" });
    const headers = [...toughness.parentElement!.children];
    const values = toughness.parentElement!.nextElementSibling!.children;
    expect(values[headers.indexOf(toughness)].textContent).toBe("12");
    expect(
        values[headers.indexOf(toughness)].querySelector(".is-modified"),
    ).not.toBeNull();
    expect(container.querySelector(".n26-print-notes")?.textContent).toContain(
        "Remember the toxin reroll.",
    );
    expect(
        container.querySelector(".n26-print-photo img")?.getAttribute("src"),
    ).toBe("/media/vex.png");
    expect(container.querySelectorAll(".n26-print-field")).toHaveLength(2);
    expect(
        screen.getByText("This model is no longer on the roster."),
    ).toBeTruthy();
    expect(
        screen.getByText(
            "Some saved equipment is no longer on this model. It is not shown on the card.",
        ),
    ).toBeTruthy();
});

it("leaves the write-in, picture and gang notes off when the sheet says so", () => {
    const { container } = render(
        <PrintGang
            {...sheet}
            toolbar={null}
            notes={null}
            orientation="portrait"
            gridColumns={2}
            models={sheet.models.map((model) => ({ ...model, foot: null }))}
        />,
    );
    expect(container.querySelector(".n26-print-field")).toBeNull();
    expect(container.querySelector(".n26-print-photo")).toBeNull();
    expect(container.querySelector(".n26-print-notes")).toBeNull();
    expect(screen.queryByRole("navigation")).toBeNull();
    expect(
        container
            .querySelector(".n26-print-grid")
            ?.getAttribute("data-print-cols"),
    ).toBe("2");
});

it("separates a group's parts with a comma and a space", () => {
    render(
        <PrintGang
            {...sheet}
            models={[
                {
                    ...sheet.models[1],
                    columns: [
                        [
                            {
                                label: "Gear",
                                text: "",
                                parts: [
                                    { kind: "text", text: "Respirator" },
                                    { kind: "text", text: "Photo-goggles" },
                                ],
                            },
                        ],
                    ],
                },
            ]}
        />,
    );
    expect(
        screen
            .getByText("Gear")
            .closest(".n26-print-entry")
            ?.querySelector(".n26-print-entry-value")?.textContent,
    ).toBe("Respirator, Photo-goggles");
});

it("prints each marked stash copy in its own cell and keeps a tier on the weapon name", () => {
    const { container } = render(
        <PrintGang
            {...sheet}
            stash={{
                badge: "260¢",
                rows: [
                    { name: "Heavy stubber*", kind: "Weapon", rating: "130¢" },
                    { name: "Heavy stubber*", kind: "Weapon", rating: "130¢" },
                ],
            }}
            models={[
                {
                    ...sheet.models[0],
                    weapons: {
                        columns: sheet.models[0].weapons!.columns,
                        rows: [
                            {
                                ...sheet.models[0].weapons!.rows[0],
                                name: "Bolt launchers (Tier 2)",
                                subname: "",
                            },
                        ],
                    },
                    columns: [
                        [
                            {
                                label: "Gear",
                                text: "",
                                parts: [
                                    {
                                        kind: "text",
                                        text: "Jakara hunting rig (Tier 2)",
                                    },
                                ],
                            },
                        ],
                    ],
                },
            ]}
        />,
    );
    const cells = [...container.querySelectorAll("td")].map(
        (cell) => cell.textContent,
    );
    expect(cells.filter((text) => text === "Heavy stubber*")).toHaveLength(2);
    expect(cells.some((text) => text?.includes("(x2)"))).toBe(false);
    expect(container.textContent).toContain("Bolt launchers (Tier 2)");
    expect(container.textContent).toContain("Jakara hunting rig (Tier 2)");
    expect(container.textContent).not.toContain("Augmentation: Tier 2");
});
