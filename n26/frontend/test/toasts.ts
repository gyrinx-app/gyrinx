import { onTestFinished } from "vitest";

export function captureSuccessToasts() {
    const messages: string[] = [];
    function capture(event: Event) {
        if (event instanceof CustomEvent && event.detail.variant === "success")
            messages.push(event.detail.message);
    }
    window.addEventListener("toast", capture);
    onTestFinished(() => window.removeEventListener("toast", capture));
    return messages;
}
