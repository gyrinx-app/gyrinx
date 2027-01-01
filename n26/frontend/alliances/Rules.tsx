import { Badge, InlineGroup, SectionHeading, Stack, Text } from "../ui";

export type Rule = { title: string; summary: string; timing: string };

export function AllianceRules({
    benefits,
    drawbacks,
    compact = false,
}: {
    benefits: Rule[];
    drawbacks: Rule[];
    compact?: boolean;
}) {
    if (!benefits.length && !drawbacks.length) return null;
    return (
        <details className="open:pb-3">
            <Text
                as="summary"
                variant={compact ? "small" : "body"}
                className="cursor-pointer py-3"
            >
                Alliance rules
            </Text>
            <Text as="div" variant={compact ? "fine" : "small"}>
                <Stack>
                    <Rules title="Benefits" rules={benefits} />
                    <Rules title="Drawbacks" rules={drawbacks} />
                </Stack>
            </Text>
        </details>
    );
}

export function Rules({ title, rules }: { title: string; rules: Rule[] }) {
    if (!rules.length) return null;
    return (
        <Stack as="section">
            <SectionHeading level={3} variant="card">
                {title}
            </SectionHeading>
            {rules.map((rule, index) => (
                <Stack key={index} spacing="tight">
                    <InlineGroup>
                        {rule.title && (
                            <Text variant="strong">{rule.title}</Text>
                        )}
                        {rule.timing && (
                            <Badge color="ink">{rule.timing}</Badge>
                        )}
                    </InlineGroup>
                    <Text variant="inherit">{rule.summary}</Text>
                </Stack>
            ))}
        </Stack>
    );
}
