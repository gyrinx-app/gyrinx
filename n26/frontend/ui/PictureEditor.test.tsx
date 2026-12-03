import {
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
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

it("posts one cropped file, keeps the dialog during an uncertain save and checks by reading", async () => {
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
    const onSave = vi.fn<PictureEditorProps["onSave"]>(
        () =>
            new Promise((resolve) => {
                acknowledge = resolve;
            }),
    );
    const onCheck = vi
        .fn<NonNullable<PictureEditorProps["onCheck"]>>()
        .mockResolvedValue({ kind: "checked" });
    render(<PictureEditor {...picture} onSave={onSave} onCheck={onCheck} />);

    const input = screen.getByLabelText("Choose picture");
    fireEvent.change(input, {
        target: {
            files: [new File(["source"], "picture.png", { type: "image/png" })],
        },
    });
    const dialog = screen.getByRole("dialog", { name: "Crop the picture" });
    const apply = within(dialog).getByRole("button", { name: "Use this crop" });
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
    acknowledge!({
        kind: "unknown",
        message: "Check the saved picture before trying again.",
    });

    const check = await within(dialog).findByRole("button", {
        name: "Check saved picture",
    });
    fireEvent.click(check);
    await waitFor(() => {
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(revokeObjectURL).toHaveBeenCalledWith("blob:crop-source");
        expect(destroy).toHaveBeenCalledOnce();
        expect(document.activeElement).toBe(input);
    });
    expect(onSave).toHaveBeenCalledOnce();
    expect(onCheck).toHaveBeenCalledOnce();
});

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
