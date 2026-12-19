import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CreateGang, type CreateGangProps } from "./CreateGang";

const fields = { description: "", errors: [] };
const icon = {
    tag: "svg",
    props: { viewBox: "0 0 12 12" },
    children: [{ tag: "path", props: { d: "M2 2h8v8H2Z" } }],
};
const props: CreateGangProps = {
    action: "/n26/gangs/new/",
    csrfToken: "csrf",
    requestKey: "issued",
    recoveryKey: "CreateGang",
    commandHref: "/n26/gangs/new/command/",
    recoveryHref: "/n26/gangs/new/?recover=scope",
    owner: { name: "player", href: "/n26/users/@player/", badge: null },
    cancelUrl: "/n26/gangs/",
    submitLabel: "Create gang",
    errors: [],
    name: {
        ...fields,
        label: "Gang name",
        description: "You can change this later.",
        value: "Rust in Peace",
    },
    gangType: { ...fields, label: "Gang type" },
    gangTypes: [
        {
            value: "goliath",
            label: "Goliath",
            description: "Founding budget 1,000¢",
            foundingBudget: 1000,
            checked: false,
            icon,
        },
        {
            value: "outcasts",
            label: "Underhive Outcasts",
            description: "",
            foundingBudget: null,
            checked: true,
            icon: null,
        },
    ],
    startingCredits: {
        ...fields,
        label: "Starting credits",
        description: "Choose a gang type to see its budget.",
        value: "",
    },
    colour: {
        ...fields,
        label: "Colour",
        description: "Shown next to the gang's name wherever it is listed.",
        value: "",
    },
};

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    history.replaceState(null, "", "/");
});

function response(body: Record<string, unknown>, status = 200) {
    return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

function submitted(label = "Create gang") {
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: label,
    }).form!;
    return { form, data: new FormData(form) };
}

function credits(description: string) {
    return screen.getByRole<HTMLInputElement>("spinbutton", {
        name: "Starting credits",
        description,
    });
}

it("explains the selected default without submitting it as an override", () => {
    const gangTypes = [
        ...props.gangTypes.map((type) => ({ ...type, checked: false })),
        {
            value: "scavengers",
            label: "Scavengers",
            description: "Founding budget 0¢",
            foundingBudget: 0,
            checked: false,
            icon: null,
        },
    ];
    render(<CreateGang {...props} gangTypes={gangTypes} />);
    expect(credits(props.startingCredits.description).placeholder).toBe("");
    fireEvent.click(screen.getByRole("radio", { name: /Goliath/ }));
    expect(credits("Leave blank to start with 1,000¢.").placeholder).toBe(
        "1000",
    );
    expect(submitted().data.get("starting_credits")).toBe("");
    fireEvent.click(screen.getByRole("radio", { name: /Scavengers/ }));
    expect(credits("Leave blank to start with 0¢.").placeholder).toBe("0");
    expect(submitted().data.get("starting_credits")).toBe("");
    fireEvent.click(screen.getByRole("radio", { name: /Outcasts/ }));
    expect(credits("Leave blank for no spending limit.").placeholder).toBe(
        "No limit",
    );
});

it("keeps the submitted amount and shows the selected budget after validation", () => {
    render(
        <CreateGang
            {...props}
            name={{ ...props.name, errors: ["Enter a gang name."], value: "" }}
            startingCredits={{ ...props.startingCredits, value: "425" }}
        />,
    );
    expect(credits("Leave blank for no spending limit.").value).toBe("425");
    fireEvent.click(screen.getByRole("radio", { name: /Goliath/ }));
    expect(credits("Leave blank to start with 1,000¢.").value).toBe("425");
});

it("posts the chosen type, a deliberate zero and no colour", () => {
    render(<CreateGang {...props} />);
    fireEvent.change(
        screen.getByRole("spinbutton", { name: "Starting credits" }),
        {
            target: { value: "0" },
        },
    );
    fireEvent.click(screen.getByText("Founding budget 1,000¢"));
    const { form, data } = submitted();
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(props.action);
    expect(data.get("gang_type")).toBe("goliath");
    expect(data.get("starting_credits")).toBe("0");
    expect(data.get("colour")).toBe("");
    expect(data.get("name")).toBe("Rust in Peace");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(props.cancelUrl);
});

it("draws artwork only beside a type that has a mark", () => {
    render(<CreateGang {...props} />);
    const goliath = screen
        .getByRole("radio", { name: /Goliath/ })
        .closest("label")!;
    const plain = screen
        .getByRole("radio", {
            name: "Underhive Outcasts",
        })
        .closest("label")!;
    expect(goliath.querySelector("svg")).not.toBeNull();
    expect(goliath.querySelector(".n26-icon-inline")).not.toBeNull();
    expect(plain.querySelector("svg")).toBeNull();
    expect(plain.querySelector(".n26-icon-inline")).toBeNull();
});

it("posts a blank budget and a chosen colour", () => {
    render(<CreateGang {...props} />);
    fireEvent.click(screen.getByText("Red"));
    const { data } = submitted();
    expect(data.get("starting_credits")).toBe("");
    expect(data.get("colour")).toBe("red");
    expect(data.get("gang_type")).toBe("outcasts");
});

it("shows validation where the reader can correct it", () => {
    render(
        <CreateGang
            {...props}
            errors={["The gang could not be founded."]}
            name={{ ...props.name, value: "", errors: ["Enter a gang name."] }}
            gangType={{
                ...props.gangType,
                errors: [
                    "That is not a gang type you can found. Select one of the types shown.",
                ],
            }}
            colour={{
                ...props.colour,
                value: "red",
                errors: ["Choose one of the colours shown."],
            }}
        />,
    );
    expect(screen.getByText("Enter a gang name.")).toBeTruthy();
    expect(
        screen.getByText(
            "That is not a gang type you can found. Select one of the types shown.",
        ),
    ).toBeTruthy();
    expect(screen.getByText("Choose one of the colours shown.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLInputElement>("radio", { name: "Red" }).checked,
    ).toBe(true);
});

it("keeps the submit control busy after the form is sent", () => {
    render(<CreateGang {...props} />);
    const { form } = submitted();
    vi.stubGlobal(
        "fetch",
        vi.fn(() => new Promise(() => {})),
    );
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Create gang" })
            .disabled,
    ).toBe(true);
});

it("submits a chosen type and opens the founding questions", async () => {
    const navigate = vi.fn();
    const save = vi.fn().mockResolvedValue(
        response({
            outcome: "saved",
            requestKey: "issued",
            nextUrl: "/n26/gangs/new-gang/next/",
        }),
    );
    vi.stubGlobal("fetch", save);
    render(<CreateGang {...props} onNavigate={navigate} />);
    fireEvent.click(screen.getByText("Founding budget 1,000¢"));
    fireEvent.click(screen.getByText("Red"));
    fireEvent.click(screen.getByRole("button", { name: "Create gang" }));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/n26/gangs/new-gang/next/"),
    );
    expect(save).toHaveBeenCalledTimes(1);
    const [url, options] = save.mock.calls[0];
    expect(url).toBe(props.commandHref);
    expect(options.headers.Accept).toBe("application/json");
    expect(Object.fromEntries(options.body)).toEqual({
        request_key: "issued",
        csrfmiddlewaretoken: "csrf",
        name: "Rust in Peace",
        gang_type: "goliath",
        colour: "red",
        starting_credits: "",
    });
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

it("keeps the chosen type and zero budget while correcting individual issues", async () => {
    const navigate = vi.fn();
    const save = vi
        .fn()
        .mockResolvedValueOnce(
            response(
                {
                    outcome: "rejected",
                    requestKey: "issued",
                    nextKey: "second",
                    recoveryHref: props.recoveryHref,
                    quote: null,
                    unavailable: false,
                    errors: {
                        name: ["Enter a name."],
                        colour: ["Pick a colour."],
                    },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(
            response({
                outcome: "saved",
                requestKey: "second",
                nextUrl: "/n26/gangs/gold/",
            }),
        );
    vi.stubGlobal("fetch", save);
    render(<CreateGang {...props} onNavigate={navigate} />);
    const amount = screen.getByRole<HTMLInputElement>("spinbutton", {
        name: "Starting credits",
    });
    fireEvent.change(amount, { target: { value: "0" } });
    const field = screen.getByRole("textbox", { name: "Gang name *" });
    fireEvent.change(field, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Create gang" }));
    expect(await screen.findByText("Enter a name.")).toBeTruthy();
    expect(field.getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Pick a colour.")).toBeTruthy();
    expect(screen.getByText("Please fix 2 issues in the form.")).toBeTruthy();
    expect(screen.getByRole("spinbutton", { name: "Starting credits" })).toBe(
        amount,
    );
    expect(amount.value).toBe("0");
    fireEvent.change(field, { target: { value: "Gold" } });
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    fireEvent.click(screen.getByText("Red"));
    expect(screen.queryByText(/Please fix/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Create gang" }));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/n26/gangs/gold/"),
    );
    expect(Object.fromEntries(save.mock.calls[1][1].body)).toMatchObject({
        name: "Gold",
        colour: "red",
        gang_type: "outcasts",
        starting_credits: "0",
        request_key: "second",
    });
});

it("restores the submitted type and price even after the type is withdrawn", async () => {
    const navigate = vi.fn();
    const save = vi
        .fn()
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValueOnce(response({}, 403))
        .mockResolvedValueOnce(
            response({
                outcome: "saved",
                requestKey: "issued",
                nextUrl: "/n26/gangs/ash/",
            }),
        );
    vi.stubGlobal("fetch", save);
    const first = render(<CreateGang {...props} />);
    fireEvent.click(screen.getByText("Founding budget 1,000¢"));
    fireEvent.click(screen.getByText("Red"));
    fireEvent.change(screen.getByRole("textbox", { name: "Gang name *" }), {
        target: { value: "Ash" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create gang" }));
    await screen.findByRole("button", { name: "Retry save" });
    const saved = sessionStorage.getItem(props.recoveryKey)!;
    expect(saved).not.toContain("csrf");
    first.unmount();
    render(
        <CreateGang
            {...props}
            errors={["Old error"]}
            requestKey="other"
            csrfToken="new-token"
            gangTypes={[]}
            onNavigate={navigate}
        />,
    );
    expect(screen.queryByText("Old error")).toBeNull();
    expect(
        screen.getByRole<HTMLInputElement>("textbox", { name: "Gang name *" })
            .value,
    ).toBe("Ash");
    const choice = screen.getByRole<HTMLInputElement>("radio", {
        name: /Goliath/,
    });
    expect(choice.checked).toBe(true);
    expect(choice.matches(":disabled")).toBe(true);
    expect(
        screen.getByRole<HTMLInputElement>("radio", { name: "Red" }).checked,
    ).toBe(true);
    expect(screen.getByText("Leave blank to start with 1,000¢.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await screen.findByText(/could not be verified/);
    expect(choice.matches(":disabled")).toBe(true);
    expect(sessionStorage.getItem(props.recoveryKey)).toBe(saved);
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledTimes(1));
    const retry = save.mock.calls[2][1];
    expect(Object.fromEntries(retry.body)).toEqual({
        ...Object.fromEntries(save.mock.calls[0][1].body),
        csrfmiddlewaretoken: "new-token",
    });
    expect(retry.headers["X-CSRFToken"]).toBe("new-token");
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

it("takes an old draft to a fresh form without submitting an unkeyed write", () => {
    const navigate = vi.fn();
    const save = vi.fn();
    vi.stubGlobal("fetch", save);
    const first = render(
        <CreateGang
            {...props}
            errors={["Reload to review."]}
            requestKey=""
            onNavigate={navigate}
        />,
    );
    fireEvent.click(screen.getByText("Red"));
    fireEvent.click(screen.getByRole("button", { name: "Reload form" }));
    expect(navigate).toHaveBeenCalledWith(props.action);
    expect(save).not.toHaveBeenCalled();
    first.unmount();
    render(
        <CreateGang
            {...props}
            name={{ ...props.name, value: "" }}
            requestKey="fresh"
        />,
    );
    const { data } = submitted();
    expect(data.get("request_key")).toBe("fresh");
    expect(data.get("colour")).toBe("red");
    expect(data.get("name")).toBe("Rust in Peace");
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});
