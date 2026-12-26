import { Breadcrumbs, ButtonLink, FlairName, PageHeader } from "../../../ui";

export default function Example() {
    return (
        <PageHeader
            title="The Ashen Choir"
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "tom", href: "#" },
                        { label: "Gangs", href: "#" },
                        { label: "The Ashen Choir" },
                    ]}
                />
            }
            lead={<FlairName name="Escher (HoB)" artwork={null} tone="ink" />}
            actions={
                <>
                    <ButtonLink size="sm" variant="primary" href="#">
                        Hire Fighters
                    </ButtonLink>
                    <ButtonLink size="sm" href="#">
                        Print
                    </ButtonLink>
                </>
            }
        />
    );
}
