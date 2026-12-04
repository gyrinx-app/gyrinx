import { mount as mountRoot } from "../../runtime/mount";
import { RosterBreakdown, type RosterSummaryData } from "../../ui";

export function mount(
    element: HTMLElement,
    props: { roster: RosterSummaryData },
) {
    return mountRoot(element, RosterBreakdown, props);
}
