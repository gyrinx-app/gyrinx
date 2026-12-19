import {
    type ComponentProps,
    useEffect,
    useEffectEvent,
    useRef,
    useState,
} from "react";
import { createPortal } from "react-dom";
import { CampaignSettings, type Settings } from "./CampaignSettings";
import { CampaignTypes } from "./CampaignTypes";
import {
    isTypeSettings,
    type AssetTypeSettings,
} from "../../campaign-settings/settings";
import {
    Breadcrumbs,
    Button,
    InlineError,
    PageFrame,
    QuickSwitcher,
    type QuickSwitcherProps,
    Stack,
    StatusText,
    Tabs,
    UserLink,
    showSuccessToast,
} from "../../ui";
import { CampaignForm } from "./CampaignForm";
import { isGeneral, type CampaignFormProps, type Draft } from "./settings";
import { loadEditor } from "../../ui/loadEditor";

type Common = {
    listHref: string;
    owner: ComponentProps<typeof UserLink>;
    onNavigate?: (href: string) => void;
};
type Tab = "general" | "asset-types" | "counters-and-labels";
type Editor = Common & {
    campaign: { name: string; href: string };
    viewer: string;
    switcher: QuickSwitcherProps;
    editorScripts?: string[];
    tabs: { id: Tab; label: string; href: string }[];
} & (
        | ({ tab: "general" } & CampaignFormProps)
        | { tab: "asset-types"; panel: AssetTypeSettings }
        | { tab: "counters-and-labels"; panel: Settings }
    );
export type CampaignPageProps =
    Editor | (Common & { tab: "new" } & CampaignFormProps);

function trail(page: Common) {
    return [
        { label: <UserLink {...page.owner} /> },
        { label: "Campaigns", href: page.listHref },
    ];
}

export function CampaignPage(props: CampaignPageProps) {
    if (props.tab === "new")
        return (
            <PageFrame
                className="max-w-3xl space-y-8"
                title="Set up a campaign"
                lead="Track battles, gang resources and player actions."
                breadcrumb={
                    <Breadcrumbs items={[...trail(props), { label: "New" }]} />
                }
            >
                <CampaignForm {...props} />
            </PageFrame>
        );
    return <SettingsPage {...props} />;
}

function SettingsPage(props: Editor) {
    const [name, setName] = useState(props.campaign.name);
    const [tab, setTab] = useState<Tab>(props.tab);
    const [general, setGeneral] = useState<CampaignFormProps | undefined>(
        props.tab === "general" ? props : undefined,
    );
    const [draft, setDraft] = useState<Draft>();
    const [panel, setPanel] = useState<
        AssetTypeSettings | Settings | undefined
    >(props.tab === "general" ? undefined : props.panel);
    const [error, setError] = useState("");
    const pending = useRef<AbortController | null>(null);
    const saving = useRef(false);
    function onPending(value: boolean) {
        saving.current = value;
    }
    function update(next: CampaignFormProps, edited?: Draft) {
        setGeneral(next);
        setDraft(edited);
        setName(next.name.value);
        document.title = "Edit " + next.name.value + " | Gyrinx";
    }
    async function open(next: Tab, push = false) {
        const target = props.tabs.find((t) => t.id === next);
        if (!target || (push && (next === tab || saving.current))) return;
        pending.current?.abort();
        if (push) {
            const state = { ...history.state, htmx: false };
            history.replaceState(state, "", location.href);
            history.pushState(state, "", target.href);
        }
        setTab(next);
        setPanel(undefined);
        setError("");
        // Keep General mounted so tab changes preserve the draft and the rich text editor.
        if (next === "general" && general) return;
        const controller = new AbortController();
        pending.current = controller;
        try {
            const response = await fetch(target.href, {
                headers: { Accept: "application/json" },
                redirect: "error",
                cache: "no-store",
                signal: controller.signal,
            });
            if (!response.ok) throw new Error();
            const data = await response.json();
            if (controller.signal.aborted) return;
            if (
                next === "general" &&
                isGeneral(data, target.href, props.viewer)
            ) {
                await loadEditor(props.editorScripts);
                if (!controller.signal.aborted) update(data);
            } else if (next === "asset-types" && isTypeSettings(data)) {
                setPanel(data);
            } else if (
                next === "counters-and-labels" &&
                data?.action === target.href &&
                data.viewer === props.viewer &&
                data.kind === "settings" &&
                data.counter?.requestKey &&
                data.label?.requestKey &&
                Array.isArray(data.counters) &&
                Array.isArray(data.labels) &&
                Array.isArray(data.archived)
            ) {
                setPanel(data);
            } else throw new Error();
        } catch {
            if (!controller.signal.aborted)
                setError("These settings could not load. Try again.");
        } finally {
            if (pending.current === controller) pending.current = null;
        }
    }
    const restore = useEffectEvent(() => {
        const selected =
            new URLSearchParams(location.search).get("tab") ?? "general";
        const next =
            props.tabs.find((item) => item.id === selected)?.id ?? "general";
        if (next === tab) return;
        if (saving.current) {
            const current = props.tabs.find((t) => t.id === tab);
            if (current) history.replaceState(history.state, "", current.href);
            return;
        }
        void open(next);
    });
    useEffect(() => {
        window.addEventListener("popstate", restore);
        return () => {
            pending.current?.abort();
            window.removeEventListener("popstate", restore);
        };
    }, []);

    function content(id: Tab) {
        if (id === "general" && general)
            return (
                <CampaignForm
                    key={general.requestKey}
                    {...general}
                    draft={draft}
                    onPending={onPending}
                    onSaved={(form, message) => {
                        update(form);
                        showSuccessToast(message);
                    }}
                    onReview={update}
                />
            );
        if (id !== tab) return null;
        if (error)
            return (
                <Stack>
                    <InlineError>{error}</InlineError>
                    <Button type="button" onClick={() => void open(id)}>
                        Try again
                    </Button>
                </Stack>
            );
        if (!panel) return <StatusText>Loading settings…</StatusText>;
        return "types" in panel ? (
            <CampaignTypes {...panel} onPending={onPending} />
        ) : (
            <CampaignSettings {...panel} onPending={onPending} />
        );
    }
    const container = document.getElementById("campaign-settings-switcher");
    return (
        <PageFrame
            className="max-w-3xl space-y-6"
            title={"Edit " + name}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        ...trail(props),
                        { label: name, href: props.campaign.href },
                        { label: "Edit" },
                    ]}
                />
            }
        >
            {container &&
                createPortal(
                    <QuickSwitcher
                        key={name}
                        {...props.switcher}
                        label={name}
                        items={props.switcher.items.map((item) =>
                            item.href === props.campaign.href
                                ? { ...item, label: name }
                                : item,
                        )}
                    />,
                    container,
                )}
            <div>
                <Tabs
                    label="What to edit"
                    tabs={props.tabs.map((item) => ({
                        ...item,
                        content: content(item.id),
                    }))}
                    value={tab}
                    mobile={{
                        visibleLimit: 2,
                        heading: "What to edit",
                        menuLabel: "Other tabs",
                        placeholder: "Search tabs",
                    }}
                    onChange={(id) => void open(id as Tab, true)}
                />
            </div>
        </PageFrame>
    );
}
