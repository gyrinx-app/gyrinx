import { useEffect, useRef, useState, type MouseEvent } from "react";

import {
    ButtonLink,
    campaignViewHref,
    FieldErrors,
    runCampaignDialog,
    useCampaignDialogRequests,
    type ButtonLinkVariant,
} from "../../ui";

type Props = {
    href: string;
    label: string;
    variant: ButtonLinkVariant;
    className: string;
    dialog?: boolean;
};
export function CampaignViewLink(
    props: Props & {
        onOpenDialog?: (href: string) => Promise<unknown>;
    },
) {
    const [search, setSearch] = useState(window.location.search);
    const [error, setError] = useState(false);
    const opening = useRef(false);
    const { pending, requests } = useCampaignDialogRequests();
    const [busy, setBusy] = useState(false);
    useEffect(() => {
        const update = () => setSearch(window.location.search);
        window.addEventListener("popstate", update);
        window.addEventListener("n26:location-changed", update);
        return () => {
            window.removeEventListener("popstate", update);
            window.removeEventListener("n26:location-changed", update);
        };
    }, []);
    const href = campaignViewHref(props.href, search);
    async function open(event: MouseEvent<HTMLAnchorElement>) {
        if (
            !props.dialog ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        event.preventDefault();
        if (opening.current || requests.current.size) return;
        opening.current = true;
        setBusy(true);
        setError(false);
        try {
            await runCampaignDialog(() => props.onOpenDialog?.(href));
        } catch {
            setError(true);
        } finally {
            opening.current = false;
            setBusy(false);
        }
    }
    return (
        <>
            <ButtonLink
                href={href}
                size="sm"
                variant={props.variant}
                className={props.className}
                busy={busy}
                aria-disabled={props.dialog && pending}
                onClick={open}
            >
                <span className="truncate">{props.label}</span>
            </ButtonLink>
            {error && (
                <FieldErrors
                    errors={[
                        "The form could not load. Reload the page and try again.",
                    ]}
                />
            )}
        </>
    );
}
