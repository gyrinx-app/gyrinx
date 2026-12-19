import { SectionHeading, Stack, Text } from "../../../ui";

export default function Example() {
    return (
        <Stack>
            <SectionHeading level={3}>Open awards</SectionHeading>
            <Text variant="supporting">
                Record credits awarded for the current phase.
            </Text>
        </Stack>
    );
}
