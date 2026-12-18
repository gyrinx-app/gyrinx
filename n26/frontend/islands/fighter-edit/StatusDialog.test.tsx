import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { StatusDialog } from "../../ui/StatusDialog";

beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});

it("submits the chosen ransom, payee and the clicked outcome on the existing route", async () => {
    const fetchCommand = vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValue(
            Response.json(
                { error: "The gang cannot afford this ransom." },
                { status: 422 },
            ),
        );
    render(
        <StatusDialog
            csrfToken="csrf"
            onDismiss={vi.fn()}
            data={{
                kind: "ransom",
                title: "Pay the ransom for Mara",
                lead: "Choose the amount.",
                action: "/n26/fighters/mara/ransom/?back=edit",
                amounts: [10, 20],
                payees: [{ value: "rivals", label: "Rivals" }],
            }}
        />,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: "20¢" }));
    await user.click(screen.getByRole("radio", { name: "Rivals" }));
    const pay = screen.getByRole("button", {
        name: "Pay",
    }) as HTMLButtonElement;
    const form = pay.form!;
    let posted: FormData | undefined;
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        posted = new FormData(form, event.submitter);
    });
    await user.click(pay);
    expect(form.getAttribute("action")).toBe(
        "/n26/fighters/mara/ransom/?back=edit",
    );
    expect(Object.fromEntries(posted!)).toEqual({
        csrfmiddlewaretoken: "csrf",
        credits: "20",
        to: "rivals",
        outcome: "paid",
    });
    expect((await screen.findByRole("alert")).textContent).toContain(
        "The gang cannot afford this ransom.",
    );
    expect(fetchCommand.mock.calls[0][0]).toBe(form.getAttribute("action"));
    expect(
        (fetchCommand.mock.calls[0][1]?.body as FormData).get("outcome"),
    ).toBe("paid");
    fetchCommand.mockRestore();
});
