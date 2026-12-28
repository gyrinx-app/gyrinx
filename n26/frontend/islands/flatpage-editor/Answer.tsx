import { Fragment, type ReactNode } from "react";
import { ElementApi, NodeApi, type Descendant, type TElement } from "platejs";
import { highlightColour } from "./appearance";

export type Answer = string | TElement[];

export function answerText(value: Answer) {
    return typeof value === "string"
        ? value
        : value.map((block) => NodeApi.string(block)).join("\n");
}

const tags = {
    bold: "strong",
    italic: "em",
    underline: "u",
    strikethrough: "s",
    code: "code",
    subscript: "sub",
    superscript: "sup",
} as const;

// Inactive answers are ordinary React content, without a Plate instance per slide.
function content(node: Descendant): ReactNode {
    if (ElementApi.isElement(node)) {
        const children = node.children.map((child, i) => (
            <Fragment key={i}>{content(child)}</Fragment>
        ));
        switch (node.type) {
            case "a":
                return (
                    <span title={String(node.href)} className="fp-link">
                        {children}
                    </span>
                );
            case "p":
                return <p>{children}</p>;
            case "ul":
                return <ul>{children}</ul>;
            case "ol":
                return <ol>{children}</ol>;
            case "li":
                return <li>{children}</li>;
            default:
                return children;
        }
    }
    let text: ReactNode = node.text;
    for (const [name, Tag] of Object.entries(tags)) {
        if (node[name]) text = <Tag>{text}</Tag>;
    }
    const colour = highlightColour(node.highlight);
    return colour ? (
        <mark
            className={colour === "yellow" ? undefined : "highlight-" + colour}
        >
            {text}
        </mark>
    ) : (
        text
    );
}

export function AnswerContent({ value }: { value: Answer }) {
    return typeof value === "string" ? (
        <p>{value}</p>
    ) : (
        <>
            {value.map((block, i) => (
                <Fragment key={i}>{content(block)}</Fragment>
            ))}
        </>
    );
}
