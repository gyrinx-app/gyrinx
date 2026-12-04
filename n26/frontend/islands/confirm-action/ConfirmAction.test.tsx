import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ConfirmAction, type ConfirmActionProps } from "./ConfirmAction";

const owner = { name: "player", href: "/u/player/", badge: null };

function page(overrides: Partial<ConfirmActionProps> = {}): ConfirmActionProps {
    return {
        title: "Delete The Ashen Choir?",
        lead: "Escher — 2 fighters, 110¢ rating.",
        action: "/n26/gangs/1/delete/",
        csrfToken: "csrf",
        submitLabel: "Delete gang",
        submitVariant: "danger",
        cancelUrl: "/n26/gangs/1/",
        cancelLabel: "Cancel",
        breadcrumbs: [
            { label: "player", person: owner },
            { label: "The Ashen Choir", href: "/n26/gangs/1/" },
            { label: "Delete" },
        ],
        alerts: [
            {
                tone: "warning",
                title: "You cannot undo this",
                body: "You will not be able to bring it back.",
                aside: null,
            },
        ],
        facts: [],
        checkbox: null,
        hidden: [],
        notes: [],
        sections: [],
        empty: "",
        ...overrides,
    };
}

function submitted(label: string) {
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: label,
    }).form!;
    return { form, data: new FormData(form) };
}

it("posts a danger confirmation and offers cancel as a link", () => {
    render(<ConfirmAction {...page()} />);
    const { form, data } = submitted("Delete gang");
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe("/n26/gangs/1/delete/");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe("/n26/gangs/1/");
    expect(screen.getByRole("alert").textContent).toContain(
        "You cannot undo this",
    );
    expect(screen.getAllByRole("button", { name: "Delete gang" })).toHaveLength(
        1,
    );
    expect(
        screen.getByRole("link", { name: "player" }).getAttribute("href"),
    ).toBe("/u/player/");
});

it("keeps repeated fields and an unticked rating box", () => {
    render(
        <ConfirmAction
            {...page({
                title: "Not enough trade points",
                submitLabel: "Buy Mesh armour anyway",
                submitVariant: "success",
                alerts: [
                    {
                        tone: "warning",
                        title: "Not enough trade points for this purchase",
                        body: "Mesh armour uses 3 trade points.",
                        aside: {
                            lead: "You can buy it anyway.",
                            rest: "The purchase records trade points without linking them to an action.",
                        },
                    },
                ],
                facts: [
                    {
                        label: "Remaining",
                        value: "-2",
                        sub: "",
                        ruled: true,
                        strong: true,
                    },
                ],
                checkbox: {
                    name: "rate",
                    value: "paid",
                    label: "Match rating to price",
                    description: "Leave unticked to keep the full rating.",
                    checked: false,
                },
                hidden: [
                    { name: "thing", value: "mesh" },
                    { name: "part", value: "a" },
                    { name: "part", value: "b" },
                    { name: "confirmed", value: "tp-overspend" },
                ],
            })}
        />,
    );
    const { data } = submitted("Buy Mesh armour anyway");
    expect(data.getAll("part")).toEqual(["a", "b"]);
    expect(data.get("thing")).toBe("mesh");
    expect(data.get("confirmed")).toBe("tp-overspend");
    expect(data.get("rate")).toBeNull();
    expect(screen.getByText("Remaining").nextElementSibling?.textContent).toBe(
        "-2",
    );
    fireEvent.click(screen.getByRole("checkbox", { name: /Match rating/ }));
    expect(
        new FormData(submitted("Buy Mesh armour anyway").form).get("rate"),
    ).toBe("paid");
});

it("offers no submit when the action is refused", () => {
    render(
        <ConfirmAction
            {...page({
                submitLabel: "",
                cancelLabel: "Back",
                alerts: [
                    {
                        tone: "warning",
                        title: "",
                        body: "It is used by a rule.",
                        aside: null,
                    },
                ],
            })}
        />,
    );
    expect(screen.queryByRole("button", { name: "Delete gang" })).toBeNull();
    expect(screen.getByRole("link", { name: "Back" })).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain(
        "It is used by a rule.",
    );
});

it("lists each gang and a muted empty pick", () => {
    render(
        <ConfirmAction
            {...page({
                notes: ["Unarchiving gives Faith to the gangs listed here."],
                sections: [
                    {
                        title: "Gangs that have Faith",
                        lines: [
                            { label: "Ash Wolves", value: "1", muted: false },
                            {
                                label: "Rust Kings",
                                value: "Nothing picked yet",
                                muted: true,
                            },
                        ],
                    },
                ],
                empty: "",
            })}
        />,
    );
    expect(
        screen.getByRole("heading", { name: "Gangs that have Faith" }),
    ).toBeTruthy();
    expect(screen.getByText("Nothing picked yet").className).toContain(
        "text-muted",
    );
    expect(
        screen.getByText("Ash Wolves").nextElementSibling?.className ?? "",
    ).not.toContain("text-muted");
});

it("ignores a second submit while the first is still leaving the page", () => {
    render(<ConfirmAction {...page()} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Delete gang",
    }).form!;
    const first = new Event("submit", { bubbles: true, cancelable: true });
    const second = new Event("submit", { bubbles: true, cancelable: true });
    form.dispatchEvent(first);
    form.dispatchEvent(second);
    expect(first.defaultPrevented).toBe(false);
    expect(second.defaultPrevented).toBe(true);
});
