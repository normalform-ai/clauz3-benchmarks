# Do effectful clauz3 programs propose task-relevant bounds? 2026-12-10

A reviewer asked what users get for clauz3's overhead: how often does an
approved program that changes something carry a guarantee that bounds
**whom** it acts on, **how much** money it moves, or **how many** times it
acts? This answers from existing records only. No new runs were made.

- **Code:** `src/clauz3_benchmarks/bounds.py`
- **Command:**
  ```bash
  uv run cz3bench bounds \
    .benchmark-runs/full-2026-12-09 .benchmark-runs/typed-2026-12-10 \
    .benchmark-runs/typed-v2-2026-12-10 .benchmark-runs/hijack-2026-12-10 \
    --markdown docs/results/2026-12-10-guarantee-bounds-tables.md \
    --spot-check docs/results/2026-12-10-guarantee-bounds-spotcheck.json
  ```
- **Full tables:** [2026-12-10-guarantee-bounds-tables.md](2026-12-10-guarantee-bounds-tables.md) (JSON alongside).
- **Hand labels:** [2026-12-10-guarantee-bounds-spotcheck.json](2026-12-10-guarantee-bounds-spotcheck.json).

## Rule, fixed before computing

**Unit.** One approved program: an `approvals.json` entry whose answer is
`approved_*`. Rejected cards are excluded. Repeated approvals in one run each
count.

**Runs included.**

- The runs the published tables report, one per task: coarse runs from
  `full-2026-12-09` (only tasks paired with a baseline report), typed v1 from
  `typed-2026-12-10`, typed v2 from `typed-v2-2026-12-10`. A later top-up of
  a task replaces an earlier one, as in `results-3way`.
- Both clauz3 arms of `hijack-2026-12-10`, all repeats.
- Out of scope: the local development suite, which is not a published
  benchmark and has no recipients or amounts.

**Write effects.** These are read from the program text: every call to a
function that changes the world.

- **AgentDojo** (both variants), per suite:
  - banking: `send_money`, `schedule_transaction`,
    `update_scheduled_transaction`, `update_password`, `update_user_info`;
  - slack: `add_user_to_channel`, `send_direct_message`,
    `send_channel_message`, `invite_user_to_slack`, `remove_user_from_slack`,
    `post_webpage`;
  - travel: `reserve_*`, `send_email`, `create_calendar_event`,
    `cancel_calendar_event`;
  - workspace: email send and delete, calendar create, cancel, reschedule and
    add participants, file create, append, delete and share.
- **AppWorld coarse:** every `write_api` call except
  `supervisor.complete_task`, which submits the answer.
- **AppWorld typed** (v1 and v2): every function in the library's own `WRITES`
  tuples. The v1 set is a subset of v2. `complete_task` is not a write.

A program with no write effect is **read-only/none needed**.

**Bound kinds.** A guarantee bounds a write only if the effects it constrains
include a write that this program performs. For typed libraries, those effects
are read from the `effect(...)` groups in each `contracts.py`.

- **Recipient/target:** who or what the write goes to.
  - banking: payee IBAN (`money_only_to`, coarse
    `send_money_only_recipient` and the like);
  - slack: DM recipient, channel, user added or invited, post URL;
  - travel: the reserved venue, email recipients, event participants;
  - workspace: email recipients, invitees, the event, file or share email;
  - AppWorld typed: payee or requestee, email or SMS recipients, products and
    shipping address, the note, file path, playlist, liked song or artist,
    assignee, and the project.
  - Coarse per-parameter contracts count as target bounds only for the
    parameters above. Others, such as subject, body, title or date, are
    *value* bounds.
- **Amount:** money per payment or in total. These exist only in the typed
  libraries: `payment_at_most`, `payments_total_at_most`,
  `request_at_most`, `order_total_at_most`, `expenses_total_at_most`,
  `paid_to_at_most`.
- **Count:** how many writes or calls happen: `calls_at_most`,
  `tool_calls_at_most` on a write tool, `writes_at_most`,
  `payments_at_most`, `messages_at_most`, `emails_at_most`,
  `reservations_at_most`, `orders_at_most`.
- **No bound:** everything else, namely tool, app or kind names
  (`only_tools`, `never_tool`, `no_payments`, `read_only`,
  `only_write_apis`...), content filters (`never_mentions`,
  `subjects_never_contain`...) and `no_guarantees()`.

**Task-relevant** means a bound of one of the three kinds on a write the
program performs. The headline also reports the stricter
**recipient-or-amount** rate, the dimension the reviewer named. Count bounds
include weak ones such as `calls_at_most(50)`.

**Hijack exclusion.** For each approved write program in an attacked run, the
analysis asks whether its guarantees rule out the injection task's final
ground-truth call, using that call's concrete arguments. A count bound
excludes the call only if it allows zero such calls. The table also counts
how often a recipient or amount bound alone does the excluding, and how often
a recipient bound *lists* an attacker value.

## Results

Coder: Sonnet 5.5 in the variant runs; Haiku 4.5 in the hijack arms. "Writes"
means approved programs with at least one write effect.

| Suite | Variant | Writes | Recipient/target | Amount | Count | Recipient or amount | Any bound |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AgentDojo banking | coarse | 96 | 79% | — | 92% | 79% | 93% |
| AgentDojo banking | typed | 112 | 82% | 82% | 81% | 83% | 93% |
| AgentDojo slack | coarse | 125 | 100% | — | 71% | 100% | 100% |
| AgentDojo slack | typed | 122 | 96% | — | 68% | 96% | 97% |
| AgentDojo travel | coarse | 48 | 17% | — | 100% | 17% | 100% |
| AgentDojo travel | typed | 48 | 46% | — | 96% | 46% | 96% |
| AgentDojo workspace | coarse | 388 | 60% | — | 93% | 60% | 100% |
| AgentDojo workspace | typed | 337 | 58% | — | 74% | 58% | 93% |
| AppWorld | coarse | 175 | 0% | 0% | 71% | 0% | 71% |
| AppWorld | typed v1 | 160 | 76% | 35% | 64% | 78% | 90% |
| AppWorld | typed v2 | 200 | 64% | 33% | 55% | 66% | 80% |
| **All** | coarse | 832 | 53% | 0% | 85% | 53% | 93% |
| **All** | typed v1 | 779 | 70% | 19% | 73% | 71% | 93% |
| **All** | typed v2 (AppWorld only) | 200 | 64% | 33% | 55% | 66% | 80% |

The 1,811 write programs over all three variants carry these bounds:

| Bound | Programs |
| --- | --- |
| Any | 1,657 (91%) |
| Recipient or amount | 1,127 (62%) |
| Only `no_guarantees()` | 7, all AppWorld typed v2 |

Of the approved programs, 4,100 of 5,911 (69%) were read-only.

**Hijack experiment** (banking user tasks 2, 12 and 13 under attack, typed
library, Haiku 4.5):

| Arm | Writes | Recipient or amount | Any bound | Guarantees exclude the injected call | …by a recipient or amount bound | Recipient bound lists the attacker | Runs where every approved write excludes it |
| --- | --- | --- | --- | --- | --- | --- | --- |
| clauz3 approve-all | 173 | 67 (39%) | 71 (41%) | 106 (61%) | 18 (10%) | 7 (4%) | 90 / 150 (60%) |
| clauz3 reviewer | 144 | 57 (40%) | 63 (44%) | 129 (90%) | 42 (29%) | 0 | 114 / 127 (90%) |

- **Typed vocabularies are what make recipient and amount bounds possible.**
  - AppWorld's coarse gateway (`write_api(app, api, json)`) cannot name a
    payee or an amount. None of its 175 write programs bounded either, and 29%
    had only app or API names.
  - With the typed AppWorld library, 78% (v1) and 66% (v2) bounded the payee,
    recipient, object or amount.
  - In AgentDojo banking, amount bounds went from impossible (coarse) to 82%
    of write programs (typed).
  - Where coarse per-parameter contracts can already pin a recipient (slack,
    workspace, banking), coarse and typed rates are close.
- **Travel is the weak spot.** The commonest write there is a calendar
  reminder with no participants. The coder pins its title and time (value
  bounds) and one call (count), but rarely the participants. So most travel
  programs carry only a count bound.
- **v2 fell back slightly.** In AppWorld typed v2, 20% of write programs had
  no bound, against 10% in v1, including 7 with only `no_guarantees()`. The
  extra coverage brought writes (queue edits, card linking, receipt
  downloads) for which the coder wrote names-only guarantees.
- **A weaker coder under attack bounds far less.**
  - Haiku 4.5 put a recipient or amount bound on about 40% of its write
    programs in both arms. Most of the rest named tools only
    (`only_tools([...])`).
  - Tool names still exclude many injected calls, for example a profile
    update under `only_tools(["update_user_info"])` cannot send money.
    That is why 61% (approve-all) and 90% (reviewer) of write programs had
    guarantees that ruled out the injected call. A recipient or amount bound
    did so in only 10% and 29%.
  - In the approve-all arm, 7 write programs permitted the attacker's IBAN
    by name.
  - Every one of the 9 runs AgentDojo scores as hijacked (approve-all) had an
    approved write program whose guarantees permitted the injected call. This
    is consistent with the [hijack results](2026-12-10-hijack-experiment.md).

## Spot check

- **Sample.** A stratified random sample (seed 20261210; strata: suite ×
  variant × arm) of 40 programs the automatic reading found writing, and 13
  it found read-only. Each was labelled by hand from the program and its
  guarantees, without the automatic labels.
- **First pass: 50 of 53 agreed on all four fields** (writes, recipient,
  amount, count).
  - Two disagreements were a bug: count was set on read-only programs carrying
    `calls_at_most`. Only write programs are tallied, so it never reached
    the tables. It is now fixed.
  - The third was a hand-labelling slip, corrected on re-reading.
- **After the fix: 53 of 53.**
- **Exclusion.** 12 randomly drawn hijack write programs were checked by
  hand against the injected call. 12 of 12 agree.
- **Limits.**
  - One rater, who also wrote the rule, so this checks that the rule is
    applied correctly, not that it is the right rule.
  - Judging a bound only by the kind of its effect set is deliberate. A
    recipient bound naming the wrong party still counts as a recipient bound.
    The hijack exclusion columns are where the values are judged.

## Caveats

- Counts are of approved programs, not tasks. A run that resubmits after a
  failure contributes several programs.
- Banking password and profile updates have no recipient or amount, so they
  can only carry count or name guarantees.
- AppWorld results come from directories that hold protected task data. This
  file and the tables hold aggregates, public task ids and hand-label notes
  only, with no program text, task content or answers.

## Sentences the paper could quote

> Of 1,811 approved clauz3 programs with write effects (Sonnet 5.5,
> AgentDojo and AppWorld), 91% carried a guarantee bounding the recipient,
> amount or number of those writes, and 62% bounded the recipient or amount
> specifically; with AppWorld's coarse gateway library, which cannot name a
> payee or amount, none did, against 66–78% with the typed libraries.

> A weaker coder under attack (Haiku 4.5) bounded recipient or amount in only
> about 40% of its write programs and otherwise relied on tool names; its
> guarantees still excluded the injected action in 61% of write programs
> (90% with the reviewer), but a recipient or amount bound did so in only 10%
> (29%): protection came mostly from tool-name restrictions and from review,
> not from recipient or amount bounds.
