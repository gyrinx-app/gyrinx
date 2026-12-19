import { Link, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <Text variant="inherit">
                <Link href="/n26/design/">Accent, the default</Link>
            </Text>
            <Text variant="inherit">
                <Link href="/n26/design/" tone="muted">
                    Muted, for secondary links
                </Link>
            </Text>
            <Text variant="error">
                In red text,{" "}
                <Link href="/n26/design/" tone="current" underline="always">
                    the link stays red
                </Link>
            </Text>
        </>
    );
}
