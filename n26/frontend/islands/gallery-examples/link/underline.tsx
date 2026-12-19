import { Link, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <Text variant="inherit">
                <Link href="/n26/design/" underline="hover">
                    Underline on hover
                </Link>
            </Text>
            <Text variant="inherit">
                <Link href="/n26/design/" underline="always">
                    Always underlined
                </Link>
            </Text>
            <Text variant="inherit">
                <Link href="/n26/design/" underline="dashed">
                    Dashed underline for an explanation
                </Link>
            </Text>
            <Text variant="inherit">
                <Link href="/n26/design/" underline="none">
                    Never underlined
                </Link>
            </Text>
        </>
    );
}
