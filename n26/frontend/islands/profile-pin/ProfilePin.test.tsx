import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ProfilePin } from "./ProfilePin";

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
