import { useState } from "react";
import {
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
            <section
                aria-label="Set up your campaign"
                className="relative grid gap-6 md:grid-cols-2"
            >
                <Stack>
                    <SectionHeading level={2}>
                        Set up your campaign
                    </SectionHeading>
                    <Stack spacing="compact" as="ul">
                        {items.map((item) => (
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
                                        tone={
                                            item.complete ? "muted" : "accent"
                                        }
                                    >
                                        {item.label}
                                    </Link>
                                </Text>
                            </li>
                        ))}
                    </Stack>
                </Stack>
                <div className="space-y-2 pr-7 md:border-l md:border-box-border md:pl-6">
                    <SectionHeading level={3} variant="compact">
                        Manage your campaign
                    </SectionHeading>
                    <Text variant="supporting">
                        As arbitrator, you set the campaign rules and keep play
                        moving. Invite players to bring their gangs, organise
                        the schedule and prepare territories before play begins.
                    </Text>
                    <Text variant="supporting">
                        Use the campaign menu to change settings and open its
                        pages. Battles, territory changes and dice rolls appear
                        in the activity log.
                    </Text>
                </div>
                <Button
                    size="xs"
                    variant="ghost"
                    className="absolute right-0 top-0 inline-flex! size-6! items-center justify-center p-0!"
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
            </section>
        </Card>
    );
}
