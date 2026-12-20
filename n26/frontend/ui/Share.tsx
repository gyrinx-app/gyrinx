import { useEffect, useId, useRef, useState, type MouseEvent } from "react";
import cotton from "../generated/cotton.json";
import { useQueryHref } from "../runtime/useQueryHref";
import {
    Button,
    ButtonLink,
    type ButtonLinkSize,
    type ButtonLinkVariant,
    Dialog,
    Field,
    FormActions,
    Icon,
    Textarea,
} from ".";
import { useAnchoredPlacement } from "./anchoredPanel";
import { StatusText } from "./Typography";

export type ShareProps = {
    url: string;
    label?: string;
    compact?: boolean;
    message: string;
    size: ButtonLinkSize;
    variant: ButtonLinkVariant;
    queryKeys?: string[];
};

const COPIED_FOR_MS = 4000;
// These overrides hold the control to 20px so it sits on a breadcrumb row.
const FIT = "!inline-flex min-h-5 items-center gap-1.5 !py-px";

export const shareNavigation = {
    assign(url: string) {
        window.location.assign(url);
    },
};

function isAbort(error: unknown) {
    return (
        typeof error === "object" &&
        error !== null &&
        "name" in error &&
        error.name === "AbortError"
    );
}

export function Share({
    url,
    message,
    size,
    variant,
    label = "Share",
    compact = true,
    queryKeys,
}: ShareProps) {
    const href = useQueryHref(url, queryKeys);
    const triggerId = useId();
    const fieldId = useId();
    const [manualUrl, setManualUrl] = useState<string | null>(null);
    const selectedLink = useRef<HTMLTextAreaElement>(null);
    const latest = useRef(0);
    const [copied, setCopied] = useState(false);
    const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
    const trigger = useRef<HTMLAnchorElement>(null);
    const notice = useRef<HTMLSpanElement>(null);
    const position = useAnchoredPlacement({
        open: copied,
        trigger,
        panel: notice,
        width: "content",
        align: "end",
        preferredSide: "top",
        gap: 8,
    });

    useEffect(
        () => () => {
            latest.current++;
            if (timer.current !== null) clearTimeout(timer.current);
        },
        [],
    );

    useEffect(() => {
        if (manualUrl) {
            selectedLink.current?.focus();
            selectedLink.current?.select();
        }
    }, [manualUrl]);

    function showCopied() {
        setCopied(true);
        if (timer.current !== null) clearTimeout(timer.current);
        timer.current = setTimeout(() => setCopied(false), COPIED_FOR_MS);
    }

    async function share(absoluteUrl: string) {
        const attempt = ++latest.current;
        setCopied(false);
        const data = { url: absoluteUrl };
        try {
            const open = navigator.share?.bind(navigator);
            if (open && navigator.canShare?.(data) !== false) {
                await open(data);
                return;
            }
        } catch (error) {
            if (isAbort(error)) return;
        }
        if (attempt !== latest.current) return;

        try {
            const clipboard = navigator.clipboard;
            if (clipboard?.writeText) {
                await clipboard.writeText(absoluteUrl);
                if (attempt === latest.current) showCopied();
                return;
            }
        } catch {
            // Clipboard access can be blocked even when the API is available.
        }
        if (attempt !== latest.current) return;

        const target = new URL(absoluteUrl);
        if (
            target.origin === location.origin &&
            target.pathname === location.pathname
        ) {
            setManualUrl(absoluteUrl);
        } else {
            shareNavigation.assign(absoluteUrl);
        }
    }

    function onClick(event: MouseEvent<HTMLAnchorElement>) {
        const link = event.currentTarget;
        // Leave modified clicks and other-window targets to the browser.
        if (
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        if (link.target && link.target !== "_self") return;
        event.preventDefault();
        // Use the browser-resolved absolute URL for sharing and clipboard fallback.
        void share(link.href);
    }

    return (
        <>
            <ButtonLink
                ref={trigger}
                id={triggerId}
                href={href}
                size={size}
                variant={variant}
                aria-label={label}
                className={compact ? FIT : "inline-flex items-center gap-1.5"}
                onClick={onClick}
            >
                <Icon name="share-2" className="size-3.5" strokeWidth={1.7} />
                <span className={compact ? "hidden sm:inline" : undefined}>
                    {label}
                </span>
            </ButtonLink>
            {/* Keep the live region mounted and out of the breadcrumb layout. */}
            <span
                ref={notice}
                className={
                    copied
                        ? `${cotton.tooltip.small} pointer-events-none fixed wrap-anywhere whitespace-normal`
                        : "sr-only"
                }
                style={copied ? position : undefined}
            >
                <StatusText as="span" variant="fine">
                    {copied ? message : ""}
                </StatusText>
            </span>
            {manualUrl && (
                <Dialog
                    title={label}
                    returnFocusId={triggerId}
                    onDismiss={() => setManualUrl(null)}
                    onSubmit={(event) => {
                        event.preventDefault();
                        setManualUrl(null);
                    }}
                >
                    <Field
                        htmlFor={fieldId}
                        label="Link"
                        description="Copy this link to share it."
                    >
                        <Textarea
                            ref={selectedLink}
                            rows={3}
                            className="h-auto! resize-none"
                            value={manualUrl}
                            readOnly
                        />
                    </Field>
                    <FormActions>
                        <Button type="submit">Close</Button>
                    </FormActions>
                </Dialog>
            )}
        </>
    );
}
