import { ColorSwatch, PageHeader } from "../../../ui";

export default function Example() {
    return (
        <PageHeader
            title="The Ashen Choir"
            lead="Escher (HoB)"
            mark={<ColorSwatch color="var(--color-violet-500)" />}
        />
    );
}
