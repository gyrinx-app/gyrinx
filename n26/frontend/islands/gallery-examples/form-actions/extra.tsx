import { Button, ButtonLink, FormActions } from "../../../ui";

export default function Example() {
    return (
        <FormActions>
            <ButtonLink href="#" variant="ghost">
                Cancel
            </ButtonLink>
            <Button type="submit" name="action" value="draft">
                Save as draft
            </Button>
            <Button type="submit" variant="success">
                Publish
            </Button>
        </FormActions>
    );
}
