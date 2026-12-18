import { mount as mountRoot } from "../../runtime/mount";
import { NewTable, type NewTableProps } from "./NewTable";

export function mount(element: HTMLElement, props: NewTableProps) {
    return mountRoot(element, NewTable, props);
}
