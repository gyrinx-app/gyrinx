import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { StatusDialog } from "../../ui/StatusDialog";

async function checkRejection(kind: "status" | "ransom") {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    const send = vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValue(
            Response.json({ error: "Try again." }, { status: 422 }),
        );
    const common = { action: "/command/", title: "Confirm", lead: "" };
    const data =
        kind === "status"
            ? {
                  ...common,
                  kind,
                  statuses: [{ value: "active", label: "Active" }],
                  current: "active",
                  kitDefault: null,
              }
            : { ...common, kind, amounts: [10], payees: [] };
    render(<StatusDialog data={data} csrfToken="csrf" onDismiss={vi.fn()} />);
    await userEvent.click(
        screen.getByRole("button", {
            name: kind === "status" ? "Save" : /Could not pay/,
        }),
    );
    expect((await screen.findByRole("alert")).textContent).toBe("Try again.");
    const body = send.mock.calls[0][1]?.body as FormData;
    expect(body.get(kind === "status" ? "status" : "outcome")).toBe(
        kind === "status" ? "active" : "unpaid",
    );
    send.mockRestore();
}

it("keeps rejected status choices", () => checkRejection("status"));
it("keeps rejected ransom choices", () => checkRejection("ransom"));

it("recovers a ransom with its original choices and key after losing the response", async () => {
    const send = vi
        .spyOn(globalThis, "fetch")
        .mockRejectedValue(new TypeError("Offline"));
    const data = {
        action: "/recover-ransom/",
        title: "Ransom",
        lead: "",
        kind: "ransom" as const,
        amounts: [30],
        payees: [],
    };
    const first = render(
        <StatusDialog data={data} csrfToken="csrf" onDismiss={vi.fn()} />,
    );
    await userEvent.click(screen.getByRole("radio", { name: "30¢" }));
    await userEvent.click(screen.getByRole("button", { name: "Pay" }));
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    render(
        <StatusDialog
            data={{ ...data, recoveryOnly: true }}
            csrfToken="fresh"
            onDismiss={vi.fn()}
        />,
    );
    const choice = screen.getByRole("radio", {
        name: "30¢",
    }) as HTMLInputElement;
    expect(choice.checked).toBe(true);
    expect(choice.disabled).toBe(true);
    expect(
        (screen.getByRole("button", { name: "Cancel" }) as HTMLButtonElement)
            .disabled,
    ).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const [original, retry] = send.mock.calls.map(
        (call) => call[1]?.body as URLSearchParams,
    );
    expect(original.get("request_key")).toBeTruthy();
    for (const key of ["request_key", "outcome", "credits", "to"])
        expect(retry.get(key)).toBe(original.get(key));
    expect(retry.get("csrfmiddlewaretoken")).toBe("fresh");
    sessionStorage.clear();
    send.mockRestore();
});
