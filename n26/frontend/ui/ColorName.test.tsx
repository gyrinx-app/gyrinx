import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ColorName, ColorTag } from "./index";

it("draws the colour mark after the name", () => {
    const { container } = render(
        <ColorName name="The Ashen Choir" color="var(--color-violet-500)" />,
    );
    const mark = container.querySelector("span[style]");
    const wrapper = mark?.parentElement;

    expect(container.textContent).toBe("The Ashen Choir\u2060");
    expect(mark).toBeTruthy();
    expect(wrapper?.className).toBe("ml-[0.4em] [&>span]:mr-0");
    expect(wrapper?.className).not.toContain("inline-flex");
});

it("draws the name alone when there is no colour", () => {
    const { container } = render(<ColorName name="Outies" color="" />);

    expect(container.textContent).toBe("Outies");
    expect(container.querySelector("[aria-hidden='true']")).toBeNull();
});

it("keeps the trailing tag on the last word", () => {
    const { container } = render(<ColorTag color="var(--color-violet-500)" />);

    expect(container.textContent).toBe("\u2060");
    expect(container.querySelector("span[style]")).toBeTruthy();
});

it("names a gang with the mark inside the link", () => {
    render(
        <a href="/g/">
            <ColorName name="Conspiracy" color="var(--color-violet-500)" />
        </a>,
    );
    const link = screen.getByRole("link", { name: "Conspiracy" });

    expect(link.textContent).toBe("Conspiracy\u2060");
    expect(link.querySelector("span[style]")).toBeTruthy();
});
