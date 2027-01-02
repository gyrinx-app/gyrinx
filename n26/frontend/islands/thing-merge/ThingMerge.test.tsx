import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ThingMerge, type ThingMergeProps } from "./ThingMerge";

const page: ThingMergeProps = {
    title: "Merge Shotgun into another weapon?",
    lead: "Everything that names Shotgun — fighters' kit, list lines, built-ins, modifiers — is pointed at the weapon you choose, and Shotgun is deleted. Nobody's money moves. You cannot undo this.",
    action: "/n26/authoring/weapon/1/merge/",
    csrfToken: "csrf",
    into: "",
    placeholder: "Choose a weapon",
    others: [{ pk: "2", label: "Shotgun" }],
    chooseTitle: "Merge into",
    chooseDescription:
        "The weapon that stays. Choose it, then read what merging would do before you confirm.",
    keepLabel: "Keep",
    readPlanLabel: "Read the plan",
    plan: false,
    refusals: [],
    refusalTitle: "Something stands in the way",
    refusalNote: "Nothing is merged while any of these stands.",
    previewTitle: "What merging does",
    preview: [],
    gangsTitle: "Gangs whose fighters have it",
    gangsDescription: "",
    gangs: [],
    submitLabel: "",
    cancelUrl: "/n26/authoring/weapon/1/",
    cancelLabel: "Cancel",
    breadcrumbs: [
        { label: "Content management", href: "/n26/authoring/" },
        { label: "Shotgun", href: "/n26/authoring/weapon/1/" },
        { label: "Merge" },
    ],
};

it("asks for the survivor before it shows a plan", () => {
    render(<ThingMerge {...page} />);
    const chooser = screen.getByRole<HTMLButtonElement>("button", {
        name: "Read the plan",
    }).form!;
    expect(chooser.method).toBe("get");
    expect(chooser.getAttribute("action")).toBe(
        "/n26/authoring/weapon/1/merge/",
    );
    expect(screen.getByLabelText("Keep")).toBeTruthy();
    expect(
        screen.queryByRole("button", { name: /Merge Shotgun into/ }),
    ).toBeNull();
});

it("posts the confirmed plan and lists the gangs that hold it", () => {
    render(
        <ThingMerge
            {...page}
            into="2"
            plan
            preview={[
                "Delete Shotgun.",
                "The line “scatter ammo” becomes Shotgun's.",
            ]}
            gangsDescription="Each is pointed at Shotgun on its own."
            gangs={[
                {
                    name: "Theirs",
                    owner: "player",
                    assignments: "2",
                    archived: true,
                },
            ]}
            submitLabel="Merge Shotgun into Shotgun"
        />,
    );
    const confirm = screen.getByRole<HTMLButtonElement>("button", {
        name: "Merge Shotgun into Shotgun",
    }).form!;
    expect(confirm.method).toBe("post");
    expect(new FormData(confirm).get("csrfmiddlewaretoken")).toBe("csrf");
    expect(new FormData(confirm).get("into")).toBe("2");
    expect(screen.getByText("Theirs")).toBeTruthy();
    expect(screen.getByText("Archived")).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe("/n26/authoring/weapon/1/");
});

it("shows refusals and offers no merge submit", () => {
    render(
        <ThingMerge
            {...page}
            into="2"
            plan
            refusals={["The survivor has no matching line."]}
        />,
    );
    expect(screen.getByRole("alert").textContent).toContain(
        "Something stands in the way",
    );
    expect(screen.getByText("The survivor has no matching line.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Merge / })).toBeNull();
});
