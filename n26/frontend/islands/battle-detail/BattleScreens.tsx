import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import {
    Alert,
    Button,
    ButtonLink,
    InlineGroup,
    PageFrame,
    Stack,
    LiveRegion,
    showSuccessToast,
} from "../../ui";
import { BattleEditor, type BattleEditorProps } from "./BattleEditor";
import { BattleDetail } from "./BattleDetail";
import {
    readBattle,
    type BattleScreen,
    type BattleReceipt,
    type BattleTarget,
} from "./readBattle";
import type { BattlePage } from "./battle";

type Visit = {
    target: BattleTarget;
    edit: boolean;
    receipt?: BattleReceipt;
    retry?: "offered" | "loading";
};

function replaceAddress(href: string) {
    history.replaceState(
        {
            ...history.state,
            htmx: false,
            battleFrom: null,
            battleDialog: false,
        },
        "",
        href,
    );
    window.dispatchEvent(new Event("n26:location-changed"));
}
function pushEditor(page: BattlePage) {
    const state = { ...history.state, htmx: false, battleDialog: false };
    history.replaceState(state, "", location.href);
    history.pushState({ ...state, battleFrom: page.href }, "", page.editHref);
    window.dispatchEvent(new Event("n26:location-changed"));
}

function restoreDraft(editor: BattleEditorProps, previous: BattleEditorProps) {
    // Keep the exact stake versions the player reviewed. Never attach a draft
    // to a newer revision or silently drop a participant who became unavailable.
    if (
        previous.values.revision === editor.values.revision &&
        JSON.stringify(previous.choices) === JSON.stringify(editor.choices)
    )
        return { ...editor, draft: previous.draft };
    return {
        ...editor,
        draft: previous.draft,
        choices: previous.choices,
        initialConflict: true,
        current: {
            scenario: editor.values.scenario,
            date: editor.values.date,
            revision: Number(editor.values.revision),
        },
    };
}

export function BattleScreens(initial: BattleScreen) {
    const [page, setPage] = useState(initial);
    const [visit, setVisit] = useState<Visit | null>(null);
    const failureHeading = useRef<HTMLHeadingElement>(null);
    const fromDetail = useRef(false);
    const [moved, setMoved] = useState(false);
    const draft = useRef<BattleEditorProps | null>(null);

    // Back and Forward can overtake a read in either direction.
    const duringRead = useEffectEvent(() => {
        if (!visit) return;
        const { target } = visit;
        if (location.pathname === target.href) {
            if (visit.edit) setVisit({ target, edit: false });
        } else if (location.pathname === target.editHref) {
            if (!visit.edit) setVisit({ target, edit: true });
        } else replaceAddress(visit.edit ? target.editHref : target.href);
    });
    useLayoutEffect(() => {
        window.addEventListener("popstate", duringRead);
        return () => window.removeEventListener("popstate", duringRead);
    }, []);

    useEffect(() => {
        if (!visit || visit.retry === "offered") return;
        const { target, edit, receipt } = visit;
        const controller = new AbortController();
        void readBattle(target, edit, controller.signal)
            .then((next) => {
                if (controller.signal.aborted) return;
                const previous = draft.current;
                if (
                    "editing" in next &&
                    previous &&
                    previous.recoveryKey === next.recoveryKey
                ) {
                    draft.current = null;
                    next = restoreDraft(next, previous);
                }
                setMoved(true);
                setPage(next);
                setVisit(null);
                if (receipt && "revision" in next)
                    showSuccessToast(
                        receipt.version === next.revision
                            ? receipt.message
                            : "Saved. The battle has changed again since then.",
                    );
            })
            .catch(() => {
                if (!controller.signal.aborted)
                    setVisit({ ...visit, retry: "offered" });
            });
        return () => controller.abort();
    }, [visit]);
    useLayoutEffect(() => {
        if (visit?.retry === "offered") {
            failureHeading.current?.focus();
            document.title = failureHeading.current?.textContent + " | Gyrinx";
        }
        if (!moved || visit) return;
        document.title =
            ("editing" in page ? page.pageTitle : page.title) + " | Gyrinx";
        if (!location.hash && (window.scrollY || window.scrollX))
            window.scrollTo(0, 0);
    }, [page, visit, moved]);

    if (visit?.retry) {
        const { target, edit, receipt } = visit;
        const href = edit ? target.editHref : target.href;
        return (
            <PageFrame
                breadcrumb={null}
                headingRef={failureHeading}
                title={
                    edit ? "Edit battle" : receipt ? "Battle saved" : "Battle"
                }
            >
                <Stack>
                    <Alert tone="error" dismissible={false}>
                        {receipt
                            ? "The battle was saved, but its details could not be loaded."
                            : "The battle could not be loaded. Try again or open the page."}
                    </Alert>
                    <InlineGroup>
                        <Button
                            variant="primary"
                            busy={visit.retry === "loading"}
                            disabled={visit.retry === "loading"}
                            onClick={() =>
                                setVisit({ ...visit, retry: "loading" })
                            }
                        >
                            Try again
                        </Button>
                        <ButtonLink href={href}>Open page</ButtonLink>
                    </InlineGroup>
                </Stack>
            </PageFrame>
        );
    }

    const status = visit && (
        <LiveRegion className="sr-only">
            {visit.receipt
                ? "Battle saved. Loading the battle."
                : visit.edit
                  ? "Loading the editor…"
                  : "Loading the battle…"}
        </LiveRegion>
    );
    if (!("editing" in page)) {
        return (
            <>
                {status}
                <BattleDetail
                    key={page.requestKey}
                    loading={!!visit}
                    {...page}
                    focusHeading={moved}
                    onEdit={(current, pop) => {
                        if (visit) return;
                        fromDetail.current = true;
                        if (!pop) pushEditor(current);
                        setVisit({ target: current, edit: true });
                    }}
                />
            </>
        );
    }

    function target(
        editor: BattleEditorProps,
        receipt?: BattleReceipt,
    ): BattleTarget {
        return {
            href: receipt?.nextUrl ?? editor.back,
            recoveryKey: receipt?.detailKey ?? editor.detailKey,
            revision: receipt?.version ?? Number(editor.values.revision),
            editHref: editor.editing ? editor.action : "",
            editorKey: editor.editing ? editor.recoveryKey : "",
        };
    }
    function leave(editor: BattleEditorProps, receipt?: BattleReceipt) {
        const destination = target(editor, receipt);
        draft.current = null;
        if (
            editor.editing &&
            fromDetail.current &&
            history.state?.battleFrom === destination.href
        )
            history.back();
        else replaceAddress(destination.href);
        setVisit({ target: destination, edit: false, receipt });
    }
    return (
        <>
            {status}
            <BattleEditor
                key={page.values.request_key}
                {...page}
                loading={!!visit}
                saved={!!visit?.receipt}
                focusHeading={moved}
                onSaved={(receipt) => leave(page, receipt)}
                onNavigate={(href) => {
                    if (page.editing && href === page.back) leave(page);
                    else if (page.editing && href === page.action) {
                        draft.current = null;
                        setVisit({ target: target(page), edit: true });
                    } else window.location.assign(href);
                }}
                onBack={(values) => {
                    const changed = Object.entries(values).some(
                        ([key, value]) => value !== page.values[key],
                    );
                    draft.current = changed ? { ...page, draft: values } : null;
                    setVisit({ target: target(page), edit: false });
                }}
            />
        </>
    );
}
