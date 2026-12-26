import { useState } from "react";
import {
    Alert,
    Button,
    ButtonLink,
    Icon,
    InlineError,
    Link,
    showSuccessToast,
} from "../../ui";
import { CommandError, postForm } from "../../http/command";
import type { Sheet, Budget } from "./sheet";
import type { Actions } from "./useSheet";

function BudgetNotice({
    notice,
    csrfToken,
    controls,
}: {
    notice: Budget;
    csrfToken: string;
    controls: Actions;
}) {
    const [error, setError] = useState("");
    const [pending, setPending] = useState(false);
    async function dismiss() {
        if (pending) return;
        setError("");
        setPending(true);
        try {
            const { status, data } = await postForm(
                notice.dismissHref,
                new URLSearchParams({ notice_signature: notice.signature }),
                csrfToken,
            );
            if (status === 200 && typeof data.message === "string") {
                showSuccessToast(data.message);
                controls.dismissBudget(notice.signature);
            } else if (status === 409) {
                controls.review();
            } else {
                setError("The notice could not be dismissed. Try again.");
            }
        } catch (e) {
            setError(
                e instanceof CommandError
                    ? e.message
                    : "The notice could not be dismissed. Try again.",
            );
        } finally {
            setPending(false);
        }
    }
    return (
        <Alert
            title={notice.title}
            tone={notice.variant}
            className="relative pr-12"
            dismissible={false}
        >
            <Button
                aria-label="Dismiss budget notice"
                size="xs"
                compact
                variant="ghost"
                className="absolute right-2 top-2"
                onClick={dismiss}
                busy={pending}
            >
                <Icon name="x" className="size-4" />
            </Button>
            {error && <InlineError>{error}</InlineError>}
            <p>{notice.lead}</p>
            {notice.customHref && (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                    {notice.useHref && (
                        <Button
                            variant="success"
                            onClick={() => controls.decide("budget")}
                            busy={controls.pending === "budget"}
                        >
                            Use campaign budget — {notice.amount}¢
                        </Button>
                    )}
                    <ButtonLink variant="subtle" href={notice.customHref}>
                        Use a custom budget
                    </ButtonLink>
                </div>
            )}
        </Alert>
    );
}

export function Notices({
    sheet,
    controls,
}: {
    sheet: Sheet;
    controls: Actions;
}) {
    return (
        <>
            {sheet.tactics && (
                <Alert title="Too many Gang Tactics" tone="warning">
                    {sheet.tactics}{" "}
                    <Link href={sheet.links.tactics}>See Gang Tactics</Link>
                </Alert>
            )}
            {sheet.budget && (
                <BudgetNotice
                    key={sheet.budget.signature}
                    notice={sheet.budget}
                    csrfToken={sheet.csrfToken}
                    controls={controls}
                />
            )}
        </>
    );
}
