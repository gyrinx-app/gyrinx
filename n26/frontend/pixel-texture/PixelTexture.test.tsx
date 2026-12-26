import { render } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PixelTexture } from "./PixelTexture";
import { recipes } from "./recipes";

const initialSize = { width: 80, height: 40 };

beforeEach(() => {
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    );
    vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(80);
    vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(40);
});
afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

it("is decoration, hidden from assistive technology", () => {
    const { container } = render(
        <PixelTexture seed="wren" recipe={recipes.paper} />,
    );
    const holder = container.querySelector(".n26-texture")!;
    expect(holder.getAttribute("aria-hidden")).toBe("true");
    expect(holder.querySelectorAll("path").length).toBeGreaterThan(0);
});

it("puts cut edges outside the element unless contained", () => {
    const recipe = recipes["torn-paper"];
    const { container, rerender } = render(
        <PixelTexture seed="wren" recipe={recipe} />,
    );
    const holder = container.querySelector<HTMLElement>(".n26-texture")!;
    expect(holder.style.top).toBe("-10px");
    rerender(<PixelTexture contained seed="wren" recipe={recipe} />);
    expect(holder.style.top).toBe("");
});

it("adjusts ink opacity without changing the pattern or the shared recipe", () => {
    const recipe = Object.freeze({ ...recipes["hazard-stripes"] });
    const { container, rerender } = render(
        <PixelTexture seed="wren" recipe={recipe} />,
    );
    const holder = container.querySelector<HTMLElement>(".n26-texture")!;
    const contrast = () =>
        holder.style.getPropertyValue("--n26-texture-contrast");
    const pattern = holder.innerHTML;
    rerender(<PixelTexture seed="wren" recipe={recipe} contrast={2.4} />);
    expect(contrast()).toBe("2.4");
    expect(holder.innerHTML).toBe(pattern);
    rerender(<PixelTexture seed="wren" recipe={recipe} />);
    expect(contrast()).toBe(String(recipe.contrast));
});

it.each([{ strength: 0 }, { fadeLength: 0.4 }])(
    "redraws with %o and restores the preset when omitted",
    (override) => {
        const recipe = Object.freeze({ ...recipes["hazard-stripes"] });
        const original = <PixelTexture seed="wren" recipe={recipe} />;
        const { container, rerender } = render(original);
        const before = container.innerHTML;
        rerender(<PixelTexture seed="wren" recipe={recipe} {...override} />);
        const adjusted = container.innerHTML;
        expect(adjusted).not.toBe(before);
        rerender(
            <PixelTexture seed="wren" recipe={{ ...recipe, ...override }} />,
        );
        expect(container.innerHTML).toBe(adjusted);
        rerender(original);
        expect(container.innerHTML).toBe(before);
    },
);

it("renders the same pixels on a server as in the browser", () => {
    const element = (
        <PixelTexture
            seed="wren"
            recipe={recipes["old-paper"]}
            initialSize={initialSize}
        />
    );
    const { container } = render(element);
    const server = document.createElement("div");
    server.innerHTML = renderToStaticMarkup(element);
    const paths = (root: Element) =>
        [...root.querySelectorAll("path")].map((path) =>
            path.getAttribute("d"),
        );
    expect(paths(server)).toEqual(paths(container));
    expect(paths(server).length).toBeGreaterThan(0);
});
