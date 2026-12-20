import { mount as mountRoot } from "../../runtime/mount";
import {
    DepartureDialog,
    type DepartureData,
} from "../../departure/DepartureDialog";

export function SheetDeparture(data: DepartureData) {
    return (
        <DepartureDialog
            data={data}
            onDismiss={() => location.replace(data.sheetHref)}
        />
    );
}

export function mount(element: HTMLElement, props: DepartureData) {
    return mountRoot(element, SheetDeparture, props);
}
