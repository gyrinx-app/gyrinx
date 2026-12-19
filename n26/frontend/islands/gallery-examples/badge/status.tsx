import { Badge } from "../../../ui";

export default function Example() {
    return (
        <>
            <Badge color="ink">Active</Badge>
            <Badge color="amber">In Recovery</Badge>
            <Badge color="red">Critically Injured</Badge>
            <Badge color="red">Captured</Badge>
            <Badge color="red">Dead</Badge>
        </>
    );
}
