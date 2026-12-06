import { useRef, useState, type MouseEvent } from "react";

/** Let the surrounding sheet open a confirmation while React owns the control. */
export function useSheetDialog(enabled: boolean) {
    const pendingRequest = useRef(false);
    const [pending, setPending] = useState(false);

    function openSheetDialog(event: MouseEvent<HTMLAnchorElement>) {
        if (
            !enabled ||
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        if (pendingRequest.current) {
            event.preventDefault();
            return;
        }
        const link = event.currentTarget;
        const request = new CustomEvent("n26:sheet-dialog", {
            bubbles: true,
            cancelable: true,
            detail: {
                complete() {
                    pendingRequest.current = false;
                    setPending(false);
                },
            },
        });
        // With no sheet listener, the original link remains a native navigation.
        if (link.dispatchEvent(request)) return;
        event.preventDefault();
        pendingRequest.current = true;
        setPending(true);
    }

    return { pending, openSheetDialog };
}
