import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { GangWriting, type GangWritingProps } from "./GangWriting";

const figures: GangWritingProps["figures"] = {
    items: [
        {
            short: "R",
            label: "Rating",
            value: "60¢",
            absent: "",
            href: "",
        },
    ],
    roster: {
        count: 1,
        rating: 60,
        groups: [],
        models: [{ name: "Vex", rating: 60 }],
    },
};

const page: GangWritingProps = {
    kind: "lore",
    title: "The Ashen Choir",
    pageLabel: "Lore",
    colour: "var(--color-violet-500)",
    owner: { name: "player", href: "/u/player/", badge: null },
    gangHref: "/n26/gangs/gang/",
    gangType: { name: "Orlock", artwork: null },
    figures,
    imageUrl: "/media/gang.png",
    imageAlt: "A picture of The Ashen Choir",
    prose: [
        {
            tag: "p",
            attributes: {},
            children: ["Founded on a debt."],
        },
    ],
    editUrl: "/n26/gangs/gang/edit/?tab=notes",
    showEdit: true,
    gap: "",
    gapLink: "the edit page",
    editAction: "Edit",
    empty: "",
    entries: [
        {
            name: "Vex",
            profile: "Ganger",
            imageUrl: "/media/vex.png",
            imageAlt: "A picture of Vex",
            prose: [
                {
                    tag: "p",
                    attributes: {},
                    children: ["Nobody knows where Vex came from."],
                },
            ],
            editUrl: "/n26/fighters/vex/edit/",
        },
    ],
};

it("shows the gang story, the model, and the owner's edit links", () => {
    const view = render(<GangWriting {...page} />);
    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading).toBeTruthy();
    expect(heading.textContent).toBe("The Ashen Choir\u2060");
    expect(
        heading.querySelector("[aria-hidden='true']")?.parentElement?.className,
    ).toBe("ml-[0.4em] [&>span]:mr-0");
    const gangType = screen.getByText("Orlock");
    expect(gangType).toBeTruthy();
    expect(gangType.className).toContain("text-ink-800");
    expect(gangType.className).toContain("dark:text-ink-200");
    expect(screen.getByText("Founded on a debt.")).toBeTruthy();
    expect(screen.getByText("Nobody knows where Vex came from.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Vex" })).toBeTruthy();
    expect(screen.getByText("Ganger")).toBeTruthy();
    expect(
        view.container.querySelector("[data-lore-entry='Vex']"),
    ).toBeTruthy();
    expect(view.container.querySelector("[data-notes-entry]")).toBeNull();
    const picture = screen.getByRole("img", {
        name: "A picture of The Ashen Choir",
    });
    expect(picture.getAttribute("src")).toBe("/media/gang.png");
    expect(picture.className).toContain("float-start");
    const edits = screen.getAllByRole("link", { name: "Edit" });
    expect(edits.map((link) => link.getAttribute("href"))).toEqual([
        page.editUrl,
        page.entries[0].editUrl,
    ]);
});

it("names a missing gang-wide story and keeps model lore", () => {
    render(
        <GangWriting
            {...page}
            prose={[]}
            showEdit={false}
            gap="No gang-wide lore yet. Add it via "
            entries={[{ ...page.entries[0], editUrl: page.entries[0].editUrl }]}
        />,
    );
    expect(screen.getByText(/No gang-wide lore yet/)).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "the edit page" })
            .getAttribute("href"),
    ).toBe(page.editUrl);
    expect(screen.queryByText("Nothing written yet.")).toBeNull();
});

it("keeps the edit link when stored writing has no visible text", () => {
    render(<GangWriting {...page} prose={[]} showEdit gap="" />);
    expect(
        screen
            .getAllByRole("link", { name: "Edit" })
            .map((link) => link.getAttribute("href")),
    ).toContain(page.editUrl);
    expect(screen.queryByText(/No gang-wide lore yet/)).toBeNull();
});

it("leaves the owner out of the trail when the gang has none", () => {
    render(<GangWriting {...page} owner={null} showEdit={false} editUrl="" />);
    expect(screen.queryByRole("link", { name: "player" })).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "The Ashen Choir" })
            .getAttribute("href"),
    ).toBe(page.gangHref);
});

it("hides edit links from a reader and says when nothing is written", () => {
    render(
        <GangWriting
            {...page}
            kind="notes"
            pageLabel="Notes"
            prose={[]}
            editUrl=""
            showEdit={false}
            gap=""
            imageUrl=""
            entries={[]}
            empty="Nothing written yet."
        />,
    );
    expect(screen.queryByRole("link", { name: "Edit" })).toBeNull();
    expect(screen.getByText("Nothing written yet.")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 })).toBeTruthy();
});
