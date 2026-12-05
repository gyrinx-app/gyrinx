import { useEffect, useRef, useState } from "react";
import { FieldDescription, FieldErrors, Textarea } from ".";

type TinyEditor = {
    getBody: () => HTMLElement | undefined;
    getContent: () => string;
    on: (events: string, callback: () => void) => void;
    remove: () => void;
};

type BlobInfo = {
    blob: () => Blob;
    filename: () => string;
};

type TinyWindow = Window & {
    tinymce?: {
        init: (config: Record<string, unknown>) => Promise<TinyEditor[]>;
    };
    n26CampaignImages?: (editor: TinyEditor) => void;
};

export type RichTextFieldProps = {
    name: string;
    id: string;
    initialValue: string;
    label: string;
    description?: string;
    errors?: string[];
    announceErrors?: boolean;
    config: Record<string, unknown>;
    rows?: number;
    previewStylesHref?: string;
    onChange?: (html: string) => void;
};

const isDark = () => document.documentElement.classList.contains("dark");

async function uploadImage(
    field: HTMLTextAreaElement,
    url: string,
    image: BlobInfo,
) {
    const token = field.form?.querySelector<HTMLInputElement>(
        'input[name="csrfmiddlewaretoken"]',
    )?.value;
    const body = new FormData();
    body.append("file", image.blob(), image.filename());
    const response = await fetch(url, {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: token ? { "X-CSRFToken": token } : {},
    });
    if (!response.ok) throw new Error("The image could not be uploaded.");
    const data: unknown = await response.json();
    if (
        !data ||
        typeof data !== "object" ||
        !("location" in data) ||
        typeof data.location !== "string" ||
        !data.location
    ) {
        throw new Error("The upload did not return an image address.");
    }
    return data.location;
}

function previewDocument(html: string, stylesheet: string, dark: boolean) {
    const css = stylesheet.replaceAll("&", "&amp;").replaceAll('"', "&quot;");
    // Preview live markup in a sandbox. Stored content still uses the server's allowlist.
    return `<!doctype html><html lang="en-gb" class="${dark ? "dark" : ""}">
        <meta charset="utf-8">
        <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src http: https: blob: data:; style-src 'unsafe-inline' http: https:; base-uri 'none'; form-action 'none'">
        ${css ? `<link rel="stylesheet" href="${css}">` : ""}
        <style>body{margin:1rem;overflow-wrap:anywhere;background:transparent}
            img{max-width:100%;height:auto}
            a{pointer-events:none}
        </style>
        <body class="rich-text">${html}</body></html>`;
}

const modeClass =
    "rounded focus-ring aria-pressed:font-bold aria-pressed:text-ink-900 dark:aria-pressed:text-ink-100 aria-[pressed=false]:text-accent-text aria-[pressed=false]:underline";

export function RichTextField({
    name,
    id,
    initialValue,
    label,
    description,
    errors = [],
    announceErrors = false,
    config,
    rows = 10,
    previewStylesHref = "",
    onChange,
}: RichTextFieldProps) {
    const wrapper = useRef<HTMLDivElement>(null);
    const textarea = useRef<HTMLTextAreaElement>(null);
    const editor = useRef<TinyEditor | null>(null);
    const editorConfig = useRef(config);
    const onChangeRef = useRef(onChange);
    onChangeRef.current = onChange;
    const [dark, setDark] = useState(isDark);
    const [preview, setPreview] = useState<{ html: string; height: number }>();
    const labelId = `${id}-label`;
    const descriptionId = description ? `${id}-help` : undefined;
    const errorsId = errors.length ? `${id}-errors` : undefined;
    const describedBy =
        [descriptionId, errorsId].filter(Boolean).join(" ") || undefined;
    const iframeAttributes = useRef<Record<string, string>>({});
    iframeAttributes.current = {
        "aria-labelledby": labelId,
        ...(describedBy ? { "aria-describedby": describedBy } : {}),
        ...(errorsId ? { "aria-invalid": "true" } : {}),
    };

    function applyIframeAttributes() {
        const frame = wrapper.current?.querySelector("iframe");
        if (!frame) return;
        for (const attribute of [
            "aria-labelledby",
            "aria-describedby",
            "aria-invalid",
        ]) {
            const value = iframeAttributes.current[attribute];
            if (value) frame.setAttribute(attribute, value);
            else frame.removeAttribute(attribute);
        }
    }

    useEffect(applyIframeAttributes, [labelId, describedBy, errorsId]);

    useEffect(() => {
        const field = textarea.current;
        if (!field) return;
        const form = field.form;
        const tinyWindow = window as TinyWindow;
        const tiny = tinyWindow.tinymce;
        const read = () => {
            if (editor.current?.getBody())
                field.value = editor.current.getContent();
            return field.value;
        };
        const change = () => onChangeRef.current?.(read());
        const prepareFormData = (event: FormDataEvent) =>
            event.formData.set(field.name, read());
        form?.addEventListener("submit", read, true);
        form?.addEventListener("formdata", prepareFormData);

        let disposed = false;
        let pending = false;
        let currentTheme: boolean | undefined;
        const refresh = () => {
            const dark = isDark();
            setDark(dark);
            if (!tiny || pending || dark === currentTheme) return;
            currentTheme = dark;
            pending = true;
            read();
            editor.current?.remove();
            editor.current = null;
            const {
                setup,
                images_upload_url: uploadUrl,
                ...options
            } = editorConfig.current;
            let pendingEditor: TinyEditor | undefined;
            void tiny
                .init({
                    ...options,
                    target: field,
                    skin: dark ? "oxide-dark" : "oxide",
                    content_css: dark ? "dark" : "default",
                    iframe_attrs: iframeAttributes.current,
                    ...(typeof uploadUrl === "string"
                        ? {
                              images_upload_handler: (image: BlobInfo) =>
                                  uploadImage(field, uploadUrl, image),
                          }
                        : {}),
                    setup(instance: TinyEditor) {
                        pendingEditor = instance;
                        if (disposed) return;
                        editor.current = instance;
                        if (setup === "n26CampaignImages")
                            tinyWindow.n26CampaignImages?.(instance);
                        instance.on("init", applyIframeAttributes);
                        instance.on(
                            "change input undo redo SetContent",
                            change,
                        );
                    },
                })
                .then(() => {
                    if (disposed && pendingEditor !== editor.current)
                        pendingEditor?.remove();
                })
                .catch(() => {
                    if (editor.current === pendingEditor) {
                        editor.current?.remove();
                        editor.current = null;
                    }
                })
                .finally(() => {
                    pending = false;
                    if (!disposed && currentTheme !== isDark()) refresh();
                });
        };

        refresh();
        const theme = new MutationObserver(refresh);
        theme.observe(document.documentElement, {
            attributes: true,
            attributeFilter: ["class"],
        });
        return () => {
            disposed = true;
            theme.disconnect();
            form?.removeEventListener("submit", read, true);
            form?.removeEventListener("formdata", prepareFormData);
            editor.current?.remove();
            editor.current = null;
        };
    }, [id]);

    function showPreview() {
        if (preview) return;
        const field = textarea.current;
        if (!field) return;
        setPreview({
            html: editor.current?.getBody()
                ? editor.current.getContent()
                : field.value,
            height: wrapper.current?.getBoundingClientRect().height ?? 0,
        });
    }

    return (
        <div className="space-y-1.5">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <label
                    id={labelId}
                    htmlFor={id}
                    className="text-sm font-medium text-ink-900 dark:text-ink-100"
                >
                    {label}
                </label>
                <div className="ml-auto flex shrink-0 items-baseline gap-1.5 text-sm">
                    <button
                        type="button"
                        className={modeClass}
                        aria-pressed={!preview}
                        onClick={() => setPreview(undefined)}
                    >
                        Edit
                    </button>
                    <span aria-hidden="true" className="text-muted">
                        ·
                    </span>
                    <button
                        type="button"
                        className={modeClass}
                        aria-pressed={!!preview}
                        onClick={showPreview}
                    >
                        Preview
                    </button>
                </div>
            </div>
            {descriptionId && (
                <FieldDescription id={descriptionId}>
                    {description}
                </FieldDescription>
            )}
            <div ref={wrapper} hidden={!!preview}>
                <Textarea
                    ref={textarea}
                    id={id}
                    name={name}
                    defaultValue={initialValue}
                    rows={rows}
                    aria-describedby={describedBy}
                    onChange={(event) => onChange?.(event.currentTarget.value)}
                />
            </div>
            {preview && (
                <iframe
                    title={`${label} preview`}
                    sandbox=""
                    className="block w-full rounded-control border border-box-border"
                    style={{ height: preview.height }}
                    srcDoc={previewDocument(
                        preview.html.trim() ||
                            '<p class="text-muted">Nothing to preview yet.</p>',
                        previewStylesHref,
                        dark,
                    )}
                />
            )}
            {announceErrors ? (
                <div role="alert" aria-atomic="true">
                    {errorsId && <FieldErrors id={errorsId} errors={errors} />}
                </div>
            ) : (
                errorsId && <FieldErrors id={errorsId} errors={errors} />
            )}
        </div>
    );
}
