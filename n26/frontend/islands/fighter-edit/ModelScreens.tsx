import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Equip, type EquipmentMemory } from "../../equipment/Equip";
import type { EquipProps, ModelNavigation } from "../../equipment/types";
import {
    readFighterEquipment,
    SignInRequired,
} from "../../equipment/equipmentRead";
import { Alert, Button, ButtonLink, StatusText } from "../../ui";
import { FighterEdit } from "./FighterEdit";
import type { ModelOptionsProps } from "./ModelOptions";
import { OptionsScreen, type OptionDraft } from "./OptionsScreen";
import { readOptions } from "./readOptions";
import type { EditorDraft } from "./drafts";
import type { FighterEditProps } from "./types";
import { readEditor } from "./useFighterEdit";
import { useCardDialogs } from "./useCardDialogs";

export type ModelPage = FighterEditProps | EquipProps | ModelOptionsProps;
type Visit = { target: URL; previous?: string };

export function ModelScreens(initial: ModelPage) {
    const [page, setPage] = useState(initial);
    const [visit, setVisit] = useState<Visit>();
    const [failure, setFailure] = useState<{ href: string; signIn: boolean }>();
    const [drafts] = useState(() => new Map<string, EditorDraft>());
    const [options] = useState(() => new Map<string, OptionDraft>());
    const [equipment] = useState<EquipmentMemory>(() => ({
        catalogues: new Map(),
        addresses: new Map(),
        query: "",
    }));
    const root = useRef<HTMLDivElement>(null);
    const feedback = useRef<HTMLDivElement>(null);
    const [generation, setGeneration] = useState(0);
    const { navigationKey, gangHref } = initial;
    const dialogs = useCardDialogs(navigationKey, gangHref, initial.signInHref);

    useEffect(() => {
        if (!visit) return;
        const { target, previous } = visit;
        const controller = new AbortController();
        const { signal } = controller;
        const read = target.pathname.endsWith("/equip/")
            ? readFighterEquipment(target, signal)
            : target.pathname.endsWith("/options/")
              ? readOptions(
                    {
                        gangHref,
                        navigationKey,
                        previousKey:
                            "groups" in page
                                ? page.values.request_key
                                : undefined,
                    },
                    target.pathname,
                    signal,
                )
              : readEditor(target.href, signal);
        void read
            .then((next) => {
                if (signal.aborted) return;
                if (
                    next.navigationKey !== navigationKey ||
                    next.gangHref !== gangHref
                )
                    throw new Error();
                if ("here" in next) {
                    if (
                        new URL(next.here, location.href).href.split("?")[0] !==
                            target.origin + target.pathname ||
                        !target.pathname.endsWith("/" + next.id + "/edit/")
                    )
                        throw new Error();
                } else if (
                    "scope" in next &&
                    target.searchParams.has("list") &&
                    target.searchParams.get("list") !== next.scope
                ) {
                    // The fighter may no longer have access to a remembered list.
                    if (next.scope) target.searchParams.set("list", next.scope);
                    else target.searchParams.delete("list");
                }
                const state = { ...history.state, htmx: false };
                if (previous) history.replaceState(state, "", target);
                else history.pushState(state, "", target);
                window.dispatchEvent(new Event("n26:location-changed"));
                document.title =
                    ("here" in next
                        ? next.name
                        : "groups" in next
                          ? next.name + " options"
                          : "Equip " + next.model?.name) + " | Gyrinx";
                setPage(next);
                setGeneration((value) => value + 1);
                setVisit(undefined);
            })
            .catch((error) => {
                if (signal.aborted) return;
                if (previous)
                    history.replaceState(
                        { ...history.state, htmx: false },
                        "",
                        previous,
                    );
                setFailure({
                    href: target.href,
                    signIn: error instanceof SignInRequired,
                });
                setVisit(undefined);
            });
        return () => controller.abort();
    }, [visit, navigationKey, gangHref, page]);

    useLayoutEffect(() => {
        if (visit) return;
        if (failure) {
            feedback.current?.focus();
            return;
        }
        if (!generation || root.current?.querySelector("dialog[open]")) return;
        root.current?.querySelector("h1")?.focus({ preventScroll: true });
        if (!location.hash && (window.scrollX || window.scrollY))
            window.scrollTo(0, 0);
    }, [visit, failure, generation]);

    const navigation: ModelNavigation = {
        pending: !!visit || dialogs.pending,
        dialogs,
        switching:
            !!visit &&
            visit.target.pathname.endsWith(
                "groups" in page ? "/options/" : "/edit/",
            ),
        tabs(tabs, follow) {
            return tabs.map((tab) => {
                const url = new URL(tab.href, location.href);
                if (
                    url.origin !== location.origin ||
                    !/\/(edit|equip|options)\/$/.test(url.pathname)
                )
                    return tab;
                return {
                    ...tab,
                    busy:
                        !tab.current && visit?.target.pathname === url.pathname,
                    onFollow: follow,
                };
            });
        },
        open(href, previous) {
            const target = new URL(href, location.href);
            if (target.origin !== location.origin) return;
            if (!previous && !target.search && !target.hash) {
                const saved = equipment.addresses.get(target.pathname);
                if (saved) target.href = saved;
            }
            setFailure(undefined);
            setVisit({ target, previous });
        },
        feedback(disabled, retry, signInHref) {
            if (!failure) return null;
            return (
                <Alert
                    ref={feedback}
                    tabIndex={-1}
                    tone="error"
                    dismissible={false}
                >
                    {failure.signIn
                        ? "Sign in again to open this model."
                        : "The model could not be loaded. Your changes are still here."}{" "}
                    <Button
                        size="sm"
                        disabled={disabled}
                        onClick={() => retry(failure.href)}
                    >
                        Try again
                    </Button>{" "}
                    <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setFailure(undefined)}
                    >
                        Cancel
                    </Button>{" "}
                    {failure.signIn && (
                        <ButtonLink size="sm" href={signInHref}>
                            Sign in
                        </ButtonLink>
                    )}
                </Alert>
            );
        },
    };
    return (
        <div ref={root} data-busy="off">
            <StatusText as="span" variant="inherit" className="sr-only">
                {visit ? "Loading model…" : ""}
            </StatusText>
            {dialogs.dialog}
            <div
                inert={navigation.pending}
                aria-busy={navigation.pending}
                key={generation}
            >
                {"here" in page ? (
                    <FighterEdit
                        {...page}
                        navigation={navigation}
                        drafts={drafts}
                    />
                ) : "groups" in page ? (
                    <OptionsScreen
                        initial={page}
                        navigation={navigation}
                        drafts={options}
                    />
                ) : (
                    <Equip
                        {...page}
                        navigation={navigation}
                        memory={equipment}
                    />
                )}
            </div>
        </div>
    );
}
