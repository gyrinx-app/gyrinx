import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { AuthoringDocs, type AuthoringDocsProps } from "./AuthoringDocs";

const props: AuthoringDocsProps = {
    title: "Documentation",
    indexHref: "/n26/authoring/",
    pages: [
        {
            slug: "concepts",
            title: "Core Concepts",
            description:
                "What each kind is: one card per kind, with its fields and behaviour.",
            href: "/n26/authoring/docs/concepts/",
        },
        {
            slug: "recipes",
            title: "Recipes",
            description: "Step-by-step walkthroughs of whole rulebook setups.",
            href: "/n26/authoring/docs/recipes/",
        },
    ],
};

it("lists each documentation page with its summary", () => {
    render(<AuthoringDocs {...props} />);
    expect(screen.getByRole("heading", { name: "Documentation" })).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Content management" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/");
    expect(
        screen
            .getByRole("link", { name: "Core Concepts" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/docs/concepts/");
    expect(
        screen.getByText(
            "What each kind is: one card per kind, with its fields and behaviour.",
        ),
    ).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Recipes" }).getAttribute("href"),
    ).toBe("/n26/authoring/docs/recipes/");
});
