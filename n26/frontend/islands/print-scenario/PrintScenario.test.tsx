import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { PrintScenario, type PrintScenarioProps } from "./PrintScenario";

const page: PrintScenarioProps = {
    page: "a4",
    orientation: "portrait",
    margin: "6mm",
    title: "Your scenario",
    backHref: "/n26/scenario/?deployment=4",
    backLabel: "Back to scenario",
    results: [
        {
            heading: "Deployment",
            label: "Crossways",
            face: "4",
            parts: [
                { text: "Crews move ", bold: false },
                { text: "at the same time", bold: true },
                { text: ".", bold: false },
            ],
            imageUrl: "/static/scenarios/deployment-4.png",
            imageAlt: "Two synthetic deployment areas.",
        },
    ],
};

it("prints from a screen-only toolbar and keeps each result on one card", () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    const { container } = render(<PrintScenario {...page} />);
    const toolbar = screen.getByRole("navigation", {
        name: "Scenario print controls",
    });
    expect(toolbar.className).toContain("print:hidden");
    expect(
        screen
            .getByRole("link", { name: "Back to scenario" })
            .getAttribute("href"),
    ).toBe("/n26/scenario/?deployment=4");
    fireEvent.click(screen.getByRole("button", { name: "Print" }));
    expect(print).toHaveBeenCalledTimes(1);
    expect(
        container
            .querySelector(".n26-print-sheet")
            ?.getAttribute("data-orientation"),
    ).toBe("portrait");
    expect(container.querySelector("style")?.textContent).toContain(
        "@page { size: a4 portrait; margin: 6mm; }",
    );
    const card = container.querySelector(".n26-print-card");
    expect(card?.querySelector("strong")?.textContent).toBe("at the same time");
    expect(card?.querySelector("img")?.getAttribute("alt")).toBe(
        "Two synthetic deployment areas.",
    );
    expect(screen.getByRole("img", { name: "A die showing 4" })).toBeTruthy();
    print.mockRestore();
});
