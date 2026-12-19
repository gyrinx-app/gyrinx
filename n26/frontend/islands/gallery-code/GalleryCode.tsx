import { useEffect, useState } from "react";
import {
    Button,
    InlineError,
    InlineGroup,
    Link,
    StatusText,
    Text,
} from "../../ui";

export type GalleryCodeProps = {
    panelId: string;
    title: string;
    alternate?: {
        label: "React" | "Cotton";
        href: string;
        sourceHref: string;
    };
};

export function GalleryCode({
    panelId,
    title,
    alternate,
    initiallyOpen,
    onToggle,
    readCode,
}: GalleryCodeProps & {
    initiallyOpen: boolean;
    onToggle: (open: boolean) => void;
    readCode: () => string;
}) {
    const [open, setOpen] = useState(initiallyOpen);
    const [copy, setCopy] = useState<"idle" | "pending" | "copied" | "failed">(
        "idle",
    );

    useEffect(() => {
        if (copy !== "copied") return;
        const timer = window.setTimeout(() => setCopy("idle"), 2000);
        return () => window.clearTimeout(timer);
    }, [copy]);

    function showCode(show: boolean) {
        setOpen(show);
        onToggle(show);
        if (!show && copy === "failed") setCopy("idle");
    }

    async function copyCode() {
        if (copy === "pending") return;
        setCopy("pending");
        try {
            await navigator.clipboard.writeText(readCode());
            setCopy("copied");
        } catch {
            showCode(true);
            setCopy("failed");
        }
    }

    return (
        <>
            <InlineGroup role="group" aria-label={title}>
                {alternate && (
                    <nav aria-label={`${title} implementation`}>
                        <InlineGroup>
                            {(["React", "Cotton"] as const).map((label) =>
                                alternate.label === label ? (
                                    <Link
                                        key={label}
                                        tone="muted"
                                        href={
                                            open
                                                ? alternate.sourceHref
                                                : alternate.href
                                        }
                                        className="inline-flex min-h-7 items-center border-b-2 border-transparent"
                                    >
                                        <Text as="span" variant="fine">
                                            {label}
                                        </Text>
                                    </Link>
                                ) : (
                                    <Text
                                        key={label}
                                        as="span"
                                        variant="compactLabel"
                                        aria-current="page"
                                        className="inline-flex min-h-7 items-center border-b-2 border-accent"
                                    >
                                        {label}
                                    </Text>
                                ),
                            )}
                        </InlineGroup>
                    </nav>
                )}
                <InlineGroup>
                    <Button
                        variant="ghost"
                        size="xs"
                        className="min-w-20"
                        aria-controls={panelId}
                        aria-expanded={open}
                        onClick={() => showCode(!open)}
                    >
                        {open ? "Hide code" : "Code"}
                    </Button>
                    <Button
                        variant="ghost"
                        size="xs"
                        className="min-w-16"
                        busy={copy === "pending"}
                        aria-disabled={copy === "pending"}
                        onClick={copyCode}
                    >
                        {copy === "copied" ? "Copied" : "Copy"}
                    </Button>
                </InlineGroup>
            </InlineGroup>
            <StatusText className="sr-only">
                {copy === "copied" && "Code copied."}
            </StatusText>
            {copy === "failed" && (
                <InlineError>
                    Could not copy. Select the code and copy it manually.
                </InlineError>
            )}
        </>
    );
}
