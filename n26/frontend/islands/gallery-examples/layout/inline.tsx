import { Button, InlineGroup, Text } from "../../../ui";

export default function Example() {
    return (
        <InlineGroup>
            <Button>Select all</Button>
            <Button>Clear</Button>
            <Text as="span" variant="supporting">
                2 selected
            </Text>
        </InlineGroup>
    );
}
