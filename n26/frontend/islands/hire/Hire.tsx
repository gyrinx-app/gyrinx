import {
    Breadcrumbs,
    Alert,
    Button,
    Dialog,
    FormActions,
    GangFigures,
    UserLink,
    WorkflowPage,
} from "../../ui";
import type { HireProps } from "./types";
import { Catalogue } from "./Catalogue";
import { Confirmation } from "./Confirmation";
import { useHire } from "./useHire";

export function Hire(
    props: HireProps & {
        onReload?: () => void;
        onNavigate?: (url: string) => void;
    },
) {
    const hire = useHire(props, props.onReload);
    return (
        <>
            <WorkflowPage
                title="Hire fighters"
                lead="Choose a profile and its options, then confirm the name, payment and rating."
                breadcrumb={
                    <Breadcrumbs
                        items={[
                            { label: <UserLink {...props.owner} /> },
                            { label: props.gangName, href: props.gangHref },
                            { label: "Hire fighters" },
                        ]}
                    />
                }
                footer={null}
                onSubmit={(event) => event.preventDefault()}
            >
                <GangFigures data={hire.figures} />
                {props.notice && <Alert tone="warning">{props.notice}</Alert>}
                {props.messages.map((message, index) => (
                    <Alert key={index} tone={message.tone}>
                        {message.text}
                    </Alert>
                ))}
                <Catalogue
                    {...props}
                    onHire={hire.open}
                    pendingHref={hire.pendingHref}
                />
            </WorkflowPage>
            {hire.failure ? (
                <Dialog
                    title="Could not load this hire"
                    lead="The profile or its options may have changed. Retry or return to the catalogue."
                    onDismiss={hire.dismiss}
                    onSubmit={(event) => {
                        event.preventDefault();
                        hire.retry();
                    }}
                >
                    <FormActions>
                        <Button variant="ghost" onClick={hire.dismiss}>
                            Cancel
                        </Button>
                        <Button type="submit">Retry</Button>
                    </FormActions>
                </Dialog>
            ) : (
                hire.question && (
                    <Confirmation
                        {...hire.question}
                        key={hire.question.values.request_key}
                        onFigures={hire.setFigures}
                        onFrozen={hire.freeze}
                        onSaved={hire.saved}
                        onLeaving={hire.leaving}
                        onDismiss={hire.dismiss}
                        onNavigate={props.onNavigate}
                        onReview={hire.review}
                        reviewing={!!hire.pendingHref}
                    />
                )
            )}
        </>
    );
}
