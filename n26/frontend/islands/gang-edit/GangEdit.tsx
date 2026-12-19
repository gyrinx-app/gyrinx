import {
    type ComponentProps,
    useEffect,
    useEffectEvent,
    useRef,
    useState,
} from "react";
import { createPortal } from "react-dom";
import {
    Breadcrumbs,
    Button,
    InlineError,
    PageFrame,
    QuickSwitcher,
    type QuickSwitcherProps,
    Stack,
    StatusText,
    TabLinks,
    type TabLink,
    UserLink,
} from "../../ui";
import { loadEditor } from "../../ui/loadEditor";
import {
    General,
    isGeneral,
    type GeneralSettings,
    type Draft,
} from "./General";
import { Dismissed, isDismissed, type DismissedSettings } from "./Dismissed";
import { Writing, type NotesEdit } from "./Writing";

import { TradePoints } from "./TradePoints";
import { cycleReturn, isTradeSettings, type TradeSettings } from "./trade";

type Tab = "general" | "notes" | "dismissed" | "trade-points";
type Page = {
    name: string;
    owner: ComponentProps<typeof UserLink>;
    gangHref: string;
    tabs: (TabLink & { id: Tab })[];
    switcher: QuickSwitcherProps;
    editorScripts: string[];
};
export type GangEditProps = (
    GeneralSettings | NotesEdit | DismissedSettings | TradeSettings
) & { page: Page };

function isWriting(
    data: unknown,
    action: string,
    viewer: string,
): data is NotesEdit {
    const panel = data as NotesEdit | undefined;
    return (
        panel?.tab === "notes" &&
        panel.viewer === viewer &&
        panel.action === action &&
        !!panel.csrfToken &&
        !!panel.readUrl &&
        !!panel.recoveryKey &&
        !!panel.revisions?.notes &&
        !!panel.revisions.lore &&
        !!panel.revisions.picture &&
        !!panel.notes?.config &&
        !!panel.lore?.config &&
        !!panel.picture?.id
    );
}

export function GangEdit(props: GangEditProps) {
    const { action, viewer, page } = props;
    const [tab, setTab] = useState<Tab>(props.tab);
    const [name, setName] = useState(page.name);
    const [general, setGeneral] = useState<{
        page: GeneralSettings;
        draft?: Draft;
        version: number;
    } | null>(props.tab === "general" ? { page: props, version: 0 } : null);
    const [notes, setNotes] = useState<NotesEdit | null>(
        props.tab === "notes" ? props : null,
    );
    const [dismissed, setDismissed] = useState<DismissedSettings | null>(
        props.tab === "dismissed" ? props : null,
    );
    const [trade, setTrade] = useState<TradeSettings | null>(
        props.tab === "trade-points" ? props : null,
    );
    const tradeLink = page.tabs.find((t) => t.id === "trade-points");
    const [error, setError] = useState("");
    const reading = useRef<AbortController | null>(null);
    const saving = useRef(false);
    function onPending(value: boolean) {
        saving.current = value;
    }
    function update(next: GeneralSettings, draft?: Draft) {
        setName(next.name);
        setGeneral((old) => ({
            page: next,
            draft,
            version: (old?.version ?? 0) + 1,
        }));
        document.title = "Edit " + next.name + " | Gyrinx";
    }
    async function open(next: Tab, fresh = false) {
        reading.current?.abort();
        setTab(next);
        setError("");
        // Both editors keep their DOM while hidden, including the picture crop
        // and both rich text fields. Always re-read the live choice list.
        if (
            (next === "general" && general) ||
            (next === "notes" && notes) ||
            (next === "trade-points" && trade && !fresh)
        )
            return;
        if (next === "trade-points") setTrade(null);
        if (next === "dismissed") setDismissed(null);
        const controller = new AbortController();
        reading.current = controller;
        try {
            const url = page.tabs.find((item) => item.id === next)!.href;
            const response = await fetch(
                next === "notes" ? url + "&panel=1" : url,
                {
                    headers: { Accept: "application/json" },
                    cache: "no-store",
                    redirect: "error",
                    signal: controller.signal,
                },
            );
            if (!response.ok) throw new Error();
            const data: unknown = await response.json();
            if (controller.signal.aborted) return;
            if (next === "general" && isGeneral(data, action, viewer))
                update(data);
            else if (next === "notes" && isWriting(data, action, viewer)) {
                await loadEditor(page.editorScripts);
                if (!controller.signal.aborted) setNotes(data);
            } else if (
                next === "dismissed" &&
                isDismissed(data, action, viewer)
            )
                setDismissed(data);
            else if (next === "trade-points") {
                if (isTradeSettings(data, action, viewer, url)) setTrade(data);
                else {
                    const resume = cycleReturn(
                        (data as { nextUrl?: unknown })?.nextUrl,
                        url,
                    );
                    if (!resume) throw new Error();
                    window.location.assign(resume);
                }
            } else throw new Error();
        } catch {
            if (!controller.signal.aborted)
                setError("This tab could not load. Try again.");
        } finally {
            if (reading.current === controller) reading.current = null;
        }
    }
    function follow(href: string) {
        const item = page.tabs.find((t) => t.href === href);
        if (!item) return false;
        if (saving.current || tab === item.id) return true;
        const state = { ...history.state, htmx: false };
        history.replaceState(state, "", location.href);
        history.pushState(state, "", href);
        void open(item.id);
        return true;
    }
    const restore = useEffectEvent(() => {
        const next = new URLSearchParams(location.search).get("tab");
        const id =
            tradeLink &&
            new URL(tradeLink.href, location.href).pathname ===
                location.pathname
                ? "trade-points"
                : next === "notes" || next === "dismissed"
                  ? next
                  : "general";
        if (id === tab) return;
        if (saving.current) {
            const here = page.tabs.find((t) => t.id === tab);
            if (here) history.replaceState(history.state, "", here.href);
            return;
        }
        void open(id);
    });
    const returned = useEffectEvent((event: PageTransitionEvent) => {
        // The browser can restore this document after a purchase without a GET.
        if (!event.persisted || saving.current) return;
        if (tab === "trade-points") void open("trade-points", true);
        else setTrade(null);
    });
    useEffect(() => {
        window.addEventListener("pageshow", returned);
        window.addEventListener("popstate", restore);
        return () => {
            reading.current?.abort();
            window.removeEventListener("pageshow", returned);
            window.removeEventListener("popstate", restore);
        };
    }, []);
    const showGeneral = tab === "general" && !!general;
    useEffect(() => {
        if (showGeneral && location.hash === "#starting-credits")
            document
                .getElementById("starting-credits")
                ?.scrollIntoView?.({ block: "center" });
    }, [showGeneral]);

    const ready =
        showGeneral ||
        (tab === "notes" && !!notes) ||
        (tab === "trade-points" && !!trade) ||
        (tab === "dismissed" && !!dismissed);
    const container = document.getElementById("gang-settings-switcher");
    return (
        <PageFrame
            title={"Edit " + name}
            className="max-w-3xl space-y-6"
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: <UserLink {...page.owner} /> },
                        { label: name, href: page.gangHref },
                        { label: "Edit" },
                    ]}
                />
            }
        >
            {container &&
                createPortal(
                    <QuickSwitcher
                        {...page.switcher}
                        key={name}
                        label={name}
                        items={page.switcher.items.map((item) =>
                            item.href === page.gangHref
                                ? { ...item, label: name }
                                : item,
                        )}
                    />,
                    container,
                )}
            <TabLinks
                label="What to edit"
                tabs={page.tabs.map((item) => ({
                    ...item,
                    current: item.id === tab,
                }))}
                onFollow={follow}
            />
            {general && (
                <div hidden={tab !== "general"}>
                    <General
                        key={general.version}
                        page={general.page}
                        draft={general.draft}
                        replace={update}
                        onPending={onPending}
                    />
                </div>
            )}
            {notes && (
                <div hidden={tab !== "notes"}>
                    <Writing
                        {...notes}
                        picture={{
                            ...notes.picture,
                            alt: "A picture of " + name,
                        }}
                    />
                </div>
            )}
            {trade && (
                <div hidden={tab !== "trade-points"}>
                    <TradePoints initial={trade} onPending={onPending} />
                </div>
            )}
            {tab === "dismissed" && dismissed && (
                <Dismissed
                    page={dismissed}
                    onPending={onPending}
                    refresh={() => void open("dismissed")}
                />
            )}
            {error ? (
                <Stack>
                    <InlineError>{error}</InlineError>
                    <Button type="button" onClick={() => void open(tab)}>
                        Try again
                    </Button>
                </Stack>
            ) : (
                !ready && <StatusText>Loading gang settings…</StatusText>
            )}
        </PageFrame>
    );
}
