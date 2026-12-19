type AssetType = {
    label: string;
    plural: string;
    group: string;
    ownership: string;
    href: string;
};

export type AssetTypeSettings = {
    types: AssetType[];
    shared: string;
    addHref: string;
};

export function isTypeSettings(value: unknown): value is AssetTypeSettings {
    const page = value as AssetTypeSettings | undefined;
    return (
        !!page?.addHref &&
        typeof page.shared === "string" &&
        Array.isArray(page.types) &&
        page.types.every((item) => item?.href && item.label && item.ownership)
    );
}
