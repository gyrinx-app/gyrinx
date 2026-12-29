import { useEffect, useRef, useState } from "react";
import { Plate, PlateContent, usePlateEditor } from "platejs/react";
import {
    Alert,
    Button,
    Field,
    FieldErrors,
    InlineGroup,
    Input,
} from "../../ui";
import type { Answer } from "./Answer";
import { plugins, translateLists, type Block } from "./blocks";
import {
    Formatting,
    applyLink,
    selectedLink,
    type LinkSelection,
} from "./Formatting";
import { insertClipboard, validLink } from "./paste";

function answerValue(blocks: Block[]): Answer {
    const [first] = blocks;
    if (
        blocks.length === 1 &&
        first.type === "p" &&
        first.children.length === 1
    ) {
        const [child] = first.children;
        if (
            "text" in child &&
            typeof child.text === "string" &&
            Object.keys(child).length === 1
        )
            return child.text;
    }
    return translateLists(blocks, true);
}

export function AnswerEditor({
    value,
    onChange,
    label,
    id,
    error,
    onLinkEdit,
}: {
    value: Answer;
    onChange: (value: Answer) => void;
    label: string;
    id: string;
    error?: string;
    onLinkEdit: (active: boolean) => void;
}) {
    const [initial] = useState(() =>
        typeof value === "string"
            ? [{ type: "p", children: [{ text: value }] }]
            : translateLists(structuredClone(value)),
    );
    const editor = usePlateEditor({ plugins, value: initial });
    const [active, highlight] = useState<Record<string, unknown>>({});
    const body = useRef<HTMLDivElement>(null);
    useEffect(() => {
        if (error) {
            body.current?.focus();
            body.current?.scrollIntoView({ block: "nearest" });
        }
    }, [error]);
    const [link, editLink] = useState<LinkSelection>();
    const [href, address] = useState("");
    const [message, warn] = useState("");
    function refresh() {
        highlight(editor.api.marks() || {});
    }
    function openLink() {
        const target = selectedLink(editor);
        if (typeof target === "string") return warn(target);
        warn("");
        address(target.node.href ?? "");
        editLink(target);
        onLinkEdit(true);
    }
    function close() {
        editLink(undefined);
        onLinkEdit(false);
        warn("");
        editor.tf.focus();
    }
    function insertLink() {
        if (!link) return;
        if (!validLink(href))
            return warn("Use a valid web address or local link.");
        applyLink(editor, link, href);
        close();
    }
    return (
        <Field label={label} htmlFor={id}>
            <div className="fp-answer">
                {link ? (
                    <InlineGroup>
                        <Input
                            aria-label="Link URL"
                            id={id + "-link"}
                            placeholder="Link URL"
                            maxLength={4096}
                            autoFocus
                            value={href}
                            onChange={(event) => address(event.target.value)}
                            onKeyDown={(event) => {
                                if (event.key === "Enter") {
                                    event.preventDefault();
                                    insertLink();
                                } else if (event.key === "Escape") {
                                    event.preventDefault();
                                    close();
                                }
                            }}
                        />
                        <Button size="sm" onClick={insertLink}>
                            Apply link
                        </Button>
                        <Button size="sm" variant="ghost" onClick={close}>
                            Cancel link
                        </Button>
                    </InlineGroup>
                ) : (
                    <div className="fp-row fp-answer-tools">
                        <Formatting
                            editor={editor}
                            active={active}
                            refresh={refresh}
                            link={openLink}
                            compact
                        />
                    </div>
                )}
                {message && (
                    <Alert tone="error" dismissible={false}>
                        {message}
                    </Alert>
                )}
                <Plate
                    editor={editor}
                    onSelectionChange={refresh}
                    onValueChange={({ value: next }) => {
                        onChange(answerValue(next));
                        refresh();
                        warn("");
                    }}
                >
                    <PlateContent
                        className="fp-body fp-answer-body flatpage-prose rich-text"
                        id={id}
                        ref={body}
                        aria-label={label}
                        aria-required={true}
                        aria-invalid={!!error}
                        aria-describedby={error ? id + "-error" : undefined}
                        readOnly={!!link}
                        onPaste={(event) => {
                            event.preventDefault();
                            if (!link)
                                insertClipboard(
                                    editor,
                                    event.clipboardData,
                                    true,
                                );
                            return true;
                        }}
                        onDrop={(event) => {
                            event.preventDefault();
                            return true;
                        }}
                    />
                </Plate>
            </div>
            {error && <FieldErrors id={id + "-error"} errors={[error]} />}
        </Field>
    );
}
