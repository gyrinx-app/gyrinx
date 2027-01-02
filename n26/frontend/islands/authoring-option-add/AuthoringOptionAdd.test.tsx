import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import {
    AuthoringOptionAdd,
    type AuthoringOptionAddProps,
} from "./AuthoringOptionAdd";

const field = {
    name: "thing_kind",
    id: "id_thing_kind",
    label: "Kind",
    help: "",
    required: true,
    kind: "select",
    errors: [] as string[],
    min: null,
    max: null,
    maxLength: null,
    placeholder: "",
    accept: "",
    unionKind: "thing",
    unionOf: "",
    unionMember: "",
    extras: false,
    value: "weapon",
    choices: [
        { value: "weapon", label: "weapon" },
        { value: "rule", label: "rule" },
    ],
};

const props: AuthoringOptionAddProps = {
    csrfToken: "csrf",
    action: "/n26/authoring/options/opt/add/",
    bringsSaid: "Already brings: Assault claw.",
    reachSaid:
        "Held by no gang yet, so anything added here changes only what is acquired from now on.",
    form: {
        fields: [
            field,
            {
                ...field,
                name: "thing_weapon",
                id: "id_thing_weapon",
                label: "Weapon",
                required: false,
                unionKind: "",
                unionOf: "thing",
                unionMember: "weapon",
                value: "",
                choices: [{ value: "claw", label: "Assault claw" }],
            },
            {
                ...field,
                name: "thing_rule",
                id: "id_thing_rule",
                label: "Rule",
                required: false,
                unionKind: "",
                unionOf: "thing",
                unionMember: "rule",
                value: "",
                choices: [{ value: "plain", label: "Plain Style" }],
            },
        ],
        extras: [],
        extrasOpen: false,
        hidden: [],
        errors: [],
        multipart: false,
    },
    profilesUrl: "/n26/authoring/sets/set/profiles/",
    profilesLabel: "Add a weapon profile…",
    submitLabel: "Add it",
    cancelUrl: "/n26/authoring/profile/ganger/",
};

it("posts the option member form and keeps the weapon-profile link", () => {
    render(<AuthoringOptionAdd {...props} />);
    expect(screen.getByText("Already brings: Assault claw.")).toBeTruthy();
    expect(
        screen.getByText(
            "Held by no gang yet, so anything added here changes only what is acquired from now on.",
        ),
    ).toBeTruthy();
    expect(screen.getByLabelText("Kind *")).toHaveProperty("value", "weapon");
    expect(screen.getByLabelText("Weapon")).toBeTruthy();
    expect(
        document.querySelector('[name="thing_weapon"]')?.closest("[hidden]"),
    ).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "Add a weapon profile…" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/sets/set/profiles/");
    expect(
        screen.getByRole("button", { name: "Add it" }).getAttribute("type"),
    ).toBe("submit");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe("/n26/authoring/profile/ganger/");
});

it("hides union members that do not match the chosen kind", async () => {
    const user = userEvent.setup();
    render(<AuthoringOptionAdd {...props} />);
    expect(
        document.querySelector('[name="thing_rule"]')?.closest("[hidden]"),
    ).toBeTruthy();
    await user.selectOptions(screen.getByLabelText("Kind *"), "rule");
    expect(
        document.querySelector('[name="thing_rule"]')?.closest("[hidden]"),
    ).toBeNull();
    expect(
        document.querySelector('[name="thing_weapon"]')?.closest("[hidden]"),
    ).toBeTruthy();
});
