import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
    AuthoringDetailOverview,
    type AuthoringDetailOverviewProps,
} from "./AuthoringDetailOverview";

const switcher: AuthoringDetailOverviewProps["switcher"] = {
    heading: "Special rules",
    menuLabel: "Switch to another special rule",
    placeholder: "Search special rules",
    empty: "No special rules match",
    align: "start",
    minWidth: "16rem",
    hotkey: "r",
    triggerWords: "",
    items: [
        { label: "Lead Ritual", href: "/n26/authoring/rule/here/" },
        { label: "Sump Sense", href: "/n26/authoring/rule/other/" },
    ],
    current: "/n26/authoring/rule/here/",
    source: "/n26/switcher/siblings/?kind=rule",
    next: null,
};

const props: AuthoringDetailOverviewProps = {
    title: "Lead Ritual",
    breadcrumbs: [
        { label: "Content management", href: "/n26/authoring/" },
        { label: "Special rules", href: "/n26/authoring/rule/" },
        { label: "Lead Ritual" },
    ],
    switcher,
    staging: {
        csrfToken: "token",
        staged: true,
        badge: "Staged",
        badgeColor: "amber",
        act: "put_live",
        submitLabel: "Put live",
        submitVariant: "success",
    },
    overview: null,
};

describe("AuthoringDetailOverview", () => {
    it("draws the heading, trail and sibling switcher", () => {
        render(<AuthoringDetailOverview {...props} />);
        expect(
            screen.getByRole("heading", { name: "Lead Ritual" }),
        ).toBeTruthy();
        expect(
            screen
                .getByRole("link", { name: "Content management" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/");
        expect(
            screen
                .getByRole("link", { name: "Special rules" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/rule/");
        expect(
            screen.getByRole("button", {
                name: "Switch to another special rule",
            }),
        ).toBeTruthy();
    });

    it("offers to put a staged row live", () => {
        const { container } = render(<AuthoringDetailOverview {...props} />);
        expect(screen.getByText("Staged")).toBeTruthy();
        expect(screen.getByRole("button", { name: "Put live" })).toBeTruthy();
        expect(
            container.querySelector('input[name="act"]')?.getAttribute("value"),
        ).toBe("put_live");
        expect(
            container
                .querySelector('input[name="csrfmiddlewaretoken"]')
                ?.getAttribute("value"),
        ).toBe("token");
    });

    it("offers to stage a live row", () => {
        render(
            <AuthoringDetailOverview
                {...props}
                staging={{
                    csrfToken: "token",
                    staged: false,
                    badge: "Live",
                    badgeColor: "green",
                    act: "stage",
                    submitLabel: "Stage",
                    submitVariant: "ghost",
                }}
            />,
        );
        expect(screen.getByText("Live")).toBeTruthy();
        expect(screen.getByRole("button", { name: "Stage" })).toBeTruthy();
        expect(screen.queryByRole("button", { name: "Put live" })).toBeNull();
    });

    it("omits staging controls when the kind cannot be staged", () => {
        render(<AuthoringDetailOverview {...props} staging={null} />);
        expect(screen.queryByText("Staged")).toBeNull();
        expect(screen.queryByRole("button", { name: "Put live" })).toBeNull();
        expect(screen.queryByRole("button", { name: "Stage" })).toBeNull();
    });

    it("shows gang-action timing and the builder link", () => {
        render(
            <AuthoringDetailOverview
                {...props}
                title="Claim turf"
                staging={null}
                overview={{
                    kind: "gang-action",
                    editUrl: "?edit=builder",
                    timing: "After a cycle",
                    recipesUrl:
                        "/n26/authoring/docs/recipes/#create-a-gang-action",
                    recipesLabel: "See how to grant a gang action",
                }}
            />,
        );
        expect(
            screen
                .getByRole("link", { name: "Edit in builder" })
                .getAttribute("href"),
        ).toBe("?edit=builder");
        expect(screen.getByText("After a cycle")).toBeTruthy();
        expect(
            screen
                .getByRole("link", { name: "See how to grant a gang action" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/docs/recipes/#create-a-gang-action");
    });

    it("hides the builder link when the gang action is archived", () => {
        render(
            <AuthoringDetailOverview
                {...props}
                staging={null}
                overview={{
                    kind: "gang-action",
                    editUrl: "",
                    timing: "Recruitment",
                    recipesUrl:
                        "/n26/authoring/docs/recipes/#create-a-gang-action",
                    recipesLabel: "See how to grant a gang action",
                }}
            />,
        );
        expect(
            screen.queryByRole("link", { name: "Edit in builder" }),
        ).toBeNull();
        expect(screen.getByText("Recruitment")).toBeTruthy();
    });

    it("links a fighter action to its grant page", () => {
        render(
            <AuthoringDetailOverview
                {...props}
                staging={null}
                overview={{
                    kind: "action",
                    grantUrl: "/n26/authoring/actions/grant/",
                    grantLabel: "Grant to fighter entries →",
                }}
            />,
        );
        expect(
            screen
                .getByRole("link", { name: "Grant to fighter entries →" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/actions/grant/");
    });
});
