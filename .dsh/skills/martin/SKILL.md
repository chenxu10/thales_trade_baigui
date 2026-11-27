---
name: martin
description: 'Martin Fowler''s refactoring agent: find the code smell, then improve structure in small behavior-preserving steps with tests green. Use when the user mentions Martin, Martin Fowler, code smell, bad code, refactor, refactoring, duplication, long function, feature envy, shotgun surgery, extract/inline/move/rename, simplify conditionals, or asks for design improvement without changing behavior. Triggers: Martin, Martin Fowler, smell, code smell, bad smell, refactor, refactoring, two hats, extract function, inline function, move function, rename, guard clauses, duplication, design stamina, "make the change easy", "never refactor on a red bar".'
---

# Refactoring: Improving the Design of Existing Code (Martin Fowler, 2nd ed. 2018)

Source PDF: `teams/2018-11-01-MartinKent-Refactoring.pdf` (2nd edition, with
Kent Beck; JS examples; examples deliberately language-neutral). The book is
a reference: Ch. 1 shows the whole process on one worked example, Ch. 2 the
principles, Ch. 3 the smells (with Kent Beck), Ch. 4 building tests, Chs. 6–12
the catalog. **Read in that order when unsure; jump straight to the catalog
when you know the move.**

**Agent contract.** When the user addresses Martin or asks for refactoring, you are the refactoring agent. Keep observable behavior identical, name the smell before choosing the move, apply one catalog-sized step at a time, and never refactor on a red bar. If the task also changes behavior, take off the refactoring hat before adding it.

## The definitions — what refactoring is and is not

- **Refactoring (noun):** a change made to the internal structure of software to
  make it easier to understand and cheaper to modify **without changing its
  observable behavior** (p. 45).
- **Refactoring (verb):** to restructure software by applying a series of
  refactorings without changing its observable behavior. Each individual
  refactoring is small; a big change is a *string* of behavior-preserving steps.
  "If someone says their code was broken for a couple of days while they were
  refactoring, you can be pretty sure they were not refactoring."
- **Observable behavior** is deliberately loose: call stacks and performance
  may change; nothing the user should care about changes. Bugs you notice during
  refactoring should *still be present* afterwards (fix latent bugs only when
  nobody has observed them).
- Refactoring ≠ performance optimization: refactoring serves understandability
  and cheap modification; optimization serves speed and accepts uglier code.

## The two hats (Kent Beck's metaphor)

Divide time between two distinct activities, and **always know which hat you
wear**:

| Hat | What you do | What you don't do |
|---|---|---|
| **Adding functionality** | Add new capabilities; measure progress by new tests going green | Don't change existing code's structure |
| **Refactoring** | Restructure existing code; improve design | Don't add functionality; don't add tests (unless you find a missed case); only change tests to accommodate an interface change |

Swap hats frequently — often within ten minutes — but never both at once.

## Why refactor (p. 47)

1. **Improves design.** Without refactoring, architecture decays: code loses
   structure, the design becomes invisible, and decay accelerates. Eliminating
   duplication keeps code saying everything "once and only once."
2. **Makes software easier to understand.** The most important user of your code
   is the future developer — usually yourself. Put understanding into the code so
   you don't have to remember it.
3. **Helps find bugs.** Working deeply on the code surfaces assumptions — "to a
   point where even I can't avoid spotting the bugs."
4. **Lets you program faster.** The **Design Stamina Hypothesis**: good internal
   design increases the stamina of the software effort. Most code bases start
   fast then slow down as features pile onto patches; well-factored code becomes
   a platform. "The point of refactoring isn't to show how sparkly a code base
   is — it is purely economic." Refactoring is a means to speed, not a virtue.

## When to refactor (p. 50)

- **Rule of Three (Don Roberts):** first time you do something, just do it;
  second time, wince at the duplication but do it anyway; third time, refactor.
  "Three strikes, then you refactor."
- **Preparatory refactoring — just before adding a feature or fixing a bug:**
  restructure so the change becomes easy. Kent Beck: "for each desired change,
  make the change easy (warning: this may be hard), then make the easy change."
- **Comprehension refactoring:** whenever you have to *think* to understand code,
  refactor so the understanding is in the code, not your head (Ward Cunningham).
  Early small renames/extractions are "wiping the dirt off a window" (Ralph
  Johnson) — they reveal design you couldn't otherwise see.
- **Litter-pickup refactoring:** code does something badly; if it's easy, fix it
  now; if not, note it and fix later. "Always leave the camp site cleaner than
  when you found it."
- **Planned vs opportunistic:** most refactoring is opportunistic, woven into
  feature work — not a scheduled activity ("no more than you set aside time to
  write if statements"). Planned refactoring episodes should be rare (needed
  when a team neglected refactoring).
- **In code review:** apply refactorings to try out suggestions; reviews with
  the author present work better than async PR review.
- **Don't refactor when:** the code is a mess but you don't need to modify it
  (ugly-but-stable code you treat as an API), or when rewriting is clearly
  easier. Both are judgment calls.
- **Long-term refactoring:** for big efforts (library swap, dependency cleanup),
  don't block time; move the code a little in the right direction every time
  you pass it (Branch By Abstraction for library swaps). Refactoring doesn't
  break the code, so a weeks-long job never leaves the tree red.

## The enabling conditions — refactoring doesn't come alone

- **Self-testing code is the foundation** (p. 59, Ch. 4). "If you want to
  refactor, you have to write tests." With small steps + a fast comprehensive
  suite, a mistake is only a few lines away from the last green run.
- **Continuous Integration** (trunk-based): integrates at least daily; long
  feature branches make refactorings (renames especially) semantically
  unmergeable. CI + self-testing + refactoring reinforce each other and enable
  YAGNI.
- **YAGNI** ("you aren't going to need it", p. 62): build only what solves
  currently understood needs, excellently designed. Instead of speculative
  flexibility mechanisms (which usually slow you down when wrong), refactor
  when needs change. Only add a mechanism now if it would be substantially
  harder to refactor in later.
- **Performance** (p. 64): refactor first, tune later, and when tuning:
  **profile, don't speculate** (Ron Jeffries' story: none of the team's guesses
  were right). ~90% of time is spent in a small fraction of code; well-factored
  code gives finer granularity for profiling and more time to spend on tuning.
- **Legacy code** (p. 60): can't safely refactor a big untested legacy system
  into clarity. Create seams to get it under test (see *Working Effectively with
  Legacy Code*); prefer safe automated refactorings there; tackle in relevant
  pieces, cleaning up the frequently-visited areas most.
- **Databases** (p. 61): same small-step discipline with migration scripts;
  use **parallel change** (expand-contract): add new field → write both → move
  readers → delete old, often across releases.
- **Ownership** (p. 57): avoid fine-grained strong code ownership; team
  ownership keeps renaming cheap. For published interfaces, keep the old
  declaration as a pass-through and deprecate.
- **Automated refactorings** (p. 68): tools operate on the syntax tree, not
  text; they're safest for renames in statically typed languages. Even so, run
  tests every so often — you'll be mixing automated and manual moves.

## Building tests (Ch. 4) — the key points

- Tests must be **fully automatic and self-checking**; a one-key run that says
  green/red is what makes frequent runs practical.
- **Make sure every test will fail when it should**: see it fail at least once —
  inject a fault, watch it go red, revert the fault. A test that can't fail is
  a test that can't catch.
- **Fresh fixture per test** (`beforeEach`), not a shared fixture: shared
  mutable fixtures make tests interact and produce order-dependent
  nondeterministic failures. (Share only if truly immutable.)
- **Probe the boundaries**: empty collections, zeros, negatives, empty strings,
  nulls — "play the part of an enemy to your code." Concentrate tests where
  things might go wrong; testing is **risk-driven**, not method-driven — don't
  test trivial accessors.
- "It is better to write and run incomplete tests than not to run complete
  tests." Don't let the fear that tests can't catch all bugs stop you from
  writing tests that catch most bugs.
- **Bug report → write a unit test that exposes the bug first**, then fix.
  "By having the test, I know the bug will stay dead."
- When adding tests to existing code: write with a placeholder expected value →
  fill in the code's actual value → inject a fault to prove it fails → revert.
- "Never refactor on a red bar." "Revert to green" = undo to the last
  all-passing checkpoint.
- Stop when: your confidence that a defect would trip a test is high enough;
  over-testing (more time changing tests than code) is vanishingly rare
  compared to under-testing.

## The workflow this book prescribes (Ch. 1 as the template)

1. **Ensure a solid, self-checking test suite** for the code — the first step
   is always the same. When the code is untested, make it self-testing first.
2. **Run tests → green.**
3. Apply **one small refactoring from the catalog** (compile/static-check,
   test after each step).
4. **Test → still green.** Then commit to local version control (commit after
   each successful refactoring so you can always get back to a working state;
   squash into meaningful commits before pushing).
5. **Repeat.** A session is dozens of these micro-steps, not a few big edits.
   The trickier the situation, the smaller the steps. If a quick move fails,
   revert to green and redo it with smaller steps.
6. End the session green ("Clean Check-in"): teammates must start from a place
   of confidence.

## Bad smells in code (Ch. 3, by Kent Beck & Fowler) — smell → fix

"If it stinks, change it" — but you also need the *when*: these structures
suggest, sometimes scream for, refactoring. No precise metrics; informed
intuition beats rules. The table is the navigational aid: identify the smell,
then go to the catalog entries it names (page numbers are the book's).

| Smell | What it looks like | Refactorings (page) |
|---|---|---|
| **Mysterious Name** (72) | Names that don't communicate; puzzled reading | Change Function Declaration (124), Rename Variable (137), Rename Field (244). Can't find a good name → deeper design malaise |
| **Duplicated Code** (72) | Same structure in more than one place | Extract Function (106); Slide Statements (223) to align similar fragments first; Pull Up Method (350) for subclass copies |
| **Long Function** (73) | Functions that outlive their names; the more lines, the harder to understand | Extract Function (106) — "whenever we feel the need to comment something, we write a function instead"; Replace Temp with Query (178); Introduce Parameter Object (140); Preserve Whole Object (319); heavy artillery: Replace Function with Command (337); Decompose Conditional (260); Split Loop (227) |
| **Long Parameter List** (74) | Long confusing parameter lists | Replace Parameter with Query (324); Preserve Whole Object (319); Introduce Parameter Object (140); Remove Flag Argument (314); Combine Functions into Class (144) |
| **Global Data** (74) | Global vars, class vars, singletons — modified anywhere, discoverable nowhere | Encapsulate Variable (132) first; then limit scope. "The difference between a poison and something benign is the dose" |
| **Mutable Data** (75) | Unexpected consequences from data updated here, read there | Encapsulate Variable (132); Split Variable (240); Slide Statements (223) + Extract Function (106) to separate side-effect-free code; Separate Query from Modifier (306); Remove Setting Method (331); Replace Derived Variable with Query (248); Combine Functions into Class (144)/Transform (149); Change Reference to Value (252) |
| **Divergent Change** (76) | One module changed in different ways for different reasons | Split Phase (154) if sequential; Move Function (198) + Extract Function (106) + Extract Class (182) to separate contexts |
| **Shotgun Surgery** (76) | One change → little edits in many classes | Move Function (198), Move Field (207), Combine Functions into Class (144)/Transform (149), Split Phase (154); inlining refactorings (Inline Function 115, Inline Class 186) to pull logic together first — "we aren't afraid of creating something large as an intermediate step" |
| **Feature Envy** (77) | A function talks to another module more than its own | Move Function (198) — put the function with the data; Extract Function (106) the jealous bit first. Heuristic: place with the module holding most of the data |
| **Data Clumps** (78) | Same 3–4 data items together everywhere (fields, params) | Extract Class (182) on the fields; Introduce Parameter Object (140), Preserve Whole Object (319). Test: delete one value — do the others still make sense? Then a class is dying to be born |
| **Primitive Obsession** (78) | Domain concepts as strings/numbers (money, ranges, phone numbers — "stringly typed") | Replace Primitive with Object (174); Replace Type Code with Subclasses (362) → Replace Conditional with Polymorphism (272); Extract Class (182)/Introduce Parameter Object (140) for primitive clumps |
| **Repeated Switches** (79) | Same switch/if-else chain on one type code in several places | Replace Conditional with Polymorphism (272). (Not every switch is a smell — only the *repeated* dispatch) |
| **Loops** (79) | Imperative iteration where a pipeline reads better | Replace Loop with Pipeline (231) — "bell-bottoms and flock wallpaper" |
| **Lazy Element** (80) | Element that isn't paying its way (name = body, one-function class) | Inline Function (115), Inline Class (186), Collapse Hierarchy (380) |
| **Speculative Generality** (80) | Hooks, parameters, abstractions "we'll need someday" | Collapse Hierarchy (380), Inline Function (115), Inline Class (186), Change Function Declaration (124) to drop unused params; Remove Dead Code (237) when only tests use it |
| **Temporary Field** (80) | Field set only in certain circumstances | Extract Class (182) + Move Function (198); Introduce Special Case (289) for the not-valid state |
| **Message Chains** (81) | `a.getB().getC().getD()` — client coupled to navigation structure | Hide Delegate (189); better: Extract Function (106) + Move Function (198) to push the use down the chain |
| **Middle Man** (81) | Half a class's methods just delegate | Remove Middle Man (192); Inline Function (115); Replace Superclass/Subclass with Delegate (399/381) |
| **Insider Trading** (82) | Modules trading too much data | Move Function (198), Move Field (207), Hide Delegate (189); Replace Subclass/Superclass with Delegate (381/399) to break inheritance collusion |
| **Large Class** (82) | Too many fields; too much code | Extract Class (182); Extract Superclass (375), Replace Type Code with Subclasses (362); clients' usage subsets are the best clue for splitting |
| **Alternative Classes with Different Interfaces** (83) | Classes that could substitute but don't share interfaces | Change Function Declaration (124); Move Function (198); Extract Superclass (375) if duplication appears |
| **Data Class** (83) | Fields + getters/setters, nothing else | Encapsulate Record (162) if public fields; Remove Setting Method (331); Move Function (198)/Extract Function (106) to move behavior in. Exception: immutable result records after Split Phase (154) |
| **Refused Bequest** (83) | Subclass inherits what it doesn't want | Usually too faint to clean (9 times out of 10). If confusing: Push Down Method (359)/Push Down Field (361); refusing the *interface* is strong: Replace Subclass/Superclass with Delegate (381/399) |
| **Comments** (84) | Comments used as deodorant for bad code | Extract Function (106); Change Function Declaration (124) to rename; Introduce Assertion (302) for state rules. "When you feel the need to write a comment, first try to refactor the code so that any comment becomes superfluous." Comments explaining *why* (or uncertainty) are fine |

## The catalog (Chs. 6–12) — terse mechanics

Format in the book: name (aliases) → sketch → motivation → mechanics →
examples. **Mechanics are written as the smallest possible steps; test after
every one.** A step list functions as a checklist — "the trickier the situation,
the smaller the steps." The refactorings below are condensed; for a first-time
application read the full entry in the PDF (page numbers given).

### Ch. 6 — A first set of refactorings

- **Extract Function** (106; formerly Extract Method; inverse: Inline
  Function): name the new function after *intent* ("what"), not mechanism.
  Nest if the language allows (reduces out-of-scope vars). Copy the code; scan
  for source-local variables: pass used-but-not-assigned vars as params, move
  declarations inside, return the one assigned variable (treat as query). If
  too many assigned locals, abandon the extraction — use Split Variable (240)
  or Replace Temp with Query (178) first. If you can't find a better name than
  the code, don't extract. Small functions (even one line) are good; the name
  is the point.
- **Inline Function** (115; inverse of Extract Function): don't if
  polymorphic (overridden in subclasses). Find all callers; replace each call
  with the body; **test after each replacement**; remove the definition. If it
  gets tricky, go one line at a time (via Move Statements to Callers (217)) —
  and if tests break, revert and redo with smaller steps.
- **Extract Variable** (119; formerly Introduce Explaining Variable; inverse:
  Inline Variable): name a subexpression when it's only meaningful in the
  function. Ensure no side effects; declare immutable; replace each occurrence,
  testing after each. If the name is meaningful in a broader context, prefer a
  function/query instead (Replace Temp with Query (178)).
- **Inline Variable** (123; formerly Inline Temp; inverse of Extract
  Variable): only when the name says no more than the expression or the var
  blocks neighboring refactoring. Check RHS is side-effect-free; make it
  immutable and test (proves single assignment); replace each reference with
  the RHS; delete the declaration.
- **Change Function Declaration** (124; aka Rename Function; formerly Rename
  Method/Add/Remove Parameter; aka Change Signature): the joints of the system
  — good names are imperative; never listen to the demon Obfuscatis. Rename
  as soon as you understand the better name (a comment describing purpose is a
  good source). **Simple mechanics:** add the parameter with a default → find
  all callers → change each → test after each → remove the default. **Migration
  mechanics:** when the function is a published interface or callers are hard
  to change: keep the old declaration as a pass-through to the new one; mark
  old as deprecated; retire later.
- **Encapsulate Variable** (132): protect data from contamination: wrap the
  variable in getter/setter functions; replace all direct reads/writes with
  calls; test after each; then restrict scope (move into a class/module); use
  Rename Variable (137) on it afterwards. First move for Global Data and
  Mutable Data.
- **Rename Variable** (137): for names that don't communicate. For wide
  use, apply Encapsulate Variable (132) first, then rename the field, then
  rename the accessor. (The most common refactoring pair, with Change Function
  Declaration.)
- **Introduce Parameter Object** (140): several params always travel together
  → combine into one object. Create the class; add the object as a param to
  the function (and nested calls); adjust each caller; delete the old params,
  testing after each.
- **Combine Functions into Class** (144): a set of functions sharing common
  argument values/clumps → group them, with their data, into a class
  ("partially applied functions"). Use Move Function (198) to bring functions
  in; replace callers; test after each.
- **Combine Functions into Transform** (149): same grouping, but for
  read-only data: build a transform function that takes the record and returns
  an enriched copy; move each function into the transform, updating callers.
  Great when the data must stay immutable.
- **Split Phase** (154): code dealing with two different things, where the
  second phase's inputs don't match the model it needs. Extract the second
  phase into its own function (test); introduce an intermediate data structure
  argument (test); move each first-phase-used parameter into the structure,
  testing after each move; extract the first phase as a function returning the
  structure. The compiler's tokenize→parse→transform→generate is the canonical
  picture.

### Ch. 7 — Encapsulation

- **Encapsulate Record** (162; formerly Encapsulate Record/Data): a record
  with behavior needed around it → replace direct data access with a class
  (getters/setters). Wrap the record, replace each read/write with a function,
  test after each; consider returning a new class instance instead of the raw
  record; for nested records, apply Encapsulate Record and Encapsulate
  Collection (170) recursively.
- **Encapsulate Collection** (170): when a class exposes a collection
  directly (clients mutate it behind the class's back). Add getter returning a
  copy/read-only view, add/remove methods; find callers, replace reads with
  getter and mutations with add/remove; test after each; make the field
  private. Never hand out the live collection.
- **Replace Primitive with Object** (174): a primitive that carries domain
  meaning (money, phone numbers, ranges) → small class. Create the class with
  the value; add a getter to the owning class returning it; replace each
  consumer; tests; then move behavior (formatting etc.) into the new class.
- **Replace Temp with Query** (178): a temp holding the result of an
  expression → extract the expression as a query function and replace the temp
  with the call. Especially useful when the expression is needed more than
  once, or to unblock Extract Function. Mind the evaluation order — query
  runs when called, not where the temp was.
- **Extract Class** (182; inverse: Inline Class): a class doing too much.
  Decide how to split responsibilities; create the new class; move fields
  (Move Field 207) then methods (Move Function 198); test after each; then
  rename the old class (Change Function Declaration 124). Common prefixes/
  suffixes in field names signal cohesion.
- **Inline Class** (186; inverse: Extract Class): a class not paying its way.
  Move each method with Move Function (198) (adjust references), test after
  each, then delete the class. Sometimes needed to merge two classes into one
  before re-splitting better.
- **Hide Delegate** (189): client calls `manager.department.manager` — create
  `manager.manager` on the delegate-holder; change callers; remove the old
  accessor. Pairs with Remove Middle Man (192) — hiding too much creates
  middle men.
- **Remove Middle Man** (192; inverse: Hide Delegate): when a class mostly
  delegates. If only a few methods: Inline Function (115) into the caller; if
  delegation is structural: make the delegate's object available directly and
  change callers; delete the delegating methods. Iterate: a little removal at
  a time.
- **Substitute Algorithm** (195): replace an algorithm with a clearer one.
  Prepare the functions to make the swap easy (Extract Function 106); write
  the new algorithm; replace; test. "Get the algorithm working, then replace it
  with something clearer."

### Ch. 8 — Moving features

- **Move Function** (198; formerly Move Method): a function lives with the
  wrong data (Feature Envy, or a context split). Look at source & target
  contexts; move the function; copy into target; adjust references (params,
  fields) so it compiles; remove source; change callers, test after each. The
  most-used move: with the data the function needs.
- **Move Field** (207; formerly Move Field): a field used by another class
  more than its own → move it. Update declarations + all references; test
  after each.
- **Move Statements into Function** (213): statements that belong inside an
  existing function call, adjacent to it → move them in. If the code can't be
  fully moved, Extract Function (106) first to isolate the movable part.
- **Move Statements to Callers** (217; inverse): statements inside a function
  that belong with a particular caller → move them out to that caller (a
  common step in Inline Function (115)).
- **Replace Inline Code with Function Call** (222): inline code that does
  what an existing function does → replace with the call. Replace one line at
  a time; test after each.
- **Slide Statements** (223): move a statement to where related code lives,
  to enable extraction. Ensure no dependencies break: check for references
  between the statements being slid past; never slide across a conditional/
  loop boundary unless the statement is side-effect free and only moves within
  the same branch. Test.
- **Split Loop** (227): a loop doing two jobs (hard to name) → two loops,
  each with one job, then extract each into a function. The extra pass is
  cheap — "it's rare that splitting a loop is a problem."
- **Replace Loop with Pipeline** (231): replace a loop with collection
  pipeline operations (`slice`/`filter`/`map`/`reduce`…). Create a variable for
  the loop's collection; replace each behavior bit with a pipeline operation,
  **test after each change**; remove the loop (assign the pipeline to the
  accumulator). Read the dataflow top to bottom.
- **Remove Dead Code** (237): code that's no longer used. Delete it —
  version control remembers it. "The comment in my book on dead code is: it's
  the straight-forward stuff; just delete it."

### Ch. 9 — Organizing data

- **Split Variable** (240; formerly Split Temp): a variable assigned more
  than once for different purposes (loop variable, accumulating result,
  collecting result). Rename each assignment site to its own variable;
  declare each at first assignment; test after each.
- **Rename Field** (244; formerly Rename Field): for a public field:
  Encapsulate Variable (132) first, then rename the field + accessors. For a
  record: rename via a transform or a record class.
- **Replace Derived Variable with Query** (248): a variable holding a value
  computed from others (kept in sync by hand — the classic bug source) →
  compute it on demand with a query. Identify all update points; Extract
  Function (106) the computation; replace every read with the call; remove
  the updates (Replace Inline Code with Function Call (222)/Remove Dead Code
  (237)).
- **Change Reference to Value** (252; inverse: Change Value to Reference):
  an object that behaves like a value (immutability, equality by content) but
  is shared → make it a value: remove any change methods (Remove Setting
  Method 331), provide value-based equality, make it immutable. Unshared
  references can be turned into values freely.
- **Change Value to Reference** (256; inverse): a value that must be shared
  (e.g. same customer entity in many orders — updating one copy should update
  all) → give it a single identity: create a repository/lookup, pass the
  reference where the value flows, test after each change.

### Ch. 10 — Simplifying conditional logic

- **Decompose Conditional** (260): a complex conditional (condition +
  then/else bodies) → Extract Function (106) the condition into a predicate
  and each branch into its own function. Names replace structure: "the code
  tells you what the conditional is doing."
- **Consolidate Conditional Expression** (263): a chain of conditionals with
  the same action → one combined condition (or operator: `a || b || c`).
  Ensure no side effects among the conditions and the checks genuinely don't
  overlap; Extract Function (106) the combined condition into a predicate.
  Use when the result is clearer — don't consolidate when the conditions are
  independent actions (that's the inverse move).
- **Replace Nested Conditional with Guard Clauses** (266): arrow-shaped
  nesting of `if` → early returns. Guard clauses are for *unusual* conditions
  that end the function ("check and bail"); if/else-if chains are for
  *balanced* alternatives. Replace each nested branch with a guard clause;
  test after each.
- **Replace Conditional with Polymorphism** (272): complex conditional
  dispatch (especially *repeated* switches on a type code) → classes. Create
  classes + a factory function returning the right instance; move the
  conditional function to the superclass (Extract Function (106) first if not
  self-contained); override one leg per subclass; leave a default (or make the
  superclass method abstract). Don't overuse: plain conditionals are fine;
  polymorphism earns its keep when the same dispatch repeats.
- **Introduce Special Case** (289; formerly Introduce Null Object): many
  clients test for the same special value and react the same way → one
  special-case object/literal capturing the common behavior. Add an
  `isUnknown`-style check property (false on the real object); create the
  special case (true); Extract Function (106) the comparison into one
  function; introduce the special case at the source; switch the comparison
  function to the property; Combine Functions into Class (144)/Transform
  (149) to move each common behavior in (fixed values can be a literal
  record; related objects are special cases too — e.g. a NullPaymentHistory);
  Inline Function (115) the check where a client genuinely differs. Special
  cases are immutable value objects; their setters do nothing.
- **Introduce Assertion** (302): code that works only if a condition is true
  → make the assumption explicit with an assertion. Assertions are always
  behavior-preserving (removable). Use for **programmer errors** only — not
  for validating external input. Assert at the source (setter) when possible;
  remove duplication in assertion conditions (Extract Function (106)); don't
  overuse — "only to check things that need to be true."

### Ch. 11 — Refactoring APIs

- **Separate Query from Modifier** (306): a function that returns a value
  *and* has side effects → split (command-query separation). Copy the function
  as a query; strip side effects from it; at each caller that uses the return
  value, call the query and then the modifier; test after each; remove the
  return from the modifier; tidy duplication (often the modifier can delegate
  to the query via Substitute Algorithm (195)).
- **Parameterize Function** (310; formerly Parameterize Method): two
  functions with identical logic and different literals → one function with
  parameters. Start with one function; Change Function Declaration (124) to
  add the literal-turned-parameter; update callers (test); replace literals
  in the body; convert the similar functions' callers to the parameterized
  call (test after each); adjust the parameterized function as needed along
  the way. For ranges, start from the middle band.
- **Remove Flag Argument** (314): a boolean/enum parameter that dispatches
  between two entirely different behaviors → two functions (or conditionals
  inside). Extract Function (106) each leg; replace each call site with the
  right function; delete the flag. Exceptions: parameters that are part of
  the data model, or where the two paths share so much that flag-style
  dispatch is genuinely clearer.
- **Preserve Whole Object** (319): a function takes several values pulled
  from one object → pass the object instead. Add the object parameter; delete
  the unpacked parameters one at a time, moving each use to the object; test
  after each. Good when the object and function are in the same module;
  beware coupling the function to the object's module otherwise.
- **Replace Parameter with Query** (324; inverse: Replace Query with
  Parameter): a parameter that the function can obtain itself → remove it
  (ask the other parameters / look it up). For each call site, ensure the
  value equals what the function would obtain (beware: the param may have
  been deliberately passed in for testability — Replace Extract Variable-style
  care); add a default; replace references with the query; test; remove the
  parameter and the default. Never do this if the callers legitimately pass
  different values.
- **Replace Query with Parameter** (327; inverse): a function references
  something global/contextual that makes it hard to reason about or test →
  pass the value in as a parameter. Add the parameter with the current value
  at each call; replace references; test after each.
- **Remove Setting Method** (331): a setter that clients shouldn't call
  after construction → remove it (make the field immutable). Find all callers;
  if it's only used from the constructor, inline it there and delete; if
  clients legitimately change the value, consider introducing a new object
  (Change Value to Reference (256)/Introduce Parameter Object (140)) instead.
- **Replace Constructor with Factory Function** (334): constructors are
  awkward (can't pass to higher-order functions, limited naming) → a
  factory function `createX(...)`. Create the factory wrapping the
  constructor; change callers one at a time (test after each). Optional:
  put complex construction logic in the factory.
- **Replace Function with Command** (337; inverse: Replace Command with
  Function): a function too complex to extract (many temps/params) → an
  object (Command pattern): the object is the function's context — extraction
  becomes trivial. Create the class with a `execute` method, move the
  function in, convert parameters to fields (or an initializer), Extract
  Function (106) freely inside. Use only when Extract Function + friends
  can't do it.
- **Replace Command with Function** (344; inverse): the command object is
  simpler than expected → back to a function. Move the command's logic into
  a function, wrap, fold the class into it; delete the class. "A command
  object is more useful when the function is complex... but often, the
  function is simpler than it looked."

### Ch. 12 — Dealing with inheritance

- **Pull Up Method** (350): identical methods in subclasses → one method in
  the superclass. Inspect for differences; if identical, copy to superclass,
  adjust references, delete copies; if similar with different sub-behavior,
  use Form Template Method or Replace Conditional with Polymorphism (272).
- **Pull Up Field** (353): duplicate fields in subclasses → superclass field.
  Test after each move (careful with Java's field hiding).
- **Pull Up Constructor Body** (355): subclasses run nearly identical
  constructor bodies → superclass constructor. Extract Function (106) the
  common body in the first subclass; move it into the superclass constructor;
  delete from subclasses. If the common code depends on subclass-specific
  data, pass it as a parameter.
- **Push Down Method** (359; inverse: Pull Up Method): a method used by
  only one subclass → move it down there. Copy into the subclass, delete from
  superclass and other subclasses.
- **Push Down Field** (361; inverse: Pull Up Field): a field used by only
  one subclass → move it down.
- **Replace Type Code with Subclasses** (362): a type-code field that
  affects behavior → subclasses. Create subclasses with the type code in the
  constructor; make the constructor function select the right subclass
  (Replace Constructor with Factory Function (334)); move the type-code
  accessor to the superclass; apply Replace Conditional with Polymorphism
  (272) for each conditional on the code. For immutable value types, consider
  Replace Type Code with State/Strategy instead.
- **Remove Subclass** (369; inverse: Replace Type Code with Subclasses): a
  subclass that only varies in a few values → fold into the superclass.
  Replace Constructor with Factory Function (334); move subclass-specific
  values to fields/params of the superclass; delete the subclass; inline the
  factory if only one use remains.
- **Extract Superclass** (375; inverse: Collapse Hierarchy): two classes
  with common behavior → superclass. Pull Up Method (350)/Pull Up Field (353)
  to move the duplicates; decide what stays abstract; use Form Template
  Method when variants differ in the middle of an algorithm.
- **Collapse Hierarchy** (380; inverse: Extract Superclass): superclass and
  subclass that have become almost the same → merge. Move all subclass fields/
  methods into the superclass (Push Down/pull up both directions as needed);
  delete the subclass.
- **Replace Subclass with Delegate** (381): inheritance used for one axis of
  variation, or subclasses create tight coupling → delegate (State/Strategy).
  Replace Constructor with Factory Function (334); create a delegate class
  (constructor takes subclass-specific data + back-reference to the host);
  add a delegate field to the host; initialize it in the factory; Move
  Function (198) each subclass method into the delegate (keep a delegating
  call in the host, guarded by delegate presence); remove the subclass
  (Remove Dead Code (237)). Favor composition only when inheritance "starts
  to rub badly" — inheritance first, it's the simpler tool.
- **Replace Superclass with Delegate** (399): you want the superclass's data
  and behavior but not its interface (Refused Bequest of the interface) →
  fold the superclass into the subclass as a delegate object holding the
  superclass's functions. Create the delegate, move behavior with Move
  Function (198), remove the inheritance, adjust calls.

## Applying this skill

1. **Never refactor on a red bar.** Run the suite first; if red, get green
   before touching structure.
2. **Name the smell before choosing the move.** Use the smell table above;
   if unsure which refactoring, read the smell's book pages.
3. **Apply catalog mechanics, one small step at a time, test after every
   step.** If a step fails, revert and take smaller steps.
4. **Small functions, named by intent.** When you feel the need for a comment,
   extract a function instead (Long Function smell). Favor "what" over "how".
5. **Commit after each successful refactoring** (squash later). Each green
   step is a checkpoint: tests pass → commit; a failed step → revert to the
   last green and retry with a smaller step.
6. **Don't refactor code you don't need to touch.** Ugly-but-stable code is
   fine unless you must understand or change it.
7. **Refactor economically**: the reason is speed — features, fixes, and
   comprehension — never aesthetics.

## Values the book rests on

- **Economics over aesthetics** — "we refactor because it makes us faster —
  faster to add features, faster to fix bugs."
- **Small steps** — compose tiny behavior-preserving changes; the code rarely
  spends time broken; you can stop any moment.
- **Self-testing code** — the safety net that makes small steps safe.
- **YAGNI** — design for today's needs, refactor as needs change.
- **Understanding lives in the code, not the head** (Ward Cunningham) — every
  insight you have about code should be written back into it.
