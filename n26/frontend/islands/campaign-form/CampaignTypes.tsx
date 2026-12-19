import { useRef, useState, type MouseEvent } from "react";
import {
    ButtonLink,
    FormSection,
    InlineError,
    Link,
    SectionHeading,
    SplitRow,
    Text,
    showSuccessToast,
} from "../../ui";
import {
    EditAssetType,
    type EditAssetTypeProps,
} from "../../campaign-settings/EditAssetType";
import type { AssetTypeSettings } from "../../campaign-settings/settings";

export function CampaignTypes(
    initial: AssetTypeSettings & { onPending?: (pending: boolean) => void },
) {
    const [settings, setSettings] = useState(initial);
    const [editor, setEditor] = useState<EditAssetTypeProps>();
    const [loading, setLoading] = useState("");
    const [error, setError] = useState("");
    const busy = useRef(false);
    async function load(href: string) {
        if (busy.current) return;
        busy.current = true;
        setError("");
        setLoading(href);
        try {
            const response = await fetch(href, {
                headers: { Accept: "application/json" },
                cache: "no-store",
                redirect: "error",
            });
            if (!response.ok) throw new Error();
            const page = await response.json();
            if (
                page?.action !== href ||
                !page?.commandHref ||
                !page?.fields?.label_singular ||
                !page?.csrfToken ||
                !(page?.values?.snapshot || page?.values?.request_key)
            )
                throw new Error();
            setEditor(page);
        } catch {
            setError("The form could not load. Try again or reload the page.");
        } finally {
            busy.current = false;
            setLoading("");
        }
    }
    function open(event: MouseEvent<HTMLAnchorElement>, href: string) {
        if (
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        event.preventDefault();
        event.currentTarget.focus({ preventScroll: true });
        void load(href);
    }
    function close() {
        setEditor(undefined);
    }
    return (
        <FormSection boxed>
            <SplitRow>
                <SectionHeading level={2}>Asset types</SectionHeading>
                <ButtonLink
                    href={settings.addHref}
                    variant="primary"
                    size="sm"
                    busy={loading === settings.addHref}
                    onClick={(event) => open(event, settings.addHref)}
                >
                    Add asset type
                </ButtonLink>
            </SplitRow>
            {error && <InlineError>{error}</InlineError>}
            {settings.types.length ? (
                <ul
                    className="divide-y divide-box-border"
                    aria-busy={!!loading}
                >
                    {settings.types.map((item) => (
                        <li
                            key={item.href}
                            className="py-3 first:pt-0 last:pb-0"
                        >
                            <SplitRow>
                                <div className="min-w-0 flex-1 wrap-anywhere">
                                    <Text variant="strong">{item.label}</Text>
                                    <Text variant="supporting">
                                        {item.plural} · {item.ownership}
                                        {item.group && " · " + item.group}
                                    </Text>
                                </div>
                                <Link
                                    href={item.href}
                                    aria-label={"Edit " + item.label}
                                    onClick={(event) => open(event, item.href)}
                                >
                                    {loading === item.href
                                        ? "Loading…"
                                        : "Edit"}
                                </Link>
                            </SplitRow>
                        </li>
                    ))}
                </ul>
            ) : (
                <Text variant="supporting">
                    This campaign has no asset types of its own yet.
                </Text>
            )}
            {settings.shared && (
                <Text variant="supporting">{settings.shared}</Text>
            )}
            {editor && (
                <EditAssetType
                    onPending={initial.onPending}
                    {...editor}
                    onDismiss={close}
                    onReview={() => {
                        close();
                        void load(editor.action);
                    }}
                    onSaved={(next, message) => {
                        setSettings(next);
                        close();
                        showSuccessToast(message);
                    }}
                />
            )}
        </FormSection>
    );
}
