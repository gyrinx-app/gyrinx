import { Button, ButtonLink, Icon, InlineGroup, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <InlineGroup variant="stretch">
                <ButtonLink href="#" variant="ghost" size="sm">
                    <Icon name="plus" strokeWidth={1.7} />
                    Add phase
                </ButtonLink>
                <ButtonLink href="#" size="sm">
                    Schedule settings
                </ButtonLink>
                <ButtonLink href="#" variant="primary" size="sm">
                    Advance cycle
                </ButtonLink>
            </InlineGroup>
            <InlineGroup>
                <Button size="xs">
                    <Icon name="pencil" className="size-3" strokeWidth={1.7} />
                    Edit
                </Button>
                <Button size="sm">
                    <Icon name="plus" strokeWidth={1.7} />
                    Add step
                </Button>
                <Button>
                    <Icon name="check" strokeWidth={1.7} />
                    Confirm
                </Button>
                <Button variant="primary" size="sm" busy>
                    <Icon name="plus" strokeWidth={1.7} />
                    Add step
                </Button>
            </InlineGroup>
            <Text variant="small">
                Follow the{" "}
                <ButtonLink href="#" variant="text">
                    <Icon name="arrow-right" strokeWidth={1.7} /> next step
                </ButtonLink>{" "}
                to continue.
            </Text>
        </>
    );
}
