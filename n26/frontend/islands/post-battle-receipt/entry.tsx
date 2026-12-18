import { mount as mountRoot } from "../../runtime/mount";
import {
    PostBattleReceipt,
    type PostBattleReceiptProps,
} from "./PostBattleReceipt";

export function mount(element: HTMLElement, props: PostBattleReceiptProps) {
    return mountRoot(element, PostBattleReceipt, props);
}
