import { Badge, InlineGroup, SectionHeading, Stack, Text } from "../ui";

export type Rule = { title: string; summary: string; timing: string };

export function AllianceRules({
    benefits,
    drawbacks,
}: {
    benefits: Rule[];
    drawbacks: Rule[];
}) {
    if (!benefits.length && !drawbacks.length) return null;
    return (
        <details className="open:pb-3">
            <summary className="cursor-pointer py-3">
                <Text variant="strong" as="span">
                    Alliance rules
                </Text>
            </summary>
            <Stack>
                <Rules title="Benefits" rules={benefits} />
                <Rules title="Drawbacks" rules={drawbacks} />
            </Stack>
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
                    <Text variant="body">{rule.summary}</Text>
                </Stack>
            ))}
        </Stack>
    );
}
