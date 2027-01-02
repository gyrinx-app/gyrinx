import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import {
    AuthoringIngestPreview,
    type AuthoringIngestPreviewProps,
} from "./AuthoringIngestPreview";

const ready: AuthoringIngestPreviewProps = {
    csrfToken: "csrf",
    action: "/n26/authoring/ingest/preview/",
    indexUrl: "/n26/authoring/",
    ingestUrl: "/n26/authoring/ingest/",
    title: "Import preview",
    lead: "Review the changes before importing. The preview uses your uploaded files and the current library content.",
    sheetsTitle: "Uploaded sheets",
    held: [
        { label: "Equipment", filename: "equipment.csv", lines: 12 },
        { label: "All Profiles", filename: "fighters.csv", lines: 3 },
    ],
    missingSaid:
        "Not uploaded: Weapon profiles, Equipment lists. Referenced content from these sheets must already exist in the library.",
    summaryTitle: "Import summary",
    ok: true,
    statusLabel: "No blocking problems",
    notesLabel: "Notes: 2",
    actionsSaid: "14 to create, 1 to change, 3 unchanged",
    counts: [
        { kind: "Weapon", count: 6 },
        { kind: "Profile", count: 3 },
    ],
    reachSaid: "",
    staged: {
        htmlName: "staged",
        id: "id_staged",
        label: "Stage new content",
        description:
            "Publish new content from the Staged content page when it is ready for players. Updates to existing content apply immediately.",
        checked: true,
    },
    submitLabel: "Import",
    cancelUrl: "/n26/authoring/ingest/",
    cancelLabel: "Back to the sheets",
    blockedTitle: "Import blocked",
    blockedText: "Fix the problems below, then upload the corrected sheet.",
    diffsTitle: "Changes to existing content",
    diffsDescription:
        "Library content that this import will update, grouped by content type and changed fields.",
    mostlyChanged: true,
    mostlyChangedTitle: "More than half of the matching records would change",
    mostlyChangedText:
        "Check that you uploaded the correct files before importing.",
    diffs: [
        {
            count: 8,
            shape: "Weapon — price",
            examples: [{ name: "Autogun", said: "price 20 → 25" }],
            moreSaid: "…and 2 more",
        },
    ],
    problemsTitle: "Problems",
    problemsDescription:
        "Fix blocking problems before importing. Notes do not stop the import.",
    shapes: [
        {
            severity: "note",
            severityLabel: "note",
            count: 2,
            shape: "This entry will be skipped",
            examples: [
                {
                    where: "equipment_lists:4",
                    message: "This entry will be skipped",
                },
            ],
        },
    ],
    examplesTitle: "Examples",
    examplesDescription:
        "Sample spreadsheet lines and the resulting library content.",
    examples: [
        {
            sourceSaid: "equipment:2",
            creates: [
                { kind: "Weapon", name: "Autogun", action: "create" },
                { kind: "Category", name: "", action: "resolved" },
            ],
        },
    ],
};

describe("AuthoringIngestPreview", () => {
    it("shows the held sheets, summary and a native import form", async () => {
        const user = userEvent.setup();
        render(<AuthoringIngestPreview {...ready} />);

        expect(
            screen.getByRole("heading", { name: "Import preview" }),
        ).toBeTruthy();
        expect(
            screen.getByText("equipment.csv", { exact: false }),
        ).toBeTruthy();
        expect(screen.getByText("fighters.csv", { exact: false })).toBeTruthy();
        expect(screen.getByText(ready.missingSaid)).toBeTruthy();
        expect(screen.getByText("No blocking problems")).toBeTruthy();
        expect(screen.getByText("Notes: 2")).toBeTruthy();
        expect(
            screen.getByText("14 to create, 1 to change, 3 unchanged"),
        ).toBeTruthy();
        expect(screen.getByText("Weapon")).toBeTruthy();
        expect(
            screen.getByText(
                "More than half of the matching records would change",
            ),
        ).toBeTruthy();
        expect(screen.getByText("Autogun — price 20 → 25")).toBeTruthy();
        expect(screen.getByText("…and 2 more")).toBeTruthy();
        expect(screen.getByText("equipment:2")).toBeTruthy();
        expect(screen.getByText("Weapon — Autogun (create)")).toBeTruthy();
        expect(screen.getByText("Category (resolved)")).toBeTruthy();

        const staged = screen.getByRole("switch", {
            name: "Stage new content",
        });
        expect(staged.getAttribute("aria-checked")).toBe("true");
        await user.click(staged);
        expect(staged.getAttribute("aria-checked")).toBe("false");

        const form = screen
            .getByRole("button", { name: "Import" })
            .closest("form")!;
        expect(form.getAttribute("method")).toBe("post");
        expect(form.getAttribute("action")).toBe(ready.action);
        expect(new FormData(form).get("csrfmiddlewaretoken")).toBe("csrf");
        expect(new FormData(form).get("staged")).toBeNull();
        expect(
            screen
                .getByRole("link", { name: "Back to the sheets" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/ingest/");
    });

    it("hides the import form when the plan has blocking problems", () => {
        render(
            <AuthoringIngestPreview
                {...ready}
                ok={false}
                statusLabel="Blocking: 1"
                diffs={[]}
                mostlyChanged={false}
                shapes={[
                    {
                        severity: "error",
                        severityLabel: "blocking",
                        count: 1,
                        shape: "needs a Profile value",
                        examples: [
                            {
                                where: "equipment:3",
                                message: "needs a Profile value",
                            },
                        ],
                    },
                ]}
            />,
        );

        expect(screen.getByText("Blocking: 1")).toBeTruthy();
        expect(screen.getByText("Import blocked")).toBeTruthy();
        expect(
            screen.getByText(
                "Fix the problems below, then upload the corrected sheet.",
            ),
        ).toBeTruthy();
        expect(screen.queryByRole("button", { name: "Import" })).toBeNull();
        expect(screen.queryByRole("switch")).toBeNull();
        expect(screen.getByText("blocking")).toBeTruthy();
        expect(
            screen.getByRole("link", { name: "Back to the sheets" }),
        ).toBeTruthy();
    });
});
