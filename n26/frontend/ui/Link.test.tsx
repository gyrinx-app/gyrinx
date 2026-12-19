import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import cotton from "../generated/cotton.json";
import { ActionLinks, Link } from ".";

it("leaves separators to the shared recipe when an action is omitted", () => {
    render(
        <ActionLinks>
            <Link href="/notes">Notes</Link>
            {null}
            <Link href="/lore">Lore</Link>
        </ActionLinks>,
    );
    const links = screen.getAllByRole("link");
    const group = links[0].parentElement!;
    expect(group.className).toBe(cotton.actionLinks);
    expect(Array.from(group.childNodes)).toEqual(links);
});

it("keeps the default accent link and its hover underline", () => {
    render(<Link href="/n26/design/">Overview</Link>);
    const link = screen.getByRole("link", { name: "Overview" });
    expect(link.getAttribute("href")).toBe("/n26/design/");
    expect(link.className.trim()).toBe(cotton.link[0]);
    expect(link.firstElementChild?.className).toBe(cotton.link[1]);
});

it.each(["hover", "always", "dashed", "none"] as const)(
    "applies the %s underline only to the words of a link",
    (underline) => {
        render(
            <Link
                href="/n26/gangs/"
                tone="current"
                underline={underline}
                trailing={<span aria-hidden="true">↗</span>}
            >
                Gangs
            </Link>,
        );
        const link = screen.getByRole("link", { name: "Gangs" });
        expect(link.hasAttribute("underline")).toBe(false);
        expect(link.className.trim()).toBe(cotton.linkCurrent[0]);
        expect(screen.getByText("Gangs").className).toBe(
            cotton.linkUnderline[underline],
        );
        expect(screen.getByText("↗").parentElement).toBe(link);
    },
);
