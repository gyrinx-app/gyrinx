import { InlineGroup } from "../../../ui";
import { Share } from "../../../ui/Share";

export default function Example() {
    return (
        <InlineGroup variant="roomy">
            <Share
                url="/n26/design/c/share/"
                size="xs"
                variant="ghost"
                message="Link copied."
            />
            <Share
                url="/n26/design/c/share/"
                size="xs"
                variant="ghost"
                message="Link copied. This gang is unlisted, so only people with the link can open it."
            />
        </InlineGroup>
    );
}
