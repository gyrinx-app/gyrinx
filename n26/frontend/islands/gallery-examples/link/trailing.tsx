import { Icon, Link, Text } from "../../../ui";

export default function Example() {
    return (
        <Text variant="inherit">
            <Link
                href="https://django-cotton.com/ui"
                underline="always"
                className="inline-flex items-center gap-1"
                trailing={
                    <Icon
                        name="external-link"
                        className="size-3.5"
                        strokeWidth={2}
                    />
                }
            >
                django-cotton-ui
            </Link>
        </Text>
    );
}
