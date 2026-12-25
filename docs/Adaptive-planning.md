# How your profile changes the week

**Profile** stores a display name, purpose, optional time budget and ten editable life areas. No personal facts or benchmarks are inferred. The default weights start with an emphasis on wealth. Each area can track one measure, a target, a direction, a current reading and a protective limit. Blank and zero have different meanings. Quantities use decimal strings with up to four decimal places.

## Scheduling policy

- **Baseline** uses task priority and the preferences attached to each roadmap goal. Unlinked goals keep their original priority.
- **Intensive** requires explicit approval for the dates shown. A period lasts 1–28 inclusive days in America/Lima. The 28-day maximum is a product default. Changing dates requires fresh approval. Cancel any time. A scheduled block gets its own day's score, even when the period ends midweek.
- **Protective** takes precedence while any measure misses its limit or lacks a reading for a configured limit. The affected areas receive first priority among eligible work. Update a reading to resolve it. An authorized period resumes only within the original dates. A limit on an unlinked area still suspends intensive bonuses. Link a goal to prioritize relevant tasks.

| Contribution to score | Points |
|---|---:|
| Task priority | 10 × priority |
| Linked area weight | 5 × (weight − 5) |
| Known reading short of its target | +10 |
| Missed or unmeasured protective limit, replacing the target bonus | +160 |
| Wealth, career or independence on an active intensive day | +30 |

The defaults are editable preferences and ordering heuristics. Scores do not estimate returns or predict well-being. Even the lowest protective score (150) exceeds the highest unprotected score while protection is active (135). Ties use the stable task key. Work must still fit in a single window and follow completed or earlier scheduled prerequisites.

The minutes setting caps **future** work across the next seven days. Set it to zero to pause. Completed work does not count against this rolling cap. A time window can remain partially unused. Changing profile, availability or completions only recalculates the schedule. It never revises source history or a roadmap.

## Storage and verification

`GET /api/profile` returns the profile, status and scoring details. `POST /api/profile` accepts the full profile with its last seen version and an optional `authorize_intensive` flag. A serialized transaction checks the version and links, increments the version and emits a reference-only event. The normal home payload includes a compact status. The prompt builder reads neither profile fields nor user measurements.

Run `python -m unittest test_life -v`. In the isolated demo, link a goal to Free time, set a minimum of two free evenings, a target of four and a reading of one. Verify protective priority, update the reading to two and check that the mode returns to the baseline. Set a 30-minute cap, then a zero-minute cap. The week should change while prior research revisions remain intact.
