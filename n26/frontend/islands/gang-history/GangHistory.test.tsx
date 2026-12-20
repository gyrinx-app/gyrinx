import { createEvent, fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { GangHistory, type GangHistoryProps } from "./GangHistory";

const field = {
    id: "history-kind",
    name: "kind",
    label: "Action type",
    value: "",
    blank: "All action types",
    options: [{ value: "credits", label: "Credits" }],
};

const page: GangHistoryProps = {
    title: "History",
    lead: "Everything done to The Ashen Choir, newest first.",
    owner: { name: "player", href: "/u/player/", badge: null },
    gangName: "The Ashen Choir",
    gangHref: "/n26/gangs/gang/",
    pageLabel: "History",
    action: "/n26/gangs/gang/history/",
    query: "",
    queryLabel: "Search the history",
    kindField: field,
    modelField: {
        id: "history-model",
        name: "model",
        label: "Model",
        value: "",
        blank: "Any model",
        options: [{ value: "vex", label: "Vex" }],
    },
    clearHref: "/n26/gangs/gang/history/",
    narrowed: false,
    summary: "",
    days: [
        {
            label: "Today",
            acts: [
                {
                    time: "14:05",
                    datetime: "2026-12-05T14:05:00+00:00",
                    when: "2026-12-05T14:05:00+00:00",
                    actor: "You",
                    spans: [
                        { text: "hired ", href: "" },
                        { text: "Vex", href: "/n26/fighters/vex/" },
                    ],
                    note: "",
                    subs: [{ name: "Stub gun", detail: "Weapon" }],
                    figures: [
                        {
                            text: "+60¢",
                            title: "What this did to the gang's credits",
                            emphasis: true,
                            muted: false,
                        },
                        {
                            text: "-2 TP",
                            title: "What this spent of a Visit Trading Post action's Trade Points",
                            emphasis: false,
                            muted: true,
                        },
                    ],
                    category: "credits",
                    miniatureId: "vex",
                },
            ],
        },
    ],
    empty: "",
    pages: null,
};

it("filters through a GET form and leaves Enter to submit it", () => {
    render(<GangHistory {...page} query="hired" />);
    const form = screen
        .getByRole("button", { name: "Apply filters" })
        .closest("form")!;
    expect(form.method).toBe("get");
    expect(form.getAttribute("action")).toBe(page.action);
    const search = screen.getByRole("searchbox", { name: page.queryLabel });
    expect(search.getAttribute("name")).toBe("q");
    expect((search as HTMLInputElement).value).toBe("hired");
    const enter = createEvent.keyDown(search, { key: "Enter" });
    fireEvent(search, enter);
    expect(enter.defaultPrevented).toBe(false);
    expect(screen.queryByRole("link", { name: "Clear filters" })).toBeNull();
    expect(screen.getByRole("combobox", { name: "Action type" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "Model" })).toBeTruthy();
    expect(Array.from(new FormData(form))).toEqual([
        ["q", "hired"],
        ["kind", ""],
        ["model", ""],
    ]);
    const vex = screen.getByRole("link", { name: "Vex" });
    expect(vex.getAttribute("href")).toBe("/n26/fighters/vex/");
    expect(vex.firstElementChild?.classList.contains("underline")).toBe(true);
    expect(vex.closest("p")?.textContent).toBe("You hired Vex");
    expect(screen.getByText("+60¢").className).toContain("font-medium");
    expect(screen.getByText("-2 TP").className).toContain("text-muted");
    expect(screen.getByText("Stub gun")).toBeTruthy();
    expect(screen.getByText("Today")).toBeTruthy();
});

it("leaves a former fighter as plain text in the history", () => {
    const day = page.days[0];
    const act = {
        ...day.acts[0],
        spans: [
            { text: "hired ", href: "" },
            { text: "Kestrel", href: "" },
        ],
    };
    render(<GangHistory {...page} days={[{ ...day, acts: [act] }]} />);
    const name = screen.getByText("Kestrel");
    expect(name.closest("a")).toBeNull();
    expect(name.classList.contains("underline")).toBe(false);
});

it("offers clear when the address is already narrowed", () => {
    render(
        <GangHistory
            {...page}
            narrowed
            summary="1 of 4 acts"
            kindField={{ ...field, value: "credits" }}
        />,
    );
    expect(
        screen
            .getByRole("link", { name: "Clear filters" })
            .getAttribute("href"),
    ).toBe(page.clearHref);
    expect(screen.getByText("1 of 4 acts")).toBeTruthy();
    expect(
        (
            screen.getByRole("combobox", {
                name: "Action type",
            }) as HTMLSelectElement
        ).value,
    ).toBe("credits");
});

it("keeps one way to clear the filters when nothing matches", () => {
    render(
        <GangHistory
            {...page}
            days={[]}
            narrowed
            summary="0 of 4 acts"
            empty="Nothing matches that."
        />,
    );
    expect(screen.getByText("Nothing matches that.")).toBeTruthy();
    const resets = screen
        .getAllByRole("link")
        .filter((link) => link.getAttribute("href") === page.clearHref);
    expect(resets).toEqual([
        screen.getByRole("link", { name: "Clear filters" }),
    ]);
});

it("disables the previous control on the first page", () => {
    render(
        <GangHistory
            {...page}
            pages={{
                previous: "",
                next: "?page=2",
                label: "Page 1 of 2",
                numbers: [
                    { elided: false, label: 1, href: "?page=1", current: true },
                    {
                        elided: false,
                        label: 2,
                        href: "?page=2",
                        current: false,
                    },
                ],
            }}
        />,
    );
    const previous = screen.getByRole("link", { name: "Previous page" });
    expect(previous.className).toContain("pointer-events-none");
    expect(previous.getAttribute("href")).toBe("#");
    expect(previous.getAttribute("aria-disabled")).toBe("true");
    expect(previous.tabIndex).toBe(-1);
    expect(screen.getByText("Page 1 of 2")).toBeTruthy();
    const next = screen.getByRole("link", { name: "Next page" });
    expect(next.getAttribute("href")).toBe("?page=2");
    expect(next.className).not.toContain("pointer-events-none");
});
