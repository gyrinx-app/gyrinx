import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AuthoringIngest, type AuthoringIngestProps } from "./AuthoringIngest";

const empty: AuthoringIngestProps = {
    csrfToken: "csrf",
    action: "/n26/authoring/ingest/",
    indexUrl: "/n26/authoring/",
    previewUrl: "/n26/authoring/ingest/preview/",
    title: "Ingest",
    lead: "Import library content from CSV spreadsheets. Upload the sheets you need, review the changes, then import.",
    sheetsTitle: "Sheets",
    sheetsDescription:
        "Upload any sheets you need. A new upload replaces that sheet's previous file. Missing references are listed in the preview.",
    nextTitle: "What happens next",
    nextDescription: "Preview the new content and updates before importing.",
    emptyNext: "No sheets uploaded yet. Upload a CSV file to preview it.",
    heldCount: 0,
    previewLabel: "Preview 0 sheets",
    rows: [
        {
            sheet: "equipment",
            label: "Equipment",
            holds: "Weapons, wargear and accessories, with their categories and prices.",
            uploadUrl: "/n26/authoring/ingest/sheet/equipment/",
            uploadLabel: "Upload",
            upload: null,
        },
        {
            sheet: "profiles",
            label: "All Profiles",
            holds: "Fighter profiles, including categories, statlines, starting equipment and equipment lists.",
            uploadUrl: "/n26/authoring/ingest/sheet/profiles/",
            uploadLabel: "Upload",
            upload: null,
        },
    ],
};

describe("AuthoringIngest", () => {
    it("offers an upload page for every sheet and the empty next step", () => {
        render(<AuthoringIngest {...empty} />);

        expect(screen.getByRole("heading", { name: "Ingest" })).toBeTruthy();
        expect(
            screen
                .getAllByRole("link", { name: "Upload" })
                .map((link) => link.getAttribute("href")),
        ).toEqual([
            "/n26/authoring/ingest/sheet/equipment/",
            "/n26/authoring/ingest/sheet/profiles/",
        ]);
        expect(screen.getAllByText("No file uploaded")).toHaveLength(2);
        expect(
            screen.getByText(
                "No sheets uploaded yet. Upload a CSV file to preview it.",
            ),
        ).toBeTruthy();
        expect(screen.queryByRole("link", { name: /Preview/ })).toBeNull();
    });

    it("posts a native remove for a held sheet and links to the preview", () => {
        render(
            <AuthoringIngest
                {...empty}
                heldCount={1}
                previewLabel="Preview 1 sheet"
                rows={[
                    {
                        ...empty.rows[0],
                        uploadLabel: "Replace",
                        upload: {
                            filename: "equipment.csv",
                            lines: 12,
                            uploaded: "3 minutes ago",
                        },
                    },
                    empty.rows[1],
                ]}
            />,
        );

        expect(screen.getByText("equipment.csv")).toBeTruthy();
        expect(screen.getByText("12")).toBeTruthy();
        expect(screen.getByText("3 minutes ago")).toBeTruthy();
        expect(
            screen.getByRole("link", { name: "Replace" }).getAttribute("href"),
        ).toBe("/n26/authoring/ingest/sheet/equipment/");
        expect(
            screen
                .getByRole("link", { name: "Preview 1 sheet" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/ingest/preview/");

        const remove = screen.getByRole("button", { name: "Remove" });
        const form = remove.closest("form")!;
        expect(form.getAttribute("method")).toBe("post");
        expect(form.getAttribute("action")).toBe("/n26/authoring/ingest/");
        expect(new FormData(form).get("remove")).toBe("equipment");
        expect(new FormData(form).get("csrfmiddlewaretoken")).toBe("csrf");

        const removeAll = screen.getByRole("button", {
            name: "Remove all files",
        });
        expect(new FormData(removeAll.closest("form")!).get("remove")).toBe(
            "everything",
        );
    });
});
