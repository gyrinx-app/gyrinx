import { expect, it } from "vitest";
import {
    canonical,
    visibility,
    combine,
    drop,
    groupByProfile,
    newGroup,
    nudge,
    ungroup,
    type Arrangement,
} from "./cardLayout";
import { runs } from "./Roster";
import type { Sheet } from "./sheet";

const draft: Arrangement = {
    order: ["a", "b", "c", "d", "e"],
    groups: [newGroup(["b", "c"], "Crew")],
    hidden: [],
    pins: {},
    panels: [],
};

it("preserves separate masks when showing a whole group or revealing one member", () => {
    const masked = visibility({ ...draft, hidden: ["c"] }, ["b", "c"], true);
    expect(masked.groups[0].hidden).toBe(true);
    expect(visibility(masked, ["b", "c"], false).hidden).toEqual(["c"]);
    expect(visibility(masked, ["c"], false, true).hidden).toEqual(["b"]);
});

it("moves a group together and moves or detaches its children", () => {
    expect(nudge(draft, ["b", "c"], false).order).toEqual([
        "b",
        "c",
        "a",
        "d",
        "e",
    ]);
    expect(nudge(draft, ["b"], true).groups[0].ids).toEqual(["c", "b"]);
    expect(drop(draft, ["e"], "c").groups[0].ids).toEqual(["b", "e", "c"]);
    expect(drop(draft, ["b"], "end").order).toEqual(["a", "c", "d", "e", "b"]);
    expect(ungroup(draft, ["b"]).groups).toEqual([]);
    expect(combine(draft, newGroup(["c", "e"], "Pets")).groups).toEqual([
        newGroup(["c", "e"], "Pets"),
    ]);
});

it("sorts within a group then compares first members respecting both levels of pins", () => {
    const next = canonical(
        {
            ...draft,
            pins: { a: "bottom", b: "top" },
            groups: [{ ...draft.groups[0], pin: "top" }],
        },
        (a, b) => b.localeCompare(a),
    );
    expect(next.order).toEqual(["b", "c", "e", "d", "a"]);
    expect(canonical(draft, (a, b) => b.localeCompare(a)).order).toEqual([
        "e",
        "d",
        "c",
        "b",
        "a",
    ]);
});

it("moves fighters to both edges of a group without detaching them", () => {
    const last = drop(draft, ["b"], "tail-b");
    expect(last.order).toEqual(["a", "c", "b", "d", "e"]);
    expect(last.groups).toEqual([newGroup(["c", "b"], "Crew")]);
    expect(drop(last, ["b"], "group-c")).toEqual(draft);
    expect(drop(draft, ["b"], "d").groups[0].ids).toEqual(["c"]);
    expect(drop(draft, ["c"], "b").groups[0].ids).toEqual(["b"]);
});

it("returns a fighter to a one-card group without moving the group", () => {
    const apart = drop(draft, ["b"], "end");
    expect(apart.groups).toEqual([newGroup(["c"], "Crew")]);
    expect(drop(apart, ["b"], "group-c")).toEqual(draft);
});

it("reuses a matching profile group for a selection or the entire roster", () => {
    const group = {
        ...newGroup(["c"], "Crew"),
        colour: "red",
        outline: false,
        hidden: true,
    };
    const apart = { ...draft, groups: [group] };
    const profile = (id: string) => (["a", "c"].includes(id) ? "Crew" : id);
    for (const chosen of [["a"], []]) {
        const { next: result, replaced } = groupByProfile(
            apart,
            chosen,
            profile,
        );
        expect(replaced).toEqual([]);
        expect(result.groups.filter((g) => g.name === "Crew")).toEqual([
            { ...group, ids: ["c", "a"] },
        ]);
        expect(result.order).toEqual(["b", "c", "a", "d", "e"]);
        expect(groupByProfile(result, chosen, profile).next).toBe(result);
    }
});

it("groups a selection by profile and releases unselected members", () => {
    const { next } = groupByProfile(draft, ["a", "b", "e"], (id) =>
        id === "b" ? "Gang Queen" : "Gang Sister",
    );
    expect(next.groups.map((g) => g.ids)).toEqual([["a", "e"], ["b"]]);
    expect(next.order).toEqual(["a", "e", "b", "c", "d"]);
});

it("moves a dead pet into the dead section instead of leaving it beside its owner", () => {
    const sheet = {
        layout: { roots: { pet: "pet", owner: "owner", other: "other" } },
        members: ["owner", "other", "pet"].map((id) => ({
            card: {
                stored: { id, status: id === "pet" ? "dead" : "active" },
            },
        })),
    } as unknown as Sheet;
    expect(
        runs(sheet).map((row) => [
            row.section,
            row.members.map((m) => m.card.stored.id),
        ]),
    ).toEqual([
        [undefined, ["owner", "other"]],
        ["dead", ["pet"]],
    ]);
});

it("keeps a living pet beside its dead owner", () => {
    const sheet = {
        layout: { roots: { pet: "owner", owner: "owner", other: "other" } },
        members: ["pet", "other", "owner"].map((id) => ({
            card: {
                stored: { id, status: id === "owner" ? "dead" : "active" },
            },
        })),
    } as unknown as Sheet;
    expect(
        runs(sheet).flatMap((row) => row.members.map((m) => m.card.stored.id)),
    ).toEqual(["other", "owner", "pet"]);
});

it("keeps a dead pet in the dead section when its owner is hidden", () => {
    const sheet = {
        layout: {
            roots: { pet: "pet", owner: "owner", other: "other" },
            masked: ["owner"],
        },
        members: ["owner", "other", "pet"].map((id) => ({
            card: {
                stored: { id, status: id === "pet" ? "dead" : "active" },
            },
        })),
    } as unknown as Sheet;
    expect(
        runs(sheet).map((row) => [
            row.section,
            row.members.map((m) => m.card.stored.id),
        ]),
    ).toEqual([
        [undefined, ["other"]],
        ["dead", ["pet"]],
    ]);
});

it("keeps departed cards out of active groups and the dead row", () => {
    const sheet = {
        members: ["active", "recovery", "dead", "left", "left"].map(
            (status, index) => ({
                card: { stored: { id: String(index), status } },
            }),
        ),
    } as unknown as Sheet;
    expect(runs(sheet).map((row) => row.members.length)).toEqual([2, 1, 2]);
});

it("keeps attached cards inside a group and skips hidden groups", () => {
    const sheet = {
        layout: { ...draft, roots: { pet: "b" } },
        members: ["a", "b", "pet", "c", "d"].map((id) => ({
            card: { stored: { id } },
        })),
    } as unknown as Sheet;
    expect(runs(sheet).map((row) => row.members.length)).toEqual([1, 3, 1]);
    sheet.layout!.masked = ["b", "c", "pet"];
    expect(runs(sheet).map((row) => row.members.length)).toEqual([2]);
});

it("shows a moved casualty in its chosen group beside the automatic group", () => {
    const sheet = {
        layout: {
            order: ["b", "a", "c"],
            deadStart: "c",
            roots: { a: "a", b: "b", c: "c" },
            groups: [
                newGroup(["b", "a"], "Crew"),
                { ...newGroup(["c"], "Memorial"), casualties: true },
            ],
        },
        members: ["b", "a", "c"].map((id) => ({
            card: { stored: { id, status: id === "a" ? "active" : "dead" } },
        })),
    } as unknown as Sheet;
    expect(runs(sheet).map((row) => row.group?.name)).toEqual([
        "Crew",
        "Memorial",
    ]);
    expect(
        runs(sheet, false).map((row) =>
            row.members.map((m) => m.card.stored.id),
        ),
    ).toEqual([["b", "a", "c"]]);
});

it("keeps the automatic group when one casualty leaves and avoids adding live namesakes", () => {
    const group = {
        ...newGroup(["b", "c"], "Crew"),
        casualties: true as const,
    };
    const next = ungroup({ ...draft, groups: [group] }, ["b"]);
    expect(next.groups).toEqual([{ ...group, ids: ["c"] }]);
    const sorted = groupByProfile(next, ["a"], () => "Crew").next;
    expect(sorted.groups.find((g) => g.casualties)?.ids).toEqual(["c"]);
});
