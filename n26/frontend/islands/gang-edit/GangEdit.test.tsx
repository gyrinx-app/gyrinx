import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { GangEdit, type GangEditProps } from "./GangEdit";

function response(data: Record<string, unknown>, status = 200) {
    return new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

const action = "/n26/gangs/one/edit/";
const props: GangEditProps = {
    tab: "notes",
    action,
    readUrl: action + "?tab=notes",
    csrfToken: "csrf",
    revisions: { notes: "1", lore: "2", picture: "3" },
    notes: {
        name: "notes",
        id: "id_notes",
        label: "Notes",
        initialValue: "Earlier notes",
        config: {},
    },
    lore: {
        name: "lore",
        id: "id_lore",
        label: "Lore",
        initialValue: "Earlier lore",
        config: {},
    },
    picture: {
        id: "gang-image",
        imageUrl: "",
        alt: "Gang picture",
        ratio: "16:9",
        maxPx: 1600,
    },
};

afterEach(() => vi.unstubAllGlobals());

it("checks a lost Notes response without posting again or replacing either live draft", async () => {
    let loseReply: (reason: Error) => void;
    const fetch = vi
        .fn()
        .mockImplementationOnce(
            () =>
                new Promise((_resolve, reject) => {
                    loseReply = reject;
                }),
        )
        .mockResolvedValueOnce(
            response({
                notes: "New notes",
                lore: "Earlier lore",
                imageUrl: "",
                revisions: { ...props.revisions, notes: "2" },
            }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...props} />);
    const notes = screen.getByRole("textbox", {
        name: "Notes",
    }) as HTMLTextAreaElement;
    const lore = screen.getByRole("textbox", {
        name: "Lore",
    }) as HTMLTextAreaElement;
    fireEvent.change(notes, { target: { value: "New notes" } });
    fireEvent.change(lore, { target: { value: "Unsaved lore" } });
    const save = screen.getByRole("button", {
        name: "Save notes",
    }) as HTMLButtonElement;
    fireEvent.click(save);

    expect(save.disabled).toBe(true);
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("notes")).toBe("New notes");
    expect(body.get("revision")).toBe("1");
    expect(body.has("lore")).toBe(false);
    fireEvent.change(notes, { target: { value: "Later notes draft" } });
    loseReply!(new Error("lost response"));
    const check = await screen.findByRole("button", {
        name: "Check saved notes",
    });
    fireEvent.click(check);
    await screen.findByText("Notes saved.");

    expect(fetch.mock.calls.map(([address]) => address)).toEqual([
        action,
        props.readUrl,
    ]);
    expect(fetch.mock.calls[1][1].method).toBeUndefined();
    expect(notes.value).toBe("Later notes draft");
    expect(lore.value).toBe("Unsaved lore");
    await waitFor(() =>
        expect(screen.getByRole("button", { name: "Save notes" })).toBeTruthy(),
    );
});

it("keeps both drafts and uses the fresh Notes revision only on an explicit new save", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            response(
                {
                    errors: {
                        __all__: [
                            "Notes changed. Review your draft before saving again.",
                        ],
                    },
                    revision: "2",
                    notes: "Newer saved notes",
                },
                409,
            ),
        )
        .mockResolvedValueOnce(
            response({ message: "Notes saved.", revision: "3" }),
        )
        .mockResolvedValueOnce(
            response({ message: "Lore saved.", revision: "3" }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...props} />);
    const notes = screen.getByRole("textbox", {
        name: "Notes",
    }) as HTMLTextAreaElement;
    const lore = screen.getByRole("textbox", {
        name: "Lore",
    }) as HTMLTextAreaElement;
    fireEvent.change(notes, { target: { value: "Draft notes" } });
    fireEvent.change(lore, { target: { value: "Draft lore" } });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));

    await screen.findByText(
        "Notes changed. Review your draft before saving again.",
    );
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(notes.value).toBe("Draft notes");
    expect(lore.value).toBe("Draft lore");

    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await screen.findByText("Notes saved.");
    fireEvent.click(screen.getByRole("button", { name: "Save lore" }));
    await screen.findByText("Lore saved.");
    expect(
        fetch.mock.calls.map(([, init]) => [
            init.body.get("act"),
            init.body.get("revision"),
        ]),
    ).toEqual([
        ["notes", "1"],
        ["notes", "2"],
        ["lore", "2"],
    ]);
});
