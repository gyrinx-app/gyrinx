import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    CampaignAssetForm,
    type CampaignAssetFormProps,
} from "./CampaignAssetForm";

const source = {
    catalogueHref: "/assets/add/?type=territory&group=faction",
    customHref: "/assets/add/?type=territory&source=custom&group=faction",
    customLabel: "Create custom territory",
};
const props: CampaignAssetFormProps = {
    kind: "custom",
    action: source.customHref,
    cancelUrl: "/campaign/?group=faction#assets",
    title: source.customLabel,
    lead: "Created in this campaign, initially unclaimed.",
    csrfToken: "csrf",
    submitLabel: "Create",
    errors: [],
    breadcrumbs: [{ label: source.customLabel }],
    source,
    inputs: [
        {
            name: "name",
            id: "asset-name",
            label: "Name *",
            help: "",
            value: "Sump Bridge",
            errors: [],
            number: false,
        },
        {
            name: "income",
            id: "asset-income",
            label: "Income",
            help: "",
            value: "0",
            errors: [],
            number: true,
        },
    ],
    radios: {
        name: "asset_type",
        label: "Asset type *",
        errors: [],
        hidden: true,
        options: [
            {
                value: "territory",
                label: "Territory",
                description:
                    "Owned by one gang at a time and can be transferred.",
                checked: true,
            },
        ],
    },
};

it("preserves the locked type, zero income and source URL in a native POST", () => {
    render(<CampaignAssetForm {...props} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Create",
    }).form!;
    expect(form.getAttribute("action")).toBe(source.customHref);
    expect([...new FormData(form)]).toEqual([
        ["csrfmiddlewaretoken", "csrf"],
        ["asset_type", "territory"],
        ["name", "Sump Bridge"],
        ["income", "0"],
    ]);
    expect(
        screen
            .getByRole("link", { name: "From catalogue" })
            .getAttribute("href"),
    ).toBe(source.catalogueHref);
    expect(
        screen
            .getByRole("link", { name: source.customLabel })
            .getAttribute("aria-current"),
    ).toBe("page");
});

it("keeps full ownership descriptions and posts the new selection", () => {
    const description = "Each gang that receives an asset owns its own.";
    render(
        <CampaignAssetForm
            {...props}
            kind="type"
            title="Add an asset type"
            submitLabel="Add asset type"
            radios={{
                name: "ownership",
                label: "Ownership *",
                errors: [],
                hidden: false,
                options: [
                    {
                        value: "pooled",
                        label: "Transferable",
                        description:
                            "One gang holds it at a time, and it can change hands.",
                        checked: true,
                    },
                    {
                        value: "held-one-each",
                        label: "Inherent",
                        description,
                        checked: false,
                    },
                ],
            }}
        />,
    );
    const option = screen.getByRole("radio", { name: /Inherent/ });
    expect(screen.getByText(description).closest(".truncate")).toBeNull();
    fireEvent.click(option);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Add asset type",
    }).form!;
    expect(new FormData(form).get("ownership")).toBe("held-one-each");
});
