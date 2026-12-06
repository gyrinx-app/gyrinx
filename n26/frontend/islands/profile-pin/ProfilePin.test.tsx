import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProfilePin, profilePinNavigation } from "./ProfilePin";

describe("profile pin", () => {
    it.each([false, true])(
        "posts an explicit pin state rather than toggling blindly: %s",
        (pinned) => {
            render(
                <ProfilePin
                    actionUrl="/profile/pins/"
                    csrfToken="csrf"
                    edition="n26"
                    recordKey="gang:123"
                    name="Ash Road"
                    pinned={pinned}
                />,
            );
            const button = screen.getByRole("button", {
                name: `${pinned ? "Unpin" : "Pin"} Ash Road ${pinned ? "from" : "to"} your profile`,
            });
            expect(button.getAttribute("aria-pressed")).toBe(String(pinned));
            const form = button.closest("form")!;
            const data = new FormData(form);
            expect(data.get("pinned")).toBe(String(!pinned));
            expect(data.get("record_key")).toBe("gang:123");
            expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
            fireEvent.submit(form);
            expect((button as HTMLButtonElement).disabled).toBe(true);
        },
    );
});

it("reloads a submitted pin after Back restores it from the page cache", () => {
    const reload = vi
        .spyOn(profilePinNavigation, "reload")
        .mockImplementation(() => {});
    try {
        render(
            <ProfilePin
                actionUrl="/profile/pins/"
                csrfToken="csrf"
                edition="n26"
                recordKey="gang:123"
                name="Ash Road"
                pinned={false}
            />,
        );
        window.dispatchEvent(
            new PageTransitionEvent("pageshow", { persisted: true }),
        );
        expect(reload).not.toHaveBeenCalled();
        fireEvent.submit(screen.getByRole("button").closest("form")!);
        window.dispatchEvent(
            new PageTransitionEvent("pageshow", { persisted: false }),
        );
        expect(reload).not.toHaveBeenCalled();
        window.dispatchEvent(
            new PageTransitionEvent("pageshow", { persisted: true }),
        );
        expect(reload).toHaveBeenCalledTimes(1);
    } finally {
        reload.mockRestore();
    }
});
