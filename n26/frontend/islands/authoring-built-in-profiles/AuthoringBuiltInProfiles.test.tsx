import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    AuthoringBuiltInProfiles,
    type AuthoringBuiltInProfilesProps,
} from "./AuthoringBuiltInProfiles";

const listing: AuthoringBuiltInProfilesProps = {
    csrfToken: "token",
    title: "Add a weapon profile to Gunner built-ins",
    indexUrl: "/n26/authoring/",
    holder: { label: "Gunner", url: "/n26/authoring/profile/gunner/" },
    backUrl: "/n26/authoring/profile/gunner/",
    reachSaid:
        "Held by no gang yet, so a line added here changes only what is acquired from now on.",
    landingSaid: "Each line lands under this Launcher.",
    weaponPk: "weapon-1",
    weaponLabel: "Launcher",
    picker: null,
    rows: [
        { pk: "smoke", label: "Smoke", notes: ["+10cr"] },
        { pk: "choke", label: "Choke", notes: ["+15cr"] },
    ],
};

it("lists priced profiles and posts the chosen line", () => {
    render(<AuthoringBuiltInProfiles {...listing} />);
    expect(
        screen.getByRole("heading", {
            name: "Add a weapon profile to Gunner built-ins",
            level: 1,
        }),
    ).toBeTruthy();
    expect(screen.getByText("Smoke")).toBeTruthy();
    expect(screen.getByText("Choke")).toBeTruthy();
    expect(
        screen.getByText(
            "Free profiles are not listed: they arrive with the Launcher on their own.",
        ),
    ).toBeTruthy();
    expect(
        screen.getAllByRole("button", { name: "Add this profile" }),
    ).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Back" })).toHaveProperty(
        "href",
        expect.stringContaining("/n26/authoring/profile/gunner/"),
    );
});

it("asks for a weapon before listing profiles", () => {
    render(
        <AuthoringBuiltInProfiles
            {...listing}
            title="Add a weapon profile to Smoke rounds"
            landingSaid=""
            weaponPk=""
            weaponLabel=""
            picker={[{ pk: "weapon-1", label: "Launcher" }]}
            rows={[]}
        />,
    );
    expect(screen.getByRole("heading", { name: "Whose lines?" })).toBeTruthy();
    expect(screen.getByLabelText("Weapon")).toBeTruthy();
    expect(
        screen.getByRole("button", { name: "Show its profiles" }),
    ).toBeTruthy();
    expect(
        screen.queryByRole("button", { name: "Add this profile" }),
    ).toBeNull();
});

it("says when the weapon has no priced profiles", () => {
    render(<AuthoringBuiltInProfiles {...listing} rows={[]} />);
    expect(
        screen.getByText(
            "Launcher has no priced profiles — every line it has arrives with it already.",
        ),
    ).toBeTruthy();
});
