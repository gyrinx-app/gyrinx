import { Alert, ButtonLink } from "../../../ui";

export default function Example() {
    return (
        <Alert title="Unlimited credits" dismissible={false}>
            <ButtonLink variant="subtle" href="#">
                Use a custom budget
            </ButtonLink>
        </Alert>
    );
}
