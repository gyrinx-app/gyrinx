import { mount as mountRoot } from "../../runtime/mount";
import { openCampaignDialog, registerCampaignDialogLifecycle } from "../../ui";
import { CampaignGangs } from "./CampaignGangs";
import type { CampaignGangsProps } from "./table";

export { openCampaignDialog, guardDialogSubmission } from "../../ui";

export function mount(element: HTMLElement, props: CampaignGangsProps) {
    const source = element.closest<HTMLElement>("#n26-campaign-gangs");
    const releaseDialogs = registerCampaignDialogLifecycle();
    const dispose = mountRoot(element, CampaignGangs, {
        ...props,
        async loadCounter(href: string) {
            const response = await fetch(href, {
                headers: { Accept: "application/json" },
                redirect: "error",
                cache: "no-store",
            });
            if (!response.ok) throw new Error("Counter unavailable");
            const data = await response.json();
            if (!data.page?.requestKey)
                throw new Error("Missing counter details");
            return data;
        },
        onOpenDialog: (href: string) => openCampaignDialog(source, href),
    });
    return () => {
        releaseDialogs();
        dispose();
    };
}
