import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { OtherActions, type OtherActionsProps } from "./OtherActions";

const page: OtherActionsProps = {
    gangName: "The Lanterns",
    gangHref: "/n26/gangs/lanterns/",
    visit: {
        title: "Visit Trading Post",
        body: "This action is not normally used by Spyre Hunters gangs. You can still use it for house rules or an exception.",
        href: "/n26/gangs/lanterns/trade-points/",
        label: "Set up Trading Post visit →",
    },
    empty: "No other actions for this gang. Available actions are shown on the gang page.",
};

it("offers the excluded trading post visit from the gang trail", () => {
    render(<OtherActions {...page} />);
    expect(
        screen.getByRole("heading", { level: 1, name: "Other actions" }),
    ).toBeTruthy();
    expect(
        screen.getByRole("heading", { level: 2, name: "Visit Trading Post" }),
    ).toBeTruthy();
    expect(screen.getByText(/house rules or an exception/)).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "The Lanterns" }).getAttribute("href"),
    ).toBe("/n26/gangs/lanterns/");
    expect(
        screen
            .getByRole("link", { name: "Set up Trading Post visit →" })
            .getAttribute("href"),
    ).toBe("/n26/gangs/lanterns/trade-points/");
    expect(screen.queryByText(page.empty)).toBeNull();
});

it("says when the gang page already shows every action", () => {
    render(<OtherActions {...page} visit={null} />);
    expect(screen.getByText(page.empty)).toBeTruthy();
    expect(
        screen.queryByRole("heading", { name: "Visit Trading Post" }),
    ).toBeNull();
    expect(
        screen.queryByRole("link", { name: "Set up Trading Post visit →" }),
    ).toBeNull();
    expect(
        screen.getByRole("link", { name: "The Lanterns" }).getAttribute("href"),
    ).toBe("/n26/gangs/lanterns/");
});
