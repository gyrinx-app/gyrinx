import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { printPage, setup } from "./fixtures";
import { PrintPage } from "./PrintSetup";
import { mount } from "./entry";

const model = {
    id: "m",
    name: "Vex",
    profileName: "Ganger",
    baseRating: 20,
    rating: 32,
    ticked: true,
    hasWeapons: true,
    weapons: [
        {
            id: "a",
            label: "Lasgun",
            slots: 1,
            slotsLabel: "",
            rating: 10,
            ticked: true,
        },
        {
            id: "b",
            label: "Knife",
            slots: 1,
            slotsLabel: "",
            rating: 2,
            ticked: true,
        },
    ],
};
const page = printPage({ models: [model] });
const selected = {
    ...page,
    config: setup.id,
    revision: setup.revision,
    values: { ...page.values, setup_name: setup.name, include_stash: false },
};
const added = {
    ...setup,
    id: "2",
    href: "/setup/?config=2",
    printHref: "/print/?config=2",
    name: "Patrol",
    stash: true,
};
const json = (data: unknown, status = 200) => ({
    status,
    ok: status === 200,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => data,
});
const saved = () =>
    json({ outcome: "saved", message: "Saved Patrol.", setup: added });
const name = () => screen.getByLabelText<HTMLInputElement>("Setup name");
const save = () =>
    screen.getByRole<HTMLButtonElement>("button", { name: "Save setup" });
const edit = () => screen.getByRole("link", { name: "Edit Night shift" });
const knife = () =>
    screen.getByRole<HTMLInputElement>("checkbox", { name: /Knife/ });
const send = vi.fn();

beforeEach(() => {
    history.replaceState(null, "", page.here);
    vi.stubGlobal("fetch", send.mockReset());
});
afterEach(() => {
    sessionStorage.clear();
    history.replaceState(null, "", "/");
    vi.unstubAllGlobals();
});

test("saves a named setup in place with only the selected weapons", async () => {
    const user = userEvent.setup();
    const toast = vi.fn();
    window.addEventListener("toast", toast);
    try {
        send.mockResolvedValueOnce(saved());
        render(<PrintPage {...page} />);
        await user.type(name(), "Patrol");
        await user.click(knife());
        await user.click(save());
        const [url, options] = send.mock.calls[0];
        expect(url).toBe(page.here);
        expect(options.method).toBe("POST");
        expect(options.headers).toMatchObject({
            Accept: "application/json",
            "X-CSRFToken": page.csrfToken,
        });
        const body: URLSearchParams = options.body;
        expect(Object.fromEntries(body)).toMatchObject({
            picker: "1",
            name: "Patrol",
            intent: "save",
            fighters: "m",
            "model-a": "m",
        });
        expect(body.getAll("weapons")).toEqual(["a"]);
        expect(body.has("model-b")).toBe(false);
        expect(
            screen
                .getByRole("link", { name: "Print Patrol" })
                .getAttribute("href"),
        ).toBe(added.printHref);
        expect(location.search).toBe("?config=2");
        expect(knife().checked).toBe(false);
        expect(toast).toHaveBeenCalledOnce();
        expect(sessionStorage.length).toBe(0);

        send.mockResolvedValueOnce(saved());
        await user.click(save());
        expect(send.mock.calls[1][1].body.get("revision")).toBe(added.revision);
        expect(
            screen.getAllByRole("link", { name: "Edit Patrol" }),
        ).toHaveLength(1);
    } finally {
        window.removeEventListener("toast", toast);
    }
});

test("shows a duplicate name by the input and the issue beside Save", async () => {
    const user = userEvent.setup();
    send.mockResolvedValueOnce(
        json(
            {
                outcome: "conflict",
                errors: { name: ["Choose another name."] },
                reviewHref: setup.href,
            },
            409,
        ),
    );
    render(<PrintPage {...page} />);
    await user.type(name(), setup.name);
    await user.click(knife());
    await user.click(save());
    expect(name().getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Choose another name.")).toBeTruthy();
    expect(document.activeElement).toBe(
        screen.getByText("Please fix 1 issue in the form."),
    );
    expect(knife().checked).toBe(false);
    await user.type(name(), " B");
    expect(screen.queryByText("Choose another name.")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
});

test("keeps the draft through failed and wrong-account reads, then restores it on Back", async () => {
    const user = userEvent.setup();
    render(<PrintPage {...page} />);
    await user.type(name(), "Patrol");
    await user.click(knife());
    send.mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(json({ ...selected, viewerKey: "other" }))
        .mockResolvedValueOnce(json(selected));
    await user.click(edit());
    expect(name().value).toBe("Patrol");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(location.search).toBe("");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(name().value).toBe(setup.name);
    expect(document.activeElement).toBe(name());
    expect(location.search).toBe("?config=1");
    send.mockResolvedValueOnce(json(page));
    history.replaceState(null, "", page.here);
    fireEvent(window, new PopStateEvent("popstate"));
    await waitFor(() => expect(name().value).toBe("Patrol"));
    expect(knife().checked).toBe(false);
});

test("offers review after a stale save and never resends it on review", async () => {
    const user = userEvent.setup();
    history.replaceState(null, "", setup.href);
    send.mockResolvedValueOnce(
        json(
            {
                outcome: "conflict",
                errors: { __all__: ["Another edit was saved."] },
                reviewHref: setup.href,
            },
            409,
        ),
    )
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(json({ ...selected, revision: "next" }));
    render(<PrintPage {...selected} />);
    await user.click(knife());
    await user.click(save());
    expect(screen.queryByRole("button", { name: "Save setup" })).toBeNull();
    expect(screen.getByText("Another edit was saved.")).toBeTruthy();
    const review = () =>
        screen.getByRole("button", { name: "Review saved setup" });
    await user.click(review());
    expect(knife().checked).toBe(false);
    expect(screen.queryByRole("button", { name: "Save setup" })).toBeNull();
    await user.click(review());
    expect(knife().checked).toBe(true);
    expect(save().disabled).toBe(false);
    expect(
        send.mock.calls.filter(([, init]) => init.method === "POST"),
    ).toHaveLength(1);
    expect(sessionStorage.length).toBe(0);
});

test("retries only the original choices after reload and a rejected retry with fresh CSRF", async () => {
    const user = userEvent.setup();
    send.mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(json({}, 403))
        .mockResolvedValueOnce(saved());
    const view = render(<PrintPage {...page} />);
    await user.type(name(), "Patrol");
    await user.click(knife());
    await user.click(save());
    expect(name().matches(":disabled")).toBe(true);
    view.unmount();
    render(<PrintPage {...page} csrfToken="fresh" />);
    expect(name().value).toBe("Patrol");
    expect(knife().checked).toBe(false);
    const retry = () => screen.getByRole("button", { name: "Retry save" });
    await user.click(retry());
    expect(name().matches(":disabled")).toBe(true);
    await user.click(retry());
    const expected = new URLSearchParams(send.mock.calls[0][1].body);
    expected.set("csrfmiddlewaretoken", "fresh");
    expect(String(send.mock.calls[2][1].body)).toBe(String(expected));
    expect(name().matches(":disabled")).toBe(false);
    expect(sessionStorage.length).toBe(0);
});

test("guards duplicate posts and keeps an unrecognised result for retry", async () => {
    const { container } = render(<PrintPage {...page} />);
    let done!: (reply: unknown) => void;
    send.mockReturnValueOnce(
        new Promise((resolve) => {
            done = resolve;
        }),
    );
    fireEvent.submit(container.querySelector("form")!);
    fireEvent.submit(container.querySelector("form")!);
    expect(send).toHaveBeenCalledOnce();
    expect(save().getAttribute("aria-busy")).toBe("true");
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);
    await act(async () =>
        done(
            json({
                outcome: "saved",
                message: "Saved.",
                setup: { ...setup, href: "/elsewhere/" },
            }),
        ),
    );
    expect(screen.getByRole("button", { name: "Retry save" })).toBeTruthy();
    expect(location.search).toBe("");
});

test("keeps a reader's one-off print a GET with no owner fields", async () => {
    const user = userEvent.setup();
    const { container } = render(
        <PrintPage
            {...page}
            canSave={false}
            csrfToken=""
            marker=""
            saved={[{ ...setup, href: "", revision: "" }]}
        />,
    );
    expect(screen.queryByRole("button", { name: "Save setup" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Edit Night shift" })).toBeNull();
    await user.click(knife());
    await user.click(screen.getByRole("radio", { name: /Landscape/ }));
    const form = container.querySelector("form")!;
    expect(form.method).toBe("get");
    expect(form.getAttribute("action")).toBe(page.printHref);
    const request = new FormData(form);
    expect(request.getAll("weapons")).toEqual(["a"]);
    expect(Object.fromEntries(request)).toMatchObject({
        pick: "1",
        fighters: "m",
        orientation: "landscape",
    });
    expect(request.has("csrfmiddlewaretoken")).toBe(false);
    expect(request.has("name")).toBe(false);
    expect(send).not.toHaveBeenCalled();
});

test("preserves a name, caret and options changed before React mounts", () => {
    const host = document.createElement("div");
    document.body.append(host);
    host.innerHTML =
        '<form><input name="name" value="Patrol"><input name="include_notes" type="checkbox"><input type="radio" name="orientation" value="landscape" checked></form>';
    const field = host.querySelector("input")!;
    field.focus();
    field.setSelectionRange(1, 4);
    let unmount = () => {};
    act(() => {
        unmount = mount(host, page);
    });
    expect(document.activeElement).toBe(name());
    expect(name().selectionStart).toBe(1);
    expect(name().selectionEnd).toBe(4);
    expect(
        screen.getByRole<HTMLInputElement>("radio", { name: /Landscape/ })
            .checked,
    ).toBe(true);
    expect(
        screen.getByRole<HTMLInputElement>("checkbox", {
            name: /Include notes/,
        }).checked,
    ).toBe(false);
    act(() => unmount());
    host.remove();
});
