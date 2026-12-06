import { mount as mountRoot } from "../../runtime/mount";
import {
    RecordBattleOutcome,
    type RecordBattleOutcomeProps,
} from "./RecordBattleOutcome";

export function mount(element: HTMLElement, props: RecordBattleOutcomeProps) {
    return mountRoot(element, RecordBattleOutcome, props);
}
