import {
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { Profiler, useState } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PictureEditor, type PictureEditorProps } from "./PictureEditor";

const picture = {
    id: "group-picture",
    imageUrl: "/pictures/current.jpg",
    alt: "The current gang picture",
    ratio: "16:9",
    maxPx: 1600,
};

beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});
afterEach(() => vi.unstubAllGlobals());

function unloading() {
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    return event.defaultPrevented;
}

it.each([
    { kind: "changed", next: "Discard crop", current: "/pictures/newer.jpg" },
    { kind: "changed", next: "Retry save", current: "" },
    { kind: "unchanged", next: "Retry save", current: picture.imageUrl },
] as const)(
    "checks an uncertain crop save ($kind, $next)",
    async ({ kind, next, current }) => {
        const cropped = new Blob(["pixels"], { type: "image/jpeg" });
        const destroy = vi.fn();
        const getCroppedCanvas = vi.fn(() => ({
            toBlob(callback: (blob: Blob) => void) {
                callback(cropped);
            },
        }));
        const createObjectURL = vi.fn(() => "blob:crop-source");
        const revokeObjectURL = vi.fn();
        vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });
        vi.stubGlobal(
            "Cropper",
            class {
                destroy = destroy;
                getCroppedCanvas = getCroppedCanvas;
                constructor(
                    _image: HTMLImageElement,
                    options: { ready: () => void; aspectRatio: number },
                ) {
                    expect(options.aspectRatio).toBe(16 / 9);
                    options.ready();
                }
            },
        );
        let acknowledge: (
            value: Awaited<ReturnType<PictureEditorProps["onSave"]>>,
        ) => void;
        const onSave = vi
            .fn<PictureEditorProps["onSave"]>()
            .mockImplementationOnce(
                () =>
                    new Promise((resolve) => {
                        acknowledge = resolve;
                    }),
            )
            .mockResolvedValue({
                kind: "saved",
                imageUrl: "/pictures/updated.jpg",
                message: "Picture saved.",
            });
        const parentOwnsWarning = next === "Discard crop";
        const onUnsettled = vi.fn();
        const onCheck = vi
            .fn<NonNullable<PictureEditorProps["onCheck"]>>()
            .mockResolvedValue({ kind });
        if (kind === "unchanged") {
            onCheck.mockResolvedValueOnce({
                kind: "rejected",
                message: "The saved picture could not be loaded. Try again.",
            });
        }
        function Editor() {
            const [imageUrl, setImageUrl] = useState(picture.imageUrl);
            return (
                <PictureEditor
                    {...picture}
                    imageUrl={imageUrl}
                    onSave={onSave}
                    onCheck={async () => {
                        const result = await onCheck();
                        if (result.kind !== "rejected") setImageUrl(current);
                        return result;
                    }}
                    onUnsettled={parentOwnsWarning ? onUnsettled : undefined}
                />
            );
        }
        let warnedOnReview: boolean | undefined;
        render(
            <Profiler
                id="picture"
                onRender={() => {
                    // Observe the first commit showing the result, before passive effects run.
                    if (
                        warnedOnReview === undefined &&
                        screen.queryByRole("button", { name: next })
                    ) {
                        warnedOnReview = parentOwnsWarning
                            ? onUnsettled.mock.lastCall?.[0]
                            : unloading();
                    }
                }}
            >
                <Editor />
            </Profiler>,
        );

        const input = screen.getByLabelText("Choose picture");
        fireEvent.change(input, {
            target: {
                files: [
                    new File(["source"], "picture.png", { type: "image/png" }),
                ],
            },
        });
        const dialog = screen.getByRole("dialog", { name: "Crop the picture" });
        const alert = within(dialog).getByRole("alert", {
            name: "Picture errors",
        });
        expect(alert.textContent).toBe("");
        const apply = within(dialog).getByRole("button", {
            name: "Use this crop",
        });
        apply.focus();
        fireEvent.click(apply);

        await waitFor(() => expect(onSave).toHaveBeenCalledOnce());
        expect(onSave.mock.calls[0][0]).toEqual({
            image: expect.objectContaining({
                name: "picture.jpg",
                type: "image/jpeg",
            }),
        });
        expect(getCroppedCanvas).toHaveBeenCalledWith({
            maxWidth: 1600,
            maxHeight: 1600,
            imageSmoothingQuality: "high",
        });
        expect(apply.getAttribute("aria-busy")).toBe("true");
        expect(document.activeElement).toBe(apply);
        if (parentOwnsWarning)
            expect(onUnsettled).toHaveBeenLastCalledWith(true);
        expect(unloading()).toBe(!parentOwnsWarning);
        acknowledge!({
            kind: "unknown",
            message: "Check the saved picture before trying again.",
        });

        const check = await within(dialog).findByRole("button", {
            name: "Check saved picture",
        });
        expect(unloading()).toBe(!parentOwnsWarning);
        expect(
            within(dialog).getByRole("alert", { name: "Picture errors" }),
        ).toBe(alert);
        expect(alert.textContent).toBe(
            "Check the saved picture before trying again.",
        );
        expect(document.activeElement).toBe(check);
        fireEvent.click(check);
        if (kind === "unchanged") {
            await within(alert).findByText(
                "The saved picture could not be loaded. Try again.",
            );
            expect(document.activeElement).toBe(check);
            expect(within(dialog).getAllByRole("alert")).toEqual([alert]);
            expect(unloading()).toBe(true);
            expect(check.hasAttribute("aria-disabled")).toBe(false);
            expect(
                within(dialog).queryByRole("button", { name: "Retry save" }),
            ).toBeNull();
            expect(destroy).not.toHaveBeenCalled();
            fireEvent.click(check);
        }
        const action = await within(dialog).findByRole("button", {
            name: next,
        });
        expect(alert.textContent).toBe("");
        expect(within(dialog).getByRole("status").textContent).toContain(
            kind === "unchanged"
                ? "The saved picture has not changed"
                : current
                  ? "The saved picture changed"
                  : "There is no saved picture now",
        );
        if (kind === "changed" && current) {
            const caption = within(dialog).getByText("Saved picture");
            expect(
                caption.parentElement
                    ?.querySelector("img")
                    ?.getAttribute("src"),
            ).toBe(current);
        }
        expect(destroy).not.toHaveBeenCalled();
        expect(revokeObjectURL).not.toHaveBeenCalled();
        expect(onSave).toHaveBeenCalledOnce();
        if (parentOwnsWarning)
            expect(onUnsettled).toHaveBeenLastCalledWith(false);
        expect(unloading()).toBe(false);
        expect(warnedOnReview).toBe(false);
        fireEvent.click(action);
        await waitFor(() => {
            expect(screen.queryByRole("dialog")).toBeNull();
            expect(revokeObjectURL).toHaveBeenCalledWith("blob:crop-source");
            expect(destroy).toHaveBeenCalledOnce();
            expect(document.activeElement).toBe(input);
        });
        if (next === "Retry save") {
            expect(onSave).toHaveBeenCalledTimes(2);
            expect(onSave.mock.calls[1][0]).toEqual({
                image: expect.objectContaining({
                    name: "picture.jpg",
                    type: "image/jpeg",
                    size: cropped.size,
                }),
            });
            expect(getCroppedCanvas).toHaveBeenCalledTimes(2);
        } else {
            expect(onSave).toHaveBeenCalledOnce();
        }
        expect(onCheck).toHaveBeenCalledTimes(kind === "unchanged" ? 2 : 1);
    },
);

it("uses the original upload when the browser cannot crop it", async () => {
    vi.stubGlobal("Cropper", undefined);
    const onSave = vi.fn<PictureEditorProps["onSave"]>().mockResolvedValue({
        kind: "saved",
        imageUrl: "/pictures/updated.jpg",
        message: "Picture saved.",
    });
    render(<PictureEditor {...picture} onSave={onSave} />);

    const file = new File(["picture"], "picture.png", { type: "image/png" });
    fireEvent.change(screen.getByLabelText("Choose picture"), {
        target: { files: [file] },
    });
    const dialog = screen.getByRole("dialog");
    fireEvent.click(
        within(dialog).getByRole("button", { name: "Save picture" }),
    );

    expect((await screen.findByRole("status")).textContent).toBe(
        "Picture saved.",
    );
    expect(onSave).toHaveBeenCalledWith({ image: file });
});

it("announces a rejected removal beside the picture without moving focus", async () => {
    const message = "The picture could not be removed.";
    const onSave = vi.fn<PictureEditorProps["onSave"]>().mockResolvedValue({
        kind: "rejected",
        message,
    });
    render(<PictureEditor {...picture} onSave={onSave} />);
    const alert = screen.getByRole("alert", { name: "Picture errors" });
    const remove = screen.getByRole("button", { name: "Remove picture" });
    expect(alert.textContent).toBe("");

    remove.focus();
    fireEvent.click(remove);
    fireEvent.click(remove);
    await within(alert).findByText(message);

    expect(screen.getAllByRole("alert")).toEqual([alert]);
    expect(onSave).toHaveBeenCalledOnce();
    expect(document.activeElement).toBe(remove);
});
