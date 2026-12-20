import { mount as mountRoot } from "../../runtime/mount";
import { Equip } from "../../equipment/Equip";
import type { EquipProps } from "../../equipment/types";
export function mount(element: HTMLElement, props: EquipProps) {
    return mountRoot(element, Equip, props);
}
