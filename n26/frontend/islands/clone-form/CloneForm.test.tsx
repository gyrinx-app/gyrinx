import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CloneForm, type CloneFormProps } from "./CloneForm";

const gang: CloneFormProps = {
    title: "Clone The Ashen Choir",
    gangsUrl: "/n26/gangs/",
    lead: "The new gang will have the same models, equipment and current credits.",
    action: "/n26/gangs/gang/clone/",
    csrfToken: "csrf",
    requestKey: "issued",
    recoveryKey: "CloneForm",
    commandHref: "/n26/gangs/gang/clone/command/",
    recoveryHref: "/n26/gangs/gang/clone/?recover=scope",
    submitLabel: "Clone gang",
    cancelUrl: "/n26/gangs/gang/",
    sectionTitle: "New gang",
    fieldId: "gang-name",
    name: {
        label: "Gang name",
        value: "The Ashen Choir (Clone)",
        errors: [],
        maxLength: 200,
    },
    errors: [],
    breadcrumbs: [
        { label: "", person: { name: "player", href: "/n26/users/@player/" } },
        { label: "The Ashen Choir", href: "/n26/gangs/gang/" },
        { label: "Clone" },
    ],
};

const model: CloneFormProps = {
    ...gang,
    title: "Clone Vex",
    lead: "The new model will have the same equipment and current state. The gang will pay the same amount for the copy.",
    action: "/n26/fighters/vex/clone/",
    commandHref: "/n26/fighters/vex/clone/command/",
    recoveryHref: "/n26/fighters/vex/clone/?recover=scope",
    quote: { price: 115, available: 400, count: 1 },
    submitLabel: "Clone model",
    cancelUrl: "/n26/fighters/vex/edit/",
    sectionTitle: "New model",
    fieldId: "model-name",
    name: {
        label: "Model name",
        value: "Vex (Clone)",
        errors: [],
        maxLength: 200,
    },
    breadcrumbs: [
        ...gang.breadcrumbs.slice(0, 2),
        { label: "Vex", href: "/n26/fighters/vex/edit/" },
        { label: "Clone" },
    ],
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

function submitted(label: string) {
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: label,
    }).form!;
    return { form, data: new FormData(form) };
}

it("posts the gang name to the clone view", () => {
    render(<CloneForm {...gang} />);
    const { form, data } = submitted("Clone gang");
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(gang.action);
    expect(data.get("name")).toBe("The Ashen Choir (Clone)");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(gang.cancelUrl);
    expect(screen.getByRole("heading", { name: gang.title })).toBeTruthy();
    expect(screen.getByText(gang.lead)).toBeTruthy();
    expect(screen.getByRole("heading", { name: "New gang" })).toBeTruthy();
    const name = screen.getByRole<HTMLInputElement>("textbox", {
        name: "Gang name *",
    });
    expect(name.maxLength).toBe(200);
    expect(name.required).toBe(true);
    expect(name.id).toBe("gang-name");
});

it("posts the model name and keeps the model in the trail", () => {
    render(<CloneForm {...model} />);
    const { data } = submitted("Clone model");
    expect(data.get("name")).toBe("Vex (Clone)");
    expect(screen.getByRole("link", { name: "Vex" }).getAttribute("href")).toBe(
        model.cancelUrl,
    );
    expect(
        screen.getByRole("link", { name: "player" }).getAttribute("href"),
    ).toBe("/n26/users/@player/");
    expect(
        screen.getByRole("navigation", { name: "Breadcrumb" }).textContent,
    ).toContain("Clone");
});

it("shows a refusal and a field error where the reader can correct them", () => {
    render(
        <CloneForm
            {...gang}
            errors={["This gang cannot be cloned."]}
            name={{
                ...gang.name,
                value: "",
                errors: ["This field is required."],
            }}
        />,
    );
    expect(screen.getByText("This gang cannot be cloned.")).toBeTruthy();
    expect(screen.getByText("This field is required.")).toBeTruthy();
    expect(
        screen.getByRole<HTMLInputElement>("textbox", { name: "Gang name *" })
            .value,
    ).toBe("");
});

it("keeps the submit control busy after the form is sent", () => {
    render(<CloneForm {...gang} />);
    const { form } = submitted("Clone gang");
    vi.stubGlobal(
        "fetch",
        vi.fn(() => new Promise(() => {})),
    );
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Clone gang" })
            .disabled,
    ).toBe(true);
});

it("saves a gang copy and opens its sheet once", async () => {
    const navigate = vi.fn();
    const save = vi.fn().mockResolvedValue(
        response({
            outcome: "saved",
            requestKey: "issued",
            nextUrl: "/n26/gangs/copy/",
        }),
    );
    vi.stubGlobal("fetch", save);
    render(<CloneForm {...gang} onNavigate={navigate} />);
    const { form } = submitted("Clone gang");
    fireEvent.change(screen.getByRole("textbox", { name: "Gang name *" }), {
        target: { value: "Crow" },
    });
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(location.pathname + location.search).toBe(gang.recoveryHref);
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/n26/gangs/copy/"),
    );
    expect(navigate).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledTimes(1);
    const [url, options] = save.mock.calls[0];
    expect(url).toBe(gang.commandHref);
    expect(options.headers.Accept).toBe("application/json");
    expect(Object.fromEntries(options.body)).toEqual({
        name: "Crow",
        request_key: "issued",
        csrfmiddlewaretoken: "csrf",
    });
});

it("accepts a revised price before opening the copied model", async () => {
    const navigate = vi.fn();
    const save = vi
        .fn()
        .mockResolvedValueOnce(
            response(
                {
                    outcome: "rejected",
                    requestKey: "issued",
                    nextKey: "revised",
                    recoveryHref: model.recoveryHref,
                    unavailable: false,
                    quote: { price: 230, available: 400, count: 2 },
                    errors: {
                        __all__: ["The price changed. Check the new figures."],
                    },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(
            response({
                outcome: "saved",
                requestKey: "revised",
                nextUrl: "/n26/fighters/crow/edit/",
            }),
        );
    vi.stubGlobal("fetch", save);
    render(<CloneForm {...model} onNavigate={navigate} />);
    const input = screen.getByRole<HTMLInputElement>("textbox", {
        name: "Model name *",
    });
    fireEvent.change(input, { target: { value: "Crow" } });
    expect(screen.getByText("285¢")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Clone model" }));
    expect(
        await screen.findByText("The price changed. Check the new figures."),
    ).toBeTruthy();
    expect(screen.getByText("Price of 2 models")).toBeTruthy();
    expect(screen.getByText("170¢")).toBeTruthy();
    expect(input.value).toBe("Crow");
    expect(screen.getByRole("textbox", { name: "Model name *" })).toBe(input);
    expect(navigate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Clone model" }));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/n26/fighters/crow/edit/"),
    );
    expect(save.mock.calls[1][0]).toBe(model.commandHref);
    expect(Object.fromEntries(save.mock.calls[1][1].body)).toEqual({
        name: "Crow",
        request_key: "revised",
        csrfmiddlewaretoken: "csrf",
    });
});

it("only releases a recovered model name after its own terminal refusal", async () => {
    const navigate = vi.fn();
    const save = vi
        .fn()
        .mockResolvedValueOnce(
            response({
                outcome: "saved",
                requestKey: "other",
                nextUrl: "/wrong/",
            }),
        )
        .mockResolvedValueOnce(
            response(
                {
                    outcome: "rejected",
                    requestKey: "issued",
                    errors: { name: ["Invalid."] },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(
            response(
                {
                    outcome: "rejected",
                    requestKey: "issued",
                    nextKey: "new",
                    recoveryHref: model.recoveryHref,
                    quote: { price: 125, available: 100, count: 1 },
                    unavailable: false,
                    errors: { name: ["Enter a model name."] },
                },
                422,
            ),
        );
    vi.stubGlobal("fetch", save);
    const first = render(<CloneForm {...model} onNavigate={navigate} />);
    fireEvent.change(screen.getByRole("textbox"), {
        target: { value: "Crow" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Clone model" }));
    await screen.findByRole("button", { name: "Retry save" });
    expect(screen.getByRole("textbox").matches(":disabled")).toBe(true);
    first.unmount();
    render(
        <CloneForm
            {...model}
            requestKey="fresh"
            quote={null}
            title="Other"
            onNavigate={navigate}
        />,
    );
    expect(screen.getByRole("heading", { name: "Clone Vex" })).toBeTruthy();
    expect(screen.getByText("115¢")).toBeTruthy();
    const field = screen.getByRole<HTMLInputElement>("textbox");
    expect(field.value).toBe("Crow");
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await screen.findByText(/could not be confirmed/);
    expect(field.matches(":disabled")).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await screen.findByText("Enter a model name.");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(field.matches(":disabled")).toBe(false);
    expect(screen.getByText("Short by")).toBeTruthy();
    expect(screen.getByText("25¢")).toBeTruthy();
    expect(navigate).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(model.recoveryKey)).toBeNull();
    for (const [, options] of save.mock.calls)
        expect(options.body.get("request_key")).toBe("issued");
});

it("only retries the original save if the source has since been removed", async () => {
    const navigate = vi.fn();
    const save = vi
        .fn()
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValueOnce(
            response({
                outcome: "saved",
                requestKey: "issued",
                nextUrl: "/n26/fighters/crow/edit/",
            }),
        );
    vi.stubGlobal("fetch", save);
    const first = render(<CloneForm {...model} onNavigate={navigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Clone model" }));
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    render(
        <CloneForm
            {...model}
            requestKey=""
            unavailable={true}
            quote={null}
            onNavigate={navigate}
        />,
    );
    const field = screen.getByRole<HTMLInputElement>("textbox");
    expect(field.value).toBe("Vex (Clone)");
    expect(field.matches(":disabled")).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/n26/fighters/crow/edit/"),
    );
    expect(sessionStorage.getItem(model.recoveryKey)).toBeNull();
});

it("keeps a removed source read-only without a saved command", () => {
    render(<CloneForm {...model} unavailable requestKey="" />);
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(model.gangsUrl);
});

it("does not navigate away or start a second copy on an untrusted destination", async () => {
    const navigate = vi.fn();
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            response({
                outcome: "saved",
                requestKey: "issued",
                nextUrl: "//other.test/gang/",
            }),
        ),
    );
    render(<CloneForm {...gang} onNavigate={navigate} />);
    fireEvent.click(screen.getByRole("button", { name: "Clone gang" }));
    await screen.findByRole("button", { name: "Retry save" });
    expect(navigate).not.toHaveBeenCalled();
    expect(screen.getByRole("textbox").matches(":disabled")).toBe(true);
});

it("keeps a rejected draft across session renewal and uses the new form key", async () => {
    const navigate = vi.fn();
    const save = vi
        .fn()
        .mockResolvedValueOnce(response({}, 401))
        .mockResolvedValueOnce(
            response({
                outcome: "saved",
                requestKey: "new",
                nextUrl: "/n26/fighters/raven/edit/",
            }),
        );
    vi.stubGlobal("fetch", save);
    const first = render(<CloneForm {...model} onNavigate={navigate} />);
    fireEvent.change(screen.getByRole("textbox"), {
        target: { value: "Raven" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Clone model" }));
    await screen.findByText(/Sign in again/);
    fireEvent.click(screen.getByRole("button", { name: "Reload form" }));
    expect(navigate).toHaveBeenCalledWith(model.action);
    first.unmount();
    render(
        <CloneForm
            {...model}
            requestKey="new"
            csrfToken="renewed"
            onNavigate={navigate}
        />,
    );
    expect(screen.getByRole<HTMLInputElement>("textbox").value).toBe("Raven");
    fireEvent.click(screen.getByRole("button", { name: "Clone model" }));
    await waitFor(() =>
        expect(navigate).toHaveBeenCalledWith("/n26/fighters/raven/edit/"),
    );
    expect(Object.fromEntries(save.mock.calls[1][1].body)).toEqual({
        name: "Raven",
        request_key: "new",
        csrfmiddlewaretoken: "renewed",
    });
});
