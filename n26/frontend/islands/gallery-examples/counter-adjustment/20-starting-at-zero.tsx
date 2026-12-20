import {
    CounterChangeField,
    useCounterChange,
} from "../../../ui/CounterChange";

export default function Example() {
    const counter = useCounterChange({ value: 0, recorded: 0, maximum: 1000 });

    return <CounterChangeField counter={counter} />;
}
