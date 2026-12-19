import { Button, ButtonLink, FormActions } from "../../../ui";

export default function Example() {
    return (
        <FormActions>
            <ButtonLink href="#" variant="ghost">
                Cancel
            </ButtonLink>
            <Button type="submit" variant="success">
                Create gang
            </Button>
        </FormActions>
    );
}
