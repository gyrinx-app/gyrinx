import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { SheetStatus } from "./entry";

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
    render(<SheetStatus data={data} csrfToken="csrf" cancelUrl="/gang/" />);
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
