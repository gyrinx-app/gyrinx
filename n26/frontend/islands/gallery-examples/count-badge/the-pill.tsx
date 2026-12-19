import { CountBadge } from "../../../ui";

export default function Example() {
    return (
        <>
            <CountBadge count={1} label="unread notifications" />
            <CountBadge count={12} label="unread notifications" />
            <CountBadge count={120} label="unread notifications" />
            <CountBadge count={0} label="unread notifications" />
        </>
    );
}
