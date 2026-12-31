"""Greedy packing for one person's open time. Offsets are integer local minutes."""
from dataclasses import dataclass
from graphlib import TopologicalSorter


@dataclass(frozen=True)
class Task:
    key: str
    title: str
    minutes: int
    priority: int
    after: tuple[str, ...] = ()


def schedule(tasks, windows, *, done=(), pins=None, rank=None, budget=None, focus=None, today_window=None):
    """Return proposed blocks, backlog and conflicts. An invalid pin needs review."""
    tasks, windows, pins = list(tasks), sorted(windows), dict(pins or {})
    if budget is not None and (type(budget) is not int or budget < 0):
        raise ValueError("Budget must be a nonnegative number of minutes")
    remaining = budget if budget is not None else sum(t.minutes for t in tasks)
    lookup = {t.key: t for t in tasks}
    if len(lookup) != len(tasks) or any(type(t.minutes) is not int or t.minutes <= 0 for t in tasks):
        raise ValueError("Tasks need unique IDs and positive integer minutes")
    if (any(type(s) is not int or type(e) is not int or s < 0 or s >= e for s, e in windows)
            or any(b[0] < a[1] for a, b in zip(windows, windows[1:]))):
        raise ValueError("Bad or overlapping availability")
    list(TopologicalSorter({t.key: t.after for t in tasks}).static_order())
    done = set(done)
    pending = set(lookup) - done
    blocks, conflicts, reasons = [], [], {}
    limits = focus or {}
    # An invalid commitment stays visible and cannot be silently moved.
    for key, start in sorted(pins.items(), key=lambda pair: pair[1]):
        if key in done:
            continue
        t = lookup.get(key)
        duration = t.minutes if t else 0
        # Keep a session already in progress until its original end. Only the
        # unelapsed minutes consume rolling capacity. A changed window still wins.
        if t and type(start) is int and today_window:
            opens, now, closes = today_window
            if opens <= start < now < start + duration <= closes:
                duration -= now - start
                start = now
        if not t:
            reasons[key] = "This task is no longer on the active plan"
        elif not set(t.after) <= done:
            reasons[key] = "Finish prerequisites first"
        elif type(start) is not int or not any(s <= start and start+duration <= e for s,e in windows):
            reasons[key] = "Outside remaining availability"
        elif t.minutes > limits.get(start // 1440, 1440):
            reasons[key] = "Longer than the day's focus limit"
        elif any(start < e and s < start+duration for s,e,_ in blocks):
            reasons[key] = "Overlaps another commitment"
        elif duration > remaining:
            reasons[key] = "Exceeds the remaining weekly budget"
        if key in reasons:
            conflicts.append(key)
            continue
        blocks.append((start, start + duration, key))
        pending.remove(key)
        remaining -= duration
    if conflicts and focus is None:
        # Preserve conservative behavior for standalone scheduler users.
        return dict(blocks=sorted(blocks), backlog=sorted(pending), conflicts=conflicts)
    free = []
    for lo, hi in windows:
        cursor = lo
        for start, end, _ in blocks:
            if lo <= start < hi:
                if cursor < start:
                    free.append((cursor, start))
                cursor = end
        if cursor < hi:
            free.append((cursor, hi))
    finished = {k: 0 for k in done}
    finished.update({k: end for _, end, k in blocks})
    for lo, hi in free:
        cursor = lo
        while cursor < hi:
            ready = [lookup[k] for k in pending if k not in reasons
                     and lookup[k].minutes <= min(hi-cursor, remaining, limits.get(cursor//1440,1440))
                     and all(p in finished and finished[p] <= cursor for p in lookup[k].after)]
            if not ready:
                break
            t = min(ready, key=lambda x: (-(rank(x, cursor) if rank else x.priority), x.key))
            end = cursor + t.minutes
            blocks.append((cursor, end, t.key))
            finished[t.key] = end
            pending.remove(t.key)
            remaining -= t.minutes
            cursor = end
    return dict(blocks=sorted(blocks), backlog=sorted(pending), conflicts=conflicts, reasons=reasons)
