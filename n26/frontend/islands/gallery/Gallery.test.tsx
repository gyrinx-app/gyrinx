import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { Gallery, type GalleryProps } from "./Gallery";

const entry = {
    name: "button",
    href: "/c/button/",
    variants: "/gallery/?component=button",
    examples: [
        {
            title: "Variants",
            preview: "/variants/",
            source: "/c/button/#demo-variants",
        },
        { title: "Sizes", preview: "/sizes/", source: "/c/button/#demo-sizes" },
    ],
};
const props: GalleryProps = {
    groups: [
        {
            heading: "Actions",
            anchor: "actions",
            entries: [
                entry,
                {
                    ...entry,
                    name: "link",
                    href: "/c/link/",
                    examples: [
                        {
                            title: "Basic",
                            preview: "/basic/",
                            source: "/c/link/#demo-basic",
                        },
                    ],
                },
            ],
        },
    ],
};

it("keeps examples adjacent and links to the displayed source", async () => {
    const user = userEvent.setup();
    render(<Gallery {...props} />);
    const frame = screen.getByTitle("link · Basic");
    expect(frame.getAttribute("loading")).toBe("lazy");
    expect(
        screen
            .getByRole("link", { name: "All 2 examples for button" })
            .getAttribute("href"),
    ).toBe(entry.variants);
    expect(screen.getAllByRole("combobox")).toHaveLength(1);
    const picker = screen.getByRole("combobox", { name: "Example for button" });
    expect(screen.getByTitle("button · Variants").getAttribute("src")).toBe(
        "/variants/",
    );
    await user.selectOptions(picker, "Sizes");
    expect(screen.getByTitle("button · Sizes").getAttribute("src")).toBe(
        "/sizes/",
    );
    expect(
        screen
            .getByRole("link", { name: "Code for button · Sizes" })
            .getAttribute("href"),
    ).toBe("/c/button/#demo-sizes");
    expect(
        screen
            .getByRole("link", { name: "Open button · Sizes at full width" })
            .getAttribute("href"),
    ).toBe("/sizes/");
    expect(screen.getByTitle("link · Basic")).toBe(frame);
});
