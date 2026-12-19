import { useEffect, useState } from "react";
import {
    Alert,
    Button,
    ModelCard,
    SectionHeading,
    Stack,
    SplitRow,
    Spinner,
    isModelCard,
    type ModelCardData,
} from "../../ui";
import { currentPage, selectionKey, type CardsPage } from "./cards";

type Result = {
    key: string;
    card?: ModelCardData;
    error?: string;
    changed?: CardsPage;
};

export function useCardPreview(
    page: CardsPage,
    selected: string[],
    enabled: boolean,
) {
    const key = selectionKey(selected);
    const match = page.cards.find((row) => selectionKey(row.selected) === key);
    const [last, setLast] = useState<Result | null>(null);
    const [retry, setRetry] = useState(0);
    const { href, viewer, equipmentRevision } = page;
    useEffect(() => {
        if (!enabled || match) return;
        const request = new AbortController();
        async function preview() {
            const query = new URLSearchParams({
                preview: "1",
                equipment_revision: equipmentRevision,
            });
            if (key)
                for (const id of key.split(","))
                    query.append("assignments", id);
            try {
                const response = await fetch(href + "?" + query, {
                    headers: { Accept: "application/json" },
                    cache: "no-store",
                    redirect: "error",
                    credentials: "same-origin",
                    signal: request.signal,
                });
                const data = await response.json();
                if (request.signal.aborted) return;
                if (
                    response.status === 409 &&
                    typeof data.error === "string" &&
                    currentPage(data.page, page)
                ) {
                    setLast({ key, error: data.error, changed: data.page });
                    return;
                }
                if (
                    !response.ok ||
                    data.href !== href ||
                    data.viewer !== viewer ||
                    data.equipmentRevision !== equipmentRevision ||
                    !Array.isArray(data.selected) ||
                    !data.selected.every(
                        (id: unknown) => typeof id === "string",
                    ) ||
                    selectionKey(data.selected) !== key ||
                    !isModelCard(data.card) ||
                    data.card.stored.id !== ""
                )
                    throw new Error();
                setLast({ key, card: data.card });
            } catch {
                if (!request.signal.aborted)
                    setLast({
                        key,
                        error: "The preview could not be loaded. Your equipment choices are still here.",
                    });
            }
        }
        const delay = window.setTimeout(() => void preview(), 180);
        return () => {
            window.clearTimeout(delay);
            request.abort();
        };
    }, [enabled, match, key, href, viewer, equipmentRevision, retry, page]);
    return {
        result: match
            ? { key, card: match.card }
            : last?.key === key
              ? last
              : null,
        retry() {
            setLast(null);
            setRetry((value) => value + 1);
        },
    };
}

export function CardPreview({
    page,
    title,
    preview,
}: {
    page: CardsPage;
    title: string;
    preview: Pick<ReturnType<typeof useCardPreview>, "result" | "retry">;
}) {
    const { result, retry } = preview;
    const [previous, setPrevious] = useState(result?.card);
    if (result?.card && result.card !== previous) setPrevious(result.card);
    const visible = result?.card ?? previous;
    return (
        <Stack as="section" aria-label={title}>
            <SplitRow>
                <SectionHeading level={2}>{title}</SectionHeading>
                {!result && <Spinner label="Updating preview" />}
            </SplitRow>
            {result?.error ? (
                <Alert tone="warning" dismissible={false}>
                    <Stack spacing="compact">
                        {result.error}
                        <div>
                            <Button size="sm" onClick={retry}>
                                Retry preview
                            </Button>
                        </div>
                    </Stack>
                </Alert>
            ) : (
                visible && (
                    <div
                        aria-hidden={!result || undefined}
                        inert={!result}
                        className={result ? "" : "opacity-40"}
                    >
                        <ModelCard
                            card={visible}
                            label={title + " model card"}
                            csrfToken={page.csrfToken}
                            frozen
                        />
                    </div>
                )
            )}
        </Stack>
    );
}
