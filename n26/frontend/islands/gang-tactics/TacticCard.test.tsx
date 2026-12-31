import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, afterEach, expect, test, vi } from "vitest";
import { TacticCard, type Card } from "./TacticCard";
import { fitRules } from "./useFittedRules";

const card: Card = {
    pk: "one",
    name: "Chem Queen",
    table_name: "Escher",
    dice_label: "D6",
    roll: 3,
    notes: "",
    notes_content: [],
    notes_revision: 0,
    timing: "Play this tactic.",
    effect: "",
    reference: "Page 42 - Underhive Journal: Escher",
    tableKey: "escher",
};
beforeEach(() =>
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    ),
);
afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});
test("body text grows up to its maximum while reserving 20 percent", () => {
    expect(fitRules(200, 14, (size) => size * 10)).toBe(14);
    expect(fitRules(100, 14, (size) => size * 10)).toBeCloseTo(8, 1);
    const fitted = fitRules(100, 14, (size) => Math.ceil(size) * 20);
    expect(Math.ceil(fitted) * 20).toBeLessThanOrEqual(80);
});
test("click, Space and Enter select the same card without bolding keywords", () => {
    const toggle = vi.fn();
    render(
        <TacticCard
            card={card}
            selected={false}
            printView={false}
            onToggle={toggle}
        />,
    );
    const article = screen.getByRole("checkbox", { name: card.name });
    fireEvent.click(article);
    fireEvent.keyDown(article, { key: " " });
    fireEvent.keyDown(article, { key: "Enter" });
    fireEvent.keyDown(article, { key: "ArrowDown" });
    expect(toggle).toHaveBeenCalledTimes(3);
    expect(screen.getByText("No notes yet.")).toBeTruthy();
    expect(screen.queryByText("Play this tactic.")).toBeNull();
    expect(
        screen.getByText("Underhive Journal: Escher · Page 42"),
    ).toBeTruthy();
});
test("print cards have no selection interaction", () => {
    const toggle = vi.fn();
    const { container } = render(
        <TacticCard card={card} selected printView onToggle={toggle} />,
    );
    fireEvent.click(container.querySelector("article")!);
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(container.querySelector(".n26-texture")).toBeNull();
    expect(toggle).not.toHaveBeenCalled();
});

test.each([false, true])(
    "bonus cards identify their source set and bonus status, print=%s",
    (printView) => {
        render(
            <TacticCard
                card={{ ...card, bonus: true }}
                selected={false}
                printView={printView}
                onToggle={() => {}}
            />,
        );
        expect(
            screen.getByText("Escher gang tactics").getAttribute("data-table"),
        ).toBe("Escher");
        expect(screen.getByText("Bonus").closest("header")).toBe(
            screen.getByRole("heading", { name: card.name }).closest("header"),
        );
    },
);

test("screen textures follow the tactic through selection and leave the rules alone", () => {
    vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(245);
    vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(115);
    const view = (pk: string, selected: boolean, plain = false) => (
        <TacticCard
            card={{ ...card, pk }}
            selected={selected}
            plain={plain}
            printView={false}
            onToggle={() => {}}
        />
    );
    const { container, rerender } = render(view("one", false));
    const layers = () =>
        Array.from(
            container.querySelectorAll(".n26-texture svg"),
            (svg) => svg.outerHTML,
        );
    const original = layers();
    expect(original).toHaveLength(2);
    expect(container.querySelector("header > .n26-texture")).not.toBeNull();
    expect(
        container.querySelector(".n26-tactic-content .n26-texture"),
    ).toBeNull();
    rerender(view("one", true));
    expect(layers()).toEqual(original);
    rerender(view("two", true));
    expect(layers()).not.toEqual(original);
    rerender(view("two", false, true));
    expect(layers()).toEqual([]);
});
