import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import {
    AllianceAuthoring,
    type AllianceAuthoringProps,
} from "./AllianceAuthoring";

const terms: AllianceAuthoringProps = {
    csrfToken: "test",
    staged: true,
    pickUrl: "/pick/",
    groupUrl: "/group/",
    publication: null,
    path: "/terms/",
    postUrl: "/terms/?section=terms",
    section: "terms",
    entries: [],
    errors: [],
    editing: "",
    tabs: ["Terms", "Formation choices", "Benefits", "Drawbacks"].map(
        (label, index) => ({
            label,
            href: "/section/" + index,
            current: index === 0,
        }),
    ),
    fields: [],
};

function field(
    key: string,
    label: string,
    options: string[] = [],
): AllianceAuthoringProps["fields"][number] {
    return {
        key,
        label,
        name: "edit-" + key,
        id: "id_" + key,
        required: false,
        help: "",
        errors: [],
        kind: "select",
        value: options[0] ?? "",
        options: options.map((value) => ({ value, label: value })),
    };
}

function data(label: string) {
    const button = screen.getByRole<HTMLButtonElement>("button", {
        name: label,
    });
    return new FormData(button.form!);
}

it("shows the publication state and submits only the named picklist membership", () => {
    render(
        <AllianceAuthoring
            {...terms}
            staged={false}
            publication={{
                hasList: true,
                hasOffer: true,
                rows: [
                    {
                        label: "Picklist entry",
                        name: "River charters",
                        url: "/list/",
                        status: "Staged",
                        release: "member-id",
                    },
                    {
                        label: "Offer",
                        name: "Allies",
                        url: "/offer/",
                        status: "Live",
                        release: "",
                    },
                ],
            }}
        />,
    );
    expect(
        screen
            .getByRole("link", { name: "River charters" })
            .getAttribute("href"),
    ).toBe("/list/");
    expect(data("Put entry live").get("member")).toBe("member-id");
});

it("keeps a failed edit visible and allows terms without a delegation", () => {
    render(
        <AllianceAuthoring
            {...terms}
            groupUrl=""
            publication={{ hasList: true, hasOffer: true, rows: [] }}
            editing="Captain"
            postUrl="/terms/?section=formation&entry=123"
            errors={["Move or remove dependent choices first."]}
        />,
    );
    const editor = document.getElementById("editor");
    expect(editor?.getAttribute("action")).toBe(
        "/terms/?section=formation&entry=123",
    );
    expect(document.activeElement).toBe(screen.getByRole("alert"));
    expect(
        editor?.contains(
            screen.getByText("Move or remove dependent choices first."),
        ),
    ).toBe(true);
    expect(screen.queryByText(/Put the delegation live first/)).toBeNull();
});

it("lets one ally match several gang types and submits their ids", async () => {
    const user = userEvent.setup();
    render(
        <AllianceAuthoring
            {...terms}
            fields={[
                {
                    ...field("strong_with", "Strong with gang types", [
                        "Docks",
                        "Harbour",
                        "Port",
                    ]),
                    kind: "multiple",
                    selected: ["Docks"],
                },
            ]}
        />,
    );
    await user.click(screen.getByRole("button", { name: "Add a gang type" }));
    await user.click(screen.getByRole("menuitem", { name: "Harbour" }));
    expect(data("Save terms").getAll("edit-strong_with")).toEqual([
        "Docks",
        "Harbour",
    ]);
    await user.click(screen.getByRole("checkbox", { name: "Docks" }));
    expect(data("Save terms").getAll("edit-strong_with")).toEqual(["Harbour"]);
});

it("shows only the filters and purposes of the selected source", async () => {
    const user = userEvent.setup();
    render(
        <AllianceAuthoring
            {...terms}
            section="formation"
            fields={[
                field("kind", "Source", ["slot", "fighter", "holding"]),
                field("slot", "Slot", ["Power"]),
                field("target", "Earlier answer"),
                field("subtype", "Subtype", ["Wyrd"]),
                field("asset_type", "Asset type", ["Territory"]),
                field("purpose", "Purpose", ["", "awakening", "appointment"]),
                field("power_picklist", "Awakening powers", ["Core powers"]),
            ]}
        />,
    );
    expect(data("Add choice").get("edit-slot")).toEqual("Power");
    const source = screen.getByLabelText("Source");
    await user.selectOptions(source, "fighter");
    expect(screen.getByText("awakening")).toBeTruthy();
    expect(screen.queryByText("appointment")).toBeNull();
    expect(data("Add choice").get("edit-subtype")).toEqual("Wyrd");
    expect(data("Add choice").has("edit-slot")).toBe(false);
    expect(data("Add choice").has("edit-power_picklist")).toBe(false);
    await user.selectOptions(screen.getByLabelText("Purpose"), "awakening");
    expect(data("Add choice").get("edit-power_picklist")).toBe("Core powers");
    await user.selectOptions(source, "holding");
    expect(screen.getByText("appointment")).toBeTruthy();
    expect(screen.queryByText("awakening")).toBeNull();
    expect(data("Add choice").get("edit-asset_type")).toEqual("Territory");
    expect(data("Add choice").has("edit-subtype")).toBe(false);
    expect(data("Add choice").has("edit-power_picklist")).toBe(false);
});

it("discards an irrelevant slot error and keeps purpose and power controls in sync", async () => {
    const user = userEvent.setup();
    render(
        <AllianceAuthoring
            {...terms}
            section="formation"
            fields={[
                {
                    ...field("kind", "Source", ["slot", "fighter", "holding"]),
                    value: "fighter",
                },
                { ...field("slot", "Slot", ["Old"]), errors: ["Unavailable"] },
                {
                    ...field("purpose", "Purpose", [
                        "",
                        "awakening",
                        "appointment",
                    ]),
                    value: "awakening",
                },
                field("power_picklist", "Awakening powers", ["Powers"]),
            ]}
        />,
    );
    expect(data("Add choice").has("edit-slot")).toBe(false);
    const source = screen.getByLabelText("Source");
    await user.selectOptions(source, "holding");
    await user.selectOptions(source, "fighter");
    expect(data("Add choice").get("edit-purpose")).toBe("");
    await user.selectOptions(screen.getByLabelText("Purpose"), "awakening");
    expect(data("Add choice").get("edit-power_picklist")).toBe("Powers");
});

it("clears an optional timing and confirms removal separately", async () => {
    const user = userEvent.setup();
    render(
        <AllianceAuthoring
            {...terms}
            section="benefits"
            editing="Passage"
            entries={[
                {
                    name: "Passage",
                    position: 1,
                    detail: "Travel freely.",
                    url: "/edit/",
                },
            ]}
            fields={[
                {
                    ...field("timing", "When to show it", ["", "battle"]),
                    value: "battle",
                },
            ]}
        />,
    );
    await user.selectOptions(screen.getByLabelText("When to show it"), "");
    expect(data("Save changes").get("edit-timing")).toEqual("");
    await user.click(screen.getByRole("button", { name: "Remove entry" }));
    expect(screen.getByText("Remove Passage from this alliance?")).toBeTruthy();
    expect(data("Confirm removal").get("csrfmiddlewaretoken")).toEqual("test");
    expect(data("Confirm removal").has("edit-timing")).toBe(false);
});

it("keeps optional gang picks when the author closes the disclosure", async () => {
    const user = userEvent.setup();
    render(
        <AllianceAuthoring
            {...terms}
            fields={[
                {
                    ...field("strong_markers", "Strong with gang picks", [
                        "Harbour",
                    ]),
                    kind: "multiple",
                },
            ]}
        />,
    );
    const toggle = screen.getByText("Strong with gang picks");
    expect(toggle.closest("details")?.open).toBe(false);
    await user.click(toggle);
    await user.click(screen.getByRole("button", { name: "Add a gang pick" }));
    await user.click(screen.getByRole("menuitem", { name: "Harbour" }));
    await user.click(toggle);
    expect(data("Save terms").getAll("edit-strong_markers")).toEqual([
        "Harbour",
    ]);
});

it.each([
    { selected: ["Harbour"], errors: [] },
    { selected: [], errors: ["Choose a live pick."] },
])("reveals existing gang picks or errors", (state) => {
    render(
        <AllianceAuthoring
            {...terms}
            fields={[
                {
                    ...field("strong_markers", "Strong with gang picks", [
                        "Harbour",
                    ]),
                    kind: "multiple",
                    ...state,
                },
            ]}
        />,
    );
    expect(
        screen.getByText("Strong with gang picks").closest("details")?.open,
    ).toBe(true);
});
