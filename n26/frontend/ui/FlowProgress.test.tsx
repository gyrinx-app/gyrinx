import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import cotton from "../generated/cotton.json";
import { FlowProgress } from "./FlowProgress";

test("progress uses Cotton states, links earlier steps and keeps skipped numbering", () => {
    const view = render(
        <FlowProgress
            steps={[
                { label: "Template", complete: true, href: "?step=1" },
                { label: "Customise", current: true },
                { label: "Review", skipped: true },
            ]}
        />,
    );
    expect(
        screen.getByRole("link", { name: "Template" }).getAttribute("href"),
    ).toBe("?step=1");
    expect(
        view.container.querySelector('[aria-current="step"]')?.textContent,
    ).toContain("Customise");
    expect(view.container.querySelector("ol")?.className).toBe(
        cotton.flowProgress.shortList,
    );
    expect(screen.getByText("3").className).toBe(
        cotton.flowProgress.states.skipped.circle,
    );
    expect(
        screen.getByRole("button", { name: "Review: not required" }),
    ).toBeTruthy();
});

test("sidebar progress keeps one ordered set of steps and links only available stages", () => {
    const navigate = vi.fn();
    render(
        <FlowProgress
            layout="sidebar"
            steps={[
                { label: "Roll", complete: true, href: "/roll/" },
                { label: "Advancement", complete: true, href: "/choose/" },
                {
                    label: "Skill or power",
                    skipped: true,
                    skip_reason: "No skill granted.",
                },
                { label: "Review", current: true },
                { label: "Completed" },
            ]}
            onNavigate={navigate}
        />,
    );
    expect(screen.getByRole("list").className).toBe(
        cotton.flowProgress.sidebar.list,
    );
    const progress = screen.getByRole("navigation", { name: "Progress" });
    expect(progress.className).toContain("n26-form-section-card");
    expect(
        Array.from(progress.querySelectorAll("svg")).filter(
            (icon) =>
                icon.getAttribute("class") ===
                cotton.flowProgress.sidebar.connector,
        ),
    ).toHaveLength(2);
    expect(
        screen.getByRole("list").querySelectorAll('[aria-current="step"]'),
    ).toHaveLength(1);
    expect(screen.getAllByRole("listitem")).toHaveLength(5);
    expect(screen.queryByText(/^\d+\.$/)).toBeNull();
    const upcoming = screen
        .getByText("Completed", { exact: true })
        .closest("li");
    expect(upcoming?.querySelector("svg")?.getAttribute("class")).toBe(
        cotton.flowProgress.sidebar.nextMarker,
    );
    const [first] = screen.getAllByRole("listitem");
    expect(
        Array.from(first.querySelectorAll("span")).map(
            (span) => span.className,
        ),
    ).toContain(cotton.flowProgress.sidebar.pastMarker);
    expect(
        screen
            .getAllByRole("img", { name: "Completed" })
            .map((dot) => dot.className),
    ).toEqual([
        cotton.flowProgress.sidebar.dots.complete,
        cotton.flowProgress.sidebar.dots.complete,
    ]);
    expect(screen.queryByText(/^\d+$/)).toBeNull();
    fireEvent.click(screen.getByRole("link", { name: /Advancement/ }));
    expect(navigate).toHaveBeenCalledWith("/choose/");
    expect(screen.queryByRole("link", { name: "Completed" })).toBeNull();
    fireEvent.click(
        screen.getByRole("button", { name: "Skill or power: not required" }),
    );
    expect(screen.getByText("No skill granted.")).toBeTruthy();
});
