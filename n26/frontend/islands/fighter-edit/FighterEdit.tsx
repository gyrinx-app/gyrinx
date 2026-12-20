import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
    type FormEvent,
    type MouseEvent,
} from "react";
import { ChoiceHost, useModelPicker } from "../../choices/useChoicePicker";
import type { ModelNavigation } from "../../equipment/types";
import { emptyDraft, type EditorDraft } from "./drafts";
import {
    Alert,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    FieldErrors,
    GangFigures,
    ModelHeader,
    QuickSwitcher,
    SectionHeading,
    Text,
    UserLink,
    Stack,
} from "../../ui";
import { ActionMenu } from "../../ui/ActionMenu";
import { ModelCard } from "../../ui/ModelCard";
import type { CardChoiceControl } from "../../ui/ModelPreview";
import { PictureEditor, type PictureEditorProps } from "../../ui/PictureEditor";
import { FighterActivity, FighterHistory } from "./Activity";
import {
    CounterEditor,
    EquipmentEditor,
    RatingEditor,
    RenameEditor,
} from "./CardDialogs";
import {
    Characteristics,
    FighterTextField,
    RulePicker,
    SkillPicker,
} from "./Fields";
import { DepartureDialog } from "../../departure/DepartureDialog";
import { StatusDialog } from "../../ui/StatusDialog";
import type { FighterEditProps } from "./types";
import { useFighterEdit } from "./useFighterEdit";
import { useActivityChanges } from "./ActivityChanges";

const equipmentKinds = [
    "sell",
    "reassign",
    "fit",
    "detach",
    "refund",
    "remove",
    "accessorise",
    "rechoose",
];
const dialogKeys = [
    "rename",
    "rating",
    "counter",
    "status",
    "ransom",
    "departure",
    ...equipmentKinds,
];
const labelByAct: Record<string, string> = {
    notes: "Notes",
    lore: "Lore",
    statline: "Characteristics",
    skills: "Skills and powers",
    subtypes: "Subtypes",
    rules: "Special rules",
    "reset-edits": "Reset",
    "track-progression": "Progression counter",
};

function plainParams(form: HTMLFormElement, event: FormEvent<HTMLFormElement>) {
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const data = new FormData(form, submitter);
    const payload = new URLSearchParams();
    for (const [name, value] of data) {
        if (name !== "csrfmiddlewaretoken" && typeof value === "string")
            payload.append(name, value);
    }
    return payload;
}

function recoverySignIn(href: string) {
    const signIn = new URL(href, location.href);
    signIn.searchParams.set(
        "next",
        location.pathname + location.search + location.hash,
    );
    return signIn.pathname + signIn.search;
}

function withoutDialog(href: string) {
    const url = new URL(href, location.href);
    for (const name of dialogKeys) url.searchParams.delete(name);
    return url.pathname + url.search + url.hash;
}

export function FighterEdit({
    navigation,
    drafts,
    ...initial
}: FighterEditProps & {
    navigation: ModelNavigation;
    drafts: Map<string, EditorDraft>;
}) {
    const [held] = useState(
        () => drafts.get(initial.recoveryKey) ?? emptyDraft(),
    );
    const editor = useFighterEdit(initial, held.revisions);
    const text = useRef<EditorDraft["text"]>({
        notes: editor.restoredText.notes?.value ?? held.text.notes,
        lore: editor.restoredText.lore?.value ?? held.text.lore,
    });
    const [stats, setStats] = useState(held.stats);
    const [picks, setPicks] = useState(held.picks);
    const address = useRef(location.href);
    const heading = useRef<HTMLHeadingElement>(null);
    const [pictureBusy, setPictureBusy] = useState(false);
    const { page, pending, recovery, loading, errors, failed } = editor;
    const [versions, setVersions] = useState<Record<string, number>>({});
    const [returnFocusId, setReturnFocusId] = useState<string>();
    const [pendingCounter, setPendingCounter] = useState("");
    const blocked =
        !!pending || !!loading || !!recovery || editor.refreshFailed;
    const actions = useActivityChanges(editor, blocked);
    const locked = blocked || pictureBusy;
    const detailsDirty =
        Object.keys(stats).length > 0 ||
        Object.values(picks).some((changes) => changes.size > 0);
    const picker = useModelPicker({
        page,
        href: page.here,
        title: page.name,
        tabs: page.tabs,
        blocked: () =>
            locked ||
            navigation.pending ||
            !!document.querySelector("dialog[open]"),
        refresh: (signal) => editor.refreshCard(signal, detailsDirty),
        openScreen,
    });
    useLayoutEffect(() => {
        if (!navigation.pending && !picker.showing)
            address.current = location.href;
    });

    function openScreen(href: string, previous?: string) {
        if (locked) return;
        // Keep the version the user edited. A return visit reads fresh facts,
        // but cannot silently authorise overwriting someone else's edit.
        const draft: EditorDraft = {
            text: { ...text.current },
            stats,
            picks,
            revisions: {},
        };
        for (const field of ["notes", "lore"] as const) {
            if (draft.text[field] === page[field].initialValue)
                delete draft.text[field];
            if (draft.text[field] !== undefined)
                draft.revisions[field] = editor.revisions.current[field];
        }
        if (detailsDirty)
            draft.revisions.details = editor.revisions.current.details;
        if (Object.keys(draft.revisions).length)
            drafts.set(page.recoveryKey, draft);
        else drafts.delete(page.recoveryKey);
        navigation.open(href, previous);
    }
    const restore = useEffectEvent(() => {
        if (picker.handleHistory()) return;
        if (locked || document.querySelector("dialog[open]")) {
            history.pushState(
                { ...history.state, htmx: false },
                "",
                address.current,
            );
            return;
        }
        if (
            navigation.pending ||
            location.pathname !== new URL(page.here, location.href).pathname
        ) {
            openScreen(location.href, address.current);
            return;
        }
        if (location.href.split("#")[0] !== address.current.split("#")[0])
            void editor.readCurrent();
        address.current = location.href;
    });
    useEffect(() => {
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, []);
    useLayoutEffect(() => {
        if (!pictureBusy) return;
        function warn(event: BeforeUnloadEvent) {
            event.preventDefault();
            event.returnValue = true;
        }
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [pictureBusy]);

    useEffect(() => {
        document.title = `${page.name} | Gyrinx`;
    }, [page.name]);

    useEffect(() => {
        if (recovery) {
            document.getElementById("n26-fighter-recovery")?.focus();
            history.replaceState(
                history.state,
                "",
                withoutDialog(location.href),
            );
            editor.discardDialogs();
        }
    }, [recovery, editor.discardDialogs]);

    useEffect(() => {
        if (editor.refreshFailed && !recovery)
            document.getElementById("n26-fighter-refresh")?.focus();
    }, [editor.refreshFailed, recovery]);

    useEffect(() => {
        const target = location.hash.slice(1);
        if (
            !target ||
            (target === "actions" && !matchMedia("(width < 64rem)").matches)
        )
            return;
        document.getElementById(target)?.scrollIntoView?.({ block: "start" });
    }, []);

    function dismiss() {
        history.replaceState(history.state, "", withoutDialog(location.href));
        editor.discardDialogs();
    }

    async function navigate(href: string, source: HTMLElement) {
        if (pending || recovery || editor.refreshFailed) return;
        const busyId = source.dataset.busyId || href;
        setReturnFocusId(
            source.id ||
                source
                    .closest('[role="menu"]')
                    ?.getAttribute("aria-labelledby") ||
                undefined,
        );
        if (await editor.readPage(href, busyId)) {
            history.replaceState(history.state, "", href);
            const anchor = new URL(href, location.href).hash.slice(1);
            if (anchor)
                requestAnimationFrame(() =>
                    document
                        .getElementById(anchor)
                        ?.scrollIntoView?.({ block: "start" }),
                );
        }
    }

    function open(event: MouseEvent<HTMLDivElement>) {
        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.altKey ||
            event.shiftKey ||
            !(event.target instanceof Element)
        )
            return;
        const link = event.target.closest<HTMLAnchorElement>("a[href]");
        if (!link || link.target || link.download) return;
        const url = new URL(link.href, location.href);
        if (url.origin !== location.origin) return;
        const here = new URL(page.here, location.href);
        const ownHref = (candidate: string | undefined) =>
            !!candidate && new URL(candidate, location.href).href === url.href;

        let href = "";
        const mark = page.activity.marks.find((item) => ownHref(item.href));
        if (mark) {
            event.preventDefault();
            actions.mark(
                mark,
                link
                    .closest('[role="menu"]')
                    ?.getAttribute("aria-labelledby") ?? undefined,
            );
            return;
        }
        if (ownHref(page.card.stored.renameHref)) {
            here.searchParams.set("rename", page.id);
            href = here.pathname + here.search;
        } else if (ownHref(page.card.stored.baseRatingHref)) {
            here.searchParams.set("rating", "1");
            href = here.pathname + here.search;
        } else if (
            url.pathname === page.gangHref &&
            (url.searchParams.get("refund") === page.id ||
                url.searchParams.get("delete") === page.id)
        ) {
            const kind =
                url.searchParams.get("refund") === page.id
                    ? "refund"
                    : "delete";
            here.searchParams.set("departure", kind);
            href = here.pathname + here.search;
        } else if (
            url.pathname === page.gangHref &&
            (url.searchParams.get("status") === page.id ||
                url.searchParams.get("ransom") === page.id)
        ) {
            const kind = url.searchParams.has("status") ? "status" : "ransom";
            here.searchParams.set(kind, page.id);
            href = here.pathname + here.search;
        } else {
            const counter = page.card.details
                .flatMap((row) => row.parts)
                .find(
                    (part) =>
                        part.kind === "counter" &&
                        ownHref(part.control?.adjustHref),
                );
            if (counter?.kind === "counter" && counter.control) {
                here.searchParams.set("counter", counter.control.assignment);
                href = here.pathname + here.search;
            } else if (
                url.pathname === here.pathname &&
                (dialogKeys.some((name) => url.searchParams.has(name)) ||
                    url.searchParams.has("skills"))
            ) {
                href = url.pathname + url.search + url.hash;
            }
        }
        if (!href) return;
        event.preventDefault();
        void navigate(href, link);
    }

    async function apply(
        act: string,
        body: URLSearchParams,
        {
            url = page.here,
            label = labelByAct[act] ?? act,
            key,
            close = false,
            pendingAs = act,
            version = act,
        }: {
            url?: string;
            label?: string;
            key?: string;
            close?: boolean;
            pendingAs?: string;
            version?: string;
        } = {},
    ) {
        const result = await editor.run({
            url,
            body,
            label,
            pending: pendingAs,
            key,
            section:
                act === "notes" || act === "lore"
                    ? act
                    : key
                      ? undefined
                      : "details",
        });
        if (result.kind === "saved") {
            if (close) dismiss();
            if (act === "statline") setStats({});
            if (
                act === "skills" ||
                act === "subtypes" ||
                act === "rules" ||
                act === "reset-edits"
            ) {
                setPicks((previous) =>
                    Object.fromEntries(
                        Object.entries(previous).filter(
                            ([name]) =>
                                name !== version &&
                                !name.startsWith(version + ":"),
                        ),
                    ),
                );
            }
            if (
                (act === "notes" || act === "lore") &&
                text.current[act] === body.get(act)
            )
                delete text.current[act];
            const refreshed = await editor.readCurrent();
            if (refreshed) {
                setVersions((previous) => ({
                    ...previous,
                    [version]: (previous[version] ?? 0) + 1,
                }));
            }
            return result;
        }
        if (result.kind === "unknown" && close) dismiss();
        return result;
    }

    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (blocked) return;
        const data = plainParams(event.currentTarget, event);
        const act = data.get("act") ?? "";
        const version = act === "reset-edits" ? `${data.get("kind")}s` : act;
        void apply(act, data, {
            version,
            pendingAs: act === "reset-edits" ? "reset:" + version : act,
        });
    }

    function dialogSave(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (blocked) return;
        const data = plainParams(event.currentTarget, event);
        if (page.renameDialog) {
            void apply("rename", data, {
                url: page.renameDialog.actionUrl,
                label: "Model name",
                close: true,
            });
        } else if (page.ratingDialog) {
            void apply(data.get("act") ?? "rating", data, {
                url: page.ratingDialog.actionUrl,
                label: "Base rating",
                close: true,
            });
        } else {
            const selected = page.equipmentDialog ?? page.counterDialog;
            if (!selected) return;
            const act = "kind" in selected ? selected.kind : "counter-amount";
            const key = crypto.randomUUID();
            data.set("act", act);
            data.set("assignment", selected.assignment);
            data.set("request_key", key);
            void apply(act, data, {
                label: selected.name,
                key,
                close: true,
                pendingAs: data.get("to") === "stash" ? "stash" : act,
            });
        }
    }

    function choiceVisibility(choice: CardChoiceControl) {
        if (blocked) return;
        const url = new URL(
            choice.restoreHref || choice.dismissHref,
            location.href,
        );
        const key = url.searchParams.get("request_key") || crypto.randomUUID();
        const body = new URLSearchParams({ back: page.here, request_key: key });
        void apply("choice", body, {
            url: url.pathname + url.search,
            label: choice.label,
            key,
        });
    }

    async function track(counter: string) {
        if (blocked) return;
        setPendingCounter(counter);
        try {
            await apply(
                "track-progression",
                new URLSearchParams({
                    act: "track-progression",
                    counter,
                }),
            );
        } finally {
            setPendingCounter("");
        }
    }

    const savePicture: PictureEditorProps["onSave"] = async (picture) => {
        const body = new FormData();
        body.set("act", "picture");
        if ("image" in picture) body.set("image", picture.image);
        else body.set("remove_image", "on");
        const result = await editor.run({
            url: page.here,
            body,
            label: "Picture",
            pending: "picture",
            section: "picture",
        });
        if (result.kind !== "saved") return result;
        const imageUrl = result.imageUrl ?? "";
        editor.updatePicture(imageUrl);
        await editor.readCurrent();
        return { ...result, imageUrl };
    };

    const field = (name: string) => ({
        here: page.here,
        csrfToken: page.csrfToken,
        pending,
        blocked,
        errors: failed === name || failed === "reset:" + name ? errors : {},
        clearError: editor.clearError,
        onSave: save,
    });
    function textField(name: "notes" | "lore") {
        const restored = editor.restoredText[name];
        return (
            <FighterTextField
                {...field(name)}
                conflict={editor.conflicts[name]}
                onUseSaved={() => {
                    delete text.current[name];
                    editor.takeSavedText(name);
                }}
                key={`${name}:${restored?.version ?? 0}`}
                field={{
                    ...page[name],
                    initialValue:
                        restored?.value ??
                        held.text[name] ??
                        page[name].initialValue,
                    onChange: (value) => {
                        text.current[name] = value;
                        if (failed === name && errors[name])
                            editor.clearError(name);
                    },
                }}
            />
        );
    }
    function choices(name: string) {
        return {
            initialEdits: picks[name],
            onEditsChange: (edits: Map<string, boolean>) =>
                setPicks((previous) =>
                    previous[name] === edits
                        ? previous
                        : { ...previous, [name]: edits },
                ),
        };
    }
    const modal = {
        blocked: blocked || !!loading,
        pending,
        errors,
        onDismiss: dismiss,
        onSave: dialogSave,
        returnFocusId,
    };
    const activity = page.activity;
    return (
        <ChoiceHost choices={picker} busyControl={loading || null}>
            <div data-busy="off" onClickCapture={open}>
                <ModelHeader
                    headingRef={heading}
                    title={page.name}
                    lead={page.role}
                    trailing={
                        <QuickSwitcher
                            {...page.switcher}
                            onFollow={openScreen}
                            busy={navigation.switching}
                            disabled={locked || navigation.pending}
                        />
                    }
                    breadcrumb={
                        <Breadcrumbs
                            items={[
                                { label: <UserLink {...page.owner} /> },
                                {
                                    label: page.gangName,
                                    href: page.gangHref,
                                },
                                {
                                    label: (
                                        <span
                                            id={`n26-model-breadcrumb-${page.id}`}
                                        >
                                            {page.name}
                                        </span>
                                    ),
                                },
                            ]}
                        />
                    }
                    actions={<GangFigures data={page.figures} />}
                    tabs={navigation.tabs(page.tabs, openScreen)}
                    tabActions={
                        <ActionMenu
                            items={page.menu}
                            label="More actions"
                            align="end"
                        />
                    }
                >
                    <div className="n26-model-overview">
                        <div className="min-w-0" id="n26-model-card-host">
                            <ModelCard
                                card={page.card}
                                csrfToken={page.csrfToken}
                                frozen={blocked}
                                onChoiceVisibility={choiceVisibility}
                            />
                        </div>
                        <div className="min-w-0">
                            <FighterActivity
                                controls={actions.controls}
                                activity={activity}
                                csrfToken={page.csrfToken}
                                actionUrl={page.here}
                                pendingCounter={pendingCounter}
                                onTrackProgression={(id) => void track(id)}
                            />
                        </div>
                    </div>
                </ModelHeader>

                {navigation.feedback(locked, openScreen, page.signInHref)}
                {failed &&
                    ![
                        "notes",
                        "lore",
                        "statline",
                        "rules",
                        "subtypes",
                        "skills",
                    ].includes(failed) &&
                    !failed.startsWith("activity:") &&
                    !failed.startsWith("reset:") &&
                    !recovery &&
                    !page.renameDialog &&
                    !page.ratingDialog &&
                    !page.equipmentDialog &&
                    !page.counterDialog && (
                        <FieldErrors errors={errors.__all__ ?? []} />
                    )}
                {recovery && (
                    <Alert
                        tone="warning"
                        dismissible={false}
                        id="n26-fighter-recovery"
                        tabIndex={-1}
                        className="scroll-mt-20"
                    >
                        <p>
                            {recovery.refusal ? (
                                recovery.refusal
                            ) : (
                                <>
                                    Could not confirm the save for{" "}
                                    {recovery.label}. Check the saved model
                                    before making another change.
                                </>
                            )}
                        </p>
                        <FieldErrors errors={errors.__all__ ?? []} />
                        <div className="mt-2 flex flex-wrap gap-2">
                            {recovery.retry ? (
                                <Button
                                    size="sm"
                                    busy={pending === "retry"}
                                    disabled={!!pending || !!loading}
                                    onClick={async () => {
                                        if (await editor.retry())
                                            await editor.readCurrent();
                                    }}
                                >
                                    Retry the same change
                                </Button>
                            ) : (
                                <Button
                                    size="sm"
                                    busy={!!loading}
                                    disabled={!!loading}
                                    onClick={() => void editor.review()}
                                >
                                    {recovery.reviewHref
                                        ? "View gang"
                                        : "Check saved model"}
                                </Button>
                            )}
                            <ButtonLink
                                size="sm"
                                href={recoverySignIn(page.signInHref)}
                            >
                                Sign in again
                            </ButtonLink>
                        </div>
                    </Alert>
                )}
                {editor.refreshFailed && (
                    <Alert
                        tone="warning"
                        dismissible={false}
                        id="n26-fighter-refresh"
                        tabIndex={-1}
                        className="scroll-mt-20"
                    >
                        <p>Could not load the model’s current details.</p>
                        <Button
                            size="sm"
                            busy={!!loading}
                            disabled={!!loading}
                            onClick={() => void editor.readCurrent()}
                        >
                            Refresh details
                        </Button>
                    </Alert>
                )}
                <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                    <Card
                        header={
                            <SectionHeading level={2} variant="card">
                                Picture
                            </SectionHeading>
                        }
                    >
                        <PictureEditor
                            {...page.picture}
                            id="model-image"
                            alt={`Picture of ${page.name}`}
                            imageClassName="w-40"
                            description="Shown on the model’s card and printed in its corner."
                            onSave={savePicture}
                            onCheck={editor.checkPicture}
                            onUnsettled={setPictureBusy}
                        />
                    </Card>
                    {textField("notes")}
                    {page.skills && (
                        <SkillPicker
                            {...field("skills")}
                            skills={page.skills}
                            {...choices("skills:" + page.skills.tab)}
                            key={`${page.skills.tab}:${versions.skills ?? 0}`}
                        />
                    )}
                    {(!!page.stats.length || page.subtypes || page.rules) && (
                        <div className="flex flex-col gap-4">
                            {!!page.stats.length && (
                                <Characteristics
                                    {...field("statline")}
                                    stats={page.stats}
                                    initialDraft={stats}
                                    onDraft={setStats}
                                    key={versions.statline ?? 0}
                                />
                            )}
                            {(page.subtypes || page.rules) && (
                                <Card
                                    header={
                                        <SectionHeading
                                            level={2}
                                            variant="card"
                                        >
                                            Subtypes &amp; Rules
                                        </SectionHeading>
                                    }
                                >
                                    <Stack spacing="generous">
                                        {page.subtypes && (
                                            <RulePicker
                                                {...field("subtypes")}
                                                list={page.subtypes}
                                                {...choices("subtypes")}
                                                title="Subtypes"
                                                kind="subtype"
                                                key={`subtypes:${versions.subtypes ?? 0}`}
                                            />
                                        )}
                                        {page.rules && (
                                            <RulePicker
                                                {...field("rules")}
                                                list={page.rules}
                                                {...choices("rules")}
                                                title="Special rules"
                                                kind="rule"
                                                key={`rules:${versions.rules ?? 0}`}
                                            />
                                        )}
                                    </Stack>
                                </Card>
                            )}
                        </div>
                    )}
                    {textField("lore")}
                    <FighterHistory
                        activity={activity}
                        controls={actions.controls}
                    />
                    {!!page.dismissed.length && (
                        <div id="n26-dismissed-choices">
                            <Card
                                header={
                                    <SectionHeading level={2} variant="card">
                                        Dismissed choices
                                    </SectionHeading>
                                }
                            >
                                <Stack spacing="tight" as="ul">
                                    {page.dismissed.map((choice) => (
                                        <li
                                            key={choice.key}
                                            className="flex items-center justify-between gap-2"
                                        >
                                            <Text as="span" variant="small">
                                                {choice.label}
                                            </Text>
                                            <Button
                                                size="xs"
                                                variant="ghost"
                                                disabled={blocked}
                                                aria-label={`Restore ${choice.label}`}
                                                onClick={() =>
                                                    choiceVisibility(choice)
                                                }
                                            >
                                                Restore
                                            </Button>
                                        </li>
                                    ))}
                                </Stack>
                            </Card>
                        </div>
                    )}
                </div>
                {actions.dialog}
                {page.renameDialog ? (
                    <RenameEditor
                        data={page.renameDialog}
                        {...modal}
                        returnFocusId={
                            returnFocusId ?? `n26-name-pencil-${page.id}`
                        }
                    />
                ) : page.ratingDialog ? (
                    <RatingEditor
                        data={page.ratingDialog}
                        {...modal}
                        returnFocusId={
                            returnFocusId ?? `n26-rating-pencil-${page.id}`
                        }
                    />
                ) : page.departureDialog && !recovery ? (
                    <DepartureDialog
                        data={page.departureDialog}
                        onDismiss={dismiss}
                        returnFocusId={returnFocusId}
                    />
                ) : page.statusDialog ? (
                    <StatusDialog
                        data={page.statusDialog}
                        csrfToken={page.csrfToken}
                        onDismiss={dismiss}
                        returnFocusId={returnFocusId}
                    />
                ) : page.counterDialog ? (
                    <CounterEditor
                        data={page.counterDialog}
                        {...modal}
                        key={page.counterDialog.assignment}
                    />
                ) : page.equipmentDialog ? (
                    <EquipmentEditor
                        data={page.equipmentDialog}
                        {...modal}
                        key={`${page.equipmentDialog.kind}:${page.equipmentDialog.assignment}`}
                    />
                ) : null}
            </div>
        </ChoiceHost>
    );
}
