import { useState } from "react";
import { postForm } from "../../http/command";
import {
    Alert,
    Button,
    Dialog,
    Field,
    Input,
    StatusText,
    Text,
} from "../../ui";
import type { Cover } from "./draftClient";
import type { PageDraft } from "./usePageDraft";

export function CoverPreview({
    cover,
    title,
}: {
    cover: Cover;
    title: string;
}) {
    return (
        <figure className="fp-social">
            <img src={cover.src} alt={cover.alt} />
            <figcaption>
                <Text variant="supporting">Gyrinx</Text>
                <Text variant="strong">{title.trim() || "Untitled"}</Text>
            </figcaption>
        </figure>
    );
}

export function SocialCover({ draft }: { draft: PageDraft }) {
    const { preview, props, open } = draft;
    const readOnly = !!preview || draft.locked;
    const initial = preview ? preview.cover : draft.cover;
    const [cover, setCover] = useState(initial);
    const [pending, wait] = useState(false);
    const [error, fail] = useState("");
    async function upload(input: HTMLInputElement) {
        const file = input.files?.[0];
        if (!file) return;
        const data = new FormData();
        data.set("file", file);
        data.set("kind", "cover");
        wait(true);
        fail("");
        try {
            const response = await postForm(
                props.endpoints.upload,
                data,
                props.csrfToken,
            );
            const { location, error } = response.data;
            if (response.status >= 400 || typeof location !== "string") {
                fail(
                    typeof error === "string"
                        ? error
                        : "Could not upload this image.",
                );
                return;
            }
            setCover({ src: location, alt: "" });
        } catch {
            fail(
                "Could not upload this image. Check your connection and try again.",
            );
        } finally {
            input.value = "";
            wait(false);
        }
    }
    return (
        <Dialog
            title="Social cover"
            lead={
                readOnly
                    ? undefined
                    : props.changelog
                      ? "The cover appears when you share a link to the published entry. It stays out of the body."
                      : "The cover appears in link previews for public pages. It stays out of the article."
            }
            closeLabel={readOnly ? undefined : "Close"}
            onDismiss={() => open()}
            pending={pending}
            onSubmit={(event) => {
                event.preventDefault();
                if (pending || readOnly) return;
                if (cover && !cover.alt.trim()) {
                    fail("Describe the cover image.");
                    return;
                }
                draft.setCover(
                    cover ? { ...cover, alt: cover.alt.trim() } : null,
                );
                open();
            }}
            footer={
                <div className="flex flex-wrap items-center justify-end gap-2">
                    {!readOnly && cover && (
                        <div className="mr-auto">
                            <Button
                                variant="text-danger"
                                size="sm"
                                disabled={pending}
                                onClick={() => {
                                    fail("");
                                    setCover(null);
                                }}
                            >
                                Remove cover
                            </Button>
                        </div>
                    )}
                    <Button
                        variant="ghost"
                        disabled={pending}
                        onClick={() => open()}
                    >
                        {readOnly ? "Close" : "Cancel"}
                    </Button>
                    {!readOnly && (
                        <Button
                            type="submit"
                            variant="primary"
                            disabled={pending || cover === initial}
                        >
                            Apply
                        </Button>
                    )}
                </div>
            }
        >
            {cover ? (
                <CoverPreview
                    cover={cover}
                    title={preview?.revision?.title ?? draft.title}
                />
            ) : (
                <Text variant="body">
                    {props.changelog
                        ? "This version has no social cover."
                        : "Without a cover, Gyrinx looks for a suitable image in the page."}
                </Text>
            )}
            {readOnly ? (
                cover && <Text variant="supporting">{cover.alt}</Text>
            ) : (
                <>
                    <Field
                        label={cover ? "Replace cover" : "Upload cover"}
                        htmlFor="fp-cover-file"
                        description="Landscape JPEG, PNG or WebP. Minimum 600 × 315 pixels, maximum 16 megapixels and 10 MB. Uploads are public, even in drafts."
                    >
                        <Input
                            id="fp-cover-file"
                            type="file"
                            accept="image/jpeg,image/png,image/webp"
                            disabled={pending}
                            onChange={(event) =>
                                void upload(event.currentTarget)
                            }
                        />
                    </Field>
                    {pending && <StatusText>Uploading…</StatusText>}
                    {error && (
                        <Alert tone="error" dismissible={false}>
                            {error}
                        </Alert>
                    )}
                    {cover && (
                        <Field
                            label="Alternative text"
                            htmlFor="fp-cover-alt"
                            description="Describe the image for people who cannot see it."
                        >
                            <Input
                                id="fp-cover-alt"
                                autoFocus={!initial}
                                value={cover.alt}
                                required
                                maxLength={512}
                                disabled={pending}
                                onChange={(event) => {
                                    fail("");
                                    setCover({
                                        ...cover,
                                        alt: event.target.value,
                                    });
                                }}
                            />
                        </Field>
                    )}
                </>
            )}
        </Dialog>
    );
}
