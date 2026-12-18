import { mount as mountRoot } from "../../runtime/mount";
import { StatusDialog, type StatusDialogData } from "../../ui/StatusDialog";

type Props = { data: StatusDialogData; csrfToken: string; cancelUrl: string };

export function SheetStatus({ data, csrfToken, cancelUrl }: Props) {
    return (
        <StatusDialog
            data={data}
            csrfToken={csrfToken}
            onDismiss={() => location.assign(cancelUrl)}
        />
    );
}

export function mount(element: HTMLElement, props: Props) {
    return mountRoot(element, SheetStatus, props);
}
