import { ActionBar, ActionLinks, Button, Link, Stack } from "../../../ui";

export default function Example() {
    return (
        <Stack spacing="roomy">
            <ActionBar spaced={false}>
                <ActionLinks>
                    <Link href="#">Log action</Link>
                    <Link href="#">View all</Link>
                </ActionLinks>
            </ActionBar>
            <ActionBar
                spaced={false}
                trailing={
                    <Button variant="text" size="sm">
                        Manage
                    </Button>
                }
            >
                <ActionLinks>
                    <Link href="#">Attributes</Link>
                    <Link href="#">Resources</Link>
                    <Link href="#">Add gangs</Link>
                </ActionLinks>
            </ActionBar>
        </Stack>
    );
}
