import { useState } from "react";
import { mount as mountRoot } from "../../runtime/mount";
import {
    ModelCard,
    SheetMember,
    type Member,
    type ModelCardData,
} from "../../ui";

function Demo({ card: initial }: { card: ModelCardData }) {
    const [card, setCard] = useState(initial);
    const [notice, setNotice] = useState("");
    function dismiss() {
        setNotice("This is a gallery example. No player data was changed.");
    }
    return (
        <div>
            <ModelCard
                card={card}
                csrfToken="gallery"
                frozen={false}
                onChoiceVisibility={dismiss}
                onTally={(assignment, change) => {
                    setCard((previous) => ({
                        ...previous,
                        details: previous.details.map((row) => ({
                            ...row,
                            parts: row.parts.map((part) =>
                                part.kind === "counter" &&
                                part.control?.assignment === assignment
                                    ? {
                                          ...part,
                                          value: part.value + change,
                                          control: {
                                              ...part.control,
                                              tallied:
                                                  part.control.tallied + change,
                                          },
                                      }
                                    : part,
                            ),
                        })),
                    }));
                }}
            />
            {notice && <p role="status">{notice}</p>}
        </div>
    );
}

type SheetExample = { member: Member; plain: boolean };

function SheetDemo(props: SheetExample) {
    return (
        <SheetMember
            linkHeader
            {...props}
            csrfToken=""
            pending=""
            frozen={false}
            openStatus={(event) => event.preventDefault()}
        />
    );
}

export function mount(
    element: HTMLElement,
    props: { card: ModelCardData } | SheetExample,
) {
    return "member" in props
        ? mountRoot(element, SheetDemo, props)
        : mountRoot(element, Demo, props);
}
