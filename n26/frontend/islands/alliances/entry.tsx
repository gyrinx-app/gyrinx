import { mount as mountRoot } from "../../runtime/mount";
import { Alliances } from "./Alliances";
import { Permission, type PermissionProps } from "./Permission";
import { Settlement, type SettlementProps } from "./Settlement";
import type { AllianceProps } from "./types";

export function mount(
    element: HTMLElement,
    props: AllianceProps | PermissionProps | SettlementProps,
) {
    if (props.mode === "settle") return mountRoot(element, Settlement, props);
    if (props.mode === "permission")
        return mountRoot(element, Permission, props);
    return mountRoot(element, Alliances, props);
}
