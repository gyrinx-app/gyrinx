import { Button, ButtonLink, FormActions } from "../../../ui";

export default function Example() {
    return (
        <FormActions issueCount={2}>
            <ButtonLink href="#" variant="ghost">
                Cancel
            </ButtonLink>
            <Button type="submit" variant="success">
                Save
            </Button>
        </FormActions>
    );
}
