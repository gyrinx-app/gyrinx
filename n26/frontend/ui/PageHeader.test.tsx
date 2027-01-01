import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ColorSwatch, PageFrame, WorkflowPage } from "./index";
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

it("only widens the progress layout for forms that opt in", () => {
    const page = (fullWidth?: boolean) => (
        <WorkflowPage
            fullWidth={fullWidth}
            title="Equipment"
            breadcrumb={null}
            progress={<nav aria-label="Steps" />}
            footer={null}
        >
            Options
        </WorkflowPage>
    );
    const { rerender } = render(page());
    const progress = screen.getByRole("navigation", { name: "Steps" });
    expect(progress.closest(".max-w-5xl")).toBeTruthy();
    rerender(page(true));
    expect(progress.closest(".max-w-5xl")).toBeNull();
    expect(progress.closest("form")?.className).not.toContain("max-w-3xl");
});

it("lets a workflow page draw the mark after the title", () => {
    render(
        <WorkflowPage
            title="Print"
            mark={<abbr>MK</abbr>}
            breadcrumb={null}
            footer={null}
        >
            Fields
        </WorkflowPage>,
    );
    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading.textContent).toBe("Print\u2060MK");
    expect(heading.closest("form")?.getAttribute("mark")).toBeNull();
});

it.each([
    [{}, "flex flex-col gap-6"],
    [{ layout: "edit" as const }, "max-w-3xl space-y-6"],
    [{ className: "" }, ""],
])(
    "keeps the page header and content in one frame for %o",
    (props, classes) => {
        const { container } = render(
            <PageFrame {...props} title="Edit gang" breadcrumb={null}>
                <section>General</section>
            </PageFrame>,
        );
        const frame = container.firstElementChild;
        expect(frame?.className).toBe(classes);
        expect(screen.getByText("General").parentElement).toBe(frame);
        expect(frame?.querySelector("h1")).toBeTruthy();
    },
);
