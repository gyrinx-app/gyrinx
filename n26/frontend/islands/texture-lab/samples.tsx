import { useMemo, type CSSProperties, type ReactNode } from "react";
import {
    Button,
    CardControlsContext,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
    type Member,
} from "../../ui";
import {
    frameInset,
    PixelFrame,
    PixelTexture,
    plain,
    type FrameRecipe,
    type Recipe,
} from "../../pixel-texture";
import { CardSample } from "./CardSample";
import {
    presetFor,
    type FrameValue,
    type Lab,
    type SampleTexture,
    type TextureValue,
} from "./lab";
import {
    isShaped,
    seam,
    withEdge,
    type Adjustments,
    type EdgeValue,
} from "./settings";

/** What one element wears. An element without a texture can still have an edge. */
export type Look = {
    texture?: TextureValue;
    edge?: EdgeValue;
    adjustments?: Adjustments;
};
/** A frame with the texture that fills its opening. */
export type FrameLook = { recipe: FrameRecipe; texture?: TextureValue };

/** Join a texture and an edge into the recipe that draws both. */
export function useLook({
    texture,
    edge,
    adjustments,
}: Look): SampleTexture | undefined {
    const drawn = useMemo(
        () =>
            texture || edge
                ? {
                      surface: texture?.surface ?? "page",
                      recipe: withEdge(texture?.recipe ?? plain, edge),
                  }
                : undefined,
        [texture, edge],
    );
    return drawn && adjustments ? { ...drawn, adjustments } : drawn;
}
export const frameLook = (lab: Lab, value: FrameValue): FrameLook => ({
    recipe: value.recipe,
    texture: presetFor(lab, "texture", value.texture),
});

/** Deep cuts would swallow an element this short. */
export const small = (recipe: Recipe): Recipe => ({
    ...recipe,
    edgeDepth: Math.min(3, recipe.edgeDepth),
});

export function ButtonSample({
    look,
    seed,
    variant,
    children,
}: {
    look: Look;
    seed: string;
    variant: "primary" | "default";
    children: string;
}) {
    const drawn = useLook(look);
    const full = drawn?.recipe;
    const recipe = useMemo(() => full && small(full), [full]);
    if (!recipe) return <Button variant={variant}>{children}</Button>;
    return (
        <Button
            variant={variant}
            className="n26-texture-host n26-texture-button"
            data-shaped-sample={isShaped(recipe) || undefined}
        >
            <PixelTexture
                seed={seed + children}
                recipe={recipe}
                {...look.adjustments}
            />
            {children}
        </Button>
    );
}

export function PanelSample({
    look,
    seed,
    children,
}: {
    look: Look;
    seed: string;
    children: ReactNode;
}) {
    const drawn = useLook(look);
    const shaped = drawn && isShaped(drawn.recipe);
    return (
        <div
            data-texture-surface={drawn?.surface ?? "page"}
            className={`n26-texture-host n26-texture-sample ${shaped ? "" : "border border-box-border"}`}
            data-shaped-sample={shaped || undefined}
        >
            {drawn && (
                <PixelTexture
                    seed={seed}
                    recipe={drawn.recipe}
                    {...look.adjustments}
                />
            )}
            {children}
        </div>
    );
}

export function FramedPanel({
    look: { recipe, texture },
    seed,
    children,
}: {
    look: FrameLook;
    seed: string;
    children: ReactNode;
}) {
    const panel = useMemo<FrameRecipe>(
        () => ({
            ...recipe,
            shape: recipe.shape === "box" ? "box" : "cut-box",
            rings: 0,
        }),
        [recipe],
    );
    return (
        <div
            data-texture-surface={texture?.surface ?? "page"}
            className="n26-texture-host n26-frame-panel"
            style={
                { "--frame-inset": `${frameInset(panel)}px` } as CSSProperties
            }
        >
            <PixelFrame seed={seed} recipe={panel} fill={texture?.recipe} />
            {children}
        </div>
    );
}

export function FramedDivider({
    recipe,
    seed,
}: {
    recipe: FrameRecipe;
    seed: string;
}) {
    const bar = useMemo<FrameRecipe>(
        () => ({ ...recipe, shape: "bar" }),
        [recipe],
    );
    const { band, lugDepth, shadow, pixel } = recipe;
    return (
        <div
            role="separator"
            className="n26-texture-host"
            style={{ height: (band + 2 * (lugDepth + shadow) + 2) * pixel }}
        >
            <PixelFrame seed={seed} recipe={bar} />
        </div>
    );
}

/** A figure such as credits, inside a frame if it has one. */
export function FigureSample({
    look,
    seed,
}: {
    look?: FrameLook;
    seed: string;
}) {
    const round = useMemo<FrameRecipe | undefined>(
        () =>
            look?.recipe.shape === "bar"
                ? { ...look.recipe, shape: "ring" }
                : look?.recipe,
        [look?.recipe],
    );
    return (
        <div
            data-texture-surface={look?.texture?.surface ?? "page"}
            className={look && "n26-texture-host n26-frame-figure"}
        >
            {round && (
                <PixelFrame
                    seed={seed}
                    recipe={round}
                    fill={look?.texture?.recipe}
                />
            )}
            <div className="text-center">
                <SectionHeading level={4}>95</SectionHeading>
                <Text variant="small-emphasis">Credits</Text>
            </div>
        </div>
    );
}

export function CardSamples({
    fighters,
    header,
    body,
}: {
    fighters: Member[];
    header: Look;
    body: Look;
}) {
    const top = useLook(header);
    const rest = useLook(body);
    return (
        <div
            className="n26-texture-members grid items-start gap-8 md:grid-cols-2 2xl:grid-cols-3"
            onClickCapture={(event) => {
                if ((event.target as Element).closest("a"))
                    event.preventDefault();
            }}
        >
            <CardControlsContext.Provider
                value={{ csrfToken: "", frozen: false }}
            >
                {fighters.map((member) => (
                    <CardSample
                        key={member.card.name}
                        member={member}
                        header={top}
                        body={rest}
                    />
                ))}
            </CardControlsContext.Provider>
        </div>
    );
}

export const StashText = () => (
    <>
        <Text variant="small-emphasis">Stash</Text>
        <Text variant="small">Boltgun, two frag grenades and 95¢</Text>
    </>
);

/** One look on every element that can wear it, while a preset is being made. */
export function AppElements({
    look,
    seed,
    fighters,
}: {
    look: Look;
    seed: string;
    fighters: Member[];
}) {
    return (
        <Stack spacing="generous">
            <InlineGroup variant="roomy">
                <ButtonSample look={look} seed={seed} variant="primary">
                    Hire fighter
                </ButtonSample>
                <ButtonSample look={look} seed={seed} variant="default">
                    Edit gang
                </ButtonSample>
            </InlineGroup>
            <PanelSample look={look} seed={seed}>
                <StashText />
            </PanelSample>
            <CardSamples
                fighters={fighters.slice(0, 2)}
                header={look}
                body={look}
            />
        </Stack>
    );
}

/** The edge where one element meets another. */
export function SeamSamples({ look, seed }: { look: Look; seed: string }) {
    const drawn = useLook(look)!;
    const down = useMemo(() => seam(drawn.recipe, "bottom"), [drawn]);
    const across = useMemo(() => seam(drawn.recipe, "right"), [drawn]);
    const style = {
        "--seam-depth": `${down.edgeDepth * down.pixel}px`,
    } as CSSProperties;
    return (
        <div
            className="grid gap-6 md:grid-cols-2"
            data-texture-surface={drawn.surface}
        >
            <div className="n26-texture-seam" data-seam="below" style={style}>
                <div
                    className="n26-texture-host n26-texture-sample"
                    data-shaped-sample
                >
                    <PixelTexture seed={seed} recipe={down} />
                    <Text variant="small-emphasis">Gang roster</Text>
                    <Text variant="small">Six fighters, 1,045¢</Text>
                    <div className="h-10" />
                </div>
                <div className="n26-texture-sample">Stash and credits</div>
            </div>
            <div className="n26-texture-seam" data-seam="beside" style={style}>
                <div
                    className="n26-texture-host n26-texture-sample min-h-36"
                    data-shaped-sample
                >
                    <PixelTexture seed={seed} recipe={across} />
                    Attacker
                </div>
                <div className="n26-texture-sample">Defender</div>
            </div>
        </div>
    );
}
