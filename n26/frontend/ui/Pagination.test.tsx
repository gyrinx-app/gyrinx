import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { Pagination } from "./index";

test("a long page range can wrap without dropping links or filters", () => {
    const href = (page: number) => `?q=Ember+Reach&page=${page}`;
    const number = (label: number) => ({
        elided: false,
        label,
        href: href(label),
        current: label === 4,
    });
    render(
        <Pagination
            pages={{
                previous: href(3),
                next: href(5),
                label: "Page 4 of 10",
                numbers: [
                    ...[1, 2, 3, 4, 5].map(number),
                    { elided: true },
                    number(10),
                ],
            }}
        />,
    );

    const pager = within(
        screen.getByRole("navigation", { name: "Pagination" }),
    );
    expect(pager.getByRole("list").classList.contains("flex-wrap")).toBe(true);
    const current = pager.getByRole("link", { current: "page" });
    expect(current.textContent).toBe("4");
    expect(pager.getByText("…")).toBeTruthy();
    const links = pager.getAllByRole("link").filter((link) => link !== current);
    expect(links.map((link) => link.getAttribute("href"))).toEqual(
        [3, 1, 2, 3, 5, 10, 5].map(href),
    );
});
