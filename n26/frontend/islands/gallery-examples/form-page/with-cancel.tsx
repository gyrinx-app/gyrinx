import { useState } from "react";
import {
    Alert,
    Button,
    ButtonLink,
    FormActions,
    StatusText,
    WorkflowPage,
} from "../../../ui";

export default function Example() {
    const [message, setMessage] = useState("");
    return (
        <WorkflowPage
            title="Delete The Ashen Choir?"
            lead="Escher — 4 fighters, 640¢ rating."
            breadcrumb={null}
            onSubmit={(event) => {
                event.preventDefault();
                setMessage("Example complete. No gang was deleted.");
            }}
            footer={
                <FormActions>
                    <ButtonLink
                        href="#"
                        variant="ghost"
                        onClick={(event) => {
                            event.preventDefault();
                            setMessage("Deletion cancelled.");
                        }}
                    >
                        Cancel
                    </ButtonLink>
                    <Button type="submit" variant="danger">
                        Delete gang
                    </Button>
                </FormActions>
            }
        >
            <Alert
                tone="warning"
                title="You cannot undo this"
                dismissible={false}
            >
                Deleting takes The Ashen Choir out of your gangs. Its fighters
                and everything they carry go with it.
            </Alert>
            {message && <StatusText>{message}</StatusText>}
        </WorkflowPage>
    );
}
