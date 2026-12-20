import {
    cleanup,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { departure } from "../../test/departure";
import { SheetDeparture } from "./entry";

const send = vi.fn();
const replace = vi.fn();
beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    vi.stubGlobal("fetch", send);
    vi.stubGlobal("location", {
        href: location.href,
        origin: location.origin,
        replace,
    });
});
afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    sessionStorage.clear();
    send.mockReset();
    replace.mockReset();
});

const saved = (requestKey = "issued") =>
    Response.json({
        requestKey,
        outcome: "saved",
        nextUrl: departure.sheetHref,
    });
const button = (name: string) => screen.getByRole("button", { name });
const stash = () =>
    screen.getByRole<HTMLInputElement>("radio", {
        name: /Move it to the stash/,
    });
function body(n = 0) {
    return Object.fromEntries(send.mock.calls[n][1].body as URLSearchParams);
}

it("reviews the full refund and stashes the chosen kit", async () => {
    send.mockResolvedValueOnce(saved());
    render(<SheetDeparture {...departure} />);
    expect(screen.getByText("Autogun")).toBeTruthy();
    expect(screen.getByText(/You lose Knife/)).toBeTruthy();
    expect(screen.getByText("Get 55¢ back.")).toBeTruthy();
    expect(screen.getByText("Get 85¢ back.")).toBeTruthy();
    fireEvent.click(stash());
    const submit = button("Refund");
    fireEvent.click(submit);
    fireEvent.click(submit);
    expect(send).toHaveBeenCalledTimes(1);
    expect(send.mock.calls[0][0]).toBe(departure.commandHref);
    expect(body()).toEqual({
        request_key: "issued",
        kit: "stash",
        csrfmiddlewaretoken: "initial-token",
    });
    await waitFor(() =>
        expect(replace).toHaveBeenCalledExactlyOnceWith(departure.sheetHref),
    );
    expect(sessionStorage.getItem(departure.recoveryKey)).toBeNull();
});

it("deletes a model with no equipment choice", async () => {
    send.mockResolvedValueOnce(saved());
    render(
        <SheetDeparture
            {...departure}
            offer={{
                ...departure.offer,
                kind: "delete",
                gear: [],
                full: "",
                partial: "",
            }}
        />,
    );
    expect(screen.queryByRole("radio")).toBeNull();
    expect(screen.getByText(/You get no refund/)).toBeTruthy();
    fireEvent.click(button("Delete"));
    await waitFor(() =>
        expect(replace).toHaveBeenCalledExactlyOnceWith(departure.sheetHref),
    );
    expect(body().kit).toBe("with");
});

it("clears the old choice when a changed review arrives after a lost response", async () => {
    send.mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(
            Response.json(
                {
                    requestKey: "issued",
                    outcome: "refused",
                    errors: { __all__: ["Check the new details."] },
                    offer: {
                        ...departure.offer,
                        requestKey: "fresh",
                        gear: ["Lasgun"],
                        full: "95¢",
                    },
                },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(saved("fresh"));
    render(<SheetDeparture {...departure} />);
    fireEvent.click(stash());
    fireEvent.click(button("Refund"));
    fireEvent.click(await screen.findByRole("button", { name: "Retry save" }));
    expect(await screen.findByText("Lasgun")).toBeTruthy();
    expect(screen.getByText("Check the new details.")).toBeTruthy();
    expect(screen.getByText("Get 95¢ back.")).toBeTruthy();
    expect(stash().checked).toBe(false);
    expect(stash().disabled).toBe(false);
    expect(body(1)).toEqual(body());
    fireEvent.click(
        screen.getByRole("radio", { name: /Refund it with the model/ }),
    );
    fireEvent.click(button("Refund"));
    await waitFor(() =>
        expect(replace).toHaveBeenCalledExactlyOnceWith(departure.sheetHref),
    );
    expect(body(2)).toMatchObject({ request_key: "fresh", kit: "with" });
});

it("recovers the original purchase with fresh credentials after removal and sign-in", async () => {
    send.mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(Response.json({}, { status: 401 }))
        .mockResolvedValueOnce(saved("wrong"))
        .mockResolvedValueOnce(saved());
    const page = render(<SheetDeparture {...departure} />);
    fireEvent.click(stash());
    fireEvent.click(button("Refund"));
    await screen.findByRole("button", { name: "Retry save" });
    expect(stash().disabled && stash().checked).toBe(true);
    expect(sessionStorage.getItem(departure.recoveryKey)).not.toContain(
        "initial-token",
    );
    page.unmount();
    const removed = render(
        <SheetDeparture {...departure} offer={null} reason="Already gone." />,
    );
    expect(screen.getByRole("dialog", { name: "Refund Vex?" })).toBeTruthy();
    expect(screen.getByText("Autogun")).toBeTruthy();
    expect(stash().checked && stash().disabled).toBe(true);
    expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
    fireEvent.click(button("Retry save"));
    await screen.findByText("Sign in again to save this change.");
    fireEvent.click(button("Sign in again"));
    expect(replace).toHaveBeenCalledWith(departure.signInHref);
    removed.unmount();
    render(
        <SheetDeparture {...departure} csrfToken="new-token" offer={null} />,
    );
    fireEvent.click(button("Retry save"));
    await screen.findByText(/could not be confirmed/);
    expect(replace).toHaveBeenCalledTimes(1);
    expect(stash().disabled).toBe(true);
    fireEvent.click(button("Retry save"));
    await waitFor(() =>
        expect(replace).toHaveBeenLastCalledWith(departure.sheetHref),
    );
    expect(body(3)).toEqual({ ...body(), csrfmiddlewaretoken: "new-token" });
    expect(sessionStorage.getItem(departure.recoveryKey)).toBeNull();
});

it("never offers a second removal for an archived model", () => {
    render(
        <SheetDeparture
            {...departure}
            offer={null}
            reason="This model has already left the roster."
        />,
    );
    expect(
        screen.getByText("This model has already left the roster."),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
    fireEvent.click(button("Close"));
    expect(replace).toHaveBeenCalledWith(departure.sheetHref);
    expect(send).not.toHaveBeenCalled();
});
