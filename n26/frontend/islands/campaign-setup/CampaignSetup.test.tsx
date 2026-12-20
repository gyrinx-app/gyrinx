import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test } from "vitest";
import { CampaignSetup } from "./CampaignSetup";

afterEach(() => localStorage.clear());
test("dismissal stays with its campaign and completion preserves management links", async () => {
    const props = {
        storageKey: "actor:campaign-a",
        items: [
            { label: "Invite players", href: "/invite/", complete: true },
            {
                label: "Set up phases & cycles",
                href: "/cycles/",
                complete: false,
            },
        ],
    };
    const view = render(<CampaignSetup {...props} />);
    expect(
        screen
            .getByRole("link", { name: "Set up phases & cycles" })
            .getAttribute("href"),
    ).toBe("/cycles/");
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    const completed = screen.getByRole("button", {
        name: "1 done. Show completed setup steps",
    });
    expect(completed.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(completed);
    expect(completed.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByLabelText("Complete")).toBeTruthy();
    expect(
        screen.getByRole("heading", { name: "Campaign setup", level: 2 }),
    ).toBeTruthy();
    expect(screen.getAllByRole("heading")).toHaveLength(1);
    expect(screen.getAllByRole("listitem")).toHaveLength(props.items.length);
    expect(
        screen
            .getByRole("link", { name: "Invite players" })
            .getAttribute("href"),
    ).toBe("/invite/");
    await userEvent.click(
        screen.getByRole("button", { name: "Dismiss setup checklist" }),
    );
    expect(screen.queryByRole("region", { name: "Campaign setup" })).toBeNull();
    expect(
        screen.getByRole("button", { name: "Show campaign setup" }),
    ).toBeTruthy();
    view.unmount();
    const second = render(
        <CampaignSetup
            {...props}
            insideDetails
            items={props.items.map((item) => ({ ...item, complete: true }))}
        />,
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Show campaign setup" }),
    );
    expect(screen.getAllByRole("listitem")).toHaveLength(props.items.length);
    expect(localStorage.getItem(props.storageKey)).toBeNull();
    await userEvent.click(
        screen.getByRole("button", { name: "Dismiss setup checklist" }),
    );
    second.rerender(
        <CampaignSetup {...props} key="other" storageKey="actor:campaign-b" />,
    );
    expect(screen.getByRole("region", { name: "Campaign setup" })).toBeTruthy();
});
