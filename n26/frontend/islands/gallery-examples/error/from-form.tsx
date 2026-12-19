import { FieldErrors } from "../../../ui";

export default function Example() {
    return (
        <>
            <FieldErrors errors={["Enter a valid email address."]} />
            <FieldErrors
                errors={[
                    "Ensure this value has at least 12 characters (it has 5).",
                ]}
            />
            <FieldErrors
                errors={[
                    "That email and password combination isn't recognised.",
                ]}
            />
        </>
    );
}
