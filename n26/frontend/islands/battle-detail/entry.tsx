import { mount as mountRoot } from "../../runtime/mount";
import { BattleDetail } from "./BattleDetail";
import type { BattlePage } from "./battle";

export function mount(element: HTMLElement, props: BattlePage) {
    return mountRoot(element, BattleDetail, props);
}
