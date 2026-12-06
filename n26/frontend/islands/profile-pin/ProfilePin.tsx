import { useEffect, useRef, useState } from "react";
import { Button, Icon } from "../../ui";

export type ProfilePinProps = {
    actionUrl: string;
    csrfToken: string;
    edition: string;
    recordKey: string;
    name: string;
    pinned: boolean;
};

export const profilePinNavigation = { reload: () => window.location.reload() };

export function ProfilePin(props: ProfilePinProps) {
    const [pending, setPending] = useState(false);
    const submitted = useRef(false);
    useEffect(() => {
        function restore(event: PageTransitionEvent) {
            if (event.persisted && submitted.current)
                profilePinNavigation.reload();
        }
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, []);
    const label = `${props.pinned ? "Unpin" : "Pin"} ${props.name} ${props.pinned ? "from" : "to"} your profile`;
    return (
        <form
            method="post"
            action={props.actionUrl}
            onSubmit={() => {
                submitted.current = true;
                setPending(true);
            }}
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            <input type="hidden" name="edition" value={props.edition} />
            <input type="hidden" name="record_key" value={props.recordKey} />
            <input
                type="hidden"
                name="pinned"
                value={props.pinned ? "false" : "true"}
            />
            <Button
                type="submit"
                size="sm"
                variant="ghost"
                busy={pending}
                disabled={pending}
                className={`inline-flex items-center justify-center ${props.pinned ? "text-accent-text" : ""}`}
                aria-label={label}
                title={label}
                aria-pressed={props.pinned}
            >
                <Icon
                    name="pin"
                    className={`size-4 ${props.pinned ? "fill-current" : ""}`}
                />
            </Button>
        </form>
    );
}
