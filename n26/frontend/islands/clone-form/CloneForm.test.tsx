import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { CloneForm, type CloneFormProps } from "./CloneForm";

const gang: CloneFormProps = {
    title: "Clone The Ashen Choir",
    lead: "The new gang will have the same models, equipment and current credits.",
    action: "/n26/gangs/gang/clone/",
    csrfToken: "csrf",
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
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Clone gang" })
            .disabled,
    ).toBe(true);
});
