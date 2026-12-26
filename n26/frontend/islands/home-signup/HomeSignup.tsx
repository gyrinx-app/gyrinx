import { useState, type FormEvent } from "react";
import { postForm } from "../../http/command";
import { Button, Field, Icon, Input, Stack } from "../../ui";

export interface HomeSignupProps {
    checkUrl: string;
    signupUrl: string;
    siteKey: string;
    csrfToken: string;
}

interface Captcha {
    ready(callback: () => void): void;
    execute(key: string, options: { action: string }): Promise<string>;
}

// Only contact reCAPTCHA when a visitor asks to check a name.
async function challenge(siteKey: string) {
    const browser = window as Window & { grecaptcha?: Captcha };
    if (!browser.grecaptcha) {
        await new Promise<void>((resolve, reject) => {
            const script = document.createElement("script");
            script.src =
                "https://www.google.com/recaptcha/api.js?render=" +
                encodeURIComponent(siteKey);
            script.onload = () => resolve();
            script.onerror = reject;
            document.head.append(script);
        });
    }
    const api = browser.grecaptcha;
    if (!api) throw new Error("Missing reCAPTCHA");
    await new Promise<void>((resolve) => api.ready(resolve));
    return api.execute(siteKey, { action: "check_username" });
}

export function HomeSignup({
    checkUrl,
    signupUrl,
    siteKey,
    csrfToken,
}: HomeSignupProps) {
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy) return;
        const input = event.currentTarget.elements.namedItem(
            "username",
        ) as HTMLInputElement;
        const username = input.value.trim();
        setBusy(true);
        setError("");
        let timeout: number | undefined;
        try {
            const deadline = new Promise<never>((_, reject) => {
                timeout = window.setTimeout(reject, 15000);
            });
            const token = await Promise.race([challenge(siteKey), deadline]);
            const { status, data } = await Promise.race([
                postForm(
                    checkUrl,
                    new URLSearchParams({ username, token }),
                    csrfToken,
                ),
                deadline,
            ]);
            if (status === 429) {
                setError("Too many attempts. Try again in two minutes.");
            } else if (status === 200 && data.available === false) {
                setError("That username is unavailable. Choose another.");
                input.focus();
                input.select();
            } else if (status === 200 && data.available === true) {
                const target = new URL(signupUrl, location.href);
                target.hash = new URLSearchParams({ username }).toString();
                location.assign(target.href);
            } else {
                throw new Error("Unexpected username check response");
            }
        } catch {
            setError("We couldn’t check that username. Please try again.");
        } finally {
            window.clearTimeout(timeout);
            setBusy(false);
        }
    }

    return (
        <Stack
            as="form"
            method="post"
            action={checkUrl}
            data-busy="off"
            data-username-check=""
            onSubmit={submit}
        >
            <Field
                htmlFor="home-username"
                label="Choose a username"
                errors={error ? [error] : []}
            >
                <Input
                    name="username"
                    required
                    autoComplete="username"
                    maxLength={150}
                    readOnly={busy}
                    onChange={() => setError("")}
                />
            </Field>
            <div>
                <Button
                    variant="primary"
                    type="submit"
                    busy={busy}
                    disabled={busy}
                >
                    Sign up <Icon name="arrow-right" className="size-4" />
                </Button>
            </div>
        </Stack>
    );
}
