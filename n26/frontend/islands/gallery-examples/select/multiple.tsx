import { useId } from "react";
import { NativeSelect } from "../../../ui";

export default function Example() {
    const id = useId();
    return (
        <NativeSelect
            id={id}
            name="demo-profile-types"
            aria-label="Profile types"
            multiple
            defaultValue={["fighter"]}
        >
            <option value="fighter">Fighter</option>
            <option value="vehicle">Vehicle</option>
        </NativeSelect>
    );
}
