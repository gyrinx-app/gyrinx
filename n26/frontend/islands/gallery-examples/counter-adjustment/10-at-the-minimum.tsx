import { CounterAdjustment } from "../../../ui/CounterAdjustment";

export default function Example() {
    return (
        <CounterAdjustment
            value={5}
            recorded={2}
            change="-3"
            maximum={1000}
            errors={[]}
        />
    );
}
