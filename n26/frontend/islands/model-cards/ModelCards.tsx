import {
    type MouseEvent,
    useEffect,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import { fieldErrors } from "../../http/command";
import {
    showSuccessToast,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { useCardPreview } from "./CardPreview";
import { CardEditor } from "./CardEditor";
import { CardList } from "./CardList";
import {
    currentPage,
    pathTask,
    taskHref,
    type CardsPage,
    type Draft,
    type Task,
} from "./cards";

function address(href: string, fromList?: string) {
    const state = { ...history.state, htmx: false };
    if (fromList) {
        history.replaceState(state, "", location.href);
        history.pushState({ ...state, cardsFrom: fromList }, "", href);
    } else history.replaceState(state, "", href);
    window.dispatchEvent(new Event("n26:location-changed"));
}

function plain(event: MouseEvent) {
    return (
        !event.defaultPrevented &&
        event.button === 0 &&
        !event.altKey &&
        !event.shiftKey &&
        !event.metaKey &&
        !event.ctrlKey
    );
}

type Screen = { page: CardsPage; focus?: string; warning?: string };

export function ModelCards(initial: CardsPage) {
    const [screen, setScreen] = useState<Screen>({ page: initial });
    const { page } = screen;
    const historyDraft = useRef<{ href: string; draft: Draft } | null>(null);
    const heading = useRef<HTMLHeadingElement>(null);
    useEffect(() => {
        if (screen.focus === undefined) return;
        if (screen.page.action) {
            heading.current?.focus({ preventScroll: true });
            if (window.scrollY) window.scrollTo(0, 0);
        } else {
            const target =
                document.getElementById("edit-card-" + screen.focus) ??
                document.getElementById("add-model-card");
            target?.focus({ preventScroll: true });
            function reveal() {
                if (target === document.activeElement)
                    target?.scrollIntoView?.({ block: "center" });
            }
            reveal();
            // Only traverse after the updated list owns popstate. The old editor still
            // has the pre-save cards and must never restore those over a successful save.
            if (history.state?.cardsFrom === initial.requestKey) {
                history.replaceState(
                    { ...history.state, cardsFrom: null },
                    "",
                    screen.page.href,
                );
                const returned = () => requestAnimationFrame(reveal);
                window.addEventListener("popstate", returned, { once: true });
                history.back();
                return () => window.removeEventListener("popstate", returned);
            }
        }
    }, [screen, initial.requestKey]);
    return (
        <div data-busy="off">
            <Workspace
                key={page.requestKey + ":" + page.action + ":" + page.current}
                page={page}
                heading={heading}
                warning={screen.warning ?? ""}
                session={initial.requestKey}
                onMove={(next, focus, warning) => {
                    historyDraft.current = null;
                    setScreen({ page: next, focus, warning });
                }}
                onPop={(latest, task, previous, draft) => {
                    const href = taskHref(latest, task);
                    if (location.pathname !== href) address(href);
                    const resume =
                        historyDraft.current?.href === href
                            ? historyDraft.current.draft
                            : null;
                    historyDraft.current = previous.action
                        ? { href: taskHref(latest, previous), draft }
                        : null;
                    setScreen({
                        page: { ...latest, ...task, draft: resume },
                        focus: previous.current,
                    });
                }}
            />
        </div>
    );
}

function Workspace({
    page,
    heading,
    warning,
    onMove,
    onPop,
    session,
}: {
    page: CardsPage;
    heading: React.Ref<HTMLHeadingElement>;
    warning: string;
    session: string;
    onMove: (page: CardsPage, focus: string, warning?: string) => void;
    onPop: (page: CardsPage, task: Task, previous: Task, draft: Draft) => void;
}) {
    const source = page.cards.find((row) => row.id === page.current)!;
    const writing = useRef(false);
    const [refusal, setFresh] = useState<CardsPage | null>(null);
    const form = useWorkflowForm({
        values: {
            request_key: page.requestKey,
            action: page.action,
            card: page.current,
            name: page.draft?.name ?? (source.id ? source.name : ""),
            revision: page.draft?.revision ?? source.revision,
            equipment_revision: page.equipmentRevision,
            last: page.cards.length === 2 ? "1" : "0",
        },
        errors: page.draft?.errors ?? {},
        csrfToken: page.csrfToken,
        commandHref: page.href,
        recoveryKey: page.recoveryKey,
        onPending(value) {
            writing.current = value;
            // The original edit or remove URL can disappear before we receive the reply.
            if (value && location.pathname !== page.href) address(page.href);
        },
        interpret(status, data): WorkflowResult | null {
            const next = data.page;
            if (
                data.requestKey !== form.values.request_key ||
                !currentPage(next, page) ||
                next.requestKey === form.values.request_key
            )
                return null;
            if (
                (status === 422 || status === 409) &&
                fieldErrors(data.errors) &&
                Object.values(data.errors).some((errors) => errors.length)
            ) {
                if (status === 409) {
                    const changed =
                        data.code === "cards_changed" && data.recorded === true;
                    const reused = data.code === "key_used" && !form.uncertain;
                    if (!changed && !reused) return null;
                } else if (data.recorded !== true) return null;
                if (status === 409 || form.uncertain) {
                    setFresh(next);
                    return { kind: "conflict", errors: data.errors };
                }
                form.setValues({
                    ...form.values,
                    request_key: next.requestKey,
                });
                return { kind: "invalid", errors: data.errors };
            }
            if (
                status !== 200 ||
                data.recorded !== true ||
                typeof data.notice !== "string" ||
                typeof data.card !== "string" ||
                !data.card ||
                (task.current && data.card !== task.current) ||
                (data.warning !== undefined && typeof data.warning !== "string")
            )
                return null;
            const saved = next.cards.find((item) => item.id === data.card);
            if (
                task.action === "remove"
                    ? saved
                    : !data.warning &&
                      (!saved || saved.revision !== data.revision)
            )
                return null;
            closeList(next, data.card, data.warning);
            showSuccessToast(data.notice);
            return { kind: "updated" };
        },
    });
    const { values } = form;
    const task: Task = {
        action: values.action as Task["action"],
        current: values.card,
    };
    const [selected, setSelected] = useState(
        () =>
            form.recoveredSubmission?.body.getAll("assignments") ??
            page.draft?.selected ??
            source.selected,
    );
    const [labels] = useState(
        () =>
            form.recoveredSubmission?.labels ??
            new URLSearchParams(
                page.equipment.map(({ id, name }) => [id, name]),
            ),
    );
    const preview = useCardPreview(
        page,
        selected,
        (task.action === "create" || task.action === "edit") && !form.frozen,
    );
    const fresh =
        refusal ?? (form.frozen ? null : (preview.result?.changed ?? null));
    const latest: CardsPage = {
        ...page,
        action: "",
        current: "",
        draft: null,
        requestKey: values.request_key,
    };
    const draft: Draft = {
        name: values.name,
        selected,
        revision: values.revision,
        errors: form.errors,
    };
    function closeList(next: CardsPage, id: string, message?: string) {
        const position = page.cards.findIndex((item) => item.id === id);
        const focus = next.cards.some((item) => item.id === id)
            ? id
            : (next.cards[Math.min(position, next.cards.length - 1)]?.id ?? "");
        if (location.pathname !== next.href) address(next.href);
        onMove(next, focus, message);
    }
    function cancel() {
        if (writing.current) return;
        if (form.conflicted && fresh)
            form.review(() => closeList(fresh, task.current));
        else if (!form.uncertain) closeList(fresh ?? latest, task.current);
    }
    function review() {
        if (!fresh) return;
        const rebase = () => {
            const row = fresh.cards.find((item) => item.id === task.current);
            if (!row) {
                closeList(fresh, task.current);
                return;
            }
            const revised =
                task.action === "remove"
                    ? null
                    : {
                          name: values.name,
                          revision: row.revision,
                          errors: {},
                          selected: selected.filter((id) =>
                              fresh.equipment.some((item) => item.id === id),
                          ),
                      };
            address(taskHref(fresh, task));
            onMove({ ...fresh, ...task, draft: revised }, task.current);
        };
        if (form.conflicted) form.review(rebase);
        else if (!form.frozen) rebase();
    }
    useLayoutEffect(() => {
        if (
            !form.frozen &&
            form.hasErrors &&
            task.action &&
            location.pathname === page.href
        )
            address(taskHref(page, task));
        function pop() {
            if (writing.current || form.uncertain) {
                address(page.href);
                return;
            }
            const target = pathTask(page);
            if (
                target.action === task.action &&
                target.current === task.current
            )
                return;
            onPop(latest, target, task, draft);
        }
        window.addEventListener("popstate", pop);
        return () => window.removeEventListener("popstate", pop);
    });
    function save() {
        if (fresh || form.conflicted || writing.current) return;
        const body = new URLSearchParams(values);
        for (const id of selected) body.append("assignments", id);
        void form.submit(body, labels);
    }
    if (!task.action)
        return (
            <CardList
                page={page}
                warning={warning}
                open={(event, next) => {
                    if (!plain(event)) return;
                    event.preventDefault();
                    address(taskHref(page, next), session);
                    onMove({ ...latest, ...next }, next.current);
                }}
            />
        );
    return (
        <CardEditor
            page={page}
            task={task}
            heading={heading}
            preview={preview}
            form={
                fresh && !refusal
                    ? {
                          ...form,
                          frozen: true,
                          conflicted: true,
                          notice: preview.result?.error ?? "",
                      }
                    : form
            }
            name={values.name}
            last={values.last === "1"}
            selected={selected}
            labels={labels}
            changeName={(name) => {
                form.setValues({ ...values, name });
                form.clearFieldError("name");
            }}
            changeSelection={(ids) => {
                setSelected(ids);
                form.clearFieldError("assignments");
            }}
            close={cancel}
            back={(event) => {
                if (plain(event)) {
                    event.preventDefault();
                    cancel();
                }
            }}
            save={save}
            fresh={fresh}
            review={review}
        />
    );
}
