import { ActionBar, Button, Link, Stack } from "../../../ui";

export default function Example() {
    return (
        <Stack spacing="roomy">
            <ActionBar spaced={false}>
                <div className="n26-action-links flex flex-wrap items-center">
                    <Link href="#">Log action</Link>
                    <Link href="#">View all</Link>
                </div>
            </ActionBar>
            <ActionBar
                spaced={false}
                trailing={
                    <Button variant="text" size="sm">
                        Manage
                    </Button>
                }
            >
                <div className="n26-action-links flex flex-wrap items-center">
                    <Link href="#">Attributes</Link>
                    <Link href="#">Resources</Link>
                    <Link href="#">Add gangs</Link>
                </div>
            </ActionBar>
        </Stack>
    );
}
