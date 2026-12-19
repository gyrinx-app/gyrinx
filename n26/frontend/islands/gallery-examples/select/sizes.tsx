import { NativeSelect } from "../../../ui";

export default function Example() {
    return (
        <>
            <NativeSelect
                name="s1"
                aria-label="Small"
                controlSize="sm"
                defaultValue=""
            >
                <option value="" disabled>
                    Small
                </option>
                <option value="a">Option A</option>
            </NativeSelect>
            <NativeSelect
                name="s2"
                aria-label="Large"
                controlSize="lg"
                defaultValue=""
            >
                <option value="" disabled>
                    Large
                </option>
                <option value="a">Option A</option>
            </NativeSelect>
            <NativeSelect
                name="s3"
                aria-label="Disabled"
                disabled
                defaultValue=""
            >
                <option value="" disabled>
                    Disabled
                </option>
                <option value="a">Option A</option>
            </NativeSelect>
        </>
    );
}
