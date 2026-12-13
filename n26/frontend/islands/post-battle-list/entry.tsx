import { mount as mountRoot } from "../../runtime/mount";
import { PostBattleList, type PostBattleListProps } from "./PostBattleList";

export function mount(element: HTMLElement, props: PostBattleListProps) {
    return mountRoot(element, PostBattleList, props);
}
