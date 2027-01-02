import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import cotton from "../generated/cotton.json";
import {
    Button,
    BusyControlScope,
    Callout,
    CheckboxCard,
    DividedList,
    DividedListItem,
    Field,
    FormActions,
    Input,
    Link,
    NativeSelect,
    RadioCards,
    Switch,
    Table,
} from "./index";

it("keeps a text link's label while its shared busy scope supplies the spinner", () => {
    const view = render(
        <BusyControlScope value={null}>
            <Link href="/cycles/">Cycle dates</Link>
        </BusyControlScope>,
    );
    const link = screen.getByRole("link", { name: "Cycle dates" });
    const id = link.getAttribute("data-busy-id");
    view.rerender(
        <BusyControlScope value={id}>
            <Link href="/cycles/">Cycle dates</Link>
        </BusyControlScope>,
    );
    expect(link.getAttribute("data-busy")).toBe("on");
    expect(link.getAttribute("aria-busy")).toBe("true");
    expect(link.textContent).toBe("Cycle dates");
    view.rerender(
        <BusyControlScope value={null}>
            <Link href="/cycles/">Cycle dates</Link>
        </BusyControlScope>,
    );
    expect(link.getAttribute("data-busy")).toBeNull();
});

it("keeps compact table headers native and uses the Cotton recipe", () => {
    render(
        <Table density="compact">
            <thead>
                <tr>
                    <th scope="col">Counter</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <th scope="row">Reputation</th>
                </tr>
            </tbody>
        </Table>,
    );
    const table = screen.getByRole("table");
    expect(table.className).toContain(cotton.tableCompact[1]);
    expect(table.parentElement?.className).toBe(cotton.tableCompact[0]);
    expect(screen.getByRole("columnheader", { name: "Counter" })).toBeTruthy();
    expect(screen.getByRole("rowheader", { name: "Reputation" })).toBeTruthy();
});

it("keeps row hover optional through the Cotton table recipe", () => {
    const view = render(
        <Table hover={false}>
            <tbody>
                <tr>
                    <td>Cycle 1</td>
                </tr>
            </tbody>
        </Table>,
    );
    expect(screen.getByRole("table").className).toContain(
        cotton.tableStatic[1],
    );
    expect(screen.getByRole("table").className).not.toContain("tr:hover");
    view.rerender(
        <Table>
            <tbody>
                <tr>
                    <td>Cycle 1</td>
                </tr>
            </tbody>
        </Table>,
    );
    expect(screen.getByRole("table").className).toContain("tr:hover");
});

describe("radio cards", () => {
    it("associates styled errors with the group and clears their attributes", () => {
        const view = render(
            <RadioCards legend="Roll" errors={["Choose how to roll."]}>
                <input type="radio" aria-label="Roll in Gyrinx" />
            </RadioCards>,
        );
        const group = screen.getByRole("group", { name: "Roll" });
        const error = screen.getByText("Choose how to roll.");
        expect(group.getAttribute("aria-invalid")).toBe("true");
        expect(group.getAttribute("aria-describedby")).toBe(
            error.parentElement!.id,
        );
        expect(error.className).toBe(cotton.field.error);
        view.rerender(
            <RadioCards legend="Roll">
                <input type="radio" aria-label="Roll in Gyrinx" />
            </RadioCards>,
        );
        expect(group.getAttribute("aria-invalid")).toBeNull();
        expect(group.getAttribute("aria-describedby")).toBeNull();
        expect(screen.queryByText("Choose how to roll.")).toBeNull();
    });
});

function setupCard(initialChecked = false, disabled = false) {
    const changed = vi.fn();
    const nestedClicked = vi.fn();
    function Example() {
        const [checked, setChecked] = useState(initialChecked);
        return (
            <CheckboxCard
                checked={checked}
                onCheckedChange={(value) => {
                    changed(value);
                    setChecked(value);
                }}
                label="Mara"
                description="Leader"
                meta={<span>240¢</span>}
                disabled={disabled}
            >
                <Field label="Model card" htmlFor="model-card">
                    <NativeSelect name="model_card" defaultValue="ranged">
                        <option value="ranged">Long range</option>
                        <option value="close">Close quarters</option>
                    </NativeSelect>
                </Field>
                <Button onClick={nestedClicked}>View card</Button>
            </CheckboxCard>
        );
    }
    const user = userEvent.setup();
    const view = render(<Example />);
    return {
        user,
        changed,
        nestedClicked,
        ...view,
        checkbox: screen.getByRole("checkbox", {
            name: "Mara",
        }) as HTMLInputElement,
    };
}

describe("checkbox card", () => {
    it("keeps notices and errors inside the card and readable when unselected", () => {
        const { container } = render(
            <CheckboxCard
                checked={false}
                onCheckedChange={() => {}}
                label="Mara"
                description="Leader"
                checkboxDescribedBy="recovery-note"
                notice={<Callout id="recovery-note">In recovery.</Callout>}
                errors={<p role="alert">Select the model again.</p>}
            >
                <input aria-label="Nested value" />
            </CheckboxCard>,
        );
        const note = screen.getByRole("note");
        const error = screen.getByRole("alert");
        expect(note.parentElement).toBe(container.firstElementChild);
        expect(error.parentElement).toBe(container.firstElementChild);
        expect(note.closest("[inert]")).toBeNull();
        expect(error.closest("[inert]")).toBeNull();
        expect(note.className).toContain(cotton.callout.root);
        expect(
            screen.getByRole("checkbox").getAttribute("aria-describedby"),
        ).toContain("recovery-note");
        expect(
            screen.getByLabelText("Nested value").closest("[inert]"),
        ).not.toBeNull();
    });

    it("uses the label as its name and the description separately", () => {
        const { checkbox } = setupCard();
        expect(checkbox.checked).toBe(false);
        expect(
            document.getElementById(checkbox.getAttribute("aria-labelledby")!)
                ?.textContent,
        ).toBe("Mara");
        expect(
            document.getElementById(checkbox.getAttribute("aria-describedby")!)
                ?.textContent,
        ).toBe("Leader");
        expect(checkbox.closest("label")?.textContent).toContain("240¢");
    });

    it("changes selection from the header but not nested controls or blank card space", async () => {
        const { user, checkbox, changed, nestedClicked, container } =
            setupCard();
        const root = container.firstElementChild!;
        expect(root.className).toContain(
            cotton.checkboxCard.selection.unchecked,
        );
        await user.click(screen.getByText("Mara"));
        expect(checkbox.checked).toBe(true);
        expect(changed).toHaveBeenCalledExactlyOnceWith(true);
        expect(root.className).toContain(cotton.checkboxCard.selection.checked);

        await user.selectOptions(screen.getByRole("combobox"), "close");
        await user.click(screen.getByRole("button", { name: "View card" }));
        await user.click(root);
        expect(nestedClicked).toHaveBeenCalledOnce();
        expect(changed).toHaveBeenCalledTimes(1);
        expect(checkbox.checked).toBe(true);
    });

    it("makes nested controls inert and dimmed without clearing their values", async () => {
        const { user, checkbox, container } = setupCard(true);
        const select = screen.getByRole("combobox") as HTMLSelectElement;
        const body = select.closest(
            `.${cotton.checkboxCard.body.split(" ")[0]}`,
        )!;
        expect(body.hasAttribute("inert")).toBe(false);
        await user.selectOptions(select, "close");
        await user.click(checkbox);
        expect(checkbox.checked).toBe(false);
        expect(body.hasAttribute("inert")).toBe(true);
        expect(body.className).toContain(cotton.checkboxCard.nested.unchecked);
        expect(select.value).toBe("close");
        expect(select.disabled).toBe(false);
        expect(container.querySelectorAll("select")).toHaveLength(1);
        await user.click(checkbox);
        expect(body.hasAttribute("inert")).toBe(false);
        expect(select.value).toBe("close");
    });

    it("supports keyboard selection and gives a disabled card no editable body", async () => {
        const user = userEvent.setup();
        const changed = vi.fn();
        const { rerender } = render(
            <CheckboxCard
                checked={false}
                onCheckedChange={changed}
                label="Nell"
            >
                <input aria-label="Nested value" />
            </CheckboxCard>,
        );
        const checkbox = screen.getByRole("checkbox", { name: "Nell" });
        await user.tab();
        expect(document.activeElement).toBe(checkbox);
        await user.keyboard(" ");
        expect(changed).toHaveBeenCalledExactlyOnceWith(true);
        rerender(
            <CheckboxCard
                checked
                disabled
                onCheckedChange={changed}
                label="Nell"
            >
                <input aria-label="Nested value" />
            </CheckboxCard>,
        );
        expect((checkbox as HTMLInputElement).disabled).toBe(true);
        expect(
            screen.getByLabelText("Nested value").closest("[inert]"),
        ).not.toBeNull();
        await user.click(screen.getByText("Nell"));
        expect(changed).toHaveBeenCalledTimes(1);
    });

    it("posts its name and value with the form only while ticked and enabled", async () => {
        const user = userEvent.setup();
        function Example({ disabled = false }: { disabled?: boolean }) {
            const [checked, setChecked] = useState(true);
            return (
                <form>
                    <CheckboxCard
                        checked={checked}
                        onCheckedChange={setChecked}
                        disabled={disabled}
                        label="Mara"
                        name="fighters"
                        value="01MARA"
                    />
                </form>
            );
        }
        const { container, rerender } = render(<Example />);
        const form = container.querySelector("form")!;
        const checkbox = screen.getByRole<HTMLInputElement>("checkbox", {
            name: "Mara",
        });
        expect(checkbox.name).toBe("fighters");
        expect(new FormData(form).getAll("fighters")).toEqual(["01MARA"]);
        await user.click(checkbox);
        expect(new FormData(form).getAll("fighters")).toEqual([]);
        await user.click(checkbox);
        rerender(<Example disabled />);
        expect(new FormData(form).getAll("fighters")).toEqual([]);
    });

    it("supports an explicit checkbox name without rendering labels as HTML", () => {
        const label = '<img src=x onerror="alert(1)">';
        const { container } = render(
            <CheckboxCard
                checked={false}
                onCheckedChange={() => {}}
                label={label}
                checkboxLabel="Select Mara for the crew"
            />,
        );
        expect(
            screen.getByRole("checkbox", { name: "Select Mara for the crew" }),
        ).toBeTruthy();
        expect(screen.getByText(label)).toBeTruthy();
        expect(container.querySelector("img")).toBeNull();
        expect(container.querySelector("[inert]")).toBeNull();
    });
});

describe("form controls", () => {
    it("associates labels and errors while preserving an existing description", () => {
        const { rerender } = render(
            <Field label="Crew role" htmlFor="role" errors={["Select a role."]}>
                <p id="role-help">Choose where this model starts.</p>
                <NativeSelect
                    aria-describedby="role-help"
                    defaultValue="starting"
                >
                    <option value="starting">Starting crew</option>
                </NativeSelect>
            </Field>,
        );
        const select = screen.getByRole("combobox", { name: "Crew role" });
        expect(select.id).toBe("role");
        expect(select.getAttribute("aria-invalid")).toBe("true");
        const descriptions = select
            .getAttribute("aria-describedby")!
            .split(" ");
        expect(descriptions[0]).toBe("role-help");
        expect(document.getElementById(descriptions[1])?.textContent).toBe(
            "Select a role.",
        );
        expect(screen.getByText("Select a role.").className).toBe(
            cotton.field.error,
        );
        rerender(
            <Field label="Crew role" htmlFor="role">
                <p id="role-help">Choose where this model starts.</p>
                <NativeSelect
                    aria-describedby="role-help"
                    defaultValue="starting"
                >
                    <option value="starting">Starting crew</option>
                </NativeSelect>
            </Field>,
        );
        const currentSelect = screen.getByRole("combobox", {
            name: "Crew role",
        });
        expect(currentSelect).toBe(select);
        expect(currentSelect.getAttribute("aria-invalid")).toBeNull();
        expect(currentSelect.getAttribute("aria-describedby")).toBe(
            "role-help",
        );
        expect(document.getElementById(descriptions[1])).toBeNull();
    });

    it.each(["default", "lg"] as const)(
        "keeps %s native select values, events, disabled state and the Cotton chevron",
        async (controlSize) => {
            const changed = vi.fn();
            const user = userEvent.setup();
            const { container } = render(
                <form>
                    <NativeSelect
                        name="role"
                        controlSize={controlSize}
                        aria-label="Crew role"
                        defaultValue="starting"
                        onChange={changed}
                        required
                        className="test-select"
                    >
                        <option value="starting">Starting crew</option>
                        <option value="reserve">Reinforcements</option>
                    </NativeSelect>
                    <NativeSelect
                        name="ignored"
                        aria-label="Unavailable card"
                        disabled
                    >
                        <option value="full">Full equipment</option>
                    </NativeSelect>
                </form>,
            );
            const select = screen.getByRole("combobox", {
                name: "Crew role",
            }) as HTMLSelectElement;
            await user.selectOptions(select, "reserve");
            expect(changed).toHaveBeenCalledOnce();
            const values = new FormData(container.querySelector("form")!);
            expect(values.get("role")).toBe("reserve");
            expect(values.has("ignored")).toBe(false);
            expect(select.required).toBe(true);
            const recipe =
                controlSize === "lg"
                    ? cotton.nativeSelectLarge
                    : cotton.nativeSelect;
            expect(select.className).toContain(recipe.className);
            expect(select.hasAttribute("controlSize")).toBe(false);
            expect(select.classList.contains("test-select")).toBe(true);
            expect(select.style.backgroundImage).toContain(
                "data:image/svg+xml",
            );
            const expectedStyle = document.createElement("select").style;
            expectedStyle.backgroundSize = recipe.style.backgroundSize;
            expect(select.style.backgroundSize).toBe(
                expectedStyle.backgroundSize,
            );
        },
    );

    it.each(["default", "lg"] as const)(
        "associates a %s Cotton text input with trailing help and errors",
        (controlSize) => {
            render(
                <Field
                    label="Name"
                    htmlFor="name"
                    description="Leave blank to use the generated name."
                    errors={["Use a shorter name."]}
                >
                    <Input
                        id="name"
                        name="name"
                        defaultValue="Berserker"
                        controlSize={controlSize}
                    />
                </Field>,
            );

            const input = screen.getByRole("textbox", {
                name: "Name",
            }) as HTMLInputElement;
            expect(input.value).toBe("Berserker");
            expect(input.className).toContain(
                (controlSize === "lg" ? cotton.inputLarge : cotton.input)
                    .control,
            );
            expect(input.hasAttribute("controlSize")).toBe(false);
            const descriptions = input
                .getAttribute("aria-describedby")!
                .split(" ");
            expect(document.getElementById(descriptions[0])?.textContent).toBe(
                "Leave blank to use the generated name.",
            );
            expect(document.getElementById(descriptions[1])?.textContent).toBe(
                "Use a shorter name.",
            );
        },
    );

    it("submits the Cotton switch only while it is on", async () => {
        const user = userEvent.setup();

        function Example() {
            const [checked, setChecked] = useState(false);
            return (
                <form>
                    <Field
                        label="Make reusable"
                        htmlFor="reusable"
                        description="Use a generic name."
                        variant="toggle"
                    >
                        <Switch
                            id="reusable"
                            name="make_reusable"
                            checked={checked}
                            onCheckedChange={setChecked}
                            label="Make reusable"
                        />
                    </Field>
                </form>
            );
        }

        const { container } = render(<Example />);
        const control = screen.getByRole("switch", {
            name: "Make reusable",
        });
        const form = container.querySelector("form")!;
        expect(control.className).toContain(cotton.switch.trackUnchecked);
        expect(new FormData(form).has("make_reusable")).toBe(false);
        await user.click(screen.getByText("Make reusable"));
        expect(control.getAttribute("aria-checked")).toBe("true");
        expect(control.className).toContain(cotton.switch.trackChecked);
        expect(new FormData(form).get("make_reusable")).toBe("on");
        await user.keyboard(" ");
        expect(new FormData(form).has("make_reusable")).toBe(false);
    });
});

describe("form actions", () => {
    it("puts Cancel before the main submit and uses that submit for Enter", async () => {
        const user = userEvent.setup();
        const submitted = vi.fn();
        render(
            <form
                onSubmit={(event) => {
                    event.preventDefault();
                    submitted((event.nativeEvent as SubmitEvent).submitter);
                }}
            >
                <input aria-label="Name" />
                <FormActions cancelUrl="/gang/" submitLabel="Save changes" />
            </form>,
        );
        const cancel = screen.getByRole("link", { name: "Cancel" });
        const save = screen.getByRole("button", { name: "Save changes" });
        expect(cancel.getAttribute("href")).toBe("/gang/");
        expect(cancel.className.trim()).toBe(
            `${cotton.buttons.link.plain.ghost} ${cotton.buttons.sizes.md}`,
        );
        expect(save.className.trim()).toBe(
            `${cotton.buttons.button.plain.success} ${cotton.buttons.sizes.md}`,
        );
        await user.type(screen.getByRole("textbox"), "Rook{Enter}");
        expect(submitted).toHaveBeenCalledExactlyOnceWith(save);
        await user.tab();
        expect(document.activeElement).toBe(cancel);
        await user.tab();
        expect(document.activeElement).toBe(save);
    });

    it("keeps the submit in place while saving and enables it for a retry", () => {
        const props = { cancelUrl: "/campaign/", submitLabel: "Save" };
        const view = render(<FormActions {...props} pending />);
        const save = screen.getByRole("button", { name: "Save" });
        expect(save.hasAttribute("disabled")).toBe(true);
        expect(save.getAttribute("aria-busy")).toBe("true");
        view.rerender(<FormActions {...props} issueCount={1} />);
        expect(screen.getByRole("button", { name: "Save" })).toBe(save);
        expect(save.hasAttribute("disabled")).toBe(false);
        expect(save.getAttribute("aria-busy")).toBeNull();
        expect(
            screen.getByText("Please fix 1 issue in the form."),
        ).toBeTruthy();
    });

    it("omits Cancel when the form has no return destination", () => {
        render(<FormActions submitLabel="Create gang" />);
        expect(screen.queryByRole("link")).toBeNull();
        expect(
            screen
                .getByRole("button", { name: "Create gang" })
                .getAttribute("type"),
        ).toBe("submit");
    });

    it("keeps custom controls in the same action group", () => {
        const { container } = render(
            <FormActions className="test-actions">
                <Button type="submit" name="action" value="draft">
                    Save as draft
                </Button>
            </FormActions>,
        );
        expect(container.firstElementChild?.className).toBe(
            `${cotton.formActions} test-actions`,
        );
        const draft = screen.getByRole("button", { name: "Save as draft" });
        expect(draft.getAttribute("name")).toBe("action");
        expect(draft.getAttribute("value")).toBe("draft");
        expect(screen.getAllByRole("button")).toHaveLength(1);
    });

    it("uses Cancel, success submit and a kept label as the defaults", () => {
        render(<FormActions cancelUrl="/gang/" submitLabel="Save" />);
        expect(screen.getByRole("link", { name: "Cancel" })).toBeTruthy();
        const save = screen.getByRole("button", { name: "Save" });
        expect(save.className.trim()).toBe(
            `${cotton.buttons.button.plain.success} ${cotton.buttons.sizes.md}`,
        );
        expect(save.hasAttribute("disabled")).toBe(false);
    });

    it("replaces the Cancel label on a link or a dismiss button", async () => {
        const user = userEvent.setup();
        const dismissed = vi.fn();
        const view = render(
            <FormActions
                cancelUrl="/gang/"
                cancelLabel="Back"
                submitLabel="Save"
            />,
        );
        expect(screen.getByRole("link", { name: "Back" })).toBeTruthy();
        view.rerender(
            <FormActions
                onCancel={dismissed}
                cancelLabel="Back"
                submitLabel="Save"
            />,
        );
        const cancel = screen.getByRole("button", { name: "Back" });
        expect(cancel.getAttribute("type")).toBe("button");
        expect(cancel.className.trim()).toBe(
            `${cotton.buttons.button.plain.ghost} ${cotton.buttons.sizes.md}`,
        );
        await user.click(cancel);
        expect(dismissed).toHaveBeenCalledTimes(1);
    });

    it("places one secondary action between Cancel and submit", () => {
        const { container } = render(
            <FormActions
                cancelUrl="/gang/"
                submitLabel="Save"
                secondary={<Button type="button">Remove override</Button>}
            />,
        );
        expect(
            [...container.querySelectorAll("a,button")].map(
                (control) => control.textContent,
            ),
        ).toEqual(["Cancel", "Remove override", "Save"]);
    });

    it("uses submitVariant and submitDisabled without marking the submit busy", () => {
        render(
            <FormActions
                submitLabel="Delete gang"
                submitVariant="danger"
                submitDisabled
            />,
        );
        const submit = screen.getByRole("button", { name: "Delete gang" });
        expect(submit.className.trim()).toBe(
            `${cotton.buttons.button.plain.danger} ${cotton.buttons.sizes.md}`,
        );
        expect(submit.hasAttribute("disabled")).toBe(true);
        expect(submit.getAttribute("aria-busy")).toBeNull();
    });

    it("keeps the submit busy and can replace its label while pending", () => {
        const view = render(
            <FormActions
                onCancel={() => {}}
                submitLabel="Save"
                pendingLabel="Saving…"
                pending
            />,
        );
        const save = screen.getByRole("button", { name: "Saving…" });
        expect(save.hasAttribute("disabled")).toBe(true);
        expect(save.getAttribute("aria-busy")).toBe("true");
        expect(
            screen
                .getByRole("button", { name: "Cancel" })
                .hasAttribute("disabled"),
        ).toBe(true);
        view.rerender(
            <FormActions onCancel={() => {}} submitLabel="Save" pending />,
        );
        expect(screen.getByRole("button", { name: "Save" })).toBe(save);
        expect(save.getAttribute("aria-busy")).toBe("true");
    });

    it("rejects combining cancelUrl with onCancel", () => {
        const invalid = (
            // @ts-expect-error cancelUrl and onCancel cannot be used together
            <FormActions
                submitLabel="Save"
                cancelUrl="/gang/"
                onCancel={() => {}}
            />
        );
        expect(invalid).toBeTruthy();
    });
});

it.each(["default", "sm", "lg"] as const)(
    "uses the Cotton %s multiple-select recipe and preserves selected values",
    async (controlSize) => {
        const changed = vi.fn();
        const user = userEvent.setup();
        render(
            <form>
                <NativeSelect
                    aria-label="Locations"
                    name="locations"
                    multiple
                    controlSize={controlSize}
                    defaultValue={["arm"]}
                    onChange={changed}
                >
                    <option value="arm">Arm</option>
                    <option value="leg">Leg</option>
                </NativeSelect>
            </form>,
        );
        const select = screen.getByRole("listbox", {
            name: "Locations",
        }) as HTMLSelectElement;
        await user.selectOptions(select, ["arm", "leg"]);
        const variants = {
            default: cotton.nativeSelectMultiple,
            sm: cotton.nativeSelectMultipleSmall,
            lg: cotton.nativeSelectMultipleLarge,
        };
        expect(select.className).toContain(variants[controlSize].className);
        expect(select.classList.contains("n26-select-multiple")).toBe(true);
        expect(select.classList.contains("appearance-none")).toBe(false);
        expect(select.style.backgroundImage).toBe("");
        expect(new FormData(select.form!).getAll("locations")).toEqual([
            "arm",
            "leg",
        ]);
        expect(changed).toHaveBeenCalled();
    },
);

describe("divided list", () => {
    it("draws a rule between rows and keeps the first and last padding with the section", () => {
        const { container } = render(
            <DividedList aria-label="Campaign counters">
                <DividedListItem>Reputation</DividedListItem>
                <DividedListItem>Meat</DividedListItem>
            </DividedList>,
        );
        const list = screen.getByRole("list", { name: "Campaign counters" });
        expect(list.tagName).toBe("UL");
        expect(list.getAttribute("role")).toBe("list");
        expect(list.className).toBe("divide-y divide-box-border");
        const items = screen.getAllByRole("listitem");
        expect(items).toHaveLength(2);
        expect(items[0].className).toBe("py-3 first:pt-0 last:pb-0");
        expect(container.querySelectorAll("li")).toHaveLength(2);
    });

    it("keeps list semantics and busy state when the caller chooses the element", () => {
        render(
            <DividedList as="ol" aria-busy="true" aria-label="Rank history">
                <DividedListItem>Promotion</DividedListItem>
            </DividedList>,
        );
        const list = screen.getByRole("list", { name: "Rank history" });
        expect(list.tagName).toBe("OL");
        expect(list.getAttribute("role")).toBe("list");
        expect(list.getAttribute("aria-busy")).toBe("true");
        expect(screen.getByRole("listitem").textContent).toBe("Promotion");
    });

    it("leaves a div list neutral and keeps a caller role", () => {
        const { rerender } = render(
            <DividedList as="div" aria-label="Neutral rows">
                <DividedListItem as="div">One</DividedListItem>
            </DividedList>,
        );
        expect(
            screen.getByLabelText("Neutral rows").getAttribute("role"),
        ).toBeNull();
        rerender(
            <DividedList role="presentation" aria-label="Plain rows">
                <DividedListItem>One</DividedListItem>
            </DividedList>,
        );
        expect(screen.getByLabelText("Plain rows").getAttribute("role")).toBe(
            "presentation",
        );
    });
});
