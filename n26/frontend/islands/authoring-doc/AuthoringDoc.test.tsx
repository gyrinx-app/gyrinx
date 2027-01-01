import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { AuthoringDoc, type AuthoringDocProps } from "./AuthoringDoc";
import type { RichTextNode } from "../../ui";

const body: RichTextNode[] = [
    {
        tag: "h2",
        attributes: { id: "corrupted-gangs" },
        children: [
            {
                tag: "a",
                attributes: { href: "#corrupted-gangs" },
                children: ["Corrupted gangs"],
            },
        ],
    },
    {
        tag: "p",
        attributes: {},
        children: ["Open the gang type."],
    },
];

const props: AuthoringDocProps = {
    title: "Recipes",
    indexHref: "/n26/authoring/",
    docsHref: "/n26/authoring/docs/",
    contents: [
        {
            title: "Corrupted gangs",
            slug: "corrupted-gangs",
            children: [
                { title: "The choice", slug: "the-choice", children: [] },
            ],
        },
    ],
    document: body,
};

it("renders the heading, contents and sanitised document", () => {
    render(<AuthoringDoc {...props} />);
    expect(screen.getByRole("heading", { name: "Recipes" })).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Documentation" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/docs/");
    expect(screen.getByLabelText("Contents")).toBeTruthy();
    expect(
        screen
            .getAllByRole("link", { name: "Corrupted gangs" })[0]
            .getAttribute("href"),
    ).toBe("#corrupted-gangs");
    expect(
        screen.getByRole("link", { name: "The choice" }).getAttribute("href"),
    ).toBe("#the-choice");
    expect(screen.getByText("Open the gang type.")).toBeTruthy();
    expect(window.document.querySelector("#corrupted-gangs")).toBeTruthy();
});
