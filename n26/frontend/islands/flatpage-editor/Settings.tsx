import { useState } from "react";
import {
    Alert,
    Button,
    Checkbox,
    Dialog,
    Field,
    Icon,
    Input,
    NativeSelect,
    Textarea,
} from "../../ui";
import { postForm } from "../../http/command";
import { type Block, choices, colours, features, symbols } from "./blocks";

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
    function moveItem(index: number, to: number) {
        const next = items.slice();
        next.splice(to, 0, ...next.splice(index, 1));
        set({ ...draft, items: next });
    }
    const [pending, wait] = useState(false);
    const [error, fail] = useState("");
    async function send(file: File) {
        const data = new FormData();
        data.set("file", file);
        wait(true);
        fail("");
        try {
            const result = await postForm(upload, data, csrfToken);
            const location = result.data.location;
            if (result.status >= 400 || typeof location !== "string")
                throw new Error(
                    String(result.data.error || "Could not upload this image."),
                );
            set((previous) => ({ ...previous, src: location }));
        } catch (e) {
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
                    required={required}
                    maxLength={
                        key === "detail"
                            ? 100000
                            : ["src", "href"].includes(key)
                              ? 4096
                              : key === "alt"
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
                if (!pending) apply(draft);
            }}
            footer={
                <div className="flex justify-end gap-2">
                    <Button variant="ghost" disabled={pending} onClick={close}>
                        Cancel
                    </Button>
                    <Button variant="primary" disabled={pending} type="submit">
                        Apply
                    </Button>
                </div>
            }
        >
            {type === "img" && (
                <>
                    <Field
                        label="Upload image"
                        htmlFor="fp-upload"
                        description="Uploaded images are public, even on restricted pages."
                    >
                        <Input
                            id="fp-upload"
                            type="file"
                            disabled={pending}
                            accept="image/png,image/jpeg,image/gif,image/webp"
                            onChange={(event) => {
                                const file = event.target.files?.[0];
                                if (file) void send(file);
                            }}
                        />
                    </Field>
                    {pending && "Uploading image…"}
                    {error && (
                        <Alert tone="error" dismissible={false}>
                            {error}
                        </Alert>
                    )}
                    {field("src", "Image URL")}
                    {field("alt", "Alternative text", false)}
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
                    {type === "email"
                        ? field("recipient", "Email address")
                        : field("href", "File URL")}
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
                    {(["stripe", "glow"] as const).map((key) => (
                        <Field
                            key={key}
                            label={key === "stripe" ? "Side stripe" : "Glow"}
                            htmlFor={"fp-" + key}
                            variant="toggle"
                        >
                            <Checkbox
                                id={"fp-" + key}
                                checked={!!draft[key]}
                                onChange={(event) =>
                                    set({
                                        ...draft,
                                        [key]: event.target.checked,
                                    })
                                }
                            />
                        </Field>
                    ))}
                </>
            )}
        </Dialog>
    );
}

export function Picker({
    close,
    choose,
}: {
    close: () => void;
    choose: (type: string) => void;
}) {
    const [query, filter] = useState("");
    const [index, select] = useState(0);
    const matches = Object.keys(choices).filter((key) =>
        (key + " " + choices[key]).toLowerCase().includes(query.toLowerCase()),
    );
    return (
        <Dialog
            title="Insert a block"
            closeLabel="Close"
            onDismiss={close}
            onSubmit={(event) => {
                event.preventDefault();
                if (matches[index]) choose(matches[index]);
            }}
        >
            <Input
                autoFocus
                aria-label="Find a block"
                placeholder="Find a block…"
                value={query}
                onChange={(event) => {
                    filter(event.target.value);
                    select(0);
                }}
                onKeyDown={(event) => {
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
            <div className="grid max-h-[50dvh] gap-1 overflow-y-auto">
                {!matches.length && "No matching blocks."}
                {matches.map((key, i) => (
                    <Button
                        key={key}
                        id={"fp-item-" + i}
                        size="sm"
                        variant={index === i ? "tint" : "ghost"}
                        className="justify-start!"
                        onClick={() => choose(key)}
                    >
                        {choices[key]}
                    </Button>
                ))}
                <Button type="submit" className="sr-only" tabIndex={-1}>
                    Insert
                </Button>
            </div>
        </Dialog>
    );
}
