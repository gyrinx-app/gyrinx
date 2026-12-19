import { Button, ButtonLink, Icon, Spinner } from "../../../ui";

export default function Example() {
    return (
        <>
            <Button variant="primary" disabled>
                Disabled
            </Button>
            <ButtonLink href="https://django-cotton.com/ui">
                Link button
            </ButtonLink>
            <Button variant="primary">
                <span className="inline-flex items-center gap-2">
                    <Spinner label="Loading" tone="current" />
                    Saving…
                </span>
            </Button>
            <Button>
                <Icon name="plus" strokeWidth={1.5} />
                With icon
            </Button>
        </>
    );
}
