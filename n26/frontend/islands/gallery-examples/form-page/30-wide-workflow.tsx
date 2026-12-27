import { useState } from "react";
import {
    Button,
    FlowProgress,
    FormActions,
    FormSection,
    RadioCard,
    RadioCards,
    Text,
    WorkflowPage,
} from "../../../ui";

export default function Example() {
    const [choice, setChoice] = useState("Lasgun");
    const [review, setReview] = useState(false);
    return (
        <WorkflowPage
            fullWidth
            title="Choose equipment"
            breadcrumb={null}
            onSubmit={(event) => event.preventDefault()}
            progress={
                <FlowProgress
                    layout="sidebar"
                    steps={[
                        {
                            label: "Equipment",
                            current: !review,
                            complete: review,
                        },
                        { label: "Review", current: review },
                    ]}
                />
            }
            footer={
                <FormActions>
                    {review ? (
                        <Button onClick={() => setReview(false)}>Back</Button>
                    ) : (
                        <Button
                            variant="primary"
                            onClick={() => setReview(true)}
                        >
                            Review equipment
                        </Button>
                    )}
                </FormActions>
            }
        >
            <FormSection boxed>
                {review ? (
                    <Text variant="body">{choice}</Text>
                ) : (
                    <RadioCards legend="Choose a weapon">
                        {["Lasgun", "Autogun", "Shotgun"].map((weapon) => (
                            <RadioCard
                                key={weapon}
                                label={weapon}
                                value={weapon}
                                name="weapon"
                                checked={choice === weapon}
                                onChange={() => setChoice(weapon)}
                            />
                        ))}
                    </RadioCards>
                )}
            </FormSection>
        </WorkflowPage>
    );
}
