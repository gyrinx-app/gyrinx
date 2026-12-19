import { useId } from "react";
import { Button, SectionHeading, SplitRow, Stack, Text } from "../../../ui";

export default function Example() {
    const titleId = useId();
    return (
        <Stack as="section" spacing="compact" aria-labelledby={titleId}>
            <SplitRow>
                <SectionHeading id={titleId} level={3}>
                    Cycle schedule
                </SectionHeading>
                <Button variant="ghost">Edit</Button>
            </SplitRow>
            <Text variant="supporting">
                Check the dates before starting the campaign.
            </Text>
        </Stack>
    );
}
