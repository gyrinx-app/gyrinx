import type { ReactNode, Ref } from "react";
import cotton from "../generated/cotton.json";

export type PageHeaderProps = {
    title: ReactNode;
    mark?: ReactNode;
    lead?: ReactNode;
    breadcrumb?: ReactNode;
    breadcrumbActions?: ReactNode;
    actions?: ReactNode;
    trailing?: ReactNode;
    headingRef?: Ref<HTMLHeadingElement>;
};

/** Page title with optional breadcrumb, lead, mark, and controls.
 * Keep the mark wrapper inline so a colour swatch can use its own vertical-align.
 */
export function PageHeader({
    title,
    mark,
    lead,
    breadcrumb,
    breadcrumbActions,
    actions,
    trailing,
    headingRef,
}: PageHeaderProps) {
    const h = cotton.workflowPage.header;
    const heading = (
        <h1
            ref={headingRef}
            tabIndex={headingRef ? -1 : undefined}
            className={trailing ? `min-w-0 ${h[5]}` : h[5]}
        >
            {title}
            {mark ? (
                <>
                    {"\u2060"}
                    <span className="ml-[0.4em] [&>span]:mr-0">{mark}</span>
                </>
            ) : null}
        </h1>
    );
    return (
        <div className={h[0]}>
            {breadcrumb != null && (
                <div className={h[1]}>
                    <div className={h[2]}>{breadcrumb}</div>
                    {breadcrumbActions}
                </div>
            )}
            <div className={h[3]}>
                <div className={h[4]}>
                    {trailing ? (
                        <div className="flex flex-nowrap items-start gap-2">
                            {heading}
                            <div className="shrink-0">{trailing}</div>
                        </div>
                    ) : (
                        heading
                    )}
                    {lead && <p className={h[6]}>{lead}</p>}
                </div>
                {actions && <div className={h[7]}>{actions}</div>}
            </div>
        </div>
    );
}
