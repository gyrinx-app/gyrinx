import { Button } from "../../../ui";

export default function Example() {
    return (
        <>
            {(["xs", "sm", "md", "lg", "xl", "2xl"] as const).map((size) => (
                <Button key={size} variant="primary" size={size}>
                    {size}
                </Button>
            ))}
        </>
    );
}
