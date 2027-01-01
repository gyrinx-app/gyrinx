import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import {
    AuthoringIngestSheet,
    type AuthoringIngestSheetProps,
} from "./AuthoringIngestSheet";

const props: AuthoringIngestSheetProps = {
    csrfToken: "csrf",
    action: "/n26/authoring/ingest/sheet/profiles/",
    cancelUrl: "/n26/authoring/ingest/",
    indexUrl: "/n26/authoring/",
    ingestUrl: "/n26/authoring/ingest/",
    title: "All Profiles",
    lead: "Fighter profiles, including categories, statlines, starting equipment and equipment lists.",
    upload: null,
    file: {
        htmlName: "file",
        id: "id_file",
        accept: ".csv,text/csv",
        label: "The All Profiles sheet *",
        help: "Upload a UTF-8 CSV export. This replaces the previous file for this sheet.",
        errors: [],
        required: true,
    },
    formErrors: [],
};

describe("AuthoringIngestSheet", () => {
    it("posts a multipart file to the sheet upload URL", async () => {
        const user = userEvent.setup();
        render(<AuthoringIngestSheet {...props} />);

        const input = screen.getByLabelText<HTMLInputElement>(
            "The All Profiles sheet *",
        );
        const file = new File(["Name"], "fighters.csv", { type: "text/csv" });
        await user.upload(input, file);

        const form = screen
            .getByRole("button", { name: "Upload" })
            .closest("form")!;
        expect(form.getAttribute("method")).toBe("post");
        expect(form.getAttribute("action")).toBe(props.action);
        expect(form.enctype).toBe("multipart/form-data");
        expect(input.name).toBe("file");
        expect(input.accept).toBe(".csv,text/csv");
        expect(new FormData(form).get("file")).toEqual(file);
        expect(new FormData(form).get("csrfmiddlewaretoken")).toBe("csrf");
        expect(
            screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
        ).toBe("/n26/authoring/ingest/");
        expect(
            screen.getByText(
                "Upload a UTF-8 CSV export. This replaces the previous file for this sheet.",
            ),
        ).toBeTruthy();
    });

    it("shows the held file and a refused upload beside the picker", () => {
        render(
            <AuthoringIngestSheet
                {...props}
                upload={{
                    filename: "fighters.csv",
                    lines: 1,
                    linesLabel: "1 line",
                    uploaded: "just now",
                }}
                file={{
                    ...props.file,
                    errors: ["The file is not UTF-8 text."],
                }}
            />,
        );

        expect(screen.getByText("fighters.csv")).toBeTruthy();
        expect(screen.getByText(/1 line, uploaded just now/)).toBeTruthy();
        expect(screen.getByText("The file is not UTF-8 text.")).toBeTruthy();
        expect(
            screen
                .getByLabelText("The All Profiles sheet *")
                .getAttribute("aria-invalid"),
        ).toBe("true");
    });
});
