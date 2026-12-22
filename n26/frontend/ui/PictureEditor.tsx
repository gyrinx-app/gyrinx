import {
    type FormEvent,
    useEffect,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import { Button, Dialog, Field, FieldErrors, FormActions, Input } from ".";

export type PictureChange = { image: File } | { remove: true };

export type PictureSaveResult =
    | { kind: "saved"; imageUrl: string; message?: string }
    | { kind: "rejected" | "unknown"; message: string };

export type PictureCheckResult =
    | { kind: "changed" }
    | { kind: "unchanged" }
    | { kind: "rejected"; message: string };

type PictureNotice = PictureSaveResult | { kind: "checked"; changed: boolean };

export type PictureEditorProps = {
    id: string;
    imageUrl: string;
    alt: string;
    ratio: string;
    maxPx: number;
    description?: string;
    circular?: boolean;
    imageClassName?: string;
    onSave: (change: PictureChange) => Promise<PictureSaveResult>;
    onCheck?: () => Promise<PictureCheckResult>;
    onUnsettled?: (unsettled: boolean) => void;
};

type Cropper = {
    getCroppedCanvas(options: {
        maxWidth: number;
        maxHeight: number;
        imageSmoothingQuality: "high";
    }): HTMLCanvasElement | undefined;
    destroy(): void;
};

type CropperOptions = {
    aspectRatio: number;
    viewMode: number;
    autoCropArea: number;
    dragMode: "none";
    zoomable: false;
    rotatable: false;
    scalable: false;
    movable: false;
    toggleDragModeOnDblclick: false;
    ready: () => void;
};

function cropperConstructor() {
    return (
        window as Window & {
            Cropper?: new (
                element: HTMLImageElement,
                options: CropperOptions,
            ) => Cropper;
        }
    ).Cropper;
}

async function encodeCrop(cropper: Cropper, file: File, maxPx: number) {
    const canvas = cropper.getCroppedCanvas({
        maxWidth: maxPx,
        maxHeight: maxPx,
        imageSmoothingQuality: "high",
    });
    if (!canvas) return null;
    const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, "image/jpeg", 0.9),
    );
    return blob
        ? new File([blob], file.name.replace(/\.[^.]+$/, "") + ".jpg", {
              type: "image/jpeg",
          })
        : null;
}

export function PictureEditor({
    id,
    imageUrl,
    alt,
    ratio,
    maxPx,
    description,
    circular = false,
    imageClassName = "w-full max-w-md",
    onSave,
    onCheck,
    onUnsettled,
}: PictureEditorProps) {
    const [file, setFile] = useState<File | null>(null);
    const [notice, setNotice] = useState<PictureNotice | null>(null);
    const [reading, setReading] = useState(false);
    const [readError, setReadError] = useState("");
    const [pending, setPending] = useState(false);
    const busy = useRef(false);
    const uncertain = notice?.kind === "unknown";
    const unsettled = pending || uncertain;
    const locked = unsettled || reading;

    // The warning must track the controls visible in this commit, including
    // when a parent owns navigation and a checked save becomes safe to leave.
    useLayoutEffect(() => {
        if (!unsettled) return;
        if (onUnsettled) {
            onUnsettled(true);
            return () => onUnsettled(false);
        }
        function warn(event: BeforeUnloadEvent) {
            event.preventDefault();
            event.returnValue = true;
        }
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [unsettled, onUnsettled]);

    async function save(change: () => Promise<PictureChange | null>) {
        if (busy.current || uncertain) return;
        busy.current = true;
        setPending(true);
        setNotice(null);
        try {
            const picture = await change();
            if (!picture) {
                setNotice({
                    kind: "rejected",
                    message:
                        "This crop could not be prepared. Adjust it or choose another picture.",
                });
                return;
            }
            let result: PictureSaveResult;
            try {
                result = await onSave(picture);
            } catch {
                result = {
                    kind: "unknown",
                    message:
                        "The picture save could not be confirmed. Check the saved picture before trying again.",
                };
            }
            setNotice(result);
            if (result.kind === "saved") setFile(null);
        } finally {
            busy.current = false;
            setPending(false);
        }
    }

    async function checkPicture() {
        if (!onCheck || busy.current) return;
        busy.current = true;
        setReading(true);
        setReadError("");
        try {
            const checked = await onCheck();
            if (checked.kind === "rejected") {
                setReadError(checked.message);
                return;
            }
            const changed = checked.kind === "changed";
            setNotice(changed && !file ? null : { kind: "checked", changed });
        } catch {
            setReadError("The saved picture could not be loaded. Try again.");
        } finally {
            busy.current = false;
            setReading(false);
        }
    }

    function dismiss() {
        setFile(null);
        if (!uncertain) setNotice(null);
    }

    const checked = notice?.kind === "checked";
    let status: string | undefined;
    if (checked) {
        if (notice.changed) {
            status = imageUrl
                ? "The saved picture changed. Compare it with your crop before you retry or discard."
                : "There is no saved picture now. You can retry or discard your crop.";
        } else {
            status = file
                ? "The saved picture has not changed. You can retry or discard your crop."
                : "The saved picture has not changed. You can try removing it again.";
        }
    } else if (notice?.kind === "saved") {
        status = notice.message;
    }

    const feedback = (
        <>
            {status && (
                <p role="status" className="text-sm text-muted">
                    {status}
                </p>
            )}
            {checked && notice.changed && imageUrl && (
                <figure className="flex items-center gap-2 text-sm text-muted">
                    <img
                        src={imageUrl}
                        alt=""
                        className="h-12 w-20 rounded-control object-contain"
                    />
                    <figcaption>Saved picture</figcaption>
                </figure>
            )}
        </>
    );

    const errors = [];
    if (notice?.kind === "rejected" || notice?.kind === "unknown")
        errors.push(notice.message);
    if (readError) errors.push(readError);
    const failure = (
        <div
            role="alert"
            aria-label="Picture errors"
            aria-atomic="true"
            className={errors.length ? "mt-3" : "sr-only"}
        >
            <FieldErrors errors={errors} />
        </div>
    );

    const check = uncertain && onCheck && (
        <Button
            size="sm"
            busy={reading}
            aria-disabled={reading || undefined}
            onClick={() => void checkPicture()}
        >
            Check saved picture
        </Button>
    );

    return (
        <div className="space-y-3">
            {imageUrl && (
                <>
                    <img
                        src={imageUrl}
                        alt={alt}
                        className={`rounded-control ${imageClassName}`}
                    />
                    <Button
                        size="sm"
                        busy={pending && !file}
                        aria-disabled={locked || undefined}
                        className={
                            locked && !pending ? "opacity-50" : undefined
                        }
                        onClick={() =>
                            void save(async () => ({ remove: true }))
                        }
                    >
                        Remove picture
                    </Button>
                </>
            )}
            <div>
                <Field
                    label="Choose picture"
                    htmlFor={id}
                    description={description}
                    descriptionPlacement="before"
                >
                    <Input
                        id={id}
                        type="file"
                        accept="image/*"
                        disabled={locked}
                        className="file:mr-3 file:rounded-control file:border-0 file:bg-ink-100 file:px-3 file:py-1 file:text-sm file:font-medium dark:file:bg-ink-800"
                        onChange={(event) => {
                            const picked = event.currentTarget.files?.[0];
                            event.currentTarget.value = "";
                            if (picked) {
                                setNotice(null);
                                setFile(picked);
                            }
                        }}
                    />
                </Field>
                {!file && (
                    <>
                        {(status || check) && (
                            <div className="mt-3 space-y-3">
                                {feedback}
                                {check}
                            </div>
                        )}
                        {failure}
                    </>
                )}
            </div>
            {file && (
                <CropDialog
                    circular={circular}
                    file={file}
                    ratio={ratio}
                    maxPx={maxPx}
                    pending={pending || reading}
                    uncertain={uncertain}
                    retryable={checked}
                    returnFocusId={id}
                    feedback={feedback}
                    failure={failure}
                    check={check}
                    onDismiss={dismiss}
                    onSave={save}
                />
            )}
        </div>
    );
}

function CropDialog({
    circular,
    file,
    ratio,
    maxPx,
    pending,
    uncertain,
    retryable,
    returnFocusId,
    feedback,
    failure,
    check,
    onDismiss,
    onSave,
}: {
    circular: boolean;
    file: File;
    ratio: string;
    maxPx: number;
    pending: boolean;
    uncertain: boolean;
    retryable: boolean;
    returnFocusId: string;
    feedback: React.ReactNode;
    failure: React.ReactNode;
    check: React.ReactNode;
    onDismiss: () => void;
    onSave: (change: () => Promise<PictureChange | null>) => Promise<void>;
}) {
    const image = useRef<HTMLImageElement>(null);
    const cropper = useRef<Cropper | null>(null);
    const [mode, setMode] = useState<"loading" | "crop" | "original">(
        "loading",
    );

    useEffect(() => {
        const Cropper = cropperConstructor();
        if (!image.current || !Cropper || !file.type.startsWith("image/")) {
            setMode("original");
            return;
        }
        const target = image.current;
        const source = URL.createObjectURL(file);
        const [width, height] = ratio.split(":").map(Number);
        const aspectRatio = width / height;
        function cannotLoad() {
            setMode("original");
        }
        target.addEventListener("error", cannotLoad);
        target.src = source;
        cropper.current = new Cropper(target, {
            aspectRatio:
                Number.isFinite(aspectRatio) && aspectRatio > 0
                    ? aspectRatio
                    : 1,
            viewMode: 1,
            autoCropArea: 1,
            dragMode: "none",
            zoomable: false,
            rotatable: false,
            scalable: false,
            movable: false,
            toggleDragModeOnDblclick: false,
            ready: () => setMode("crop"),
        });
        return () => {
            cropper.current?.destroy();
            cropper.current = null;
            target.removeEventListener("error", cannotLoad);
            URL.revokeObjectURL(source);
        };
    }, [file, ratio]);

    function submit(event: FormEvent<HTMLFormElement>) {
        event.stopPropagation();
        event.preventDefault();
        if (pending || mode === "loading" || uncertain) return;
        void onSave(async () => {
            if (mode === "original") return { image: file };
            try {
                const image =
                    cropper.current &&
                    (await encodeCrop(cropper.current, file, maxPx));
                return image ? { image } : null;
            } catch {
                return null;
            }
        });
    }

    return (
        <Dialog
            title="Crop the picture"
            lead={
                circular
                    ? "Drag the circle or resize it from the corners."
                    : "Drag the rectangle or its corners to choose what shows."
            }
            pending={pending}
            onDismiss={onDismiss}
            onSubmit={submit}
            returnFocusId={returnFocusId}
        >
            <div className="space-y-4">
                <div
                    className={
                        circular
                            ? "n26-crop-stage [&_.cropper-view-box]:rounded-full"
                            : "n26-crop-stage"
                    }
                    hidden={mode === "original"}
                >
                    <img ref={image} alt="" />
                </div>
                {mode === "original" && (
                    <p className="text-sm text-muted">
                        The crop preview is unavailable. Saving will crop the
                        picture around its centre.
                    </p>
                )}
                {feedback}
                <div>
                    <FormActions>
                        <Button
                            size="sm"
                            disabled={pending}
                            onClick={onDismiss}
                        >
                            {uncertain
                                ? "Close"
                                : retryable
                                  ? "Discard crop"
                                  : "Cancel"}
                        </Button>
                        {uncertain ? (
                            check
                        ) : (
                            <Button
                                size="sm"
                                type="submit"
                                variant="success"
                                busy={pending}
                                disabled={mode === "loading"}
                                aria-disabled={pending || undefined}
                            >
                                {retryable
                                    ? "Retry save"
                                    : mode === "original"
                                      ? "Save picture"
                                      : "Use this crop"}
                            </Button>
                        )}
                    </FormActions>
                    {failure}
                </div>
            </div>
        </Dialog>
    );
}
