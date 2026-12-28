import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FilterMenu } from "./FilterMenu";

const options = [
    { value: "model", label: "The model carrying it" },
    { value: "weapons", label: "The model's weapons" },
];

afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

describe("filter menu", () => {
    it("uses the medium button size when asked", () => {
        render(
            <FilterMenu
                label="Type"
                options={options}
                onApply={vi.fn()}
                size="md"
            />,
        );
        const trigger = screen.getByRole("button", { name: "Type" });
        expect(trigger.className).toContain("py-2");
        expect(trigger.className).toContain("px-4");
    });

    it("supports keyboard opening, selection, dismissal, and focus return", async () => {
        const user = userEvent.setup();
        render(
            <FilterMenu label="Reaches" options={options} onApply={vi.fn()} />,
        );

        const trigger = screen.getByRole("button", { name: "Reaches" });
        trigger.focus();
        await user.keyboard("{Enter}");
        expect(
            screen.getByRole("group", { name: "Filter: Reaches" }),
        ).toBeTruthy();

        await user.tab();
        await user.tab();
        await user.tab();
        const checkbox = screen.getByRole("checkbox", {
            name: "The model carrying it",
        });
        expect(document.activeElement).toBe(checkbox);
        expect(checkbox.querySelector("input")?.disabled).toBe(true);
        await user.keyboard(" ");
        expect(checkbox.getAttribute("aria-checked")).toBe("false");

        await user.keyboard("{Escape}");
        expect(document.activeElement).toBe(trigger);
        expect(
            screen.queryByRole("group", { name: "Filter: Reaches" }),
        ).toBeNull();
    });

    it("tabs from the last option to Cancel then Apply filters without submitting the form", async () => {
        const user = userEvent.setup();
        const onApply = vi.fn();
        const submit = vi.fn((event: Event) => event.preventDefault());
        render(
            <form onSubmit={(event) => submit(event.nativeEvent)}>
                <FilterMenu
                    label="Reaches"
                    options={options}
                    onApply={onApply}
                />
                <button type="submit">Search</button>
            </form>,
        );

        const trigger = screen.getByRole("button", { name: "Reaches" });
        await user.click(trigger);
        await user.click(
            screen.getByRole("button", {
                name: "Select only: The model's weapons",
            }),
        );
        await user.tab();
        expect(document.activeElement).toBe(
            screen.getByRole("button", { name: "Cancel" }),
        );
        await user.tab();
        expect(document.activeElement).toBe(
            screen.getByRole("button", { name: "Apply filters" }),
        );
        await user.keyboard("{Enter}");
        expect(onApply).toHaveBeenCalledExactlyOnceWith(["weapons"]);
        expect(document.activeElement).toBe(trigger);

        await user.click(trigger);
        await user.click(screen.getByRole("button", { name: "None" }));
        screen.getByRole("button", { name: "Cancel" }).focus();
        await user.keyboard(" ");
        expect(document.activeElement).toBe(trigger);
        expect(onApply).toHaveBeenCalledTimes(1);
        expect(submit).not.toHaveBeenCalled();
    });

    it("applies All, None, and one option while returning focus", async () => {
        const user = userEvent.setup();
        const onApply = vi.fn();
        render(
            <FilterMenu label="Reaches" options={options} onApply={onApply} />,
        );

        const trigger = screen.getByRole("button", { name: "Reaches" });
        await user.click(trigger);
        await user.click(
            screen.getByRole("button", {
                name: "Select only: The model's weapons",
            }),
        );
        await user.click(screen.getByRole("button", { name: "Apply filters" }));
        expect(onApply).toHaveBeenLastCalledWith(["weapons"]);
        expect(trigger.textContent).toBe("Reaches1");
        expect(document.activeElement).toBe(trigger);

        await user.click(trigger);
        await user.click(screen.getByRole("button", { name: "None" }));
        expect(trigger.textContent).toBe("Reaches1");
        await user.click(screen.getByRole("button", { name: "Apply filters" }));
        expect(onApply).toHaveBeenLastCalledWith([]);
        expect(trigger.textContent).toBe("Reaches0");

        await user.click(trigger);
        await user.click(screen.getByRole("button", { name: "All" }));
        await user.click(screen.getByRole("button", { name: "Apply filters" }));
        expect(onApply).toHaveBeenLastCalledWith(["model", "weapons"]);
        expect(trigger.textContent).toBe("Reaches");
    });

    it("retains a dismissed draft and Cancel restores the opening snapshot", async () => {
        const user = userEvent.setup();
        const onApply = vi.fn();
        render(
            <FilterMenu label="Reaches" options={options} onApply={onApply} />,
        );

        const trigger = screen.getByRole("button", { name: "Reaches" });
        await user.click(trigger);
        await user.click(
            screen.getByRole("checkbox", { name: "The model carrying it" }),
        );
        expect(trigger.textContent).toBe("Reaches");
        fireEvent.keyDown(document, { key: "Escape" });
        expect(trigger.textContent).toBe("Reaches");
        expect(document.activeElement).toBe(trigger);

        await user.click(trigger);
        const checkbox = screen.getByRole("checkbox", {
            name: "The model carrying it",
        });
        expect(checkbox.getAttribute("aria-checked")).toBe("false");
        await user.click(checkbox);
        await user.click(screen.getByRole("button", { name: "Cancel" }));
        expect(trigger.textContent).toBe("Reaches");

        await user.click(trigger);
        expect(
            screen
                .getByRole("checkbox", { name: "The model carrying it" })
                .getAttribute("aria-checked"),
        ).toBe("false");
        expect(onApply).not.toHaveBeenCalled();
    });

    it("dismisses on an outside pointer without taking focus or applying", async () => {
        const user = userEvent.setup();
        const onApply = vi.fn();
        render(
            <div>
                <FilterMenu
                    label="Reaches"
                    options={options}
                    onApply={onApply}
                />
                <button type="button">Outside</button>
            </div>,
        );

        await user.click(screen.getByRole("button", { name: "Reaches" }));
        await user.click(screen.getByRole("button", { name: "None" }));
        await user.click(screen.getByRole("button", { name: "Outside" }));
        expect(screen.getByRole("button", { name: "Reaches" })).toBeTruthy();
        expect(screen.queryByRole("group", { name: "Filter: Reaches" })).toBe(
            null,
        );
        expect(document.activeElement).toBe(
            screen.getByRole("button", { name: "Outside" }),
        );
        expect(onApply).not.toHaveBeenCalled();
    });

    it("posts a retained draft but counts applied choices until a named reset", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <form>
                <FilterMenu
                    label="House"
                    name="house"
                    options={options}
                    selected={["model"]}
                    onApply={vi.fn()}
                />
            </form>,
        );
        const posted = () =>
            new FormData(container.querySelector("form")!).getAll("house");
        const trigger = screen.getByRole("button", { name: "House1" });
        await user.click(trigger);
        await user.click(screen.getByRole("button", { name: "None" }));
        await user.click(trigger);
        expect(trigger.textContent).toBe("House1");
        expect(posted()).toEqual([]);

        fireEvent(
            window,
            new CustomEvent("filter-reset", { detail: { name: "house" } }),
        );
        expect(trigger.textContent).toBe("House");
        expect(posted()).toEqual(["model", "weapons"]);
    });

    it("flips, clamps, and repositions the panel with the viewport", async () => {
        const user = userEvent.setup();
        let anchor = {
            left: 350,
            top: 320,
            right: 390,
            bottom: 350,
            width: 40,
            height: 30,
            x: 350,
            y: 320,
            toJSON: () => ({}),
        };
        const rect = vi
            .spyOn(HTMLElement.prototype, "getBoundingClientRect")
            .mockImplementation(() => anchor);
        vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockReturnValue(
            300,
        );
        vi.stubGlobal("innerWidth", 390);
        vi.stubGlobal("innerHeight", 400);

        render(
            <FilterMenu label="Reaches" options={options} onApply={vi.fn()} />,
        );
        await user.click(screen.getByRole("button", { name: "Reaches" }));

        const panel = screen.getByRole("group", { name: "Filter: Reaches" });
        expect(panel.style.left).toBe("54px");
        expect(panel.style.top).toBe("16px");
        expect(panel.style.width).toBe("320px");
        expect(panel.style.maxHeight).toBe("300px");

        anchor = { ...anchor, left: -5, top: 20, bottom: 50, x: -5, y: 20 };
        fireEvent.resize(window);
        expect(panel.style.left).toBe("16px");
        expect(panel.style.top).toBe("54px");
        expect(panel.style.maxHeight).toBe("330px");

        anchor = { ...anchor, left: 30, top: 100, bottom: 130, x: 30, y: 100 };
        fireEvent.scroll(window);
        expect(rect).toHaveBeenCalledTimes(3);
        expect(panel.style.left).toBe("30px");
        expect(panel.style.top).toBe("134px");
        expect(panel.style.maxHeight).toBe("250px");

        anchor = { ...anchor, top: -50, bottom: -20, y: -50 };
        fireEvent.scroll(window);
        expect(panel.style.top).toBe("16px");
        expect(panel.style.maxHeight).toBe("368px");
    });
});
