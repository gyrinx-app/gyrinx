import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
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
            checked: false,
            icon,
        },
        {
            value: "outcasts",
            label: "Underhive Outcasts",
            description: "",
            checked: true,
            icon: null,
        },
    ],
    startingCredits: {
        ...fields,
        label: "Starting credits",
        description: "Leave blank to spend as much as you like.",
        value: "",
    },
    colour: {
        ...fields,
        label: "Colour",
        description: "Shown next to the gang's name wherever it is listed.",
        value: "",
    },
};

function submitted(label = "Create gang") {
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: label,
    }).form!;
    return { form, data: new FormData(form) };
}

it("posts the chosen type, a deliberate zero and no colour", () => {
    render(<CreateGang {...props} />);
    fireEvent.click(screen.getByText("Founding budget 1,000¢"));
    fireEvent.change(
        screen.getByRole("spinbutton", { name: "Starting credits" }),
        {
            target: { value: "0" },
        },
    );
    const { form, data } = submitted();
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(props.action);
    expect(data.get("gang_type")).toBe("goliath");
    expect(data.get("starting_credits")).toBe("0");
    expect(data.get("colour")).toBe("");
    expect(data.get("name")).toBe("Rust in Peace");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(screen.queryByRole("link", { name: "Cancel" })).toBeNull();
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
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Create gang" })
            .disabled,
    ).toBe(true);
});
