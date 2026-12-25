import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Outline } from "./Outline";

const blocks = [
    { id: "a", type: "h2", children: [{ text: "Starting out" }] },
    { id: "b", type: "p", children: [{ text: "Build a gang." }] },
    {
        id: "c",
        type: "note",
        label: "Before you start",
        children: [{ text: "Check the rules." }],
    },
    { id: "d", type: "protected", children: [{ text: "" }] },
];

function setup() {
    const props = {
        blocks,
        selected: 1,
        move: vi.fn(),
        focus: vi.fn(),
        actions: vi.fn(),
        close: vi.fn(),
    };
    render(<Outline {...props} />);
    return props;
}

const button = (name: string) => screen.getByRole("button", { name });
afterEach(() => {
    vi.useRealTimers();
});

it("shows the selected block and sends navigation and action requests separately", () => {
    const props = setup();
    expect(screen.getByText("8 words")).toBeTruthy();
    expect(button("Build a gang.").getAttribute("aria-current")).toBe(
        "location",
    );
    fireEvent.click(button("Before you start"));
    expect(props.focus).toHaveBeenCalledWith(2);
    fireEvent.click(button("Actions for block 4"));
    expect(props.actions).toHaveBeenCalledWith(3);
    fireEvent.click(button("Close page outline"));
    expect(props.close).toHaveBeenCalledOnce();
    expect(props.move).not.toHaveBeenCalled();
});

it("supports direct arrow moves, keyboard pickup and cancellation", () => {
    const { move } = setup();
    const handle = button("Move block 1");
    fireEvent.keyDown(handle, { key: "ArrowUp" });
    fireEvent.keyDown(handle, { key: " " });
    fireEvent.keyDown(handle, { key: "End" });
    fireEvent.keyDown(handle, { key: "Escape" });
    expect(move).not.toHaveBeenCalled();
    fireEvent.keyDown(handle, { key: "ArrowDown" });
    expect(move).toHaveBeenCalledWith(0, 1);
    fireEvent.keyDown(handle, { key: "Enter" });
    fireEvent.keyDown(handle, { key: "End" });
    fireEvent.keyDown(handle, { key: "Enter" });
    expect(move).toHaveBeenLastCalledWith(0, 3);
});

it("auto-scrolls at the edge and uses the scrolled position for a drop", () => {
    vi.useFakeTimers();
    const { move } = setup();
    const handle = button("Move block 1");
    const row = handle.parentElement!;
    const list = row.parentElement!;
    row.getBoundingClientRect = () => new DOMRect(0, 0, 240, 40);
    list.getBoundingClientRect = () => new DOMRect(0, 0, 240, 80);
    handle.setPointerCapture = vi.fn();
    handle.hasPointerCapture = () => true;
    fireEvent.pointerDown(handle, { pointerId: 1, clientY: 10 });
    fireEvent.pointerMove(handle, { pointerId: 1, clientY: 79 });
    act(() => vi.advanceTimersByTime(100));
    expect(list.scrollTop).toBeGreaterThan(0);
    expect(move).not.toHaveBeenCalled();
    fireEvent.pointerUp(handle, { pointerId: 1, clientY: 79 });
    expect(move).toHaveBeenCalledWith(0, 3);
});
