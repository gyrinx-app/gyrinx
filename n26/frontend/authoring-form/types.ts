export type AuthoringChoice = { value: string; label: string };

export type AuthoringField = {
    name: string;
    id: string;
    label: string;
    help: string;
    required: boolean;
    kind: string;
    errors: string[];
    min: number | null;
    max: number | null;
    maxLength: number | null;
    placeholder: string;
    accept: string;
    unionKind: string;
    unionOf: string;
    unionMember: string;
    extras: boolean;
    value: string;
    checked?: boolean;
    choices?: AuthoringChoice[];
    values?: string[];
};

export type AuthoringFormData = {
    fields: AuthoringField[];
    extras: AuthoringField[];
    extrasOpen: boolean;
    hidden: { name: string; value: string }[];
    errors: string[];
    multipart: boolean;
};

export type AuthoringFormSection = {
    title: string;
    description: string;
    boxed: boolean;
    form: AuthoringFormData;
};

export type AuthoringFormNote = {
    text?: string;
    href?: string;
    linkLabel?: string;
};

export type AuthoringFormAlert = {
    title: string;
    text: string;
    href: string;
    linkLabel: string;
};

export type AuthoringFormProps = {
    action: string;
    csrfToken: string;
    multipart: boolean;
    submitLabel: string;
    cancelUrl: string;
    sections: AuthoringFormSection[];
    alert: AuthoringFormAlert | null;
    notes: AuthoringFormNote[];
};
