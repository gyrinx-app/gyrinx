import { Button, FormActions } from "../../../ui";

export default function Example() {
    return (
        <FormActions
            cancelUrl="#"
            submitLabel="Save"
            secondary={
                <Button type="submit" name="act" value="remove-override">
                    Remove override
                </Button>
            }
        />
    );
}
