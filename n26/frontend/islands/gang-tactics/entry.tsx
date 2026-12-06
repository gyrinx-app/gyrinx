import { mount as mountRoot } from "../../runtime/mount";
import { GangTactics, type GangTacticsProps } from "./GangTactics";

import { CardDemo } from "./CardDemo";

export function mount(
    element: HTMLElement,
    props: GangTacticsProps | { colours: string[] },
) {
    if ("colours" in props) return mountRoot(element, CardDemo, props);
    return mountRoot(element, GangTactics, props);
}
