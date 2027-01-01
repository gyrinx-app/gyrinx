import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { ModelCard, isModelCard } from "./ModelCard";
import { card } from "../test/modelCard";

test("the delegate’s injury link opens the specialist workflow", () => {
    const href = "/gangs/ash/alliances/vale/injury/";
    const delegate = { ...card, stored: { ...card.stored, injuryHref: href } };
    render(
        <ModelCard
            card={delegate}
            csrfToken="fresh"
            frozen={false}
            onTally={vi.fn()}
        />,
    );
    expect(
        screen
            .getByRole("link", { name: "Record injury" })
            .getAttribute("href"),
    ).toBe(href);
    expect(
        isModelCard({
            ...delegate,
            stored: { ...delegate.stored, injuryHref: "https://other.test/" },
        }),
    ).toBe(false);
});

test("weapon, profile and accessory menus keep independent actions and accessory acquisition inside the weapon menu", async () => {
    const action = (
        label: string,
        target: string,
        separatorBefore = false,
    ) => ({ label, target, tone: "default", separatorBefore });
    render(
        <ModelCard
            card={{
                ...card,
                weapons: [
                    {
                        key: "gun",
                        name: "Autogun",
                        stats: [],
                        traits: [],
                        choices: [],
                        actions: [
                            action("Sell", "/sell/"),
                            {
                                ...action("Delete", "/delete/", true),
                                tone: "danger",
                            },
                        ],
                        accessorise: action("Add accessory", "/add-sight/"),
                        profiles: [
                            {
                                key: "ammo",
                                name: "Warp rounds",
                                stats: [],
                                traits: [],
                                actions: [action("Remove", "/remove-ammo/")],
                            },
                        ],
                        accessories: [
                            {
                                key: "sight",
                                text: "Sight",
                                explanation: "",
                                choices: [],
                                actions: [action("Remove", "/remove-sight/")],
                            },
                        ],
                    },
                ],
            }}
            csrfToken="fresh"
            frozen={false}
            onTally={vi.fn()}
        />,
    );
    expect(screen.queryByRole("link", { name: /Add accessory/ })).toBeNull();
    const trigger = screen.getByRole("button", { name: "More for Autogun" });
    await userEvent.click(trigger);
    const menu = screen.getByRole("menu");
    expect(
        within(menu)
            .getAllByRole("menuitem")
            .map((link) => [link.textContent, link.getAttribute("href")]),
    ).toEqual([
        ["Add accessory", "/add-sight/"],
        ["Sell", "/sell/"],
        ["Delete", "/delete/"],
    ]);
    expect(within(menu).getAllByRole("separator")).toHaveLength(2);
    await userEvent.keyboard("{Escape}");
    expect(document.activeElement).toBe(trigger);
    for (const [name, href] of [
        ["Warp rounds", "/remove-ammo/"],
        ["Sight", "/remove-sight/"],
    ]) {
        await userEvent.click(
            screen.getByRole("button", { name: `More for ${name}` }),
        );
        expect(
            screen
                .getByRole("menuitem", { name: "Remove" })
                .getAttribute("href"),
        ).toBe(href);
        await userEvent.keyboard("{Escape}");
    }
});

test("stored cards keep workflow links and hand dismissal to their owner", async () => {
    const onChoiceVisibility = vi.fn();
    const { container } = render(
        <ModelCard
            card={card}
            csrfToken="fresh"
            frozen={false}
            onTally={vi.fn()}
            onChoiceVisibility={onChoiceVisibility}
        />,
    );
    expect(
        screen.getByRole("link", { name: "Rename Vex" }).getAttribute("href"),
    ).toBe("/rename/");
    expect(
        screen
            .getByRole("link", { name: "Choose skills" })
            .getAttribute("href"),
    ).toBe("/choose/");
    const dismiss = screen.getByRole("button", { name: "Dismiss Skills" });
    expect(dismiss.getAttribute("type")).toBe("button");
    expect(container.querySelector("form")).toBeNull();
    await userEvent.click(dismiss);
    expect(onChoiceVisibility).toHaveBeenCalledWith(
        expect.objectContaining({ dismissHref: "/dismiss/", back: "/equip/" }),
    );
    expect(screen.queryByText("Lore")).toBeNull();
});

test("a pet keeps its owner tooltip and rename pencil beside its name in edit", async () => {
    const stored = { ...card.stored, ownerLabel: "Owned by Nell" };
    render(
        <ModelCard
            card={{ ...card, stored }}
            csrfToken="fresh"
            frozen={false}
        />,
    );
    const name = screen.getByText("Vex");
    const owner = within(name).getByRole("button", { name: "Owned by Nell" });
    expect(within(name).getByRole("link", { name: "Rename Vex" })).toBeTruthy();
    await userEvent.click(owner);
    expect(screen.getByRole("tooltip").textContent).toBe("Owned by Nell");
});

test("the owner link replaces Rename without hiding the rating and skills actions", async () => {
    const stored = { ...card.stored, baseRatingHref: "/rating/" };
    render(
        <ModelCard
            card={{ ...card, stored }}
            csrfToken="fresh"
            frozen={false}
            ownerAction={<a href="/owner/">Owned by Nell</a>}
        />,
    );
    expect(screen.queryByRole("link", { name: "Rename Vex" })).toBeNull();
    const owner = screen.getByRole("link", { name: "Owned by Nell" });
    expect(owner.parentElement?.textContent).toContain("Vex");
    owner.focus();
    for (const control of [
        screen.getByRole("button", { name: /4 TP/ }),
        screen.getByRole("button", { name: "35¢" }),
        screen.getByRole("link", { name: "Override Vex's base rating" }),
        screen.getByRole("link", { name: "Model cards" }),
        screen.getByRole("link", { name: "Active" }),
    ]) {
        await userEvent.tab();
        expect(document.activeElement).toBe(control);
    }
    expect(
        screen
            .getByRole("link", { name: "Override Vex's base rating" })
            .getAttribute("href"),
    ).toBe("/rating/");
    expect(
        screen
            .getByRole("link", { name: "Edit skills & powers" })
            .getAttribute("href"),
    ).toBe("/skills/");
});

test("counter decrement uses recorded tally and frozen cards block writes", async () => {
    const onTally = vi.fn();
    const view = render(
        <ModelCard
            card={card}
            csrfToken="fresh"
            frozen={false}
            onTally={onTally}
        />,
    );
    expect(
        (
            screen.getByRole("button", {
                name: "Take one off Ammo",
            }) as HTMLButtonElement
        ).disabled,
    ).toBe(true);
    await userEvent.click(
        screen.getByRole("button", { name: "Add one to Ammo" }),
    );
    expect(onTally).toHaveBeenCalledWith(
        "ammo-counter",
        1,
        "Ammo",
        "/counter/",
    );
    view.rerender(
        <ModelCard
            card={card}
            csrfToken="fresh"
            frozen
            onTally={onTally}
            onChoiceVisibility={vi.fn()}
        />,
    );
    expect(
        (
            screen.getByRole("button", {
                name: "Add one to Ammo",
            }) as HTMLButtonElement
        ).disabled,
    ).toBe(true);
    expect(
        (
            screen.getByRole("button", {
                name: "Dismiss Skills",
            }) as HTMLButtonElement
        ).disabled,
    ).toBe(true);
});

test("stored metadata and action targets are validated before a response replaces the card", () => {
    expect(isModelCard(card)).toBe(true);
    expect(
        isModelCard({
            ...card,
            stored: {
                ...card.stored,
                statusHref: "https://elsewhere.invalid/",
            },
        }),
    ).toBe(false);
    expect(
        isModelCard({
            ...card,
            details: [
                {
                    ...card.details[0],
                    parts: [
                        {
                            kind: "counter",
                            value: 1,
                            control: { name: "Ammo" },
                        },
                    ],
                },
            ],
        }),
    ).toBe(false);
});

test("short rating help stays a tooltip while overrides and pictures have separate disclosures", async () => {
    const user = userEvent.setup();
    const view = render(
        <ModelCard
            card={card}
            csrfToken="fresh"
            frozen={false}
            onTally={vi.fn()}
        />,
    );
    const shortRating = screen.getByRole("button", { name: "35¢" });
    expect(shortRating.className).toContain("cursor-help");
    await user.click(shortRating);
    expect(screen.getByRole("tooltip").textContent).toBe(
        "Rating, including weapons and wargear",
    );
    expect(screen.queryByRole("dialog")).toBeNull();
    view.rerender(
        <ModelCard
            card={{
                ...card,
                stored: {
                    ...card.stored,
                    imageHref: "/picture.png",
                    ratingOverride: { baseRating: 20, defaultBaseRating: 30 },
                },
            }}
            csrfToken="fresh"
            frozen={false}
            onTally={vi.fn()}
        />,
    );
    const rating = screen.getByRole("button", {
        name: "Vex's rating: 35¢. Includes a base rating override",
    });
    expect(rating.className).toContain("cursor-help");
    await user.click(rating);
    expect(screen.getByRole("dialog").textContent).toContain(
        "Base rating overridden to 20¢.",
    );
    await user.keyboard("{Escape}");
    expect(document.activeElement).toBe(rating);
    const picture = screen.getByRole("button", {
        name: "Show this model's picture",
    });
    await user.click(picture);
    expect(
        within(screen.getByRole("dialog", { name: "Model picture" }))
            .getByRole("img")
            .getAttribute("src"),
    ).toBe("/picture.png");
    await user.keyboard("{Escape}");
    expect(document.activeElement).toBe(picture);
});

test("read-only cards have no steps and live steps never submit a native form", () => {
    const view = render(
        <ModelCard card={card} csrfToken="fresh" frozen={false} />,
    );
    expect(
        screen.queryByRole("button", { name: "Add one to Ammo" }),
    ).toBeNull();
    view.rerender(
        <ModelCard
            card={card}
            csrfToken="fresh"
            frozen={false}
            onTally={vi.fn()}
        />,
    );
    for (const name of ["Add one to Ammo", "Take one off Ammo"]) {
        const button = screen.getByRole("button", { name });
        expect(button.getAttribute("type")).toBe("button");
        expect(button.closest("form")).toBeNull();
    }
});

test("an open choice and its dismiss share one subtle group", () => {
    render(
        <ModelCard
            card={card}
            csrfToken="fresh"
            frozen={false}
            onChoiceVisibility={vi.fn()}
        />,
    );
    const choose = screen.getByRole("link", { name: "Choose skills" });
    const dismiss = screen.getByRole("button", { name: "Dismiss Skills" });
    const group = choose.parentElement;
    expect(group?.getAttribute("role")).toBe("group");
    expect(group?.className).toContain("n26-choice-actions");
    expect(choose.className).toContain("n26-inline-choice");
    expect(dismiss.className).toContain("n26-inline-choice");
    expect(dismiss.closest("[role=group]")).toBe(group);
    expect(choose.className).toContain("bg-current/8");
    expect(choose.className).not.toContain("bg-transparent");
    expect(dismiss.className).toContain("n26-button-subtle");
});

test("a held injury uses the same vertical padding as Add", () => {
    render(
        <ModelCard
            card={{
                ...card,
                details: [
                    {
                        key: "injuries",
                        label: "Lasting Injuries",
                        editHref: "",
                        parts: [
                            {
                                kind: "choice",
                                key: "injury",
                                chosen: "Head Injury",
                                prompt: "Add",
                                control: {
                                    key: "injury",
                                    label: "Lasting Injuries",
                                    href: "/injury/",
                                    back: "/equip/",
                                    dismissHref: "/dismiss-injury/",
                                    restoreHref: "",
                                    resolved: true,
                                    full: false,
                                    several: true,
                                    followsStatus: false,
                                },
                            },
                        ],
                    },
                ],
            }}
            csrfToken="fresh"
            frozen={false}
        />,
    );
    const injury = screen.getByRole("link", { name: "Head Injury" });
    const add = screen.getByRole("link", { name: "Add" });
    expect(injury.className).toContain("bg-current/8");
    expect(injury.className).toContain("n26-inline-choice");
    expect(add.className).toContain("n26-inline-choice");
    expect(injury.closest("dd")).toBe(add.closest("dd"));
});
