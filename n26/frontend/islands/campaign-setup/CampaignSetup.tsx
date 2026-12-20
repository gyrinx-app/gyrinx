import { useId, useState } from "react";
import {
    InlineGroup,
    SplitRow,
    Stack,
    Button,
    Card,
    Icon,
    Link,
    SectionHeading,
    useCampaignChanges,
    Text,
} from "../../ui";

export type CampaignSetupProps = {
    storageKey: string;
    insideDetails?: boolean;
    items: { label: string; href: string; complete: boolean }[];
};

export function CampaignSetup({
    storageKey,
    insideDetails = false,
    items: initial,
}: CampaignSetupProps) {
    const [items, setItems] = useState(initial);
    useCampaignChanges(({ setup }) => {
        if (setup?.storageKey === storageKey)
            setItems(setup.items as CampaignSetupProps["items"]);
    });
    const [dismissed, setDismissed] = useState(() => {
        try {
            return localStorage.getItem(storageKey) === "dismissed";
        } catch {
            return false;
        }
    });
    const listId = useId();
    const [showAll, setShowAll] = useState(false);
    const remaining = items.filter((item) => !item.complete);
    const completed = items.length - remaining.length;
    // Above play, finishing a roll must not expand the whole checklist.
    const canFold = completed > 0 && !insideDetails;

    function dismiss(next: boolean) {
        setDismissed(next);
        try {
            if (next) localStorage.setItem(storageKey, "dismissed");
            else localStorage.removeItem(storageKey);
        } catch {
            // This visit still works when the browser blocks storage.
        }
    }

    if (dismissed) {
        return (
            <Button size="sm" variant="text" onClick={() => dismiss(false)}>
                Show campaign setup
            </Button>
        );
    }
    const visible = canFold && !showAll ? remaining : items;
    return (
        <Card>
            <Stack as="section" aria-label="Campaign setup">
                <SplitRow>
                    <SectionHeading level={2}>Campaign setup</SectionHeading>
                    <InlineGroup>
                        {canFold && (
                            <Button
                                size="sm"
                                variant="text"
                                aria-expanded={showAll}
                                aria-controls={
                                    visible.length ? listId : undefined
                                }
                                aria-label={
                                    showAll
                                        ? "Hide completed setup steps"
                                        : "Show completed setup steps"
                                }
                                onClick={() => setShowAll(!showAll)}
                            >
                                {completed} done
                                <Icon
                                    name="chevron-down"
                                    className={
                                        showAll ? "size-4 rotate-180" : "size-4"
                                    }
                                />
                            </Button>
                        )}
                        <Button
                            size="xs"
                            variant="ghost"
                            className="inline-flex! size-6! items-center justify-center p-0!"
                            aria-label="Dismiss setup checklist"
                            onClick={() => dismiss(true)}
                        >
                            <Icon name="x" className="size-4" />
                        </Button>
                    </InlineGroup>
                </SplitRow>
                {visible.length > 0 && (
                    <ul
                        id={listId}
                        className="flex flex-col gap-y-2 md:flex-row md:flex-wrap md:gap-x-6"
                    >
                        {visible.map((item) => (
                            <li
                                key={item.label}
                                className="flex items-center gap-2"
                            >
                                <Icon
                                    name={
                                        item.complete
                                            ? "circle-check"
                                            : "circle"
                                    }
                                    className="size-4 shrink-0"
                                    tone={item.complete ? "accent" : "muted"}
                                    label={item.complete ? "Complete" : "To do"}
                                />
                                <Text as="span" variant="small">
                                    <Link
                                        href={item.href}
                                        className="inline-flex min-h-6 items-center"
                                        tone={
                                            item.complete ? "muted" : "accent"
                                        }
                                    >
                                        {item.label}
                                    </Link>
                                </Text>
                            </li>
                        ))}
                    </ul>
                )}
            </Stack>
        </Card>
    );
}
