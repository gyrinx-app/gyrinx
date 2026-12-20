import { mount as mountRoot } from "../../runtime/mount";
import { BattleScreens } from "./BattleScreens";
import type { BattleScreen } from "./readBattle";

export function mount(element: HTMLElement, props: BattleScreen) {
    return mountRoot(element, BattleScreens, props);
}
