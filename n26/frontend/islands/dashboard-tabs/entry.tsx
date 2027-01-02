import { mount as mountRoot } from "../../runtime/mount";
import { Dashboard, type DashboardProps } from "./Dashboard";

export function mount(element: HTMLElement, props: DashboardProps) {
    return mountRoot(element, Dashboard, props);
}
