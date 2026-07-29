export interface TextRevealQueue {
  enqueue(text: string): void;
  drain(): Promise<void>;
  cancel(): void;
}

interface TextRevealOptions {
  intervalMs?: number;
  instant?: boolean;
}

/**
 * Smooths coarse SSE text blocks into small, Unicode-safe visual increments.
 * This is presentation-only: the backend remains the source of truth for
 * security decisions and terminal stream events.
 */
export function createTextRevealQueue(
  onReveal: (text: string) => void,
  { intervalMs = 18, instant = false }: TextRevealOptions = {},
): TextRevealQueue {
  let pending: string[] = [];
  let timer: ReturnType<typeof setTimeout> | null = null;
  let cancelled = false;
  let drainWaiters: Array<() => void> = [];

  function resolveDrainWaiters() {
    if (pending.length > 0 || timer !== null) return;
    const waiters = drainWaiters;
    drainWaiters = [];
    waiters.forEach((resolve) => resolve());
  }

  function schedule() {
    if (cancelled || timer !== null || pending.length === 0) {
      resolveDrainWaiters();
      return;
    }

    timer = setTimeout(() => {
      timer = null;
      if (cancelled) {
        resolveDrainWaiters();
        return;
      }

      const charactersPerTick = pending.length > 360
        ? 5
        : pending.length > 160
          ? 3
          : 2;
      onReveal(pending.splice(0, charactersPerTick).join(""));

      if (pending.length > 0) schedule();
      else resolveDrainWaiters();
    }, intervalMs);
  }

  return {
    enqueue(text) {
      if (cancelled || !text) return;
      if (instant) {
        onReveal(text);
        return;
      }
      pending.push(...Array.from(text));
      schedule();
    },

    drain() {
      if (cancelled || (pending.length === 0 && timer === null)) {
        return Promise.resolve();
      }
      return new Promise<void>((resolve) => drainWaiters.push(resolve));
    },

    cancel() {
      if (cancelled) return;
      cancelled = true;
      pending = [];
      if (timer !== null) clearTimeout(timer);
      timer = null;
      resolveDrainWaiters();
    },
  };
}
