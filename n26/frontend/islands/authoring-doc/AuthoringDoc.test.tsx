import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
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

it("keeps a document without contents in the wide column", () => {
    const { container } = render(<AuthoringDoc {...props} contents={[]} />);
    expect(screen.queryByLabelText("Contents")).toBeNull();
    expect(
        container.querySelector(
            ".lg\\:grid-cols-\\[15rem_minmax\\(0\\,1fr\\)\\]",
        ),
    ).toBeNull();
});

it("scrolls to a heading named in the address after mount", () => {
    const scrolled = vi.fn();
    const previous = HTMLElement.prototype.scrollIntoView;
    HTMLElement.prototype.scrollIntoView = scrolled;
    window.location.hash = "#corrupted-gangs";
    render(<AuthoringDoc {...props} />);
    expect(scrolled).toHaveBeenCalled();
    HTMLElement.prototype.scrollIntoView = previous;
    window.location.hash = "";
});
