import { mount as mountRoot } from "../../runtime/mount";
import { DashboardTabs, type DashboardTabsProps } from "./DashboardTabs";

export function mount(element: HTMLElement, props: DashboardTabsProps) {
    return mountRoot(element, DashboardTabs, props);
}
