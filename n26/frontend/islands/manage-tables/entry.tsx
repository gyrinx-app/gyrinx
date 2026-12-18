import { mount as mountRoot } from "../../runtime/mount";
import { ManageTables, type ManageTablesProps } from "./ManageTables";

export function mount(element: HTMLElement, props: ManageTablesProps) {
    return mountRoot(element, ManageTables, props);
}
