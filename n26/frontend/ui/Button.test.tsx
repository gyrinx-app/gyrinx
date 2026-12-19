import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import cotton from "../generated/cotton.json";
import {
    Button,
    ButtonGroup,
    ButtonLink,
    Spinner,
    type ButtonLinkSize,
} from "./index";

const recipe = cotton.buttons;

it("joins related links and buttons as direct children of a named group", () => {
    render(
        <ButtonGroup aria-label="Gang actions">
            <ButtonLink href="/edit">Edit</ButtonLink>
            <Button>Print</Button>
        </ButtonGroup>,
    );
    const group = screen.getByRole("group", { name: "Gang actions" });
    expect(group.className).toBe(cotton.buttonGroup);
    expect(Array.from(group.children)).toEqual([
        screen.getByRole("link", { name: "Edit" }),
        screen.getByRole("button", { name: "Print" }),
    ]);
});

it("lets actions use the same large outlined style as links", () => {
    render(
        <>
            <Button size="lg" variant="success" outlined>
                Save
            </Button>
            <ButtonLink href="/gangs/" size="lg" variant="success" outlined>
                View gang
            </ButtonLink>
        </>,
    );
    const save = screen.getByRole("button");
    const link = screen.getByRole("link");
    expect(save.getAttribute("type")).toBe("button");
    expect(link.getAttribute("href")).toBe("/gangs/");
    expect(save.classList.contains("n26-button-outlined")).toBe(true);
    expect(save.className).toContain(recipe.sizes.lg);
    expect(link.className).toContain(recipe.link.outlined.success);
});

it("can inherit the action colour while a standalone spinner keeps its ink tone", () => {
    render(
        <>
            <Spinner label="Loading" />
            <Button variant="primary">
                <Spinner tone="current" label="Saving" />
                Save
            </Button>
        </>,
    );
    const action = screen.getByRole("status", { name: "Saving" });
    const standalone = screen.getByRole("status", { name: "Loading" });
    expect(action.classList.contains("text-current")).toBe(true);
    expect(standalone.classList.contains("text-current")).toBe(false);
    expect(standalone.getAttribute("class")).toBe(cotton.spinner.ink[0]);
});

it("keeps submit details and navigation intact while signalling busy state", () => {
    const view = render(
        <>
            <Button type="submit" name="action" value="save" disabled busy>
                Save
            </Button>
            <ButtonLink href="/gangs/" busy>
                View gang
            </ButtonLink>
        </>,
    );
    const save = screen.getByRole("button");
    const link = screen.getByRole("link");
    expect(save.getAttribute("type")).toBe("submit");
    expect(save.getAttribute("name")).toBe("action");
    expect(save.getAttribute("value")).toBe("save");
    expect(save.hasAttribute("disabled")).toBe(true);
    expect(link.getAttribute("href")).toBe("/gangs/");
    for (const control of [save, link]) {
        expect(control.getAttribute("data-busy")).toBe("on");
        expect(control.getAttribute("aria-busy")).toBe("true");
    }
    view.rerender(
        <>
            <Button type="submit" disabled>
                Save
            </Button>
            <ButtonLink href="/gangs/">View gang</ButtonLink>
        </>,
    );
    expect(save.hasAttribute("disabled")).toBe(true);
    for (const control of [save, link]) {
        expect(control.hasAttribute("data-busy")).toBe(false);
        expect(control.hasAttribute("aria-busy")).toBe(false);
    }
});

describe("button appearances", () => {
    it.each(["xs", "sm", "md", "lg", "xl", "2xl"] as ButtonLinkSize[])(
        "shares the %s scale on compact links and buttons",
        (size) => {
            render(
                <>
                    <Button size={size} variant="primary" compact outlined>
                        Save
                    </Button>
                    <ButtonLink
                        href="/gangs/"
                        size={size}
                        variant="primary"
                        compact
                        outlined
                    >
                        Gangs
                    </ButtonLink>
                </>,
            );
            for (const kind of ["button", "link"] as const) {
                const control = screen.getByRole(kind);
                expect(control.className.trim()).toBe(
                    `${recipe[kind].outlined.primary} ${recipe.compact[size]}`,
                );
                expect(control.hasAttribute("compact")).toBe(false);
                expect(control.hasAttribute("outlined")).toBe(false);
            }
        },
    );

    it("preserves the original default size and outlined danger names", () => {
        render(
            <>
                <Button size="default" variant="danger-outlined">
                    Leave
                </Button>
                <Button outlined variant="danger">
                    Delete
                </Button>
            </>,
        );
        const [legacy, current] = screen.getAllByRole("button");
        expect(legacy.className).toBe(current.className);
        expect(legacy.className.trim()).toBe(
            `${recipe.button.outlined.danger} ${recipe.sizes.md}`,
        );
    });

    it("keeps the text variants flush even when compact", () => {
        render(
            <>
                <Button variant="text" size="xs" compact>
                    Remove
                </Button>
                <ButtonLink
                    href="/gangs/"
                    variant="text-danger"
                    size="xs"
                    compact
                >
                    Leave
                </ButtonLink>
            </>,
        );
        for (const role of ["button", "link"]) {
            const control = screen.getByRole(role);
            expect(control.classList.contains("!px-0")).toBe(true);
            expect(control.className).not.toContain(recipe.compact.xs);
        }
    });
});
