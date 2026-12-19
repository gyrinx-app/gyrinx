import { Link, Text } from "../../../ui";

export default function Example() {
    return (
        <>
            <Text variant="inherit">
                <Link href="/n26/design/">Back to the overview</Link>
            </Text>
            <Text variant="inherit">Not a link — no href</Text>
        </>
    );
}
