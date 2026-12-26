import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ColorSwatch } from "./index";
import { PageHeader } from "./PageHeader";

it("draws the mark after the title, inside the heading", () => {
    render(
        <PageHeader
            title="The Ashen Choir"
            mark={<ColorSwatch color="var(--color-violet-500)" />}
        />,
    );
    const heading = screen.getByRole("heading", { level: 1 });
    const mark = heading.querySelector("[aria-hidden='true']");
    const wrapper = mark?.parentElement;

    expect(heading.textContent).toBe("The Ashen Choir\u2060");
    expect(mark).toBeTruthy();
    expect(wrapper?.className).toBe("ml-[0.4em] [&>span]:mr-0");
    expect(wrapper?.className).not.toContain("inline-flex");
    expect(wrapper && heading.contains(wrapper)).toBe(true);
});

it("keeps a trailing control outside the heading", () => {
    render(
        <PageHeader
            title="The Ashen Choir"
            mark={<abbr>MK</abbr>}
            trailing={<a href="/others/">Switch</a>}
        />,
    );
    const heading = screen.getByRole("heading", { level: 1 });
    const switcher = screen.getByRole("link", { name: "Switch" });

    expect(heading.textContent).toBe("The Ashen Choir\u2060MK");
    expect(heading.contains(switcher)).toBe(false);
    expect(heading.className).toContain("min-w-0");
});
