import { useEffect, useState } from "react";
import {
    Alert,
    Button,
    Stack,
    LiveRegion,
    Field,
    NativeSelect,
    Table,
    Text,
    SectionHeading,
} from "../../ui";
import {
    ImprovementFields,
    readOutcome,
    type ActionBuilderProps,
} from "./ActionBuilder";

export type ImprovementEditorProps = ActionBuilderProps & {
    version: string;
    fixedScopes: string[];
    error: string;
    catalogue: { value: string; label: string }[];
};
type Preview = {
    message: string;
    rows: {
        name: string;
        reason: string;
        lines: { label: string; value: string }[];
    }[];
};

function WeaponPreview({
    catalogue,
}: Pick<ImprovementEditorProps, "catalogue">) {
    const [weapon, setWeapon] = useState("");
    const [result, setResult] = useState<Preview | null>(null);
    useEffect(() => {
        if (!weapon) return;
        const controller = new AbortController();
        const url = new URL(window.location.href);
        url.searchParams.set("preview_weapon", weapon);
        fetch(url, { signal: controller.signal })
            .then(async (response) => {
                if (!response.ok) throw new Error();
                const data: Preview = await response.json();
                if (!controller.signal.aborted) setResult(data);
            })
            .catch(() => {
                if (!controller.signal.aborted)
                    setResult({
                        message:
                            "Could not load the preview. Choose the weapon again.",
                        rows: [],
                    });
            });
        return () => controller.abort();
    }, [weapon]);
    return (
        <Stack>
            <SectionHeading level={3}>Try a weapon</SectionHeading>
            <Field
                label="Preview saved improvements on a library weapon"
                htmlFor="preview-weapon"
            >
                <NativeSelect
                    id="preview-weapon"
                    value={weapon}
                    onChange={(e) => {
                        setResult(null);
                        setWeapon(e.target.value);
                    }}
                >
                    <option value="">Choose a weapon</option>
                    {catalogue.map((w) => (
                        <option key={w.value} value={w.value}>
                            {w.label}
                        </option>
                    ))}
                </NativeSelect>
            </Field>
            {weapon && (
                <LiveRegion>
                    {!result ? (
                        <Text variant="body">Loading…</Text>
                    ) : result.message ? (
                        <Text variant="body">{result.message}</Text>
                    ) : (
                        <Table>
                            <thead>
                                <tr>
                                    <th>Improvement</th>
                                    <th>Result</th>
                                </tr>
                            </thead>
                            <tbody>
                                {result.rows.map((row, i) => (
                                    <tr key={i}>
                                        <th scope="row">{row.name}</th>
                                        <td>
                                            {row.reason ||
                                                row.lines.map((line, j) => (
                                                    <div key={j}>
                                                        {line.label} ·{" "}
                                                        {line.value}
                                                    </div>
                                                ))}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                    )}
                </LiveRegion>
            )}
        </Stack>
    );
}
export function ImprovementEditor(props: ImprovementEditorProps) {
    const [outcome, setOutcome] = useState(() =>
        readOutcome(JSON.parse(props.draft)),
    );
    if (!outcome)
        return (
            <Alert tone="error">
                Reload to review the weapon improvements.
            </Alert>
        );
    return (
        <Stack>
            {props.error && <Alert tone="error">{props.error}</Alert>}
            <WeaponPreview catalogue={props.catalogue} />
            <ImprovementFields
                outcome={outcome}
                options={props}
                fixedScopes={props.fixedScopes}
                onChange={(fields) => setOutcome({ ...outcome, ...fields })}
            />
            <input type="hidden" name="version" value={props.version} />
            <input type="hidden" name="draft" value={JSON.stringify(outcome)} />
            <div>
                <Button type="submit" variant="success">
                    Save improvements
                </Button>
            </div>
        </Stack>
    );
}
