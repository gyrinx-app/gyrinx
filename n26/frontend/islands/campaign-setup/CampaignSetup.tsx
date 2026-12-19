import { useState } from "react";
import {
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
    items: { label: string; href: string; complete: boolean }[];
};

export function CampaignSetup({
    storageKey,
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
    if (dismissed) return null;
    return (
        <Card>
            <Stack as="section" aria-label="Campaign setup">
                <SplitRow>
                    <SectionHeading level={2}>Campaign setup</SectionHeading>
                    <Button
                        size="xs"
                        variant="ghost"
                        className="inline-flex! size-6! items-center justify-center p-0!"
                        aria-label="Dismiss setup checklist"
                        onClick={() => {
                            try {
                                localStorage.setItem(storageKey, "dismissed");
                            } catch {
                                /* Dismissal still works for this visit. */
                            }
                            setDismissed(true);
                        }}
                    >
                        <Icon name="x" className="size-4" />
                    </Button>
                </SplitRow>
                <ul className="flex flex-col gap-y-2 md:flex-row md:flex-wrap md:gap-x-6">
                    {items.map((item) => (
                        <li
                            key={item.label}
                            className="flex items-center gap-2"
                        >
                            <Icon
                                name={item.complete ? "circle-check" : "circle"}
                                className="size-4 shrink-0"
                                tone={item.complete ? "accent" : "muted"}
                                label={item.complete ? "Complete" : "To do"}
                            />
                            <Text as="span" variant="small">
                                <Link
                                    href={item.href}
                                    className="inline-flex min-h-6 items-center"
                                    tone={item.complete ? "muted" : "accent"}
                                >
                                    {item.label}
                                </Link>
                            </Text>
                        </li>
                    ))}
                </ul>
            </Stack>
        </Card>
    );
}
