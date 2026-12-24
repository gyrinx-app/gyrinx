import { useEffect, useState } from "react";
import {
    Button,
    Field,
    InlineGroup,
    Input,
    Stack,
    Tabs,
    type Member,
} from "../../ui";
import { FrameTab } from "./FrameTab";
import {
    frameFromQuery,
    fromQuery,
    labToQuery,
    tabFromQuery,
    type Tab,
} from "./settings";
import { TextureTab } from "./TextureTab";

export type TextureLabProps = { fighters: Member[] };

/** Holds what the tabs share, so a texture edited on one shows on the other. */
export function TextureLab({ fighters }: TextureLabProps) {
    const [tab, setTab] = useState(() => tabFromQuery(window.location.search));
    const [texture, setTexture] = useState(() =>
        fromQuery(window.location.search),
    );
    const [frame, setFrame] = useState(() =>
        frameFromQuery(window.location.search),
    );
    const setSeed = (seed: string) => setTexture({ ...texture, seed });

    useEffect(() => {
        // Browsers limit how often a page may rewrite its address.
        const timer = setTimeout(
            () =>
                window.history.replaceState(
                    window.history.state,
                    "",
                    labToQuery(tab, texture, frame),
                ),
            250,
        );
        return () => clearTimeout(timer);
    }, [tab, texture, frame]);

    return (
        <div data-texture-surface={texture.surface}>
            <Stack spacing="page">
                <Field
                    label="Seed"
                    htmlFor="texture-seed"
                    description="Both tabs use this seed. Enter any text, such as a fighter ID."
                >
                    <InlineGroup>
                        <Input
                            id="texture-seed"
                            className="w-64!"
                            value={texture.seed}
                            onChange={(event) => setSeed(event.target.value)}
                        />
                        <Button
                            onClick={() =>
                                setSeed(Math.random().toString(36).slice(2, 10))
                            }
                        >
                            New seed
                        </Button>
                    </InlineGroup>
                </Field>
                <div>
                    <Tabs
                        label="Texture lab sections"
                        value={tab}
                        onChange={(id) => setTab(id as Tab)}
                        tabs={[
                            {
                                id: "textures",
                                label: "Textures",
                                content: (
                                    <div className="pt-4">
                                        <TextureTab
                                            settings={texture}
                                            set={setTexture}
                                            fighters={fighters}
                                        />
                                    </div>
                                ),
                            },
                            {
                                id: "frames",
                                label: "Frames and motifs",
                                content: (
                                    <div className="pt-4">
                                        <FrameTab
                                            texture={texture}
                                            settings={frame}
                                            set={setFrame}
                                            editTexture={() =>
                                                setTab("textures")
                                            }
                                        />
                                    </div>
                                ),
                            },
                        ]}
                    />
                </div>
            </Stack>
        </div>
    );
}
