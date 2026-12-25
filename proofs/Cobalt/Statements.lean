import Cobalt.Corollaries
import Cobalt.Elision
import Cobalt.Exec
import Cobalt.Statics
import Cobalt.Injunoo
/-
  What `proofs/` claims, in one file: each result the development proves, restated with its full statement
  and discharged by the theorem that proves it, then the axioms that theorem rests on. Read this file to
  know what is proved; read the others only to see how.

  - An `example` below fails to compile if its theorem's statement ever changes under it, so a statement
    here cannot drift from the proof it names.
  - Each `#print axioms` is wrapped in `#guard_msgs`: the build fails if a theorem comes to rest on any
    axiom other than those listed, `sorryAx` (an unfinished proof) included. The development uses only
    Lean's core library; the axioms it may rest on are the three of Lean's own logic, `propext`,
    `Classical.choice` and `Quot.sound`, and `impl/tools/proofcover.py --check` fails on any other name
    listed here. The table in `proofs/COVERAGE.md` is written from these blocks.

  What no machine checks: that these statements say what `spec/23` and `spec/08` say (`proofs/README.md`,
  "What is proved, and what is not").
-/
namespace Cobalt
namespace Statements
open State
open Statics

/-! ## The machine: every reachable state satisfies the invariants (`spec/23`) -/

example (σ : State) (h : Reachable σ) : σ.Invariants :=
  reachable_invariants σ h

/-! ## The corollaries `spec/23` §3 draws from the invariants -/

example (σ : State) (h : Reachable σ) (a : Token) (p : PathRecord)
    (hp : σ.paths a = some p) (hv : p.valid = true) : σ.alive p.of :=
  access_reaches_live σ h a p hp hv

example (σ : State) (h : Reachable σ) (a : Token) (p : PathRecord) (hp : σ.paths a = some p)
    (o : Identity) : o ∈ p.heldBy ↔ (σ.alive o ∧ a ∈ σ.contents o) :=
  heldBy_exact σ h a p hp o

example (σ : State) (h : Reachable σ) (o : Identity) (ho : σ.obligation o = true) :
    ∃ r ℓ tr, σ.objects o = some r ∧ r.alive = true ∧ σ.authority o = some ℓ ∧ σ.threads ℓ = some tr ∧ Owner σ o r tr :=
  obligation_owned σ h o ho

example (σ : State) (h : Reachable σ) (o : Identity) (q : List Proj) (ℓ : Thread)
    (hs : σ.subs o q = some ℓ) :
    q ≠ [] ∧ σ.obligation o = true ∧
      ∃ r tr, σ.objects o = some r ∧ r.alive = true ∧ σ.authority o = some ℓ ∧ σ.threads ℓ = some tr ∧ Owner σ o r tr :=
  sub_obligation_owned σ h o q ℓ hs

example (σ : State) (h : Reachable σ) (o : Identity) (r : ObjectRecord)
    (hr : σ.objects o = some r) (hrecl : r.reclaimed = true) (ho : σ.obligation o = true) :
    r.alive = true ∧ ∃ ℓ tr, σ.authority o = some ℓ ∧ σ.threads ℓ = some tr :=
  reclaimed_obligation_owned σ h o r hr hrecl ho

example (σ : State) (ℓ : Thread) (a : Token) (p : PathRecord) (hrun : σ.running ℓ)
    (hp : σ.paths a = some p) (htv : σ.temporallyValid a) (hc : ¬ σ.clash a Mode.shared)
    (haff : p.mode = Mode.exclusive → p.thread = some ℓ) :
    ∃ s : Step σ σ, s = Step.read σ ℓ a p hrun hp htv hc haff ∧ ¬ σ.clash a Mode.shared :=
  read_no_clash σ ℓ a p hrun hp htv hc haff

example (σ : State) (h : Reachable σ) (a b : Token) (p q : PathRecord)
    (hp : σ.paths a = some p) (hq : σ.paths b = some q) (hpl : p.lock = true) (hql : q.lock = true)
    (hpv : p.valid = true) (hqv : q.valid = true) (hof : p.of = q.of) : a = b :=
  one_lock_path σ h a b p q hp hq hpl hql hpv hqv hof

example (σ : State) (h : Reachable σ) (a : Token) (p : PathRecord) (hp : σ.paths a = some p)
    (hpend : p.pending = true) : p.heldBy = [] :=
  pending_unheld σ h a p hp hpend

example (σ : State) (ℓ : Thread) (a a' : Token) (p p' : PathRecord) (m : Mode)
    (hp : σ.paths a = some p) (ha : a < σ.nextId) (hlock : p.lock = false) (hp' : σ.paths a' = some p') (hne : a' ≠ a) (ha' : a' < σ.nextId)
    (hv' : p'.valid = true) (hpend' : p'.pending = false) (hlock' : p'.lock = false) (hof : p'.of = p.of) (hov : overlap p.proj p'.proj)
    (hanc : a' ∉ ancestors (bindParam σ ℓ a) (bindParam σ ℓ a).nextId a) (hperm : ¬ permitted m p'.mode) :
    (bindParam σ ℓ a).clash a m :=
  bound_parameter_clashes σ ℓ a a' p p' m hp ha hlock hp' hne ha' hv' hpend' hlock' hof hov hanc hperm

/-! ## The executable machine (D-0270): the replays run what was proved -/

example (σ : State) (n : Nat) (act : Act) (hinv : σ.Invariants) (hth : ThreadsBelow σ n)
    (hc : check σ n act = true) : Step σ (apply σ act) :=
  exec_sound σ n act hinv hth hc

example (σ σ' : State) (n : Nat) (act : Act) (hr : Reachable σ) (hth : ThreadsBelow σ n)
    (h : exec σ n act = some σ') : Reachable σ' :=
  exec_reachable σ σ' n act hr hth h

/-! ## The elision lemmas (`spec/08` §4 `[Standing-Local]`, D-0200) -/

example (σ σ' : State) (ℓ : Thread) (a : Token) (hrun : OthersRun ℓ a σ σ') :
    ∀ (p : PathRecord) (r : ObjectRecord), Reachable σ → Standing σ ℓ a p r →
      ∃ (p' : PathRecord) (r' : ObjectRecord), Standing σ' ℓ a p' r' ∧ p'.of = p.of ∧ p'.proj = p.proj ∧ p'.mode = p.mode :=
  standing_run σ σ' ℓ a hrun

example (σ : State) (ℓ : Thread) (a a' : Token) (p p' : PathRecord) (r : ObjectRecord) (m' : Mode)
    (hst : Standing σ ℓ a p r) (hp' : σ.paths a' = some p') (hlock' : p'.lock = false) (hne : a ≠ a') (hof : p'.of = p.of)
    (hov : overlap p'.proj p.proj) (hanc : a ∉ ancestors σ σ.nextId a') (hperm : ¬ permitted m' p.mode) :
    σ.clash a' m' :=
  conflict_diagnosed σ ℓ a a' p p' r m' hst hp' hlock' hne hof hov hanc hperm

example (σ : State) (ℓ : Thread) (a a' : Token) (p p' : PathRecord) (r : ObjectRecord)
    (hst : Standing σ ℓ a p r) (hp' : σ.paths a' = some p') (hlock' : p'.lock = false) (hne : a ≠ a') (hof : p'.of = p.of)
    (hov : overlap p'.proj p.proj) (hanc : a ∉ ancestors σ σ.nextId a') : σ.clash a' Mode.exclusive :=
  write_conflict_diagnosed σ ℓ a a' p p' r hst hp' hlock' hne hof hov hanc

example (σ : State) (ℓ : Thread) (a a' : Token) (p p' : PathRecord) (r : ObjectRecord)
    (hst : Standing σ ℓ a p r) (hexcl : p.mode = Mode.exclusive) (hp' : σ.paths a' = some p') (hlock' : p'.lock = false) (hne : a ≠ a')
    (hof : p'.of = p.of) (hov : overlap p'.proj p.proj) (hanc : a ∉ ancestors σ σ.nextId a') : σ.clash a' Mode.shared :=
  read_conflict_diagnosed σ ℓ a a' p p' r hst hexcl hp' hlock' hne hof hov hanc

example (σ σ' : State) (ℓ ℓ' : Thread) (o : Identity) (r : ObjectRecord)
    (hinv : σ.Invariants) (hs : StepBy ℓ' σ σ') (hne : ℓ' ≠ ℓ) (hrunℓ : σ.running ℓ)
    (hr : σ.objects o = some r) (halive : r.alive = true) (hfresh : r.reclaimed = false) (hguard : r.guard = false)
    (hap : ApartObj σ ℓ' o r)
    (hnone : ∀ a p, σ.paths a = some p → p.of = o → p.valid = false) :
    (∀ a p, σ'.paths a = some p → p.of = o → p.valid = false) ∧
      ∃ r' : ObjectRecord, σ'.objects o = some r' ∧ r'.alive = true :=
  unreached_stays σ σ' ℓ ℓ' o r hinv hs hne hrunℓ hr halive hfresh hguard hap hnone

/-! ## The static rules for the core (D-0300, D-0299 step 3) -/

example {F E σ F' E' σ'} (h : Run F E σ F' E' σ') (hD : Describes F E σ)
    (x : Var) (ax : Token) (px : PathRecord) (a : Token) (p : PathRecord) (π : List Proj) (m : Mode)
    (hx : E'.owner x = some ax) (hpx : σ'.paths ax = some px) (hp : σ'.paths a = some p) (hof : p.of = px.of)
    (hproj : p.proj = π) (hanc : a = ax ∨ ax ∈ ancestors σ' σ'.nextId a) (hpr : Proven F' x π m) :
    ¬ σ'.clash a m :=
  run_sound h hD x ax px a p π m hx hpx hp hof hproj hanc hpr

/-! ## The axioms each result rests on -/

/-! ## Injunoo, the model of the reference checker (D-0356, decisions 43 and 44; `proofs/Injunoo-rules.md`) -/

example {Point Slot Loan Access : Type} (F : Injunoo.Form Point Slot Loan Access)
    (C : Injunoo.Claim Point Slot Loan) (hl : Injunoo.Local F) (hc : Injunoo.Checks F C) :
    ¬ ∃ k σ a s l, Injunoo.Run F k σ ∧ F.access k a ∧ σ s l ∧ ¬ F.defs k s ∧ Injunoo.UsedAfter F k s ∧
        F.meets k a s l :=
  Injunoo.sound F C hl hc

example {Point Slot Loan Access : Type} (F : Injunoo.Form Point Slot Loan Access)
    (C : Injunoo.Claim Point Slot Loan)
    (uses' : Point → Slot → Prop) (access' : Point → Access → Prop) (live' : Point → Slot → Prop)
    (hl : Injunoo.Local { F with uses := uses', access := access' })
    (hc : Injunoo.Checks F C)
    (hsub : ∀ k s, live' k s → C.live k s)
    (hu : ∀ k k' s, F.succ k k' → uses' k' s → live' k s)
    (hp : ∀ k k' s, F.succ k k' → live' k' s → ¬ F.defs k' s → live' k s)
    (hr : ∀ k a s l, C.reached k → access' k a → C.may k s l → live' k s → ¬ F.defs k s →
      ¬ F.meets k a s l) :
    ¬ Injunoo.Fault { F with uses := uses', access := access' } :=
  Injunoo.sound_with F C uses' access' live' hl hc hsub hu hp hr

example {Point Slot Loan Access : Type} (F : Injunoo.Form Point Slot Loan Access)
    (e : Point → Injunoo.Effect Slot Loan) (hstep : ∀ k, F.step k = (e k).apply)
    (h : Injunoo.Reads F e) : Injunoo.Local F :=
  Injunoo.effect_local F e hstep h

example {Point Slot Loan Access : Type} (P : Injunoo.Core Point Slot Loan Access)
    (C : Injunoo.Claim Point Slot Loan) (hw : ∀ k, (P.kind k).wf P.keep)
    (hc : Injunoo.Checks P.form C) : ¬ Injunoo.Fault P.form :=
  Injunoo.core_sound P C hw hc

example {Point Slot Loan Access : Type} (P : Injunoo.Deep Point Slot Loan Access)
    (C : Injunoo.Claim Point Slot Loan) (hw : P.Wf)
    (hc : Injunoo.Checks P.form C) : ¬ Injunoo.Fault P.form :=
  Injunoo.deep_sound P C hw hc

example {Body Point Slot Loan Access Row : Type} (G : Injunoo.Prog Body Point Slot Loan Access Row)
    (S : Body → Row → Prop) (C : Body → Injunoo.Claim Point Slot Loan) (hg : G.Grows)
    (hl : ∀ b, Injunoo.Local (G.form S b)) (hc : G.Checked S C) (b : Body) :
    (∀ n, ¬ Injunoo.Fault (G.form (G.upto n) b))
      ∧ ¬ Injunoo.Fault (G.form (fun b r => ∃ n, G.upto n b r) b)
      ∧ ¬ Injunoo.Fault (G.form S b) :=
  Injunoo.prog_sound G S C hg hl hc b

example {Point Slot Loan Access Thread : Type} (F : Injunoo.Form Point Slot Loan Access)
    (C : Injunoo.Claim Point Slot Loan) (T : Injunoo.Threads Point Slot Loan Access Thread)
    (hl : Injunoo.Local F) (hc : Injunoo.Checks F C) (hh : T.Held F) (hw : T.Lent F) :
    ¬ Injunoo.Race T F :=
  Injunoo.no_race F C T hl hc hh hw

example : Injunoo.Fault Injunoo.faulty.form :=
  Injunoo.faulty_faults

example : Injunoo.Checks Injunoo.fine.form Injunoo.fineClaim :=
  Injunoo.fine_checks

/-- info: 'Cobalt.reachable_invariants' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms reachable_invariants
/-- info: 'Cobalt.access_reaches_live' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms access_reaches_live
/-- info: 'Cobalt.heldBy_exact' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms heldBy_exact
/-- info: 'Cobalt.obligation_owned' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms obligation_owned
/-- info: 'Cobalt.sub_obligation_owned' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms sub_obligation_owned
/-- info: 'Cobalt.reclaimed_obligation_owned' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms reclaimed_obligation_owned
/-- info: 'Cobalt.read_no_clash' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms read_no_clash
/-- info: 'Cobalt.one_lock_path' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms one_lock_path
/-- info: 'Cobalt.pending_unheld' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms pending_unheld
/-- info: 'Cobalt.bound_parameter_clashes' depends on axioms: [propext] -/
#guard_msgs in #print axioms bound_parameter_clashes
/-- info: 'Cobalt.exec_sound' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms exec_sound
/-- info: 'Cobalt.exec_reachable' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms exec_reachable
/-- info: 'Cobalt.standing_run' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms standing_run
/-- info: 'Cobalt.conflict_diagnosed' does not depend on any axioms -/
#guard_msgs in #print axioms conflict_diagnosed
/-- info: 'Cobalt.write_conflict_diagnosed' does not depend on any axioms -/
#guard_msgs in #print axioms write_conflict_diagnosed
/-- info: 'Cobalt.read_conflict_diagnosed' does not depend on any axioms -/
#guard_msgs in #print axioms read_conflict_diagnosed
/-- info: 'Cobalt.unreached_stays' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms unreached_stays
/-- info: 'Cobalt.Statics.run_sound' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in #print axioms run_sound

/-- info: 'Cobalt.Injunoo.sound' does not depend on any axioms -/
#guard_msgs in #print axioms Injunoo.sound
/-- info: 'Cobalt.Injunoo.sound_with' does not depend on any axioms -/
#guard_msgs in #print axioms Injunoo.sound_with
/-- info: 'Cobalt.Injunoo.effect_local' does not depend on any axioms -/
#guard_msgs in #print axioms Injunoo.effect_local
/-- info: 'Cobalt.Injunoo.core_sound' depends on axioms: [propext] -/
#guard_msgs in #print axioms Injunoo.core_sound
/-- info: 'Cobalt.Injunoo.deep_sound' depends on axioms: [propext] -/
#guard_msgs in #print axioms Injunoo.deep_sound
/-- info: 'Cobalt.Injunoo.prog_sound' does not depend on any axioms -/
#guard_msgs in #print axioms Injunoo.prog_sound
/-- info: 'Cobalt.Injunoo.no_race' does not depend on any axioms -/
#guard_msgs in #print axioms Injunoo.no_race
/-- info: 'Cobalt.Injunoo.faulty_faults' depends on axioms: [propext] -/
#guard_msgs in #print axioms Injunoo.faulty_faults
/-- info: 'Cobalt.Injunoo.fine_checks' depends on axioms: [propext] -/
#guard_msgs in #print axioms Injunoo.fine_checks

end Statements
end Cobalt
