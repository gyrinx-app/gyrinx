import { Checkbox } from "./index";
import { SelectionLinks } from "./FilterMenu";
import { InlineGroup } from "./Layout";
import { StatusText } from "./Typography";

export function BulkSelection({
    label,
    selected,
    total,
    onAll,
    onNone,
}: {
    label: string;
    selected: number;
    total: number;
    onAll: () => void;
    onNone: () => void;
}) {
    return (
        <InlineGroup>
            <Checkbox
                aria-label={label}
                checked={total > 0 && selected === total}
                ref={(node) => {
                    if (node)
                        node.indeterminate = selected > 0 && selected < total;
                }}
                onChange={(event) =>
                    event.target.checked ? onAll() : onNone()
                }
            />
            <SelectionLinks onAll={onAll} onNone={onNone} />
            <StatusText as="span">{selected} selected</StatusText>
        </InlineGroup>
    );
}
