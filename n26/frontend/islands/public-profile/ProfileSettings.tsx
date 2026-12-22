import { postForm, fieldErrors, CommandError } from "../../http/command";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    Stack,
    Text,
    Alert,
    Button,
    Dialog,
    Field,
    FieldErrors,
    Input,
    Textarea,
    FormActions,
} from "../../ui";
import { ColourPicker } from "../../ui/ColourPicker";
import { PictureEditor, type PictureChange } from "../../ui/PictureEditor";

export type Settings = {
    actionUrl: string;
    snapshot: string;
    bio: string;
    location: string;
    links: string[];
    instagram: string;
    discord: string;
    discordUserId: string;
    colour: string;
    cropMax: number;
};
type Errors = Record<string, string[]>;
export function ProfileSettings({
    settings: s,
    picture,
    csrfToken,
    photo,
    onDismiss,
}: {
    settings: Settings;
    picture: string;
    csrfToken: string;
    photo: boolean;
    onDismiss: () => void;
}) {
    const [bio, setBio] = useState(s.bio);
    const [pending, setPending] = useState(false);
    const [errors, setErrors] = useState<Errors>({});
    const [reload, setReload] = useState(false);
    const [change, stage] = useState<PictureChange | null>(null);
    const [preview, setPreview] = useState(picture);
    const contacts = useRef<HTMLDetailsElement>(null);
    useEffect(() => {
        if (photo) document.getElementById("profile-photo")?.focus();
    }, [photo]);
    useEffect(() => {
        if (preview.startsWith("blob:"))
            return () => URL.revokeObjectURL(preview);
    }, [preview]);
    async function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (pending || reload) return;
        const body = new FormData(event.currentTarget);

        body.set("snapshot", s.snapshot);
        if (change) {
            if ("image" in change) body.set("picture", change.image);
            else body.set("remove_picture", "on");
        }
        setPending(true);
        setErrors({});
        try {
            const { status, data } = await postForm(
                s.actionUrl + window.location.search,
                body,
                csrfToken,
            );
            if (status === 200 && typeof data.next === "string") {
                window.location.assign(data.next);
                return;
            }
            if (!fieldErrors(data.errors)) throw new Error();
            if (
                contacts.current &&
                Object.keys(data.errors).some((key) =>
                    /^(link_|instagram|discord)/.test(key),
                )
            )
                contacts.current.open = true;
            setErrors(data.errors);
            setReload(status === 409);
        } catch (error) {
            setReload(true);
            setErrors({
                __all__: [
                    error instanceof CommandError &&
                    error.outcome === "rejected"
                        ? error.message
                        : "We couldn’t confirm the save. Reload to check your profile.",
                ],
            });
        }
        setPending(false);
    }
    function field(
        name: string,
        label: string,
        value: string,
        maxLength: number,
    ) {
        return (
            <Field
                htmlFor={"profile-" + name}
                label={label}
                errors={errors[name]}
            >
                <Input
                    id={"profile-" + name}
                    name={name}
                    defaultValue={value}
                    maxLength={maxLength}
                />
            </Field>
        );
    }
    return (
        <Dialog
            title="Profile settings"
            lead="Anyone can see the details you add here."
            pending={pending}
            closeLabel="Close settings"
            onDismiss={onDismiss}
            onSubmit={save}
            footer={
                <Stack spacing="compact">
                    {errors.__all__ && (
                        <Alert tone="error" dismissible={false}>
                            {errors.__all__.join(" ")}
                        </Alert>
                    )}
                    <FormActions
                        issueCount={
                            Object.keys(errors).filter((k) => k !== "__all__")
                                .length
                        }
                    >
                        <Button disabled={pending} onClick={onDismiss}>
                            Cancel
                        </Button>
                        {reload ? (
                            <Button
                                variant="primary"
                                onClick={() => window.location.reload()}
                            >
                                Reload profile
                            </Button>
                        ) : (
                            <Button
                                variant="primary"
                                type="submit"
                                busy={pending}
                                disabled={pending}
                            >
                                Save changes
                            </Button>
                        )}
                    </FormActions>
                </Stack>
            }
        >
            <Stack
                as="fieldset"
                spacing="roomy"
                disabled={pending || reload}
                onChange={(event) => {
                    const name = event.target.name;
                    if (errors[name])
                        setErrors((old) => {
                            const updated = { ...old };
                            delete updated[name];
                            return updated;
                        });
                }}
            >
                <Field
                    htmlFor="profile-bio"
                    label="Bio"
                    errors={errors.bio}
                    description={bio.length + "/150"}
                >
                    <Textarea
                        id="profile-bio"
                        name="bio"
                        rows={3}
                        maxLength={150}
                        value={bio}
                        onChange={(e) => setBio(e.target.value)}
                    />
                </Field>
                <PictureEditor
                    id="profile-photo"
                    imageUrl={preview}
                    alt="Profile picture"
                    circular
                    ratio="1:1"
                    maxPx={s.cropMax}
                    imageClassName="size-16 !rounded-full object-cover"
                    description="Choose an image up to 10 MB."
                    onSave={async (next) => {
                        const url =
                            "image" in next
                                ? URL.createObjectURL(next.image)
                                : "";
                        setErrors((old) => {
                            const updated = { ...old };
                            delete updated.picture;
                            return updated;
                        });
                        stage(next);
                        setPreview(url);
                        return {
                            kind: "saved",
                            imageUrl: url,
                            message: "Save changes to update your picture.",
                        };
                    }}
                />
                {errors.picture && <FieldErrors errors={errors.picture} />}
                {field("location", "Location", s.location, 20)}
                <ColourPicker
                    name="colour"
                    label="Profile colour"
                    value={s.colour}
                    errors={errors.colour}
                />
                <details
                    ref={contacts}
                    className="border-t border-box-border pt-3"
                >
                    <Text
                        as="summary"
                        variant="strong"
                        className="cursor-pointer focus-ring"
                    >
                        Links and social accounts
                    </Text>
                    <Stack>
                        {[0, 1, 2].map((i) => (
                            <div key={i}>
                                {field(
                                    "link_" + i,
                                    "Link or email " + (i + 1),
                                    s.links[i] || "",
                                    2048,
                                )}
                            </div>
                        ))}
                        {field(
                            "instagram",
                            "Instagram handle",
                            s.instagram,
                            31,
                        )}
                        {field("discord", "Discord handle", s.discord, 33)}
                        {field(
                            "discord_user_id",
                            "Discord user ID (optional)",
                            s.discordUserId,
                            20,
                        )}
                    </Stack>
                </details>
            </Stack>
        </Dialog>
    );
}
