import { createElement, type ReactNode } from "react";

export type RichTextNode =
    | string
    | {
          tag: string;
          attributes: Record<string, string | Record<string, string>>;
          children: RichTextNode[];
      };

function renderNode(node: RichTextNode, index: number): ReactNode {
    if (typeof node === "string") return node;
    const props = { ...node.attributes, key: index };
    return node.children.length
        ? createElement(node.tag, props, node.children.map(renderNode))
        : createElement(node.tag, props);
}

/** Render the element tree projected by the server's rich text sanitiser. */
export function RichText({
    content,
    className = "rich-text mt-1 text-sm",
}: {
    content: RichTextNode[];
    className?: string;
}) {
    return <div className={className}>{content.map(renderNode)}</div>;
}
