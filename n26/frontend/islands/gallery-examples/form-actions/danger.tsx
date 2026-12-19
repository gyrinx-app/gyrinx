import { Button, ButtonLink, FormActions } from "../../../ui";

export default function Example() {
    return (
        <FormActions>
            <ButtonLink href="#" variant="ghost">
                Cancel
            </ButtonLink>
            <Button type="submit" variant="danger">
                Delete gang
            </Button>
        </FormActions>
    );
}
