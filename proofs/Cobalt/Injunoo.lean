/-
  Injunoo, the model of the reference checker (D-0356, decisions 43 and 44): the form, the rules and
  the validator's check, and the proof that a claim that checks means a body in which no execution
  reaches an access that conflicts with a live loan.

  The rules are stated once, in `proofs/Injunoo-rules.md` (R1 to R15); the validator
  (`impl/front/injunoo_validate.cb`) and this file both follow that statement, and each definition
  here names the rule it is.

  What is here:
  - `Form`: a body as a graph of points (decision 2), with what each point uses and gives a new value
    (R1), what it does to a state (R7), the accesses it makes (R10) and which loans an access meets
    (R11).
  - `Run`: the executions of a form, each a path through its graph from the entry, with the state the
    points along it give (the pairs a slot holds on that path, none dropped).
  - `UsedAfter`: decision 5, "some place that holds it may still be used on a path from that point".
  - `Fault`: some execution reaches an access that meets a loan held by a slot whose value may still
    be used (decision 6: a live loan conflicts with the access).
  - `Claim` and `Checks`: what Injunoo claims of a body and what the validator checks of the claim
    (R2 the live slots, R9 the pairs held, R12 the verdict "decided").
  - `sound`: for a form whose points read only what they use (`Local`), a claim that checks means no
    fault.
  - `Effect`, `effect_local`: every point that empties slots, then gives target slots a loan made
    here and what source slots hold, is `Local`, when its sources are among its uses and its choice of
    sources and targets grows with the state.
  - `Core`, `core_sound`: the core of the implemented model stated outright: borrows (with what a
    reborrow inherits), copies (slot by slot), moves, writes, ends, lapses, a call's result by its
    summary's row, and a copy out of or into what a reference refers to (one reference deep), over
    straight-line and branching graphs with loops, in either reading of where a holder ends.

  - `Refs`, `Val`, `Tgt`, `Step`, `Deep`, `deep_sound`: R4, R5, R6 and R8 through references to any
    depth, as the rules file states them.
  - `Prog`, `prog_sound`: bodies that call each other, read by summaries (R13): the fixed point over the
    call graph.
  - `Threads`, `no_race`: the threads a body starts (R14), under two assumptions stated as hypotheses.

  What is outside the proof is listed in the rules file ("What the proof covers").
-/
namespace Cobalt
namespace Injunoo

/-- R9. A state: the pairs (slot, loan), read "the slot may hold the loan". -/
abbrev State (Slot Loan : Type) := Slot → Loan → Prop

/-- Decision 2. A body in the form: a graph of points. `uses` and `defs` are R1 (the slots a point
uses, and those it gives a new value); `step` is R7 (what the point does to a state); `init` is the
state on entry (R9); `keep` are the slots of locals some point borrows, whose pairs are kept though the
slot is dead (R9); `access` are the accesses a point makes (R10) and `meets` says which loans, held by
which slot, an access conflicts with (R11: the places are not apart, the loan's mode does not permit
the access, and none of the rule's reasons N1 to N15 applies). -/
structure Form (Point Slot Loan Access : Type) where
  entry : Point
  succ : Point → Point → Prop
  uses : Point → Slot → Prop
  defs : Point → Slot → Prop
  step : Point → State Slot Loan → State Slot Loan
  init : State Slot Loan
  keep : Slot → Prop
  access : Point → Access → Prop
  meets : Point → Access → Slot → Loan → Prop

variable {Point Slot Loan Access : Type}

/-- An execution of the form: a path from the entry, point by point along the graph's edges, reaching
point `k` with the state `σ` before it. The state is what the points on the path gave, with nothing
dropped: this is the form's own meaning, not the analysis's solution. -/
inductive Run (F : Form Point Slot Loan Access) : Point → State Slot Loan → Prop where
  | start : Run F F.entry F.init
  | next {k k' : Point} {σ : State Slot Loan} : Run F k σ → F.succ k k' → Run F k' (F.step k σ)

/-- Decision 5. The value slot `s` holds after point `k` may still be used: some path from `k` reaches
a point that uses `s` with no point before it on the path giving `s` a new value. -/
inductive UsedAfter (F : Form Point Slot Loan Access) : Point → Slot → Prop where
  | here {k k' : Point} {s : Slot} : F.succ k k' → F.uses k' s → UsedAfter F k s
  | later {k k' : Point} {s : Slot} :
      F.succ k k' → ¬ F.defs k' s → UsedAfter F k' s → UsedAfter F k s

/-- Decision 6, on executions. A fault: an execution reaches point `k` in a state where slot `s` holds
loan `l`; `k` makes an access that meets `l` as `s` holds it; and what `s` holds is live there: `k`
does not give `s` a new value, and `s` may be used after `k`. (An end is an access, so a reference
that outlives its referent is a fault at the referent's end: decision 7.) -/
def Fault (F : Form Point Slot Loan Access) : Prop :=
  ∃ k σ a s l, Run F k σ ∧ F.access k a ∧ σ s l ∧ ¬ F.defs k s ∧ UsedAfter F k s ∧ F.meets k a s l

/-- What the proof asks of R7: a point reads only the slots it uses and the kept slots, gives a new
value only to what it is said to, and gives more from a larger state. Precisely: if every pair of `σ`
whose slot the point uses, or is kept, or is in `L` and not given a new value, is in `σ'`, then every
pair the point gives from `σ` to a slot of `L` or a kept slot, it gives from `σ'`. -/
def Local (F : Form Point Slot Loan Access) : Prop :=
  ∀ (k : Point) (σ σ' : State Slot Loan) (L : Slot → Prop),
    (∀ s l, σ s l → (F.uses k s ∨ F.keep s ∨ (L s ∧ ¬ F.defs k s)) → σ' s l) →
    ∀ s l, F.step k σ s l → (L s ∨ F.keep s) → F.step k σ' s l

/-- What Injunoo claims of a body (decision 44's certificate): the slots that live after each point,
the pairs that may be held before each point, and the points some path reaches. -/
structure Claim (Point Slot Loan : Type) where
  live : Point → Slot → Prop
  may : Point → State Slot Loan
  reached : Point → Prop

/-- The validator's check of a claim with the verdict "decided".
- `live_use`, `live_pass` (R2): a slot live before a successor is live after the point.
- `entry_reached`, `entry_in`, `flow` (R9): the entry state is in the first point's set; what a reached
  point gives, of slots that live after it or are kept, is in each successor's set, which is reached.
- `rule` (R11, R12): at each access of a reached point, no pair of the point's set whose slot lives
  after the point, and is not given a new value by it, is met. -/
structure Checks (F : Form Point Slot Loan Access) (C : Claim Point Slot Loan) : Prop where
  live_use : ∀ k k' s, F.succ k k' → F.uses k' s → C.live k s
  live_pass : ∀ k k' s, F.succ k k' → C.live k' s → ¬ F.defs k' s → C.live k s
  entry_reached : C.reached F.entry
  entry_in : ∀ s l, F.init s l → C.may F.entry s l
  flow : ∀ k k', C.reached k → F.succ k k' →
    C.reached k' ∧ ∀ s l, F.step k (C.may k) s l → (C.live k s ∨ F.keep s) → C.may k' s l
  rule : ∀ k a s l, C.reached k → F.access k a → C.may k s l → C.live k s → ¬ F.defs k s →
    ¬ F.meets k a s l

/-- A checked claim's live slots contain every slot that may still be used. -/
theorem usedAfter_live (F : Form Point Slot Loan Access) (C : Claim Point Slot Loan)
    (hc : Checks F C) {k : Point} {s : Slot} (h : UsedAfter F k s) : C.live k s := by
  induction h with
  | here hs hu => exact hc.live_use _ _ _ hs hu
  | later hs hd _ ih => exact hc.live_pass _ _ _ hs ih hd

/-- Every execution stays within a checked claim: the point it reaches is reached, and each pair of
its state whose slot the point uses, or is kept, or is live and not given a new value, is in the
claim's set before the point. -/
theorem run_within (F : Form Point Slot Loan Access) (C : Claim Point Slot Loan)
    (hl : Local F) (hc : Checks F C) {k : Point} {σ : State Slot Loan} (h : Run F k σ) :
    C.reached k ∧
      ∀ s l, σ s l → (F.uses k s ∨ F.keep s ∨ (UsedAfter F k s ∧ ¬ F.defs k s)) → C.may k s l := by
  induction h with
  | start => exact ⟨hc.entry_reached, fun s l h _ => hc.entry_in s l h⟩
  | @next k k' σ _ hs ih =>
    obtain ⟨hr, hin⟩ := ih
    obtain ⟨hr', hflow⟩ := hc.flow k k' hr hs
    refine ⟨hr', ?_⟩
    intro s l hstep hlive
    have hL : UsedAfter F k s ∨ F.keep s := by
      cases hlive with
      | inl hu => exact Or.inl (UsedAfter.here hs hu)
      | inr h =>
        cases h with
        | inl hk => exact Or.inr hk
        | inr h => exact Or.inl (UsedAfter.later hs h.2 h.1)
    have hmay : F.step k (C.may k) s l := hl k σ (C.may k) (UsedAfter F k) hin s l hstep hL
    refine hflow s l hmay ?_
    cases hL with
    | inl hu => exact Or.inl (usedAfter_live F C hc hu)
    | inr hk => exact Or.inr hk

/-- **Soundness of a checked claim** (decisions 43 and 44). For a form whose points are `Local`, if
the validator's check of a claim passes, no execution of the form reaches an access that conflicts
with a live loan. -/
theorem sound (F : Form Point Slot Loan Access) (C : Claim Point Slot Loan)
    (hl : Local F) (hc : Checks F C) : ¬ Fault F := by
  intro ⟨k, σ, a, s, l, hrun, hacc, hσ, hnd, hused, hmeets⟩
  obtain ⟨hr, hin⟩ := run_within F C hl hc hrun
  exact hc.rule k a s l hr hacc (hin s l hσ (Or.inr (Or.inr ⟨hused, hnd⟩)))
    (usedAfter_live F C hc hused) hnd hmeets

/-- R2's second set (decision 67). Some accesses (an end) meet a holder only where it is used again by
other uses than the ends that merely keep a closure's captures. The validator checks a second live set,
closed under those fewer uses and within the first, and reads the rule at such accesses by it. That is
`Checks` for the form with the fewer uses and those accesses, with the same sets of pairs: so no
execution reaches such an access while a loan it meets is held by a slot that those uses may still
use. -/
theorem sound_with (F : Form Point Slot Loan Access) (C : Claim Point Slot Loan)
    (uses' : Point → Slot → Prop) (access' : Point → Access → Prop) (live' : Point → Slot → Prop)
    (hl : Local { F with uses := uses', access := access' })
    (hc : Checks F C)
    (hsub : ∀ k s, live' k s → C.live k s)
    (hu : ∀ k k' s, F.succ k k' → uses' k' s → live' k s)
    (hp : ∀ k k' s, F.succ k k' → live' k' s → ¬ F.defs k' s → live' k s)
    (hr : ∀ k a s l, C.reached k → access' k a → C.may k s l → live' k s → ¬ F.defs k s →
      ¬ F.meets k a s l) :
    ¬ Fault { F with uses := uses', access := access' } := by
  refine sound _ { live := live', may := C.may, reached := C.reached } hl ?_
  refine ⟨hu, hp, hc.entry_reached, hc.entry_in, ?_, hr⟩
  intro k k' hrk hs
  obtain ⟨hr', hflow⟩ := hc.flow k k' hrk hs
  refine ⟨hr', fun s l hstep hk => hflow s l hstep ?_⟩
  cases hk with
  | inl h => exact Or.inl (hsub k s h)
  | inr h => exact Or.inr h

/-! ## Points that empty slots and give loans (R7) -/

/-- What a point does to a state, in the shape every point kind of R7 has: the slots `kill` are
emptied; each `target` slot is then given the loans `fresh` (the loan a borrow makes) and what its
`source` slots held before the point; last, the pairs `drop` are taken out (a moved local's slots, the
loans through a reference given a new value). Targets, fresh loans and sources may be chosen by the
state (a store through a reference goes where the reference's loans say). -/
structure Effect (Slot Loan : Type) where
  kill : Slot → Prop
  drop : Slot → Loan → Prop
  target : State Slot Loan → Slot → Prop
  fresh : State Slot Loan → Loan → Prop
  source : State Slot Loan → Slot → Slot → Prop

/-- R7. The state after the point. -/
def Effect.apply (e : Effect Slot Loan) (σ : State Slot Loan) : State Slot Loan :=
  fun s l =>
    ((σ s l ∧ ¬ e.kill s) ∨ (e.target σ s ∧ (e.fresh σ l ∨ ∃ s', e.source σ s s' ∧ σ s' l)))
      ∧ ¬ e.drop s l

/-- What makes such points `Local`: a slot the point is said to give a new value is emptied; a source
is a slot the point uses, or a kept one; and the choice of targets, fresh loans and sources reads only
used and kept slots and grows with what they hold. -/
structure Reads (F : Form Point Slot Loan Access) (e : Point → Effect Slot Loan) : Prop where
  defs_kill : ∀ k s, F.defs k s → (e k).kill s
  source_read : ∀ k σ t s, (e k).source σ t s → F.uses k s ∨ F.keep s
  target_mono : ∀ k σ σ', (∀ s l, σ s l → (F.uses k s ∨ F.keep s) → σ' s l) →
    ∀ s, (e k).target σ s → (e k).target σ' s
  fresh_mono : ∀ k σ σ', (∀ s l, σ s l → (F.uses k s ∨ F.keep s) → σ' s l) →
    ∀ l, (e k).fresh σ l → (e k).fresh σ' l
  source_mono : ∀ k σ σ', (∀ s l, σ s l → (F.uses k s ∨ F.keep s) → σ' s l) →
    ∀ t s, (e k).source σ t s → (e k).source σ' t s

theorem effect_local (F : Form Point Slot Loan Access) (e : Point → Effect Slot Loan)
    (hstep : ∀ k, F.step k = (e k).apply) (h : Reads F e) : Local F := by
  intro k σ σ' L hσ s l hs hL
  rw [hstep] at hs ⊢
  obtain ⟨hkg, hnd⟩ := hs
  have hread : ∀ s l, σ s l → (F.uses k s ∨ F.keep s) → σ' s l := by
    intro s l hsl hu
    refine hσ s l hsl ?_
    cases hu with
    | inl hu => exact Or.inl hu
    | inr hk => exact Or.inr (Or.inl hk)
  refine ⟨?_, hnd⟩
  cases hkg with
  | inl hkept =>
    refine Or.inl ⟨hσ s l hkept.1 ?_, hkept.2⟩
    cases hL with
    | inl hLs => exact Or.inr (Or.inr ⟨hLs, fun hd => hkept.2 (h.defs_kill k s hd)⟩)
    | inr hk => exact Or.inr (Or.inl hk)
  | inr hgen =>
    obtain ⟨ht, hv⟩ := hgen
    refine Or.inr ⟨h.target_mono k σ σ' hread s ht, ?_⟩
    cases hv with
    | inl hf => exact Or.inl (h.fresh_mono k σ σ' hread l hf)
    | inr hsrc =>
      obtain ⟨s', hs', hσs'⟩ := hsrc
      exact Or.inr ⟨s', h.source_mono k σ σ' hread s s' hs',
        hread s' l hσs' (h.source_read k σ s s' hs')⟩

/-! ## The core of the implemented model -/

/-- The point kinds of the core (decision 2, R7), each with the slots the rules name for it:
`cov`, the slots its destination covers (emptied, then given the value); `wide`, the slots that cover
more than the destination (given the value, not emptied); `src t s`, slot `s` is a source of what
target `t` is given (R6: slot by slot from a field path, else every slot the source reaches).
- `borrow`: the destination holds the new loan (R3: each borrow point makes one, `loan`) and what the
  borrowed place's holder holds (a reborrow).
- `copy`, `move`: the destination holds what the source holds; a move takes it out of `gone`.
- `call`: the result holds what the arguments its summary's row names hold (R8).
- `write`: the destination is given a value that holds no loan.
- `load`: a copy out of `*r`: the destination holds what the referents of `r`'s loans hold; `via` are
  the slots `r` reaches and `refers l s` says slot `s` holds what is stored in loan `l`'s place (R4 and
  R5, one reference deep, without R4's last clause).
- `store`: a copy into `*r`: the referents of `r`'s loans are given what the source holds, and keep what
  they held (R6 through a reference).
- `finish`: the end of a local's storage: its slots `all` hold nothing more.
- `lapse`: the binding holds nothing from here (decision 75).
`lost` are the loans of places through the destination when it is a whole local given a new value: its
name reaches what it referred to no more (R7's last clause). -/
inductive Kind (Slot Loan : Type) where
  | nop
  | read (src : Slot → Prop)
  | borrow (loan : Loan) (src : Slot → Slot → Prop) (cov wide : Slot → Prop) (lost : Loan → Prop)
  | copy (src : Slot → Slot → Prop) (cov wide : Slot → Prop) (lost : Loan → Prop)
  | move (src : Slot → Slot → Prop) (cov wide gone : Slot → Prop) (lost : Loan → Prop)
  | call (src : Slot → Slot → Prop) (cov wide : Slot → Prop) (lost : Loan → Prop)
  | write (cov : Slot → Prop) (lost : Loan → Prop)
  | load (via : Slot → Prop) (refers : Loan → Slot → Prop) (cov wide : Slot → Prop) (lost : Loan → Prop)
  | store (src via : Slot → Prop) (refers : Loan → Slot → Prop)
  | finish (all : Slot → Prop)
  | lapse (cov : Slot → Prop)

/-- R7 for each kind of the core. -/
def Kind.effect : Kind Slot Loan → Effect Slot Loan
  | .nop => ⟨fun _ => False, fun _ _ => False, fun _ _ => False, fun _ _ => False, fun _ _ _ => False⟩
  | .read _ => ⟨fun _ => False, fun _ _ => False, fun _ _ => False, fun _ _ => False, fun _ _ _ => False⟩
  | .borrow loan src cov wide lost =>
      ⟨cov, fun _ l => lost l, fun _ s => cov s ∨ wide s, fun _ l => l = loan, fun _ => src⟩
  | .copy src cov wide lost =>
      ⟨cov, fun _ l => lost l, fun _ s => cov s ∨ wide s, fun _ _ => False, fun _ => src⟩
  | .move src cov wide gone lost =>
      ⟨cov, fun s l => gone s ∨ lost l, fun _ s => cov s ∨ wide s, fun _ _ => False, fun _ => src⟩
  | .call src cov wide lost =>
      ⟨cov, fun _ l => lost l, fun _ s => cov s ∨ wide s, fun _ _ => False, fun _ => src⟩
  | .write cov lost => ⟨cov, fun _ l => lost l, fun _ _ => False, fun _ _ => False, fun _ _ _ => False⟩
  | .load via refers cov wide lost =>
      ⟨cov, fun _ l => lost l, fun _ s => cov s ∨ wide s, fun _ _ => False,
        fun σ _ s => ∃ r l, via r ∧ σ r l ∧ refers l s⟩
  | .store src via refers =>
      ⟨fun _ => False, fun _ _ => False, fun σ s => ∃ r l, via r ∧ σ r l ∧ refers l s, fun _ _ => False,
        fun _ _ s => src s⟩
  | .finish all => ⟨all, fun _ _ => False, fun _ _ => False, fun _ _ => False, fun _ _ _ => False⟩
  | .lapse cov => ⟨cov, fun _ _ => False, fun _ _ => False, fun _ _ => False, fun _ _ _ => False⟩

/-- R1: the slots a kind reads. -/
def Kind.reads : Kind Slot Loan → Slot → Prop
  | .nop => fun _ => False
  | .read src => src
  | .borrow _ src _ _ _ => fun s => ∃ t, src t s
  | .copy src _ _ _ => fun s => ∃ t, src t s
  | .move src _ _ _ _ => fun s => ∃ t, src t s
  | .call src _ _ _ => fun s => ∃ t, src t s
  | .write _ _ => fun _ => False
  | .load via _ _ _ _ => via
  | .store src via _ => fun s => src s ∨ via s
  | .finish _ => fun _ => False
  | .lapse _ => fun _ => False

/-- R1: the slots a kind gives a new value. -/
def Kind.gives : Kind Slot Loan → Slot → Prop
  | .nop => fun _ => False
  | .read _ => fun _ => False
  | .borrow _ _ cov _ _ => cov
  | .copy _ cov _ _ => cov
  | .move _ cov _ _ _ => cov
  | .call _ cov _ _ => cov
  | .write cov _ => cov
  | .load _ _ cov _ _ => cov
  | .store _ _ _ => fun _ => False
  | .finish all => all
  | .lapse cov => cov

/-- What a `load` needs of the form: the slots a loan's place is stored in are kept slots (they are
slots of a borrowed local, R9). -/
def Kind.wf (keep : Slot → Prop) : Kind Slot Loan → Prop
  | .load _ refers _ _ _ => ∀ l s, refers l s → keep s
  | _ => True

/-- A body of the core. `also` are the uses R1 adds to what a point reads, by the reading: a named
holder given a new value held the old one until then (decision 100); an end is a use where the holder
lives to its end or its destructor reaches through it; a call uses all of each argument; the exit
uses what the result and each parameter's referent hold. -/
structure Core (Point Slot Loan Access : Type) where
  entry : Point
  succ : Point → Point → Prop
  kind : Point → Kind Slot Loan
  also : Point → Slot → Prop
  init : State Slot Loan
  keep : Slot → Prop
  access : Point → Access → Prop
  meets : Point → Access → Slot → Loan → Prop

/-- The core body as a form. -/
def Core.form (P : Core Point Slot Loan Access) : Form Point Slot Loan Access where
  entry := P.entry
  succ := P.succ
  uses := fun k s => (P.kind k).reads s ∨ P.also k s
  defs := fun k s => (P.kind k).gives s
  step := fun k => (P.kind k).effect.apply
  init := P.init
  keep := P.keep
  access := P.access
  meets := P.meets

theorem core_reads (P : Core Point Slot Loan Access) (hw : ∀ k, (P.kind k).wf P.keep) :
    Reads P.form (fun k => (P.kind k).effect) where
  defs_kill := by
    intro k s h
    show ((P.kind k).effect).kill s
    have h' : (P.kind k).gives s := h
    cases hk : P.kind k <;> rw [hk] at h' <;> first | exact h' | exact h'.elim
  source_read := by
    intro k σ t s h
    have h' : ((P.kind k).effect).source σ t s := h
    have hw' := hw k
    have key : (P.kind k).reads s ∨ P.keep s := by
      cases hk : P.kind k <;> rw [hk] at h' hw' <;>
        first
        | exact h'.elim
        | exact Or.inl ⟨t, h'⟩
        | exact Or.inl (Or.inl h')
        | (obtain ⟨_, l, _, _, hr⟩ := h'; exact Or.inr (hw' l s hr))
    cases key with
    | inl h => exact Or.inl (Or.inl h)
    | inr h => exact Or.inr h
  target_mono := by
    intro k σ σ' hm s h
    show ((P.kind k).effect).target σ' s
    have h' : ((P.kind k).effect).target σ s := h
    have hm' : ∀ r l, σ r l → (P.kind k).reads r → σ' r l :=
      fun r l hσ hr => hm r l hσ (Or.inl (Or.inl hr))
    cases hk : P.kind k <;> rw [hk] at h' hm' <;>
      first
      | exact h'
      | (obtain ⟨r, l, hv, hσ, hr⟩ := h'; exact ⟨r, l, hv, hm' r l hσ (Or.inr hv), hr⟩)
  fresh_mono := by
    intro k σ σ' _ l h
    show ((P.kind k).effect).fresh σ' l
    have h' : ((P.kind k).effect).fresh σ l := h
    cases hk : P.kind k <;> rw [hk] at h' <;> exact h'
  source_mono := by
    intro k σ σ' hm t s h
    show ((P.kind k).effect).source σ' t s
    have h' : ((P.kind k).effect).source σ t s := h
    have hm' : ∀ r l, σ r l → (P.kind k).reads r → σ' r l :=
      fun r l hσ hr => hm r l hσ (Or.inl (Or.inl hr))
    cases hk : P.kind k <;> rw [hk] at h' hm' <;>
      first
      | exact h'
      | (obtain ⟨r, l, hv, hσ, hr⟩ := h'; exact ⟨r, l, hv, hm' r l hσ hv, hr⟩)

/-- **Soundness for the core.** In a body of borrows, copies, moves, writes, ends, lapses, calls by
their result's row, and copies out of and into what a reference refers to, with any graph, if the
validator's check of a claim passes, no execution reaches an access that conflicts with a live loan. -/
theorem core_sound (P : Core Point Slot Loan Access) (C : Claim Point Slot Loan)
    (hw : ∀ k, (P.kind k).wf P.keep) (hc : Checks P.form C) : ¬ Fault P.form :=
  sound P.form C
    (effect_local P.form (fun k => (P.kind k).effect) (fun _ => rfl) (core_reads P hw)) hc

/-! ## The statement is not empty

Two bodies of three points over one slot `r`, one loan and one kind of access, which every loan meets.
In the first, `r = &x; write x; read r`, an execution reaches the write while `r` holds the loan and is
read after it: a fault. In the second, `r = &x; read r; write x`, the claim "`r` lives after the borrow
only; the pair is held before the read" checks, though the execution's own state still has the pair at
the write (nothing is dropped from it): `r` is not used after it. -/

/-- The three points. -/
inductive P3 where
  | p0
  | p1
  | p2

/-- `p0 → p1 → p2`. -/
def P3.next : P3 → P3 → Prop
  | .p0, .p1 => True
  | .p1, .p2 => True
  | _, _ => False

/-- `r = &x; write x; read r`: the access is at `p1`. -/
def faulty : Core P3 Unit Unit Unit where
  entry := .p0
  succ := P3.next
  kind := fun k => match k with
    | .p0 => .borrow () (fun _ _ => False) (fun _ => True) (fun _ => False) (fun _ => False)
    | .p1 => .nop
    | .p2 => .read (fun _ => True)
  also := fun _ _ => False
  init := fun _ _ => False
  keep := fun _ => False
  access := fun k _ => k = .p1
  meets := fun _ _ _ _ => True

theorem faulty_faults : Fault faulty.form := by
  refine ⟨.p1, faulty.form.step .p0 faulty.form.init, (), (), (), ?_, rfl, ?_, ?_, ?_, trivial⟩
  · exact Run.next Run.start (show P3.next .p0 .p1 from trivial)
  · exact ⟨Or.inr ⟨Or.inl trivial, Or.inl rfl⟩, fun h => h⟩
  · exact fun h => h
  · have h1 : faulty.form.succ .p1 .p2 := trivial
    have h2 : faulty.form.uses .p2 () := Or.inl trivial
    exact UsedAfter.here h1 h2

/-- `r = &x; read r; write x`: the access is at `p2`. -/
def fine : Core P3 Unit Unit Unit where
  entry := .p0
  succ := P3.next
  kind := fun k => match k with
    | .p0 => .borrow () (fun _ _ => False) (fun _ => True) (fun _ => False) (fun _ => False)
    | .p1 => .read (fun _ => True)
    | .p2 => .nop
  also := fun _ _ => False
  init := fun _ _ => False
  keep := fun _ => False
  access := fun k _ => k = .p2
  meets := fun _ _ _ _ => True

/-- Its claim: `r` lives after `p0` only; the pair is held before `p1` only. -/
def fineClaim : Claim P3 Unit Unit where
  live := fun k _ => k = .p0
  may := fun k _ _ => k = .p1
  reached := fun _ => True

theorem fine_checks : Checks fine.form fineClaim where
  live_use := by
    intro k k' s hs hu
    cases k <;> cases k' <;> first | rfl | exact hs.elim | skip
    rcases hu with hu | hu
    · exact hu.elim
    · exact hu.elim
  live_pass := by
    intro k k' s hs hl _
    cases k <;> cases k' <;> first | rfl | exact hs.elim | skip
    cases hl
  entry_reached := trivial
  entry_in := fun _ _ h => h.elim
  flow := by
    intro k k' _ hs
    refine ⟨trivial, ?_⟩
    intro s l _ hk
    cases k <;> cases k' <;> first | rfl | exact hs.elim | skip
    rcases hk with hk | hk
    · cases hk
    · exact hk.elim
  rule := by
    intro k a s l _ hacc _ hl _
    cases hacc
    cases hl

theorem fine_sound : ¬ Fault fine.form :=
  core_sound fine fineClaim (fun k => by cases k <;> exact trivial) fine_checks

/-! ## Through references to any depth (R4, R5, R6, R8)

The core above reads one reference deep. Here the rules are stated as the rules file has them: the
referents of a loan are found through the state, reference behind reference; a value read through
several `*` walks them; a store goes to the referents, and at a call grows through exclusive loans.
Every clause adds, loan by loan (decision 105), so each of these grows with the state; and every slot
they read is one the point uses or a kept one. -/

/-- R5, the facts of the form about each loan. `direct l s`: slot `s` holds what is stored in the place
of loan `l` whatever the state: the referent slot of an entry loan's parameter; the slots a borrowed
place reaches when it is not through a reference; the root's referent slot when it starts with `*`.
`via l r`: the place is through a reference whose own slots are `r`. `own l s`: the slots the place
itself reaches. `twice`: the place is behind two `*` or more. `unseen`: the body cannot see into the
loan's referent, by the form alone (R5). `stays`: an entry loan, or an opaque one (R4: the walk keeps
it). `entry`: the entry loan of a referent (R4: what it held on entry, kept as one loan). `excl`: an
exclusive loan (R8: a call's stores grow through these). `lone s l`: slot `s` is of a reference made once,
by the borrow of loan `l`, and never borrowed itself (R4: that loan is not among what is stored there). -/
structure Refs (Slot Loan : Type) where
  direct : Loan → Slot → Prop
  via : Loan → Slot → Prop
  own : Loan → Slot → Prop
  twice : Loan → Prop
  unseen : Loan → Prop
  stays : Loan → Prop
  entry : Loan → Prop
  excl : Loan → Prop
  lone : Slot → Loan → Prop

/-- R5. The referents of loan `l` in state `σ`, at most `n` references deep: the slots that hold what
is stored in the place it borrowed. Through a reference: the referents of each loan the reference's
own slots hold; behind two `*`, also those of what these hold; and the place's own slots where one of
the reference's loans is opaque. At the depth's end, the place's own slots. -/
def Refs.refers (R : Refs Slot Loan) : Nat → State Slot Loan → Loan → Slot → Prop
  | 0 => fun _ l s => R.direct l s ∨ R.own l s
  | n + 1 => fun σ l s =>
      R.direct l s
      ∨ (∃ r l', R.via l r ∧ σ r l' ∧ R.refers n σ l' s)
      ∨ (R.twice l ∧ ∃ r l' t l'', R.via l r ∧ σ r l' ∧ R.refers n σ l' t ∧ σ t l'' ∧ R.refers n σ l'' s)
      ∨ (∃ r l', R.via l r ∧ σ r l' ∧ R.unseen l' ∧ R.own l s)

/-- R9, what the proof asks of R5: every slot the referents are read through, or found in, is in `K`
(for the bodies of the implemented model `K` is the kept slots: a borrowed place's root is a local some
point borrows, and a parameter's referent slot is kept). -/
structure Refs.Within (R : Refs Slot Loan) (K : Slot → Prop) : Prop where
  via : ∀ l r, R.via l r → K r
  direct : ∀ l s, R.direct l s → K s
  own : ∀ l s, R.own l s → K s

theorem Refs.Within.wider {R : Refs Slot Loan} {K K' : Slot → Prop} (h : R.Within K)
    (hk : ∀ s, K s → K' s) : R.Within K' :=
  ⟨fun l r hv => hk r (h.via l r hv), fun l s hd => hk s (h.direct l s hd),
    fun l s ho => hk s (h.own l s ho)⟩

theorem Refs.refers_in (R : Refs Slot Loan) {K : Slot → Prop} (h : R.Within K) :
    ∀ (n : Nat) (σ : State Slot Loan) (l : Loan) (s : Slot), R.refers n σ l s → K s := by
  intro n
  induction n with
  | zero =>
    intro σ l s hr
    cases hr with
    | inl h1 => exact h.direct l s h1
    | inr h1 => exact h.own l s h1
  | succ n ih =>
    intro σ l s hr
    rcases hr with h1 | ⟨_, l', _, _, h3⟩ | ⟨_, _, _, _, l'', _, _, _, _, h5⟩ | ⟨_, _, _, _, _, h4⟩
    · exact h.direct l s h1
    · exact ih σ l' s h3
    · exact ih σ l'' s h5
    · exact h.own l s h4

/-- R5 grows with the state, and reads only slots of `K`. -/
theorem Refs.refers_mono (R : Refs Slot Loan) {K : Slot → Prop} (h : R.Within K)
    {σ σ' : State Slot Loan} (hm : ∀ s l, σ s l → K s → σ' s l) :
    ∀ (n : Nat) (l : Loan) (s : Slot), R.refers n σ l s → R.refers n σ' l s := by
  intro n
  induction n with
  | zero => intro l s hr; exact hr
  | succ n ih =>
    intro l s hr
    rcases hr with h1 | ⟨r, l', hv, hσ, h3⟩ | ⟨ht, r, l', t, l'', hv, hσ, h3, hσ2, h5⟩ |
      ⟨r, l', hv, hσ, ho, hw⟩
    · exact Or.inl h1
    · exact Or.inr (Or.inl ⟨r, l', hv, hm r l' hσ (h.via l r hv), ih l' s h3⟩)
    · exact Or.inr (Or.inr (Or.inl ⟨ht, r, l', t, l'', hv, hm r l' hσ (h.via l r hv), ih l' t h3,
        hm t l'' hσ2 (R.refers_in h n σ l' t h3), ih l'' s h5⟩))
    · exact Or.inr (Or.inr (Or.inr ⟨r, l', hv, hm r l' hσ (h.via l r hv), ho, hw⟩))

/-- R4, the walk. The loans a read through `m` further `*` starts its last step from: at first what
the slots `via` (those the place reaches) hold; at each further `*`, a loan that stays is kept and
every other gives way to what its referents hold (less a slot's `lone` loan). -/
def Refs.walk (R : Refs Slot Loan) (N : Nat) (via : Slot → Prop) : Nat → State Slot Loan → Loan → Prop
  | 0 => fun σ l => ∃ r, via r ∧ σ r l
  | m + 1 => fun σ l =>
      (R.walk N via m σ l ∧ R.stays l)
      ∨ ∃ l0 t, R.walk N via m σ l0 ∧ ¬ R.stays l0 ∧ R.refers N σ l0 t ∧ σ t l ∧ ¬ R.lone t l

theorem Refs.walk_mono (R : Refs Slot Loan) {K : Slot → Prop} (h : R.Within K) (N : Nat)
    (via : Slot → Prop) (hv : ∀ r, via r → K r) {σ σ' : State Slot Loan}
    (hm : ∀ s l, σ s l → K s → σ' s l) :
    ∀ (m : Nat) (l : Loan), R.walk N via m σ l → R.walk N via m σ' l := by
  intro m
  induction m with
  | zero =>
    intro l hw
    obtain ⟨r, hr, hσ⟩ := hw
    exact ⟨r, hr, hm r l hσ (hv r hr)⟩
  | succ m ih =>
    intro l hw
    rcases hw with ⟨h1, hs⟩ | ⟨l0, t, h1, hns, hr, hσ, hn⟩
    · exact Or.inl ⟨ih l h1, hs⟩
    · exact Or.inr ⟨l0, t, ih l0 h1, hns, R.refers_mono h hm N l0 t hr,
        hm t l hσ (R.refers_in h N σ l0 t hr), hn⟩

/-- R4, R7, R8. A value a point gives: `loan`, the loan a borrow makes (R3); `plain src`, what the
slots `src` hold (a copy, a move, what a reborrow inherits, an argument under the row "all it holds");
`thru via m skip`, read through references (R4): of the loans the walk ends with, the entry loans of
referents and the opaque ones not in `skip` themselves, and what the referents of all of them hold,
less a slot's `lone` loan.
With `m = 0` and `skip` a temporary's own loan this is an argument under the row "what its referent
holds" (R8). -/
inductive Val (Slot Loan : Type) where
  | loan (l : Loan)
  | plain (src : Slot → Prop)
  | thru (via : Slot → Prop) (levels : Nat) (skip : Loan → Prop)

/-- R4. The loans a value holds in a state. -/
def Val.holds (R : Refs Slot Loan) (N : Nat) : Val Slot Loan → State Slot Loan → Loan → Prop
  | .loan l0 => fun _ l => l = l0
  | .plain src => fun σ l => ∃ s, src s ∧ σ s l
  | .thru via m skip => fun σ l =>
      (R.walk N via m σ l ∧ (R.entry l ∨ (R.unseen l ∧ ¬ skip l)))
      ∨ ∃ l0 t, R.walk N via m σ l0 ∧ R.refers N σ l0 t ∧ σ t l ∧ ¬ R.lone t l

/-- R1. The slots a value's reading uses. -/
def Val.reads : Val Slot Loan → Slot → Prop
  | .loan _ => fun _ => False
  | .plain src => src
  | .thru via _ _ => via

theorem Val.holds_mono (R : Refs Slot Loan) {K : Slot → Prop} (h : R.Within K) (N : Nat)
    (v : Val Slot Loan) (hv : ∀ s, v.reads s → K s) {σ σ' : State Slot Loan}
    (hm : ∀ s l, σ s l → K s → σ' s l) (l : Loan) (hh : v.holds R N σ l) : v.holds R N σ' l := by
  cases v with
  | loan l0 => exact hh
  | plain src =>
    obtain ⟨s, hs, hσ⟩ := hh
    exact ⟨s, hs, hm s l hσ (hv s hs)⟩
  | thru via m skip =>
    rcases hh with ⟨hw, he⟩ | ⟨l0, t, hw, hr, hσ, hn⟩
    · exact Or.inl ⟨R.walk_mono h N via hv hm m l hw, he⟩
    · exact Or.inr ⟨l0, t, R.walk_mono h N via hv hm m l0 hw, R.refers_mono h hm N l0 t hr,
        hm t l hσ (R.refers_in h N σ l0 t hr), hn⟩

/-- R8 (decision 87). Slots grown `d` times through exclusive loans: with each slot, the referents of
the exclusive loans it holds. -/
def Refs.grown (R : Refs Slot Loan) (N : Nat) (base : Slot → Prop) :
    Nat → State Slot Loan → Slot → Prop
  | 0 => fun _ s => base s
  | d + 1 => fun σ s =>
      R.grown N base d σ s ∨ ∃ t l, R.grown N base d σ t ∧ σ t l ∧ R.excl l ∧ R.refers N σ l s

theorem Refs.grown_in (R : Refs Slot Loan) {K : Slot → Prop} (h : R.Within K) (N : Nat)
    (base : Slot → Prop) (hb : ∀ s, base s → K s) :
    ∀ (d : Nat) (σ : State Slot Loan) (s : Slot), R.grown N base d σ s → K s := by
  intro d
  induction d with
  | zero => intro σ s hg; exact hb s hg
  | succ d ih =>
    intro σ s hg
    rcases hg with h1 | ⟨_, l, _, _, _, hr⟩
    · exact ih σ s h1
    · exact R.refers_in h N σ l s hr

theorem Refs.grown_mono (R : Refs Slot Loan) {K : Slot → Prop} (h : R.Within K) (N : Nat)
    (base base' : Slot → Prop) (hbb : ∀ s, base s → base' s) {σ σ' : State Slot Loan}
    (hm : ∀ s l, σ s l → K s → σ' s l) :
    ∀ (d : Nat), (d ≠ 0 → ∀ s, base s → K s) → ∀ s, R.grown N base d σ s → R.grown N base' d σ' s := by
  intro d
  induction d with
  | zero => intro _ s hg; exact hbb s hg
  | succ d ih =>
    intro hb s hg
    have hbK : ∀ s, base s → K s := hb (Nat.succ_ne_zero d)
    rcases hg with h1 | ⟨t, l, h1, hσ, hx, hr⟩
    · exact Or.inl (ih (fun _ => hbK) s h1)
    · exact Or.inr ⟨t, l, ih (fun _ => hbK) t h1, hm t l hσ (R.grown_in h N base hbK d σ t h1), hx,
        R.refers_mono h hm N l s hr⟩

/-- R6, R8. Where a value goes: the slots `direct` (a local's slots the place covers or that cover it;
a closure's capture), and the referents (R5) of the loans `only` and of what the slots `via` hold (a
store through a reference; at a call, through an argument); grown `grow` times through exclusive loans
(R8: three at a call's store, none elsewhere). -/
structure Tgt (Slot Loan : Type) where
  direct : Slot → Prop
  via : Slot → Prop
  only : Loan → Prop
  grow : Nat

/-- R6. The slots a value goes to in a state. -/
def Tgt.slots (R : Refs Slot Loan) (N : Nat) (t : Tgt Slot Loan) (σ : State Slot Loan) : Slot → Prop :=
  R.grown N (fun s => t.direct s ∨ ∃ l, ((∃ r, t.via r ∧ σ r l) ∨ t.only l) ∧ R.refers N σ l s)
    t.grow σ

/-- R1. The slots finding a target uses: the reference stored through, and the slots grown from. -/
def Tgt.reads (t : Tgt Slot Loan) (s : Slot) : Prop :=
  t.via s ∨ (t.grow ≠ 0 ∧ t.direct s)

theorem Tgt.slots_mono (R : Refs Slot Loan) {K : Slot → Prop} (h : R.Within K) (N : Nat)
    (t : Tgt Slot Loan) (ht : ∀ s, t.reads s → K s) {σ σ' : State Slot Loan}
    (hm : ∀ s l, σ s l → K s → σ' s l) (s : Slot) (hs : t.slots R N σ s) : t.slots R N σ' s := by
  refine R.grown_mono h N _ _ ?_ hm t.grow ?_ s hs
  · intro s hb
    rcases hb with hd | ⟨l, hl, hr⟩
    · exact Or.inl hd
    · refine Or.inr ⟨l, ?_, R.refers_mono h hm N l s hr⟩
      rcases hl with ⟨r, hv, hσ⟩ | ho
      · exact Or.inl ⟨r, hv, hm r l hσ (ht r (Or.inl hv))⟩
      · exact Or.inr ho
  · intro hne s hb
    rcases hb with hd | ⟨l, _, hr⟩
    · exact ht s (Or.inr ⟨hne, hd⟩)
    · exact R.refers_in h N σ l s hr

/-- R7. What a point does, in the shape every point of the model has: the slots `kill` are emptied;
for each `part v t` the slots of target `t` are given what value `v` holds, both read in the state
before the point; last, the pairs `drop` are taken out. A borrow is two parts to its destination (its
loan; what the borrowed place's holder holds, or the value read through a shared reference); a copy or
move is one part per slot pair, or one for a store through a reference; a call is one part per row of
its result and of each store its summary names (R8). -/
structure Step (Slot Loan : Type) where
  kill : Slot → Prop
  drop : Slot → Loan → Prop
  part : Val Slot Loan → Tgt Slot Loan → Prop

/-- R7. The state after the point. -/
def Step.apply (R : Refs Slot Loan) (N : Nat) (p : Step Slot Loan) (σ : State Slot Loan) :
    State Slot Loan :=
  fun s l =>
    ((σ s l ∧ ¬ p.kill s) ∨ ∃ v t, p.part v t ∧ t.slots R N σ s ∧ v.holds R N σ l) ∧ ¬ p.drop s l

/-- R1. The slots a point reads. -/
def Step.reads (p : Step Slot Loan) (s : Slot) : Prop :=
  ∃ v t, p.part v t ∧ (v.reads s ∨ t.reads s)

/-- A body of the model with references to any depth. `depth` is how deep R5 follows (four); `also`
are the uses R1 adds to what a point reads, as in `Core`; `gives` the slots a point gives a new
value. -/
structure Deep (Point Slot Loan Access : Type) where
  entry : Point
  succ : Point → Point → Prop
  refs : Refs Slot Loan
  depth : Nat
  step : Point → Step Slot Loan
  also : Point → Slot → Prop
  gives : Point → Slot → Prop
  init : State Slot Loan
  keep : Slot → Prop
  access : Point → Access → Prop
  meets : Point → Access → Slot → Loan → Prop

/-- The body as a form. -/
def Deep.form (P : Deep Point Slot Loan Access) : Form Point Slot Loan Access where
  entry := P.entry
  succ := P.succ
  uses := fun k s => (P.step k).reads s ∨ P.also k s
  defs := P.gives
  step := fun k => (P.step k).apply P.refs P.depth
  init := P.init
  keep := P.keep
  access := P.access
  meets := P.meets

/-- What the proof asks of such a body (R1, R9): a slot a point gives a new value is emptied by it, and
the slots R5 reads through or finds are kept slots. -/
structure Deep.Wf (P : Deep Point Slot Loan Access) : Prop where
  refs : P.refs.Within P.keep
  gives_kill : ∀ k s, P.gives k s → (P.step k).kill s

theorem deep_local (P : Deep Point Slot Loan Access) (hw : P.Wf) : Local P.form := by
  intro k σ σ' L hσ s l hs hL
  have hK : P.refs.Within (fun s => P.form.uses k s ∨ P.keep s) :=
    hw.refs.wider (fun _ hk => Or.inr hk)
  have hm : ∀ s l, σ s l → (P.form.uses k s ∨ P.keep s) → σ' s l := by
    intro s l hsl hu
    refine hσ s l hsl ?_
    cases hu with
    | inl hu => exact Or.inl hu
    | inr hk => exact Or.inr (Or.inl hk)
  obtain ⟨hkg, hnd⟩ := hs
  refine ⟨?_, hnd⟩
  cases hkg with
  | inl hkept =>
    refine Or.inl ⟨hσ s l hkept.1 ?_, hkept.2⟩
    cases hL with
    | inl hLs => exact Or.inr (Or.inr ⟨hLs, fun hd => hkept.2 (hw.gives_kill k s hd)⟩)
    | inr hk => exact Or.inr (Or.inl hk)
  | inr hgen =>
    obtain ⟨v, t, hp, ht, hv⟩ := hgen
    refine Or.inr ⟨v, t, hp, ?_, ?_⟩
    · exact t.slots_mono P.refs hK P.depth (fun r hr => Or.inl (Or.inl ⟨v, t, hp, Or.inr hr⟩)) hm s ht
    · exact v.holds_mono P.refs hK P.depth (fun r hr => Or.inl (Or.inl ⟨v, t, hp, Or.inl hr⟩)) hm l hv

/-- **Soundness with references to any depth** (R4 to R8 as the rules file states them). If the
validator's check of a claim passes, no execution reaches an access that conflicts with a live
loan. -/
theorem deep_sound (P : Deep Point Slot Loan Access) (C : Claim Point Slot Loan)
    (hw : P.Wf) (hc : Checks P.form C) : ¬ Fault P.form :=
  sound P.form C (deep_local P hw) hc

/-! ## Summaries and the call graph (R13) -/

/-- An execution under a step that gives no more than the form's stays within the form's checked
claim. -/
theorem run_under (F F' : Form Point Slot Loan Access) (C : Claim Point Slot Loan)
    (hl : Local F) (hc : Checks F C)
    (he : F'.entry = F.entry) (hi : ∀ s l, F'.init s l → F.init s l)
    (hs : ∀ k k', F'.succ k k' → F.succ k k')
    (ht : ∀ k σ s l, F'.step k σ s l → F.step k σ s l)
    {k : Point} {σ : State Slot Loan} (h : Run F' k σ) :
    C.reached k ∧
      ∀ s l, σ s l → (F.uses k s ∨ F.keep s ∨ (UsedAfter F k s ∧ ¬ F.defs k s)) → C.may k s l := by
  induction h with
  | start =>
    rw [he]
    exact ⟨hc.entry_reached, fun s l h _ => hc.entry_in s l (hi s l h)⟩
  | @next k k' σ _ hs' ih =>
    have hsF : F.succ k k' := hs k k' hs'
    obtain ⟨hr, hin⟩ := ih
    obtain ⟨hr', hflow⟩ := hc.flow k k' hr hsF
    refine ⟨hr', ?_⟩
    intro s l hstep hlive
    have hL : UsedAfter F k s ∨ F.keep s := by
      cases hlive with
      | inl hu => exact Or.inl (UsedAfter.here hsF hu)
      | inr h =>
        cases h with
        | inl hk => exact Or.inr hk
        | inr h => exact Or.inl (UsedAfter.later hsF h.2 h.1)
    have hmay : F.step k (C.may k) s l :=
      hl k σ (C.may k) (UsedAfter F k) hin s l (ht k σ s l hstep) hL
    refine hflow s l hmay ?_
    cases hL with
    | inl hu => exact Or.inl (usedAfter_live F C hc hu)
    | inr hk => exact Or.inr hk

theorem UsedAfter.of (F F' : Form Point Slot Loan Access)
    (hs : ∀ k k', F'.succ k k' → F.succ k k') (hu : ∀ k s, F'.uses k s → F.uses k s)
    (hd : ∀ k s, F.defs k s → F'.defs k s) {k : Point} {s : Slot} (h : UsedAfter F' k s) :
    UsedAfter F k s := by
  induction h with
  | here h1 h2 => exact UsedAfter.here (hs _ _ h1) (hu _ _ h2)
  | later h1 h2 _ ih => exact UsedAfter.later (hs _ _ h1) (fun h => h2 (hd _ _ h)) ih

/-- Decision 8, R13. A program: bodies that call each other. A summary is a set of rows; what a point
does (`step`: a call's result and stores, R8), the accesses it makes and the loans they meet may
depend on the summaries the bodies are read by; the graph, the uses and the new values do not.
`exit b k`: `k` is the exit of body `b`. `row b s l r`: at `b`'s exit, slot `s` holding loan `l` says
row `r` of `b`'s summary (R13: a result slot or a parameter's referent slot holding a loan of a
parameter). -/
structure Prog (Body Point Slot Loan Access Row : Type) where
  entry : Body → Point
  succ : Body → Point → Point → Prop
  uses : Body → Point → Slot → Prop
  defs : Body → Point → Slot → Prop
  init : Body → State Slot Loan
  keep : Body → Slot → Prop
  step : (Body → Row → Prop) → Body → Point → State Slot Loan → State Slot Loan
  access : (Body → Row → Prop) → Body → Point → Access → Prop
  meets : (Body → Row → Prop) → Body → Point → Access → Slot → Loan → Prop
  exit : Body → Point → Prop
  row : Body → Slot → Loan → Row → Prop

variable {Body Row : Type}

/-- Body `b` read by the summaries `S`. -/
def Prog.form (G : Prog Body Point Slot Loan Access Row) (S : Body → Row → Prop) (b : Body) :
    Form Point Slot Loan Access where
  entry := G.entry b
  succ := G.succ b
  uses := G.uses b
  defs := G.defs b
  step := G.step S b
  init := G.init b
  keep := G.keep b
  access := G.access S b
  meets := G.meets S b

/-- R8, R13. What the proof asks of how summaries are read: summaries that say more make a point give
more, access more and meet more; and a row is read at the exit from a slot the exit uses (R1). -/
structure Prog.Grows (G : Prog Body Point Slot Loan Access Row) : Prop where
  step : ∀ S S' : Body → Row → Prop, (∀ b r, S b r → S' b r) →
    ∀ b k σ s l, G.step S b k σ s l → G.step S' b k σ s l
  access : ∀ S S' : Body → Row → Prop, (∀ b r, S b r → S' b r) →
    ∀ b k a, G.access S b k a → G.access S' b k a
  meets : ∀ S S' : Body → Row → Prop, (∀ b r, S b r → S' b r) →
    ∀ b k a s l, G.meets S b k a s l → G.meets S' b k a s l
  row_used : ∀ b k s l r, G.exit b k → G.row b s l r → G.uses b k s

/-- R13. The summaries the executions themselves give, calls nested at most `n` deep: none at 0; at
`n + 1`, for each body the rows its executions reach the exit with, its calls read by the summaries of
depth `n`. -/
def Prog.upto (G : Prog Body Point Slot Loan Access Row) : Nat → Body → Row → Prop
  | 0 => fun _ _ => False
  | n + 1 => fun b r =>
      ∃ k σ s l, G.exit b k ∧ Run (G.form (G.upto n) b) k σ ∧ σ s l ∧ G.row b s l r

/-- R13. What the validator checks of the kept summaries `S` with the bodies' claims: every body's
claim checks with its calls read by `S`, and `S` says no less than the summary read from each body's
claim at its exit. -/
structure Prog.Checked (G : Prog Body Point Slot Loan Access Row) (S : Body → Row → Prop)
    (C : Body → Claim Point Slot Loan) : Prop where
  body : ∀ b, Checks (G.form S b) (C b)
  summary : ∀ b k s l r, G.exit b k → (C b).reached k → (C b).may k s l → G.row b s l r → S b r

/-- The kept summaries say no less than the executions give, to any depth of calls: the fixed point
over the call graph, recursion included. -/
theorem upto_within (G : Prog Body Point Slot Loan Access Row) (S : Body → Row → Prop)
    (C : Body → Claim Point Slot Loan) (hg : G.Grows) (hl : ∀ b, Local (G.form S b))
    (hc : G.Checked S C) : ∀ n b r, G.upto n b r → S b r := by
  intro n
  induction n with
  | zero => intro b r h; exact h.elim
  | succ n ih =>
    intro b r h
    obtain ⟨k, σ, s, l, hx, hrun, hσ, hrow⟩ := h
    have hw := run_under (G.form S b) (G.form (G.upto n) b) (C b) (hl b) (hc.body b) rfl
      (fun _ _ h => h) (fun _ _ h => h) (fun k σ s l h => hg.step _ _ ih b k σ s l h) hrun
    exact hc.summary b k s l r hx hw.1 (hw.2 s l hσ (Or.inl (hg.row_used b k s l r hx hrow))) hrow

/-- **Soundness over the call graph** (R13, decisions 8 and 91). If every body's claim checks with its
calls read by the kept summaries, and every kept summary says no less than the one read from its
body's claim at the exit, then no body has a fault when its calls are read by any summaries that say
no more than the kept ones. -/
theorem prog_sound_le (G : Prog Body Point Slot Loan Access Row) (S : Body → Row → Prop)
    (C : Body → Claim Point Slot Loan) (hg : G.Grows) (hl : ∀ b, Local (G.form S b))
    (hc : G.Checked S C) (S' : Body → Row → Prop) (hle : ∀ b r, S' b r → S b r) (b : Body) :
    ¬ Fault (G.form S' b) := by
  intro ⟨k, σ, a, s, l, hrun, hacc, hσ, hnd, hused, hmeets⟩
  have hw := run_under (G.form S b) (G.form S' b) (C b) (hl b) (hc.body b) rfl
    (fun _ _ h => h) (fun _ _ h => h) (fun k σ s l h => hg.step _ _ hle b k σ s l h) hrun
  have hused' : UsedAfter (G.form S b) k s :=
    UsedAfter.of (G.form S b) (G.form S' b) (fun _ _ h => h) (fun _ _ h => h) (fun _ _ h => h) hused
  exact (hc.body b).rule k a s l hw.1 (hg.access _ _ hle b k a hacc)
    (hw.2 s l hσ (Or.inr (Or.inr ⟨hused', hnd⟩))) (usedAfter_live _ _ (hc.body b) hused') hnd
    (hg.meets _ _ hle b k a s l hmeets)

/-- **No body has a fault**, its calls read by the summaries its callees' executions give, calls nested
to any depth `n` (recursion included), or by the kept summaries themselves. -/
theorem prog_sound (G : Prog Body Point Slot Loan Access Row) (S : Body → Row → Prop)
    (C : Body → Claim Point Slot Loan) (hg : G.Grows) (hl : ∀ b, Local (G.form S b))
    (hc : G.Checked S C) (b : Body) :
    (∀ n, ¬ Fault (G.form (G.upto n) b)) ∧ ¬ Fault (G.form (fun b r => ∃ n, G.upto n b r) b)
      ∧ ¬ Fault (G.form S b) :=
  ⟨fun n => prog_sound_le G S C hg hl hc (G.upto n) (upto_within G S C hg hl hc n) b,
    prog_sound_le G S C hg hl hc _ (fun b r ⟨n, h⟩ => upto_within G S C hg hl hc n b r h) b,
    prog_sound_le G S C hg hl hc S (fun _ _ h => h) b⟩

/-! ## Threads (R14) -/

/-- Decisions 97 and 98. The threads a body starts. The model's executions are the body's own; a
thread is seen by what it was lent. `runs k t`: thread `t` may be running while the body is at point
`k`. `races k a t`: the body's access `a` at `k` conflicts with something `t` may do then. `handle t`:
the slot of `t`'s handle. `lent t l`: `t` was lent loan `l`. -/
structure Threads (Point Slot Loan Access Thread : Type) where
  runs : Point → Thread → Prop
  races : Point → Access → Thread → Prop
  handle : Thread → Slot
  lent : Thread → Loan → Prop

variable {Thread : Type}

/-- R14's first assumption (decisions 97 and 104, the following of a handle): while a thread may run,
its handle holds what the thread was lent, is not given a new value, and is still to be used (its
join, or its end that joins). A body where the lowering cannot show this is not decided. -/
def Threads.Held (T : Threads Point Slot Loan Access Thread) (F : Form Point Slot Loan Access) : Prop :=
  ∀ k σ t l, Run F k σ → T.runs k t → T.lent t l →
    σ (T.handle t) l ∧ UsedAfter F k (T.handle t) ∧ ¬ F.defs k (T.handle t)

/-- R14's second assumption (decision 98 and the facts of R14): a thread does only what it was lent
allows: an access of the body conflicts with a running thread only if it meets, by R11, a loan the
thread was lent, as its handle holds it. A body with a fact of R14 (a value given to a thread that is
not described, a `fn` value that is no parameter as given, an exclusive reference reached through a
shared one lent) is one where this cannot be shown, and is not decided. -/
def Threads.Lent (T : Threads Point Slot Loan Access Thread) (F : Form Point Slot Loan Access) : Prop :=
  ∀ k a t, F.access k a → T.runs k t → T.races k a t → ∃ l, T.lent t l ∧ F.meets k a (T.handle t) l

/-- A race: an execution of the body reaches an access that conflicts with a thread that may be
running. -/
def Race (T : Threads Point Slot Loan Access Thread) (F : Form Point Slot Loan Access) : Prop :=
  ∃ k σ a t, Run F k σ ∧ F.access k a ∧ T.runs k t ∧ T.races k a t

/-- **No race between a body and the threads it starts**, under R14's two assumptions: a race would be
a fault of the body's own executions, at the thread's handle. -/
theorem no_race (F : Form Point Slot Loan Access) (C : Claim Point Slot Loan)
    (T : Threads Point Slot Loan Access Thread) (hl : Local F) (hc : Checks F C)
    (hh : T.Held F) (hw : T.Lent F) : ¬ Race T F := by
  intro ⟨k, σ, a, t, hrun, hacc, hr, hrace⟩
  obtain ⟨l, hlent, hm⟩ := hw k a t hacc hr hrace
  obtain ⟨hσ, hu, hnd⟩ := hh k σ t l hrun hr hlent
  exact sound F C hl hc ⟨k, σ, a, T.handle t, l, hrun, hacc, hσ, hnd, hu, hm⟩

end Injunoo
end Cobalt
