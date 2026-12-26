# Injunoo: the rules, stated once

The rules of the model of D-0356 as the validator (`impl/front/injunoo_validate.cb`, decision 44) checks
them and as the proof (`proofs/Cobalt/Injunoo.lean`, decision 43) states them. Both follow this file: a
function of the validator and a definition of the proof name the rule they are. The analysis
(`impl/front/injunoo.cb`) is not the reference here; where it and this file differ, the validator fails
the body (it is left to the run).

## The form (given; decision 2)

A body is locals, slots, places, points and calls (`impl/front/injunoo_form.cb`). A *slot* is a part of a
local that can hold loans (a field path; a reference parameter also has a slot for what it refers to).
A *place* is a local and projections. For a place `p`:

- its *leading fields* are its projections up to the first that is no field;
- it *reaches* the slots of its local whose path does not part from its leading fields (inside them or
  covering them) and, when it starts with `*` and its local is a reference parameter, that parameter's
  referent slot;
- it *covers*, when it is a local or a field path of one, the slots inside its fields;
- it is *through a reference* when a `*` follows its leading fields.

A *claim* about a body is: the reading (below), the loans, the slots live after each point, the pairs
(slot, loan) held before each point on some path, the points reached, the summary read at each call, the
summary the body's callers read, and the verdict.

## R1 — what a point uses and gives a new value

| point | uses | gives a new value (`defs`) |
|---|---|---|
| borrow, copy, move, read of `src` | the slots `src` reaches | |
| call | every slot of each argument's local | |
| borrow, copy, move, call, write into `dst` | if `dst` is through a reference: the slots it reaches | if `dst` is a local or field path and the point does not only add (`weak`): the slots it covers |
| the same, `dst` rooted at a named local | also the slots it gives a new value (decision 100) | |
| lapse of `dst` | in the reading where a holder lives to its end: the slots it covers | the slots it covers |
| end of local `x` | every slot of `x`, where the holder lives to its end (that reading; `x` named; not a reference that ends at its last use), or its destructor may reach through it, or it keeps its captures (decision 67: an *end-only* use) | every slot of `x` |
| exit | the result's slots; each reference parameter's referent slot | |

The *reading* is part of the claim: by last use, or every holder living to its end (decision 96), in
which a reference may still end at its last use (`reflast`).

## R2 — the slots that live (decision 5)

A slot is live before a point that uses it, or after which it is live and which does not give it a new
value. The claim's live sets must be closed: a slot live before a successor is live after the point. A
second set, without the end-only uses, is checked the same way where the body has such an end, and must
be within the first.

## R3 — the loans (decision 4)

One loan per borrow point, of its source place in its mode. One *entry loan* per parameter that has
slots (what it holds on entry, in the parameter's mode) and one per referent slot (what the referent
holds on entry; exclusive, but shared where the parameter is a shared reference). A shared reference has a
referent slot when what it refers to holds shared references and no exclusive one (decision 125): a value
read out of the referent then holds the referent's entry loan, not the parameter's. Out of an exclusive
reference in it the value would be a reborrow, which lasts no longer than the reference it was reached
through, so such a parameter has none. The claim's table must be exactly these.

## R4 — what a value holds

The loans of the value read out of place `p` in a state:

- `p` not through a reference: what the slots it reaches hold;
- through references: start from what the slots it reaches hold (the reference's loans); at each further
  `*` (at most five) an entry loan and an *opaque* loan (R5) stay, and every other loan gives way to what
  its referents hold; the value holds, of the loans so reached, the entry loans of referents and the
  opaque loans themselves (the value lives no longer than a referent the body cannot see into is lent),
  and what the referents of all of them hold (R5);
- in both of the last, less the *lone* loan of each slot read: where the slot is of a reference written at
  one point only, by a borrow of its whole, and never borrowed itself, that borrow's loan, unless opaque.
  Such a slot is read because R5 lets it stand for what an unseen referent holds; its own loan says where
  the reference points, not what is stored there (decision 125).

Every clause is read loan by loan and only adds (decision 105): a larger state gives a value that holds no
less. (Before, "where no referent is seen, the reference's loans themselves" was decided for the whole
set: a state with one more loan could give a smaller value, and a solution closed under the rules did not
by itself bound every path.)

## R5 — where a store goes

The *referents* of a set of loans: for an entry loan, the parameter's referent slot; for a borrow's loan,
the slots that hold what is stored in the borrowed place: the slots it reaches if it is not through a
reference; else the referents of what the reference's own slots hold (and, behind two `*` or more, of
what those hold), with the root's referent slot when the place starts with `*`, and the slots the place
itself reaches where one of the loans the reference holds is opaque. At most four references deep (at
the depth's end, the slots the place reaches).

A loan is *opaque* when the body cannot see into its referent, by the form alone: an entry loan of a
parameter that has no referent slot, or a borrow, not through a reference, of a place that reaches no
slot. (A borrow through a reference is seen through that reference, and its holder holds what the
reference held: R7.)

## R6 — a value given to a place

- `dst` through a reference: every loan of the value is added to the referents (R5) of what the slots
  `dst` reaches hold. Nothing is removed.
- else: the slots `dst` covers are emptied (not when `weak`) and take the value: slot by slot from the
  matching part of the source where the source is a local or a field path, else all of it; the slots that
  cover more than `dst` take all of it and keep what they held.

## R7 — what a point does to a state

- borrow: R6 with the value {the point's loan} ∪ what the borrowed place's holder holds: what the slots
  the source reaches hold or, where the source's last `*` is through a shared reference, the value (R4)
  of the place before that `*`.
- copy, move: R6 with the value of the source (R4). A whole local moved out (to another local) then holds
  nothing.
- call: R8.
- write: R6 with a value that holds nothing.
- end of `x`: every slot of `x` holds nothing. lapse: the slots it gives a new value hold nothing.
- then, for a borrow, copy, move, call or write whose `dst` is a whole local and that is not `weak`: the
  pairs whose loan is of a place rooted at that local and through a reference, made at another point, are
  removed (the name reaches what it referred to no more).

## R8 — a call, by the callee's summary (decision 8)

Each argument holds what all slots of its local hold. Row of the result for argument `j`, and of a store
through exclusive argument `i` for argument `j`: nothing, what `j`'s referent holds, or all `j` holds;
read from the summary (`ret_from`/`ret_thru`, `store`/`store_thru`); with no summary or the widest one,
all (but of `i` through itself: nothing, or all for a call through a value given one of the program's own
structs, decision 99); lowered to "what its referent holds" where the declared types say the result, or
what `i` refers to, cannot hold the argument's own loan; nothing where the argument's type holds no
reference, `i` is no exclusive reference whose referent can hold one, or `i` is a bare type parameter.

Under "what its referent holds" the argument gives what its referents (R5) hold, its entry loans of
referents, and its opaque loans (R5) but its own loan (a temporary made by one borrow). The result
is given by R6. A store goes to the referents (R5) of what argument `i` holds (of its own loan alone when
it is a temporary that borrowed a local's own part, or the whole of what a reference refers to or a field
path of that, `&mut *p`, `&mut p.f`: the store lands in the referent, not in what the referent's contents
refer to; directly to the slots the argument reaches for a
closure's capture), grown through exclusive loans, and through those of what is so reached, (decision 87) unless the
callee's types show it no reference to store through (decision 89). A closure's borrowed capture stores
the closure's own loans too.

The result of a call that gives a shared owner (`Arc`, `Rc`, a weak one, of data with a lock) also holds the
loans of such owners its arguments hold (decision 108). `Vec::clear` of a local lent whole by the borrow made
for the call then acts as a write of that local with a value that holds nothing (R7, decision 111): that the
function empties the vector is taken from its contract, not from its summary.

## R9 — the pairs held

On entry each parameter's slots hold its entry loan and each referent slot its own. A pair is *kept*
after a point when its slot is live after it, belongs to a local some point borrows, or is a parameter's
referent slot (what R4 and R5 read through a loan is then always kept: decision 105). The claim's sets
must be ascending, hold the entry state at the first point, and be closed: every pair a reached point
gives (R7) from its set and keeps is in the set of each successor, which is reached.

## R10 — the accesses of a point (decision 6)

| point | accesses |
|---|---|
| borrow | its source: an exclusive borrow, a measure (decision 59) or a read; its destination: a write |
| copy, read | its source: a read of the value (an exclusive borrow for a copy of a whole local holding an exclusive reference, unless the copy is a capture the closure never writes through); its destination: a write |
| move | its source: a move; its destination: a write |
| call, write | its destination: a write |
| end | its local: an end |

## R11 — the one rule: which loans an access meets

An access of place `q` at point `k` meets the loan `l` of a pair (`s`, `l`) of the set before `k` unless
one of these holds:

- N1: `l` is an entry loan.
- N2: `l`'s place is rooted at another local than `q`.
- N3: `s` is a slot of `q`'s own local, and: the local is named (decision 101: its views of its own
  storage are R15's), unless `l`'s place and `q` both go through a reference the local holds (decision
  112: such a loan is met as any holder's is, and none of the rest of N3 applies); or the access is no
  write, move or exclusive borrow; or `l`'s place is through a reference; or the access is of the whole
  local and no exclusive borrow; or the fields the callee is known to write (decision 54), or the field
  accessed, are none of those the views are known to be of (decision 71: known for a loan made by lending
  the local whole to a callee whose summary names the fields, not for a loan of a part).
- N4: `s` is not live after `k` (R2; for an end, by the set without the end-only uses where there is
  one), or `k` gives `s` a new value; and (decision 74, where read) `s` is not a named local's slot used
  by an earlier point of `k`'s own simple statement; and (decision 112) no slot that is live after `k`
  and given no new value there holds a loan of the storage of `s`'s local, a borrowed local (a reference
  to the holder through which what it holds may be read; followed from holder to holder, and past eight taken to live).
- N13 (decision 115): the access is an end made at a block's exit, `s` is live after `k`, and the points
  that follow `k` one after another with no branch (ends of the same exit, lapses and points that do
  nothing only; an end's exit is given by the form: one number per leaving of a block, the function's own
  exit, its body and its parameters, being one) include the end of the
  whole of `s`'s local, a named local that is no reference, no guard and no thread's handle and whose end
  does not read what it holds: the run puts the owner's end off behind the holder's.
- N14 (decision 122): the loan, or the access, is the shared borrow of a `Vec` made to find an assigned
  element's place (`v[0].x = e`, the point's `finds`), and the other of the two is of something past the
  `Vec` itself. Finding a place reads the `Vec`'s address and length and nothing its elements hold.
- N15 (decision 120): `s` is a reference (a local, or a field of one by name), `l` is of what that
  reference refers to, and the access goes through the same reference (`w.rest = &mut w.rest[1 .. $]`, then
  `w.rest[0]`): it is the holder's own access.
- N5: the loan is shared and the access is a read. (A copy of a shared view a callee stored is a shared
  loan, and is apart from a field its summary does not name: decision 101.)
- N6: the access is an end or a write and `l`'s place is through a reference past `q` (shallow), except
  the end or overwrite of a guard, which takes what was borrowed through it (decision 76).
- N7: the access is a move and the first `*` of `l`'s place past `q` is through a shared reference.
- N8: the access reads a value that holds no reference, or measures, and `l`'s place is through a
  reference past `q`.
- N9: `l` was made by the other borrow of one `swap` (decision 25).
- N10, N11: the access is an exclusive borrow of a place lent whole to a callee that writes (for a shared
  `l`), or reads or writes (for an exclusive `l`), only fields other than the one `l` is of (decision 54).
- N12: `l`'s place and `q` are apart (decision 3): different fields or payloads before any element;
  different elements of a `Vec`, wherever that `Vec` is (decision 123);
  different literal indexes, or two stable names known different there (a test that guards the point,
  or one whose taken branch leaves the block: `if (i == j) { return; }`); ranges or an element and a range
  apart by literal bounds, or two ranges meeting at one stable name (a name is stable when it is written
  once, or only by the branches of one statement and by nothing after it).

## R12 — the verdict

"Decided": no access of a reached point meets a pair of its set. "A point check": some do, and each is
between two arguments of one call (the borrow that makes one argument meets a loan another argument's
temporary holds). A body that is not modelled is neither.

## R13 — the body's summary

Read at the exit's set: a pair of a result slot with a loan of parameter `j` (an entry loan of `j`, or a
borrow of a place rooted at `j`) says the result holds `j`'s loan, or what `j`'s referent holds when the
loan is the referent's entry loan, or of a place two `*` down; the same pair in parameter `i`'s referent
slot says it is stored through `i` (not `i`'s own entry loans in its own referent); a borrow of `i`'s
referent held there is a view of itself, of the named field it is of, or of no named field. A call
through a value given a parameter's loans exclusively may store through that parameter views of no named
field (decision 99). The summary the callers read must say no less.

## R14 — the facts of threads and `fn` values (decisions 97 and 98)

The lowering records facts no loan says (`RunFact`). A body with one of these at a reached point is not
decided: a `fn` value lent by a shared reference; a thread lent a shared reference through which an
exclusive one is reached; a thread given a value holding references that are not all *described* (every
point that gives the local a value is a borrow, a write, a copy or move of a described local, or a call
of a function or constructor; no parameter); a thread running a `fn` value that is not a *parameter as
given* (a parameter of a body that is no closure's, never assigned, never borrowed exclusively); a `fn`
value that is no parameter as given, or that may write what it holds, handed to a parameter threads may
run (which parameters those are is given, per callee); a thread given, among its closure's captures or its
arguments, a value with a `fn` value in it, where what it is given may hold an exclusive loan or an entry
loan of a parameter that is not itself a `fn` value the thread runs (decision 125).

Two more facts leave a body to the run (decision 125). A point of a destructor of the program's that puts a
value holding a loan past the destructor's own value: by a store whose place, or by a call one of whose
arguments (its row says it may be stored through), reaches what the value's references refer to. A call through a value whose result
may hold an exclusive reference, where a slot live after the call, of neither the value nor the result,
may hold an exclusive loan (or an entry loan, unless the value is a parameter as given) that the value may
hold. For a parameter as given its callers answer: a `fn` value whose result may hold an exclusive
reference, given to a call while it may hold an exclusive loan, or an entry loan and is no parameter as
given, is such a point too.

## R15 — what a root holds of its own storage (decisions 101, 112 and 114)

A *root* is a named local (or a borrowed temporary) that may hold references and is no reference, or what
a reference parameter refers to where the lowering says its referent has cells. A place is *in a root's
own storage* when it is rooted at the root and goes through no reference but the one that reaches a
parameter's referent. A *cell* of a root is one of its fields by name, a field two names deep of a local,
or the rest of the root (the name ""). The loans a root holds of its own storage are left by R11 (N3) to
these facts, claimed before each point: fresh(c, loan), a view not written under since; named(c, field),
the same given by a callee's row; stale(c); entry(c), the cell may still hold what it held on entry;
dirty(c, field), the field was written while the cell kept what it held on entry ("" is any field).

- On entry each cell of a parameter's referent has entry(c).
- A fact before a point is before each successor unless the point *drops* what the cell holds: a local
  root's end, its move whole, its lapse (of the root, of the cell's field, or of the cell two names deep);
  a call the root is lent whole to whose row says the cell is not kept (not a cell two names deep); a
  strong assignment of the root, of the cell's field, or of the cell two names deep. A fresh view may
  instead be stale.
- A point's rules are read in the order the run takes them: its source, an access through a reference, a
  call, its destination. A fact one of them asks for after the point may be dropped by a later one of the
  same point; where a fresh view is asked for a stale one will do; dirty(c, "") does for any field.
- A *read* of a place rooted at a root reads the cell of the field it names (the field's own cell or the
  rest's) with the cell two names deep (or every one under the field), or every cell; so too where the
  place goes on through a reference the cell holds. A read of a cell with stale(c) is a doubt. A read of
  one with entry(c) is in the body's own row, with each field dirty there (and the field the point wrote
  first) among the row's fields written before a read.
- A *write of a part* (a place in a root's own storage, not the root whole): each fresh view not apart
  from it (decision 3) is stale after; with entry(c), dirty(c, the field) after. Of a fresh view more is
  known in these cases. A loan a callee stored in the root lent whole to it: only where the field written
  is one its summary names (decision 71). A loan a callee stored in a part lent to it (`f(&mut o.doc)`;
  the summary's names are then fields of that part, not of the root): a write inside the part, only where
  the part's field written is one the summary names; the part itself, one field of the root, borrowed
  exclusively into a temporary that nothing uses but a call whose rows are read, for a view in the cell
  of that field or under it: only where those rows write such a field (or any), before a read or not. A
  named view: only where its field is the one written.
- A root *lent to what is not read*: every cell is read; lent exclusively, a fresh view in the root is a
  doubt, and with entry(c), dirty(c, "") after.
- The source (a borrow that is no measuring shared borrow and does not lend a root whole to a call whose
  rows are read; a move; a copy; a read), rooted at a root. The reference parameter itself borrowed, or
  copied or moved elsewhere (not as the result, not as such an argument): its referent is lent to what is
  not read, in the reference's mode. The root borrowed whole (not a referent as the result): lent to what
  is not read, unless the borrow only gives a reference its value (decision 127): a named plain reference,
  no parameter and not the result, that every other point uses through its `*` alone (or ends). Nothing is
  read or written there, and each use through it is an access of its own (below); so for `&mut *r` that only
  gives another such reference its value. A part borrowed exclusively is written, then read; a part moved out is read, then written;
  any other part is read. The root moved whole: a doubt where a cell has a fresh or a stale view. (A
  referent is moved out whole only in a generic body: the type checker refuses it where the type is no
  copy, and each instance is judged at its own types.)
- An access through a reference that reaches a root (decision 112): a place that goes through a reference
  and is in no root's own storage. The roots it reaches are those whose own storage a loan held by the
  place's local is of (not the local itself; held by the local's own slots, not by the slot of what is
  stored through a parameter). The field accessed is known where the reference is the
  local itself and every such loan is of the root whole. A source (as above) reads the field's cell, or
  every cell (always where the root has cells two names deep). A destination, a move's source and an
  exclusive borrow's source write: each fresh view of the field (of any, where it is not known), unless
  the point's source just wrote under it, is a doubt at once and stale after; with entry(c), dirty(c, the
  field) after.
- A call, where the callee's rows are read (a summary that is known and not the widest):
  - a root lent whole (a temporary that borrows the root, or copies the reference parameter, and is a
    whole argument of the call; the parameter's rows not "unknown"), cell by cell by the row of the cell's
    name, else the rest's (a cell two names deep: by the row of its first name): stale(c) where the row
    reads is a doubt; a fresh view of a field the row writes before a read is a doubt; a fresh view of a
    field the row writes is stale after (in a cell the row keeps, or two names deep); with the cell kept
    and entry(c), each such field is dirty(c, field) after, and the row's reads and fields written before
    a read are the body's own; what the row leaves stale or fresh is so after (a cell of the callee's the
    root has not by name: in the rest's).
  - (decision 112) a call through a local reference to a root: another whole local as the argument, its
    rows not "unknown". A temporary that borrowed a part of a root: where a row leaves a view stale, the
    cell of the part's field (every cell, where it names none) is stale after. A temporary that borrowed
    `*r` or copied `r`, `r` a local reference that is no root, or a reference no borrow of this body
    made: each root a loan it holds is of whole takes the rows as a root lent whole does, but *weakly*:
    no cell is dropped, and what a row says of a cell it does not keep is asked all the same.
  - (decisions 71 and 112) the views a callee stores in an argument's referent: through an exclusive
    argument that is no root lent whole the call stores what R8's rows say of each argument (under "what
    its referent holds": that, where a referent is seen; else all the argument holds but a temporary's own
    loan). In each root among the slots R5 gives (a closure's capture itself; the part a temporary
    borrowed; what the argument's loans refer to), each stored loan of the root's own storage is fresh
    after: in the cell of the field the temporary borrowed, else in every cell.
  - what R8 says the call stores in a root that is not given to it (the root is reached through a
    reference an argument holds, or through one kept in a binding): each loan of the root's own storage
    that R7's step adds to what the root holds at the call is fresh after, in every cell. Not asked of a
    root lent whole to a callee whose rows are read, of a root a part of which is the argument, nor of
    the destination's root: the rules for those say where the view is.
- The destination (of a borrow, copy, move, call or write). In a root's own storage: a part is written;
  each loan of the value that is of the root's own storage is fresh after in the cell it is stored in
  (two names deep, the field's, else every cell), but stale after where a strong assignment replaces the
  very place the loan is of (`d = f(&d)`: the value views what the store destroys). The value's loans: a
  borrow's own, and through a shared reference what that reference's value holds; a copy's or move's by
  R4; a call's result, all that each argument its row keeps anything of holds, and what its referents
  hold. Through a reference (decision 112, not a write): in each root among the slots R5 gives for the
  place, each such loan is fresh after in every cell.
- The end of a local whose destructor reads through it reads every cell.
- A body with a doubt is not decided. Where no facts are claimed, none can come to be: no parameter's
  referent is a root, no callee's row leaves a view in a root lent whole, no root's slot holds a loan of
  its own storage.
- The body's rows (its part of the summary) say no less than the facts at its exit: stale, kept (entry),
  the dirty fields, the fields of the fresh views; a parameter given a new value has "unknown" rows.

## Not checked by the validator

- The lowering of a body to the form (decision 43: the fuzzer's and the probes').
- Which reading a body must pass (decision 96) and the grouping of a body with its closures (decision 99).
- Given, not checked: the fields a callee reads and writes through a parameter (decision 54), a capture's
  copy never written through (decision 61), and which stored views are shared (decision 101).
- Of R15, given: the table of cells (each must be of a root; a missing cell falls to the rest's), and of a
  summary's rows whether a stored view may be exclusive. Every rule of R15 above is asked of the claim.
- Decision 110's settling of the proposed ends (which proposals become ends). A body that still holds a
  proposal is refused: no rule reads one.
- Decision 102's certain reading (the `s_` part of the rows) and every other refusal: which conflicts are
  certain (the pairs held on every path, the slots surely used again, what a result surely holds). A
  wrong refusal rejects a right program; it decides nothing. Round 11 added to the certain reading only:
  a path that ends in `fault` gives no result; the reference a pattern (or `unwrap`) takes out of a variant
  that is the result of one call of the program's holds what the call gives on every path but those that return
  a variant with no payload, where that has one base; a write into an object that can hold no reference replaces
  nothing; and the result of a body with `unsafe` (not read, outside `std`) certainly comes from the one
  parameter its signature names.
- Decision 97's following of a thread's handle (whether the handle of a thread lent references stays in
  a binding of the frame, leaves it in a result, a store or a call, or is captured by a `move` closure:
  decision 104): these are no facts of a solution but a walk of the form after the handle, and a
  restatement would be the same walk. Which parameters threads may run (decision 98's fixed point over
  calls) is given. Decision 99's three escapes. Each of these can only leave a body to the run.

## What the proof covers

`proofs/Cobalt/Injunoo.lean`. An execution is a path of the form from the entry, with the state its
points gave and nothing dropped. A fault is an execution that reaches an access meeting a loan held by a
slot that is not given a new value there and may be used after.

- `sound`: for every form whose points are `Local` (each reads only slots it uses and kept slots, and
  gives more from a larger state), a claim that checks (R2, R9, R12) means no fault. `sound_with`: the
  same for the second live set of R2.
- `core_sound`: R1, R2, R3, R6, R7, R9, R10 to R12, with R4, R5 and R8 one reference deep.
- `deep_sound`: R4, R5, R6 and R8 as stated above, to any depth: the referents of a loan through the
  state (`Refs.refers`), the walk of a read through several `*` with entry and opaque loans (`Refs.walk`,
  `Val.holds`), stores to referents and their growth through exclusive loans at a call (`Tgt.slots`),
  and a call as one part per row of its result and of each store (`Step`). What it asks of a body
  (`Deep.Wf`): a slot given a new value is emptied, and the slots R5 reads through or finds are kept
  slots (R9: a borrowed place's root is a borrowed local, a parameter's referent slot is kept).
- `prog_sound` (R13): for a program of bodies that call each other, if every body's claim checks with its
  calls read by the kept summaries, and every kept summary says no less than the rows read from its
  body's claim at the exit, then no body has a fault, its calls read by the kept summaries, or by the
  summaries its callees' executions themselves give with calls nested to any depth (recursion included),
  or by the union of these. It asks (`Prog.Grows`) that summaries that say more make a point give, access
  and meet more, and that a row is read from a slot the exit uses.
- `no_race` (R14): a body's access conflicts with no thread it started, under two assumptions stated as
  hypotheses: `Threads.Held` (while a thread may run, its handle holds what it was lent, is not given a
  new value and is still to be used: decisions 97, 104) and `Threads.Lent` (a thread does only what it
  was lent allows: an access of the body conflicts with it only by meeting, under R11, a loan it was
  lent). A race is then a fault at the handle. Two threads against each other are not stated: the model
  has no relation between two loans, only between an access and a loan.

Outside the proof: that the lowering gives the form of the body (decision 43's other half); that R11's
reasons N1 to N15 are right about the run (`meets` is taken as given); that `Threads.Held` and
`Threads.Lent` hold of a body the validator's R14 passes; R15 (the facts of views are not in the model:
the proof's state is the pairs); and the items under "Not checked by the validator".
