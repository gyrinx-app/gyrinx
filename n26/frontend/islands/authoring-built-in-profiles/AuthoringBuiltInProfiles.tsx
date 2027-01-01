import {
    Breadcrumbs,
    Button,
    Field,
    FormSection,
    InlineGroup,
    Link,
    NativeSelect,
    PageFrame,
    Stack,
    Table,
    Text,
} from "../../ui";

type ProfileRow = {
    pk: string;
    label: string;
    notes: string[];
};

export type AuthoringBuiltInProfilesProps = {
    csrfToken: string;
    title: string;
    indexUrl: string;
    holder: { label: string; url: string } | null;
    backUrl: string;
    reachSaid: string;
    landingSaid: string;
    weaponPk: string;
    weaponLabel: string;
    picker: { pk: string; label: string }[] | null;
    rows: ProfileRow[];
};

export function AuthoringBuiltInProfiles(props: AuthoringBuiltInProfilesProps) {
    const crumbs = [
        { label: "Content management", href: props.indexUrl },
        ...(props.holder
            ? [{ label: props.holder.label, href: props.holder.url }]
            : []),
        { label: "Add a weapon profile" },
    ];
    return (
        <PageFrame
            layout="edit"
            title={props.title}
            breadcrumb={<Breadcrumbs items={crumbs} />}
        >
            <Stack spacing="spacious">
                {props.reachSaid && (
                    <Text variant="supporting">{props.reachSaid}</Text>
                )}
                {props.picker ? (
                    <FormSection
                        boxed
                        title="Whose lines?"
                        description="Pick the weapon; its priced profiles follow."
                    >
                        <form method="get">
                            <InlineGroup>
                                <Field label="Weapon" htmlFor="door-weapon">
                                    <NativeSelect
                                        name="weapon"
                                        id="door-weapon"
                                        defaultValue=""
                                    >
                                        <option value="" disabled>
                                            Pick a weapon
                                        </option>
                                        {props.picker.map((gun) => (
                                            <option key={gun.pk} value={gun.pk}>
                                                {gun.label}
                                            </option>
                                        ))}
                                    </NativeSelect>
                                </Field>
                                <Button type="submit" variant="primary">
                                    Show its profiles
                                </Button>
                            </InlineGroup>
                        </form>
                    </FormSection>
                ) : (
                    <>
                        {props.landingSaid && (
                            <Text variant="supporting">
                                {props.landingSaid}
                            </Text>
                        )}
                        <Text variant="supporting">
                            Free profiles are not listed: they arrive with the{" "}
                            {props.weaponLabel} on their own.
                        </Text>
                        {props.rows.length ? (
                            <Table>
                                <tbody>
                                    {props.rows.map((row) => (
                                        <tr key={row.pk}>
                                            <td>{row.label}</td>
                                            <td>
                                                <Text as="span" variant="muted">
                                                    {row.notes.join(" · ")}
                                                </Text>
                                            </td>
                                            <td>
                                                <form method="post">
                                                    <input
                                                        type="hidden"
                                                        name="csrfmiddlewaretoken"
                                                        value={props.csrfToken}
                                                    />
                                                    {props.weaponPk && (
                                                        <input
                                                            type="hidden"
                                                            name="weapon"
                                                            value={
                                                                props.weaponPk
                                                            }
                                                        />
                                                    )}
                                                    <input
                                                        type="hidden"
                                                        name="weapon_profile"
                                                        value={row.pk}
                                                    />
                                                    <Button
                                                        type="submit"
                                                        size="sm"
                                                        variant="success"
                                                    >
                                                        Add this profile
                                                    </Button>
                                                </form>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </Table>
                        ) : (
                            <Text variant="supporting">
                                {props.weaponLabel} has no priced profiles —
                                every line it has arrives with it already.
                            </Text>
                        )}
                    </>
                )}
                <Link href={props.backUrl}>Back</Link>
            </Stack>
        </PageFrame>
    );
}
