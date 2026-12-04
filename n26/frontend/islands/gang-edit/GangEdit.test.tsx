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
    recoveryKey: "gang-edit:7:one",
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

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
});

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

it("restores both drafts after leaving during a save and checks the original submission", async () => {
    const fetch = vi
        .fn()
        .mockImplementationOnce(() => new Promise(() => {}))
        .mockResolvedValueOnce(
            response({
                notes: "Submitted notes",
                lore: "Earlier lore",
                imageUrl: "",
                revisions: { ...props.revisions, notes: "8" },
            }),
        )
        .mockResolvedValueOnce(
            response({
                message: "Notes saved.",
                notes: "Latest notes",
                revision: "9",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const page = render(
        <>
            <a href={action}>General</a>
            <GangEdit {...props} />
        </>,
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Notes" }), {
        target: { value: "Submitted notes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Notes" }), {
        target: { value: "Latest notes" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Lore" }), {
        target: { value: "Unsaved lore" },
    });

    expect(
        JSON.parse(sessionStorage.getItem(props.recoveryKey + ":notes")!),
    ).toEqual({
        value: "Latest notes",
        revision: "1",
        submitted: { value: "Submitted notes", revision: "1" },
    });
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(false);
    expect(fireEvent.click(screen.getByRole("link", { name: "General" }))).toBe(
        false,
    );
    expect(confirm).toHaveBeenCalledOnce();
    page.unmount();

    render(<GangEdit {...props} csrfToken="fresh" />);
    const notes = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Notes",
    });
    const lore = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Lore",
    });
    expect(notes.value).toBe("Latest notes");
    expect(lore.value).toBe("Unsaved lore");
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(
        screen.getByRole<HTMLAnchorElement>("link", { name: "Reload editor" })
            .pathname,
    ).toBe(action);
    fireEvent.click(screen.getByRole("button", { name: "Check saved notes" }));
    await screen.findByText("Notes saved.");
    expect(notes.value).toBe("Latest notes");
    expect(lore.value).toBe("Unsaved lore");
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
        action,
        props.readUrl,
    ]);
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await waitFor(() =>
        expect(sessionStorage.getItem(props.recoveryKey + ":notes")).toBeNull(),
    );
    const [, init] = fetch.mock.calls[2];
    expect(init.body.get("notes")).toBe("Latest notes");
    expect(init.body.get("revision")).toBe("8");
    expect(init.headers["X-CSRFToken"]).toBe("fresh");
    expect(lore.value).toBe("Unsaved lore");
});

it("restores drafts only for the same editor after a session rejection", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(response({}, 401))
        .mockResolvedValueOnce(
            response({
                notes: "Local notes",
                message: "Notes saved.",
                revision: "3",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const owner = render(<GangEdit {...props} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Notes" }), {
        target: { value: "Local notes" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Lore" }), {
        target: { value: "Local lore" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));

    await screen.findByText("Sign in again to save this change.");
    expect(
        screen.getByRole<HTMLAnchorElement>("link", { name: "Reload editor" })
            .search,
    ).toBe("?tab=notes");
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(true);
    owner.unmount();

    const other = render(<GangEdit {...props} recoveryKey="gang-edit:8:one" />);
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Notes" })
            .value,
    ).toBe("Earlier notes");
    other.unmount();

    render(<GangEdit {...props} csrfToken="fresh" />);
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Notes" })
            .value,
    ).toBe("Local notes");
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Lore" })
            .value,
    ).toBe("Local lore");
    expect(
        screen.queryByRole("button", { name: "Check saved notes" }),
    ).toBeNull();
    expect(fetch).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await screen.findByText("Notes saved.");
    expect(fetch.mock.calls[1][1].headers["X-CSRFToken"]).toBe("fresh");
    expect(fetch.mock.calls[1][1].body.get("notes")).toBe("Local notes");
});
