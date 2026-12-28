import { useRef, useState } from "react";
import {
    Alert,
    Button,
    Dialog,
    Field,
    Icon,
    Input,
    NativeSelect,
    RadioCard,
    RadioCards,
    Textarea,
    StatusText,
    useAnchoredPlacement,
    useDismiss,
} from "../../ui";
import { postForm } from "../../http/command";
import {
    BlockIcon,
    type Block,
    aliases,
    choices,
    colours,
    features,
    symbols,
} from "./blocks";

type Props = {
    close: () => void;
    apply: (node: Block) => void;
    node: Block;
    upload: string;
    csrfToken: string;
};

export function Settings({ node, close, apply, upload, csrfToken }: Props) {
    const [draft, set] = useState(node);
    const { type, items = [] } = draft;
    const download = type === "download";
    const [source, chooseSource] = useState(node.href ? "url" : "upload");
    const [uploadedUrl, setUploadedUrl] = useState("");
    const useUpload = download && source === "upload";
    function moveItem(index: number, to: number) {
        const next = items.slice();
        next.splice(to, 0, ...next.splice(index, 1));
        set({ ...draft, items: next });
    }
    const [pending, wait] = useState(false);
    const [error, fail] = useState("");
    async function send(input: HTMLInputElement) {
        const file = input.files?.[0];
        if (!file) return;
        const data = new FormData();
        data.set("file", file);
        if (download) data.set("kind", "download");
        wait(true);
        fail("");
        try {
            const result = await postForm(upload, data, csrfToken);
            const location = result.data.location;
            if (result.status >= 400 || typeof location !== "string")
                throw new Error(
                    String(result.data.error || "Could not upload this file."),
                );
            if (download) setUploadedUrl(location);
            set((previous) =>
                download
                    ? {
                          ...previous,
                          label:
                              previous.label ||
                              file.name.replace(/\.[^.]+$/, ""),
                          action: previous.action || "Download",
                      }
                    : { ...previous, src: location },
            );
        } catch (e) {
            setUploadedUrl("");
            input.value = "";
            fail((e as Error).message);
        } finally {
            wait(false);
        }
    }
    function field(key: string, label: string, required = true) {
        const Control = key === "detail" ? Textarea : Input;
        return (
            <Field label={label} htmlFor={"fp-" + key}>
                <Control
                    id={"fp-" + key}
                    value={String(draft[key] ?? "")}
                    onChange={(event) =>
                        set({ ...draft, [key]: event.target.value })
                    }
                    disabled={pending && (key === "href" || key === "src")}
                    required={required}
                    maxLength={
                        key === "detail"
                            ? 100000
                            : ["src", "href"].includes(key)
                              ? 4096
                              : key === "alt" || key === "caption"
                                ? 2048
                                : 256
                    }
                    type={key === "recipient" ? "email" : "text"}
                />
            </Field>
        );
    }
    function select(key: string, label: string, options: string[]) {
        return (
            <Field label={label} htmlFor={"fp-" + key}>
                <NativeSelect
                    id={"fp-" + key}
                    value={String(draft[key] ?? options[0])}
                    onChange={(event) =>
                        set({ ...draft, [key]: event.target.value })
                    }
                >
                    {options.map((option) => (
                        <option key={option} value={option}>
                            {option || "Default"}
                        </option>
                    ))}
                </NativeSelect>
            </Field>
        );
    }
    const action = type === "email" || type === "download";
    return (
        <Dialog
            title={type === "a" ? "Link" : choices[type]}
            onDismiss={close}
            pending={pending}
            onSubmit={(event) => {
                event.preventDefault();
                if (pending || (useUpload && !uploadedUrl)) return;
                apply(useUpload ? { ...draft, href: uploadedUrl } : draft);
            }}
            footer={
                <div className="flex justify-end gap-2">
                    <Button variant="ghost" disabled={pending} onClick={close}>
                        Cancel
                    </Button>
                    <Button
                        variant="primary"
                        disabled={pending || (useUpload && !uploadedUrl)}
                        type="submit"
                    >
                        Apply
                    </Button>
                </div>
            }
        >
            {download && (
                <RadioCards legend="File source" min="8rem">
                    <RadioCard
                        name="source"
                        value="upload"
                        label="Upload a file"
                        checked={useUpload}
                        disabled={pending}
                        onChange={() => chooseSource("upload")}
                    />
                    <RadioCard
                        name="source"
                        value="url"
                        label="Use a URL"
                        checked={!useUpload}
                        disabled={pending}
                        onChange={() => chooseSource("url")}
                    />
                </RadioCards>
            )}
            {(type === "img" || download) && (
                <div hidden={download && !useUpload}>
                    <Field
                        label={download ? "Upload file" : "Upload image"}
                        htmlFor="fp-upload"
                        description={
                            download
                                ? "PDF, JPEG, PNG, GIF or WebP up to 10 MB. Anyone with the link can open the file, even in a draft or on a restricted page."
                                : "Uploaded images are public, even in drafts and on restricted pages."
                        }
                    >
                        <Input
                            id="fp-upload"
                            type="file"
                            disabled={pending || (download && !useUpload)}
                            accept={
                                download
                                    ? "application/pdf,image/png,image/jpeg,image/gif,image/webp"
                                    : "image/png,image/jpeg,image/gif,image/webp"
                            }
                            onChange={(event) => void send(event.currentTarget)}
                        />
                    </Field>
                    {pending && <StatusText>Uploading…</StatusText>}
                    {error && (
                        <Alert tone="error" dismissible={false}>
                            {error}
                        </Alert>
                    )}
                </div>
            )}
            {download && !useUpload && field("href", "File URL")}
            {type === "img" && (
                <>
                    {field("src", "Image URL")}
                    {field("alt", "Alternative text", false)}
                    {node.heading && field("caption", "Caption", false)}
                    <div className="flex gap-2">
                        {field("width", "Width", false)}
                        {field("height", "Height", false)}
                    </div>
                    {select("className", "Link preview", [
                        "",
                        "link-preview",
                        "no-preview",
                    ])}
                </>
            )}
            {type === "a" && field("href", "Link URL")}
            {type in features &&
                field("label", type === "faq" ? "Question" : "Heading")}
            {(type === "expand" || type === "example") &&
                field(
                    "detail",
                    type === "example" ? "Worked example" : "More information",
                )}
            {action && (
                <>
                    {type === "email" && field("recipient", "Email address")}
                    {field("action", "Link text")}
                </>
            )}
            {(type === "links" || type === "carousel") && (
                <>
                    {items.map(([title, value], index) => {
                        const update = (row: [string, string]) =>
                            set({
                                ...draft,
                                items: items.map((item, i) =>
                                    i === index ? row : item,
                                ),
                            });
                        const Control = type === "links" ? Input : Textarea;
                        return (
                            <div key={index} className="grid gap-2">
                                <Field
                                    label={
                                        (type === "links"
                                            ? "Link "
                                            : "Question ") +
                                        (index + 1)
                                    }
                                    htmlFor={"fp-item-" + index}
                                >
                                    <Input
                                        required
                                        maxLength={1024}
                                        id={"fp-item-" + index}
                                        value={title}
                                        onChange={(event) =>
                                            update([event.target.value, value])
                                        }
                                    />
                                </Field>
                                <Field
                                    label={type === "links" ? "URL" : "Answer"}
                                    htmlFor={"fp-value-" + index}
                                >
                                    <Control
                                        required
                                        id={"fp-value-" + index}
                                        value={value}
                                        onChange={(event) =>
                                            update([title, event.target.value])
                                        }
                                    />
                                </Field>
                                {items.length > 1 && (
                                    <div className="flex items-center gap-2">
                                        <Button
                                            size="sm"
                                            aria-label={
                                                "Move item " +
                                                (index + 1) +
                                                " up"
                                            }
                                            disabled={index === 0}
                                            onClick={() =>
                                                moveItem(index, index - 1)
                                            }
                                        >
                                            <Icon name="arrow-up" />
                                        </Button>
                                        <Button
                                            size="sm"
                                            aria-label={
                                                "Move item " +
                                                (index + 1) +
                                                " down"
                                            }
                                            disabled={
                                                index === items.length - 1
                                            }
                                            onClick={() =>
                                                moveItem(index, index + 1)
                                            }
                                        >
                                            <Icon name="arrow-down" />
                                        </Button>
                                        <Button
                                            size="sm"
                                            variant="text-danger"
                                            onClick={() =>
                                                set({
                                                    ...draft,
                                                    items: items.filter(
                                                        (_, i) => i !== index,
                                                    ),
                                                })
                                            }
                                        >
                                            Remove item
                                        </Button>
                                    </div>
                                )}
                            </div>
                        );
                    })}
                    <Button
                        size="sm"
                        disabled={items.length >= 100}
                        onClick={() =>
                            set({ ...draft, items: [...items, ["", ""]] })
                        }
                    >
                        <Icon name="plus" />
                        Add {type === "links" ? "link" : "question"}
                    </Button>
                </>
            )}
            {type in features && type !== "faq" && type !== "dice" && (
                <>
                    {field("eyebrow", "Kicker (optional)", false)}
                    <div className="grid grid-cols-2 gap-2">
                        {select("colour", "Colour", colours)}
                        {select("icon", "Icon", Object.keys(symbols))}
                    </div>
                </>
            )}
        </Dialog>
    );
}

export function Picker({
    anchor,
    restoreFocus,
    close,
    choose,
}: {
    close: () => void;
    anchor: HTMLElement;
    restoreFocus: () => void;
    choose: (type: string) => void;
}) {
    const trigger = useRef(anchor);
    const panel = useRef<HTMLDivElement>(null);
    const placement = useAnchoredPlacement({
        open: true,
        trigger,
        panel,
        width: 304,
        gap: 6,
        margin: 8,
        clampHeight: true,
    });
    useDismiss(panel, trigger, true, close, {
        onEscape: () => {
            close();
            restoreFocus();
        },
    });
    const [query, filter] = useState("");
    const [index, select] = useState(0);
    const term = query.trim().toLowerCase();
    const matches = Object.keys(choices).filter((key) =>
        [key, choices[key], ...(aliases[key] ?? [])].some((name) =>
            name.toLowerCase().includes(term),
        ),
    );
    return (
        <div
            ref={panel}
            style={placement}
            className="fixed z-50 flex flex-col gap-2 rounded-box border border-box-border bg-surface p-2 shadow-lg"
        >
            <Input
                autoFocus
                role="combobox"
                aria-expanded="true"
                aria-autocomplete="list"
                aria-controls="fp-choices"
                aria-activedescendant={
                    matches.length ? "fp-item-" + index : undefined
                }
                aria-label="Find a block"
                placeholder="Find a block…"
                value={query}
                onChange={(event) => {
                    filter(event.target.value);
                    panel.current
                        ?.querySelector("#fp-choices")
                        ?.scrollTo?.(0, 0);
                    select(0);
                }}
                onKeyDown={(event) => {
                    if (event.nativeEvent.isComposing) return;
                    if (event.key === "Enter") {
                        event.preventDefault();
                        if (matches[index]) choose(matches[index]);
                        return;
                    }
                    if (
                        matches.length &&
                        ["ArrowUp", "ArrowDown"].includes(event.key)
                    ) {
                        event.preventDefault();
                        const next =
                            (index +
                                (event.key === "ArrowUp" ? -1 : 1) +
                                matches.length) %
                            matches.length;
                        select(next);
                        document
                            .getElementById("fp-item-" + next)
                            ?.scrollIntoView({ block: "nearest" });
                    }
                }}
            />
            {!matches.length && <StatusText>No matching blocks.</StatusText>}
            <div
                id="fp-choices"
                role="listbox"
                aria-label="Block types"
                className="grid min-h-0 max-h-[min(45dvh,20rem)] gap-1 overflow-y-auto"
            >
                {matches.map((key, i) => (
                    <Button
                        key={key}
                        id={"fp-item-" + i}
                        role="option"
                        aria-selected={index === i}
                        tabIndex={-1}
                        onMouseDown={(event) => event.preventDefault()}
                        size="sm"
                        variant={index === i ? "tint" : "ghost"}
                        className="justify-start!"
                        onClick={() => choose(key)}
                    >
                        <span
                            aria-hidden="true"
                            className="inline-flex w-5 justify-center opacity-70"
                        >
                            <BlockIcon kind={key} />
                        </span>
                        {choices[key]}
                    </Button>
                ))}
            </div>
        </div>
    );
}
