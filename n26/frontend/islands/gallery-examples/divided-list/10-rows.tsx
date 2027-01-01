import {
    DividedList,
    DividedListItem,
    Link,
    SplitRow,
    Text,
} from "../../../ui";

const counters = [
    { name: "Reputation", detail: "Starting value 1" },
    { name: "Meat", detail: "Starting value 0" },
];

export default function Example() {
    return (
        <DividedList>
            {counters.map((counter) => (
                <DividedListItem key={counter.name}>
                    <SplitRow>
                        <div>
                            <Text variant="small">{counter.name}</Text>
                            <Text variant="supporting">{counter.detail}</Text>
                        </div>
                        <Link href="#">{`Archive ${counter.name}`}</Link>
                    </SplitRow>
                </DividedListItem>
            ))}
        </DividedList>
    );
}
