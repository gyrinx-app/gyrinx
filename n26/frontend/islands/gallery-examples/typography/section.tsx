import { SectionHeading, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <SectionHeading level={2}>Set up your campaign</SectionHeading>
            <SectionHeading level={3} variant="compact">
                Manage your campaign
            </SectionHeading>
            <Text variant="supporting">Invite players before play begins.</Text>
            <Text as="span" variant="small">
                Campaign settings
            </Text>
        </>
    );
}
