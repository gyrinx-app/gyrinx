import { GangListFigures } from "../../../ui";

export default function Example() {
    return (
        <GangListFigures
            gang={{
                models: 4,
                rating: 360,
                credits: 1037,
                equipment: 100,
                wealth: 1497,
            }}
        />
    );
}
