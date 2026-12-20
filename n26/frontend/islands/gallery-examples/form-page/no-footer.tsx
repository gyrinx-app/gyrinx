import { Text, WorkflowLayout } from "../../../ui";

export default function Example() {
    return (
        <WorkflowLayout title="Hire fighters" breadcrumb={null} footer={null}>
            <Text variant="supporting">
                No fighter profiles are available for this gang.
            </Text>
        </WorkflowLayout>
    );
}
