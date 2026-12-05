import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { RichTextField } from "./RichTextField";

const notes = {
    id: "notes",
    name: "notes",
    initialValue: "<p>Stored notes</p>",
    label: "Notes",
    config: {},
};

afterEach(() => vi.unstubAllGlobals());

it("previews and serialises live content without replacing the editor", () => {
    const live = "<p>Unsaved formatting</p>";
    const editor = {
        getBody: () => document.body,
        getContent: () => live,
        on: vi.fn(),
        remove: vi.fn(),
    };
    const init = vi.fn(({ setup }) => {
        setup(editor);
        return Promise.resolve([editor]);
    });
    vi.stubGlobal("tinymce", { init });
    const renderForm = (errors: string[]) => (
        <form onSubmit={(event) => event.preventDefault()}>
            <RichTextField {...notes} errors={errors} />
        </form>
    );
    const view = render(renderForm([]));
    const textarea = screen.getByLabelText<HTMLTextAreaElement>("Notes");
    const form = textarea.form!;
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    const preview = screen.getByTitle("Notes preview");
    expect(preview.getAttribute("sandbox")).toBe("");
    expect(preview.getAttribute("srcdoc")).toContain(live);

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    view.rerender(renderForm(["You cannot save these notes."]));
    expect(init).toHaveBeenCalledTimes(1);
    expect(editor.remove).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Notes")).toBe(textarea);

    const formData = new FormData(form);
    const event = new Event("formdata");
    Object.defineProperty(event, "formData", { value: formData });
    form.dispatchEvent(event);
    expect(formData.get("notes")).toBe(live);
    fireEvent.submit(form);
    expect(textarea.value).toBe(live);
});

it("uses the submitted textarea when TinyMCE is unavailable", () => {
    render(
        <form>
            <RichTextField {...notes} />
        </form>,
    );
    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Notes",
    });
    fireEvent.change(textarea, { target: { value: "<p>Fallback draft</p>" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(screen.getByTitle("Notes preview").getAttribute("srcdoc")).toContain(
        "<p>Fallback draft</p>",
    );
    expect(new FormData(textarea.form!).get("notes")).toBe(
        "<p>Fallback draft</p>",
    );
});
