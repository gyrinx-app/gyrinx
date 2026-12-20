import { useCallback, useState } from "react";
import { HireCatalogue, type CatalogueData } from "../../ui";
import type { HireControls } from "../../ui/HireCatalogue";
import { Preview, type PreviewCache } from "./Preview";

export function Catalogue(props: CatalogueData & HireControls) {
    const [cache] = useState<PreviewCache>(() => new Map());
    const preview = useCallback(
        (
            href: string,
            selection: string[],
            onLoading: (loading: boolean) => void,
        ) => (
            <Preview
                href={href}
                selection={selection}
                cache={cache}
                onLoading={onLoading}
            />
        ),
        [cache],
    );
    return <HireCatalogue {...props} renderPreview={preview} />;
}
