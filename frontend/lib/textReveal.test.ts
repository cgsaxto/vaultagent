import { afterEach, describe, expect, it, vi } from "vitest";

import { createTextRevealQueue } from "./textReveal";

afterEach(() => {
  vi.useRealTimers();
});

describe("createTextRevealQueue", () => {
  it("reveals a coarse block over multiple Unicode-safe ticks", async () => {
    vi.useFakeTimers();
    const chunks: string[] = [];
    const queue = createTextRevealQueue((text) => chunks.push(text), { intervalMs: 10 });

    queue.enqueue("Vault 🔐 secure");
    await vi.advanceTimersByTimeAsync(10);

    expect(chunks.join("").length).toBeGreaterThan(0);
    expect(chunks.join("")).not.toBe("Vault 🔐 secure");

    const drained = queue.drain();
    await vi.runAllTimersAsync();
    await drained;

    expect(chunks.join("")).toBe("Vault 🔐 secure");
    expect(chunks.length).toBeGreaterThan(1);
  });

  it("cancels pending text and resolves drain waiters", async () => {
    vi.useFakeTimers();
    const onReveal = vi.fn();
    const queue = createTextRevealQueue(onReveal, { intervalMs: 10 });

    queue.enqueue("sensitive pending text");
    const drained = queue.drain();
    queue.cancel();
    await drained;
    await vi.runAllTimersAsync();

    expect(onReveal).not.toHaveBeenCalled();
  });

  it("reveals instantly when reduced motion is requested", async () => {
    const onReveal = vi.fn();
    const queue = createTextRevealQueue(onReveal, { instant: true });

    queue.enqueue("complete block");
    await queue.drain();

    expect(onReveal).toHaveBeenCalledWith("complete block");
  });
});
