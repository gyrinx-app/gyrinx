import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { CardControlsContext } from "../../ui";
import { ModelCardTabs, type ModelCardTabsProps } from "../../ui/ModelCardTabs";
import { initialPanels } from "./entry";

const props: ModelCardTabsProps = {
    card: {
        name: "Vex",
        rating: 55,
        profileName: "Ganger",
        ownerLine: "",
        typeLine: "",
        xp: 0,
        xpTarget: "–",
        statGroups: [],
        typeSpan: 1,
        details: [],
        weaponColumns: [],
        weapons: [],
    },
    lore: {
        written: true,
        content: [{ tag: "strong", attributes: {}, children: ["Iron Span"] }],
        editHref: "/edit/",
    },
    notes: { written: false, content: [], editHref: "/edit/" },
};

it("keeps each card's selection local and shows formatted lore and editor links", async () => {
    const user = userEvent.setup();
    render(
        <>
            <ModelCardTabs {...props} />
            <ModelCardTabs
                {...props}
                card={{ ...props.card, name: "Sull" }}
                notes={{ ...props.notes, editHref: "" }}
            />
        </>,
    );
    const vex = within(
        screen.getByRole("tablist", { name: "Vex card panels" }),
    );
    const sull = within(
        screen.getByRole("tablist", { name: "Sull card panels" }),
    );
    await user.click(vex.getByRole("tab", { name: "Lore" }));
    const panel = within(screen.getByRole("tabpanel", { name: "Lore" }));
    expect(panel.getByText("Iron Span").tagName).toBe("STRONG");
    expect(panel.getByRole("link", { name: "Edit" }).getAttribute("href")).toBe(
        "/edit/",
    );
    expect(
        sull.getByRole("tab", { name: "Card" }).getAttribute("aria-selected"),
    ).toBe("true");

    await user.click(vex.getByRole("tab", { name: "Notes" }));
    expect(screen.getByText("No notes yet.")).toBeTruthy();
    await user.click(sull.getByRole("tab", { name: "Notes" }));
    const [owner, reader] = screen.getAllByRole("tabpanel", { name: "Notes" });
    expect(
        within(owner).getByRole("link", { name: "Edit" }).getAttribute("href"),
    ).toBe("/edit/");
    expect(within(reader).queryByRole("link", { name: "Edit" })).toBeNull();
    expect(within(reader).queryByText("No notes yet.")).toBeNull();
});

it("retains each panel chosen in the native fallback when the sheet mounts", () => {
    const host = document.createElement("div");
    host.innerHTML =
        '<div data-member="vex" class="n26-model-card-fallback"><input type="radio" value="lore" checked></div>' +
        '<div data-member="sull" class="n26-model-card-fallback"><input type="radio" value="notes" checked></div>';
    const panels = initialPanels(host);
    expect(panels).toEqual({ vex: "lore", sull: "notes" });
    render(<ModelCardTabs {...props} initialPanel={panels.vex} />);
    expect(
        screen.getByRole("tab", { name: "Lore" }).getAttribute("aria-selected"),
    ).toBe("true");
});

it("names compact choice sources and keeps eligible dismissal controls", async () => {
    const onChoiceVisibility = vi.fn();
    const dismiss = {
        key: "gear",
        label: "Channel",
        href: "",
        dismissHref: "/dismiss/",
        restoreHref: "",
        back: "/",
        resolved: false,
        full: false,
        several: false,
        followsStatus: false,
    };
    render(
        <CardControlsContext.Provider
            value={{
                csrfToken: "local-token",
                frozen: false,
                onChoiceVisibility,
            }}
        >
            <ModelCardTabs
                {...props}
                card={{
                    ...props.card,
                    details: [
                        {
                            label: "Gear",
                            parts: [
                                {
                                    kind: "gear",
                                    lines: ["Harness", "Rebreather"].map(
                                        (name) => ({
                                            text: name,
                                            sourceName: name,
                                            explanation: "",
                                            choices: [
                                                {
                                                    label: "Channel",
                                                    values: ["—"],
                                                    controls: [dismiss],
                                                },
                                            ],
                                        }),
                                    ),
                                },
                            ],
                        },
                    ],
                }}
            />
        </CardControlsContext.Provider>,
    );
    expect(screen.getByText("Harness — Channel:")).toBeTruthy();
    expect(screen.getByText("Rebreather — Channel:")).toBeTruthy();
    expect(
        screen.getAllByRole("button", { name: "Dismiss Channel" }),
    ).toHaveLength(2);
    await userEvent.click(
        screen.getAllByRole("button", { name: "Dismiss Channel" })[0],
    );
    expect(onChoiceVisibility).toHaveBeenCalledWith(dismiss);
    expect(screen.queryByRole("link", { name: "Change" })).toBeNull();
});
