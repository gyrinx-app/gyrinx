import { Link, Text } from "../../../ui";

export default function Example() {
    return (
        <Text variant="small" className="max-w-md">
            Explore{" "}
            <Link href="https://django-cotton.com/ui" underline="always">
                django-cotton-ui
            </Link>{" "}
            controls in{" "}
            <Link href="/n26/design/#compositions" underline="always">
                Compositions
            </Link>{" "}
            and use the{" "}
            <Link href="/n26/design/theming/" underline="always" tone="muted">
                theming page
            </Link>{" "}
            to compare colour presets.
        </Text>
    );
}
