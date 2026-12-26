/* cbrt -- the CobaltC runtime's C interface (impl/COBC-PLAN.md §2).
   Generated programs include this text verbatim; the definitions live
   in impl/cbrt/src/*.c. */
#ifndef CBRT_H
#define CBRT_H
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <setjmp.h>

typedef struct { const uint8_t *p; uint64_t n; } cb_str;   /* [Sizeof-Str]: 16 */
typedef struct {} cb_unit;                                  /* [Sizeof-Unit]: 0 */
typedef __int128 cb_i128;
typedef unsigned __int128 cb_u128;

/* A reference in a register: the address and its access-path token.
   In memory a reference is the bare pointer ([Repr-Ref]); the token is
   kept by the runtime, keyed by the slot's address (cb_store_ref). */
typedef struct { void *p; uint64_t tok; } cb_ref;

typedef struct { uint32_t kind; uint64_t idx; } cb_proj;   /* a projection step */
#define CB_FIELD   0u
#define CB_INDEX   1u
#define CB_PAYLOAD 2u

#define CB_SHARED    0u
#define CB_EXCLUSIVE 1u
#define CB_EXCL_COPY 3u   /* D-0355 (review 3): cb_borrow of an exclusive copy out of a place: retires the earlier copies of the same reference */

#define CB_NOLOC  0xFFFFFFFFu   /* a line inside the prelude: reported as "unknown location" */
/* CHG-0430: a decided program's small function (`inline_small`), inlined at
   every call under GCC, which leaves a call where Clang inlines one itself. */
#if defined(__GNUC__) && !defined(__clang__)
#define CB_SMALL static inline __attribute__((always_inline))
#else
#define CB_SMALL static
#endif
#define CB_NOTYPE 0xFFFFFFFFu

/* Type descriptors: what the runtime needs to end and destroy values
   it never sees the source of (impl/COBC-PLAN.md §2). */
typedef struct { uint64_t off; uint32_t ty; } cb_field;
typedef struct {
    const char *name;
    uint64_t size;
    uint32_t kind;                 /* CB_K_* */
    uint8_t is_resource;
    uint8_t has_refs;
    void (*drop)(cb_ref);          /* the user destructor, or 0 */
    uint32_t nfields;  const cb_field *fields;     /* struct: declaration order */
    uint32_t nvariants; const uint32_t *variants;  /* enum: payload type per variant, CB_NOTYPE if none */
    uint64_t payload_off;
    uint32_t elem;  uint64_t count;                /* array */
    uint8_t owner;                 /* declared `resource`, or with a destructor (D-0049) */
    uint8_t ends_early;            /* D-0356: a holder of references by the memory it owns alone (`Vec<StringView>`), whose binding ends after its last use */
    uint32_t vec_of;               /* a `Vec<T>`, T not zero-sized: T's id + 1 (a guard's end looks for references into the elements its mutex's value owns) */
} cb_type;
#define CB_K_SCALAR 0u
#define CB_K_STRUCT 1u
#define CB_K_ENUM   2u
#define CB_K_ARRAY  3u
#define CB_K_REF    4u
#define CB_K_OTHER  5u
#define CB_K_FN     6u
#define CB_K_HANDLE 7u   /* handle<T>: the thread id; destructor [Handle-Destructor] */
#define CB_K_GUARD  8u   /* guard<T>: the mutex interior's address + lock path in the slot table */

/* A `fn` value: an 8-byte handle to a callable box — one interned box
   per fn item, or a heap box owning a moved-in closure object, called
   through an exclusive borrow of that object ([Closure-Call]). */
typedef struct { void *code; void *data; uint64_t root; uint32_t ty; uint32_t closure; uint64_t refs; uint32_t flags; uint32_t align; } cb_fnbox;   /* refs, flags, align: the runtime's (reports 148, 155, C06) */
#define CB_FN_ITEM 128u   /* D-0355 (finding 095-1): cb_fnbox.flags of a fn item's box (one per function, never changed or freed, owning nothing) */
void *cb_fn_item(void *code);
void *cb_fn_item_pure(void *code);   /* a fn item whose reference parameters are all pure direct (D-0191) */
uint8_t cb_fn_pure(void *h);         /* whether h is such a fn item or closure */
void cb_fn_mark_pure(void *code);    /* a closure code that keeps nothing of its arguments (D-0192) */
void *cb_fn_box(uint64_t obj, void *code, uint32_t ty, uint32_t align);
void *cb_fn_box_plain(void *code, const void *data, uint64_t size, uint32_t ty, uint32_t kind, uint32_t align);   /* report 385: a decided program's closure of plain captures, boxed with no object (one block, freed by its last end) */
uint64_t cb_borrow_unstamped(uint64_t base, const cb_proj *p, size_t n, uint32_t mode, uint32_t file, uint32_t line);   /* a borrow in no statement scope, ended by cb_call_done */
uint64_t cb_call_self(uint64_t root);   /* a closure call's `self`: an unstamped exclusive borrow */
uint64_t cb_call_self_fn(void *h);   /* the same for the box at h: shared where its copies share the box (report 155) */
void cb_call_done(uint64_t tok);   /* ... ended after the call when nothing holds it */
void *cb_fn_copy(void *handle, uint32_t file, uint32_t line);   /* [Read] of a fn value: clones a closure box */
void *cb_fn_read(void **slot, uint32_t file, uint32_t line);   /* D-0089: copy, or move out when the closure owns a resource */
void cb_fn_moved_out(void *addr, uint32_t ty);   /* [Rawptr-Move-Out] of a value holding fn values: its fn slots emptied (report 080) */
void cb_fn_split(void *dst, void *src, uint32_t ty, uint32_t file, uint32_t line);   /* D-0089: the same for each fn slot of a value */
_Noreturn void cb_fn_moved(void);   /* D-0089: a call through an emptied fn slot */
void cb_drop_value(void *addr, uint32_t ty);   /* D-0089: a plain temporary holding fn values ends */
void cb_fn_shared(void *handle, uint32_t file, uint32_t line);   /* D-0218: a fn value read through a shared reference holds no exclusive capture */
void cb_fn_shared_value(const void *addr, uint32_t ty, uint32_t file, uint32_t line);   /* ... the same for each fn slot of a value */

/* program */
void cb_end_owned(uint64_t root);                    /* a binding that may hold references, bound after a local with no object: it ends before that local's drop, as the frame's end would end it ([Block-Exit], last bound first) */
void cb_end_binding(uint64_t root);                  /* D-0111: a reference binding ends at its last use — [Ref-Binding-Last-Use] (D-0111): a reference binding's object and path end at its last use */
void cb_init(const char *const *files, size_t nfiles, const cb_type *types, size_t ntypes, const uint32_t *ids);   /* [Program]: Σ_0 — the files, the type descriptors and the static objects; internal to the start-up text */
_Noreturn void cb_fault(const char *diag, uint32_t file, uint32_t line);   /* [Fault-Unwind]: the diagnostic is raised at file:line; every open scope and frame of this thread is unwound ([Stmt-Exit], [Block-Exit], destructors run), then the report is written and the program ends with status 1; [Fault-Contain] in a supervised thread */
_Noreturn void cb_exit(uint8_t status);                                   /* std::exit (D-0150): unwinds this thread, ends with status — `exit` (D-0150): unwinds this thread as [Fault-Unwind] does, reporting nothing, and ends with the status */
void cb_unittest_runner(void);                                             /* internal: `cobc --unittest`'s runner calls it before its first test; an `exit` during a test then fails the run (report 374, D-0339) */
_Noreturn void cb_fault_msg(const char *diag, const uint8_t *msg, uint64_t n, uint32_t file, uint32_t line);   /* assert (D-0065) — [Fault-Unwind] with a message (assert, D-0065) */
_Noreturn void cb_terminate_ok(uint8_t status);        /* ok(s): main's value, or 0 — [Program]'s end: every frame has exited; the output is written out and the process ends with main's value */
void cb_set_args(int argc, char **argv);                /* the program's arguments (rule.stdlib.args) — [Arg-Bytes]'s source: the program's arguments (rule.stdlib.args) */
uint64_t cb_frame_here(void);                           /* D-0033 (1): a binding's frame, for cb_rebind — internal: the current frame's id, for cb_rebind */
uint64_t cb_rebind(uint64_t root, void *addr, uint32_t ty, uint64_t frame, uint32_t file, uint32_t line);   /* [Let]'s re-initialisation of a moved-from binding (D-0033 (1)): a new object at `addr`, bound in the binding's own frame */
/* The statement now executing, for faults raised without a location of
   their own (by pops, destructors): a C thread-local the generated
   program defines, set inline at each statement, read by the runtime
   through cb_where. Two uint32_t fields of one variable: a compiler
   that merges their stores writes it in one, and a store of a uint32_t
   leaves a loop's uint64_t values (a Vec<u64>'s elements, every
   vector's len) in registers, which a uint64_t location does not. */
struct cb_pos { uint32_t file, line; };
extern __thread struct cb_pos cb_at_pos;   /* internal: the location cb_at sets */
static inline void cb_at(uint32_t file, uint32_t line) { cb_at_pos.file = file; cb_at_pos.line = line; }   /* internal: the statement now executing, for faults raised without a location */
void cb_where(uint32_t *file, uint32_t *line);       /* defined by the generated program — internal: reads cb_at's location (defined by the generated program) */
void cb_set_where(uint32_t file, uint32_t line);     /* likewise — internal: sets it */
/* D-0077: this thread's stack floor (set by the runtime when the program
   and each thread start; 0 while unknown), checked at each function's
   entry: a call below it is `diag.stack-exhausted`, not a crash. */
extern __thread uintptr_t cb_stack_floor;   /* internal: this thread's stack floor (D-0077) */
void cb_set_stack_floor(uintptr_t floor);            /* defined by the generated program — internal: set by the runtime when the thread starts */
_Noreturn void cb_stack_exhausted(void);   /* [Call]'s stack limit (D-0077): `diag.stack-exhausted` raised as [Fault-Unwind] */
_Noreturn void cb_run_program(void (*start)(void), int own_stack);   /* internal: cb_run_main's body; own_stack 0 under a sanitizer */
/* A sanitizer takes the switch to the program's own stack for a corrupt
   stack: under one the program runs on a thread instead. */
#if defined(__SANITIZE_ADDRESS__) || defined(__SANITIZE_THREAD__)
#define CB_OWN_STACK 0
#elif defined(__has_feature)
#if __has_feature(address_sanitizer) || __has_feature(thread_sanitizer) || __has_feature(memory_sanitizer)
#define CB_OWN_STACK 0
#endif
#endif
#ifndef CB_OWN_STACK
#define CB_OWN_STACK 1
#endif
static inline _Noreturn void cb_run_main(void (*start)(void)) { cb_run_program(start, CB_OWN_STACK); }   /* runs the program on a large stack — [Program]: runs main on a large stack (ℓ_0) */
/* D-0257: library mode (`cobc --lib`): an entry point's stub starts the
   runtime once and registers its thread (enter), writes out what it
   printed (leave); a `_try` stub sets its jump buffer and reads the
   contained fault's code and report. */
void cb_lib_enter(void (*init)(void));   /* [Program] for a library (D-0257): starts the runtime once and registers the calling C thread */
void cb_lib_leave(void);   /* internal: writes out what the call printed */
void cb_lib_shutdown(void);   /* internal: cobalt_shutdown */
void cb_lib_jmp(void *jb);   /* [Fault-Contain] for a library entry's `_try` form (D-0257): the stub's jump buffer */
int cb_lib_fault_code(void);   /* internal: the contained fault's status, after the jump */
int cb_lib_last_fault(char *buf, size_t n);   /* internal: cobalt_last_fault's report */
/* [Extern-Entry] in a program with `main` (D-0257, CHG-0475): `main` makes the
   runtime ready for C threads it did not start (cb_entries_on); each entry
   point's stub registers such a thread on its first call (cb_entry_enter). */
void cb_entries_on(void);   /* [Program] with entry points: the main thread known; it runs unlocked, holding the door, until a C thread arrives (Update 219) */
void cb_entry_enter(void);   /* [Extern-Entry]'s calling thread: a C thread the runtime did not start registered on its first call, released when it ends */
void cb_entry_leave(void);   /* [Extern-Entry]'s call returns (Update 219): the door the first thread took again for it given back */
uint8_t cb_door_out(void);   /* [Extern-Call] begins (Update 219): the first thread of a program with entry points gives back the door (bit 1: it held it); under a schedule the call is noted (bit 2), so that one that lasts loses the turn */
void cb_door_in(uint8_t held);   /* [Extern-Call] has returned (Update 219): the door taken again; a noted call's note taken back, or the turn waited for if it was taken */
static inline void cb_stack_check(void)   /* [Call]'s stack-limit check at a function's entry (D-0077): below the floor is `diag.stack-exhausted` */
{
    /* The frame's address, not a local's: taking a local's address made
       GCC add a stack-protector canary to every function. */
    if (__builtin_expect((uintptr_t)__builtin_frame_address(0) < cb_stack_floor, 0)) cb_stack_exhausted();
}
/* Update 219: the derived `clone` of types that link to one another
   (spec/16 §4a): past `cb_stack_deep_at` on the thread's stack the copy
   goes on in the runtime's loop over a stack of its own (cb_clone_walk),
   which makes the same `clone` calls in the same order. */
extern __thread uintptr_t cb_stack_deep_at;   /* internal: the stack address below which a linked type's derived `clone` leaves its calls for the loop */
void cb_set_stack_deep(uintptr_t at);                /* defined by the generated program — internal: set by the runtime with the thread's floor */
static inline uint8_t cb_clone_now(void)   /* [Derived-Clone]: whether this thread's stack is deep enough that the copy goes on in the loop */
{
    return (uintptr_t)__builtin_frame_address(0) < cb_stack_deep_at;
}
typedef struct { uint32_t tid; uint32_t kind; uint32_t part; uint32_t align; void (*clone)(uint8_t *, cb_ref); } cb_clone_row;   /* a type a linked `clone` reaches that is not copied field by field: kind 1 a `clone` of its own (called through `clone`), 2 a Box and 3 a Vec (`part` the referent's or element's type, `align` its alignment), 4 a HashMap (`part` its entry's type) */
void cb_clone_table(const cb_clone_row *rows, uint64_t n);   /* internal: the program's table of such types, given before it starts */
void cb_clone_walk(void *dst, const void *src, uint32_t ty);   /* [Derived-Clone] of the value at `src` of type `ty`, written to `dst`: each field's `clone` in declaration order, a Box's referent, a Vec's elements and a HashMap's entries in order, with no call for each level; where a record of references is kept, a part's references are copied with their holds and a referent or element holding some has its object */
/* standard library externs: each an instance of [Extern-Call] implementing the std rule its comment names */
int64_t cb_write_out(const void *p, uint64_t n);   /* the `stdout_write` extern */
int64_t cb_write_err(const void *p, uint64_t n);   /* `std`'s private `stderr_write` (eprintf) */
int64_t cb_flush_out(void);                         /* `std`'s private `stdout_flush` (D-0178) */
int64_t cb_read_in(void *p, uint64_t n);          /* the `stdin_read` extern */
int64_t cb_read_line_in(void *p, uint64_t n);     /* `std`'s private `stdin_read_line` (read_line) */
int64_t cb_arg_bytes(uint64_t i, void *p, uint64_t n);   /* the `arg_bytes` extern */
void cb_print_int(uint64_t hi, uint64_t lo, uint32_t is_signed);   /* `print` (rule.stdlib.print) */
void cb_print_f64(double v);
void cb_print_f32(float v);
void cb_print_bool(uint32_t b);
uint64_t cb_text_int(uint64_t hi, uint64_t lo, uint32_t is_signed, void *buf);   /* `String::append` (rule.stdlib.text) */
uint64_t cb_text_f64(double v, void *buf);
uint64_t cb_text_f32(float v, void *buf);
uint64_t cb_text_bool(uint32_t b, void *buf);
int64_t cb_parse_int(const void *p, uint64_t n, uint32_t is_signed, uint32_t bits, uint64_t *out);   /* `parse` */
int64_t cb_parse_float(const void *p, uint64_t n, uint32_t is_f32, double *out);
int64_t cb_parse_bool(const void *p, uint64_t n, uint8_t *out);                /* D-0181 */
/* `parse` of an integer of at most 64 bits in at most 19 digits, in place:
   numtext_parse_int's answer (-1 and the value's two halves, -2 empty,
   -3 out of range, else the offset of the first byte that is not a digit),
   with no call; a wider type or a longer run of digits asks cb_parse_int.
   The generated code's cb_parse_int is this one. */
static inline int64_t cb_parse_int_q(const void *p, uint64_t n, uint32_t is_signed, uint32_t bits, uint64_t *out)   /* `parse` */
{
    const uint8_t *b = (const uint8_t *)p;
    if (n == 0) return -2;
    if (bits > 64) return (cb_parse_int)(p, n, is_signed, bits, out);
    int neg = b[0] == '-';
    uint64_t i = (b[0] == '+' || (neg && is_signed)) ? 1u : 0u;
    uint64_t end = i, m = 0;
    while (end < n)
    {
        uint8_t d = (uint8_t)(b[end] - '0');
        if (d > 9u) break;
        m = m * 10u + d;
        end++;
    }
    if (end == i || end < n) return (int64_t)end;
    if (end - i > 19u) return (cb_parse_int)(p, n, is_signed, bits, out);
    uint64_t limit = !is_signed ? (bits == 64u ? UINT64_MAX : ((uint64_t)1 << bits) - 1u)
                   : neg ? ((uint64_t)1 << (bits - 1u)) : ((uint64_t)1 << (bits - 1u)) - 1u;
    if (m > limit) return -3;
    if (out)
    {
        out[0] = (neg && m != 0) ? UINT64_MAX : 0u;
        out[1] = neg ? (uint64_t)0 - m : m;
    }
    return -1;
}
#define cb_parse_int cb_parse_int_q
typedef struct { uint32_t kind; uint32_t width; uint64_t hi, lo; double f; const uint8_t *p; uint64_t n; } cb_fmt_arg;
void cb_format(const uint8_t *f, uint64_t fn, const cb_fmt_arg *args, uint64_t n, cb_str *out);   /* `$fmt` (rule.stdlib.format) */
/* D-0297: a literal format of the common specifiers, written in place by
   the generated code: this thread's space for `n` bytes (not cb_format's
   buffer, which an argument may still point into), and each number's
   text as cb_format writes it. */
uint8_t *cb_fmt_space(uint64_t n);
static inline uint64_t cb_fmt_u64(uint8_t *out, uint64_t v)
{
    uint8_t t[20];
    uint32_t i = 20;
    do { t[--i] = (uint8_t)('0' + v % 10); v /= 10; } while (v != 0);
    memcpy(out, t + i, 20 - i);
    return 20 - i;
}
static inline uint64_t cb_fmt_i64(uint8_t *out, int64_t v)
{
    if (v < 0) { out[0] = '-'; return 1 + cb_fmt_u64(out + 1, (uint64_t)0 - (uint64_t)v); }
    return cb_fmt_u64(out, (uint64_t)v);
}
static inline uint64_t cb_fmt_hex(uint8_t *out, uint64_t v, uint32_t upper)
{
    const char *d = upper ? "0123456789ABCDEF" : "0123456789abcdef";
    uint8_t t[16];
    uint32_t i = 16;
    do { t[--i] = (uint8_t)d[v & 15]; v >>= 4; } while (v != 0);
    memcpy(out, t + i, 16 - i);
    return 16 - i;
}
/* The `n` bytes at `out` widened to `w`: `how` 0 spaces before, 1 spaces
   after (`-`), 2 zeros after the sign (`0`). */
static inline uint64_t cb_fmt_pad(uint8_t *out, uint64_t n, uint64_t w, uint32_t how)
{
    if (n >= w) return n;
    uint64_t pad = w - n;
    if (how == 1) { memset(out + n, ' ', pad); return w; }
    uint64_t s = (how == 2 && out[0] == '-') ? 1 : 0;
    memmove(out + s + pad, out + s, n - s);
    memset(out + s, how == 2 ? '0' : ' ', pad);
    return w;
}
int64_t cb_file_read(const void *path, uint64_t path_len, void *buf, uint64_t cap);   /* `read_file` (rule.stdlib.file) */
int64_t cb_file_write(const void *path, uint64_t path_len, const void *buf, uint64_t len);
int64_t cb_file_op(uint64_t op, uint64_t h, void *buf, uint64_t n);  /* `File` (rule.stdlib.file-handle) */
int64_t cb_file_at(uint64_t op, uint64_t h, uint64_t pos);           /* `File::seek`, `File::len` */
int64_t cb_fs_op(uint64_t op, const void *a, uint64_t an, const void *b, uint64_t bn);   /* filesystem (D-0061) */
int64_t cb_fs_query(uint64_t op, const void *a, uint64_t an, void *buf, uint64_t cap);
int64_t cb_clock_read(uint64_t which);
int64_t cb_tz_offset(int64_t moment);                                                                                              /* local time (D-0147); `unix` is a C macro */
int64_t cb_sleep_ns(uint64_t ns);                                /* D-0124 */
int64_t cb_path_op(uint64_t op, uint64_t h, const void *a, uint64_t an, const void *b, uint64_t bn, void *out, uint64_t cap);   /* paths (D-0141) */
int64_t cb_proc_op(uint64_t op, uint64_t h, const void *a, uint64_t an, const void *b, uint64_t bn, void *out, uint64_t cap);   /* processes (D-0143) */
int64_t cb_net_op(uint64_t op, uint64_t h, const void *a, uint64_t an, const void *b, uint64_t bn, void *out, uint64_t cap);    /* networking (D-0144) */
int64_t cb_os_random(void *out, uint64_t n);                                                                                      /* D-0142 */
/* bit operations (D-0123): on a value's unsigned image of `w` bits, and rotation */
#if defined(__GNUC__) && !defined(__clang__) && !defined(__POPCNT__)
static inline uint32_t cbi_popcount_swar(uint64_t v) { v -= (v >> 1) & 0x5555555555555555ull; v = (v & 0x3333333333333333ull) + ((v >> 2) & 0x3333333333333333ull); v = (v + (v >> 4)) & 0x0f0f0f0f0f0f0f0full; return (uint32_t)((v * 0x0101010101010101ull) >> 56); }
#define CBI_POPCOUNT64(v) cbi_popcount_swar(v)
#else
#define CBI_POPCOUNT64(v) ((uint32_t)__builtin_popcountll(v))
#endif
static inline uint32_t cb_popcount64(uint64_t v) { return CBI_POPCOUNT64(v); }   /* the bit count inline under GCC without POPCNT, not libgcc's `__popcountdi2` (Clang expands it inline) */
static inline uint32_t cb_clz(uint64_t v, uint32_t w) { return v == 0 ? w : (uint32_t)__builtin_clzll(v) - (64u - w); }
static inline uint32_t cb_ctz(uint64_t v, uint32_t w) { return v == 0 ? w : (uint32_t)__builtin_ctzll(v); }
static inline uint64_t cb_rotl(uint64_t v, uint32_t k, uint32_t w) { uint64_t m = w == 64 ? ~0ull : ((1ull << w) - 1); v &= m; k %= w; return k == 0 ? v : ((v << k) | (v >> (w - k))) & m; }
static inline uint64_t cb_rotr(uint64_t v, uint32_t k, uint32_t w) { uint64_t m = w == 64 ? ~0ull : ((1ull << w) - 1); v &= m; k %= w; return k == 0 ? v : ((v >> k) | (v << (w - k))) & m; }
/* Rotations at a fixed width, in the form C compilers make one instruction of. */
#define CB_ROT(W, T) \
    static inline T cb_rotl##W(T v, uint32_t k) { k %= W; return (T)((v << k) | (v >> ((W - k) % W))); } \
    static inline T cb_rotr##W(T v, uint32_t k) { k %= W; return (T)((v >> k) | (v << ((W - k) % W))); }
CB_ROT(8, uint8_t)
CB_ROT(16, uint16_t)
CB_ROT(32, uint32_t)
CB_ROT(64, uint64_t)
#undef CB_ROT
static inline uint32_t cb_popcount128(cb_u128 v) { return cb_popcount64((uint64_t)v) + cb_popcount64((uint64_t)(v >> 64)); }
static inline uint32_t cb_clz128(cb_u128 v) { uint64_t hi = (uint64_t)(v >> 64); return hi ? cb_clz(hi, 64) : 64 + cb_clz((uint64_t)v, 64); }
static inline uint32_t cb_ctz128(cb_u128 v) { uint64_t lo = (uint64_t)v; return lo ? cb_ctz(lo, 64) : 64 + cb_ctz((uint64_t)(v >> 64), 64); }
static inline cb_u128 cb_rotl128(cb_u128 v, uint32_t k) { k %= 128; return k == 0 ? v : (v << k) | (v >> (128 - k)); }
static inline cb_u128 cb_rotr128(cb_u128 v, uint32_t k) { k %= 128; return k == 0 ? v : (v >> k) | (v << (128 - k)); }
uint64_t cb_event_op(uint64_t op, uint64_t id, uint64_t seen);   /* channels' event counts (D-0063) */
uint8_t cb_bytes_less(const void *a, uint64_t an, const void *b, uint64_t bn);   /* key_less on text (D-0062) */
/* The same, inline, for a native sort's inner loop: byte order, a prefix first. */
static inline uint8_t cb_bytes_lt(const void *a, uint64_t an, const void *b, uint64_t bn)
{
    int c = memcmp(a, b, an < bn ? an : bn);
    return (uint8_t)(c < 0 || (c == 0 && an < bn));
}
void    cb_sort_plain(void *p, uint64_t n, uint32_t kind);   /* Vec::sort of integers or bools (D-0062), and of floats in [Sort-Float]'s order (report 048) */
void    cb_sort_text(void *p, uint64_t n, uint32_t kind);    /* Vec::sort of String (0) or str (1), stably by bytes (D-0297) */
/* Inline so that `cc` sees the comparison and drops it where the
   program has already proven it (a loop guard `i < n`); the fault is
   cb_fault's, as it would be from inside the runtime. */
/* `round`, half away from zero, from `trunc` (exact: the dropped fraction
   is representable), not the C library's: MinGW's over msvcrt gives 1 for
   0.49999999999999994 (D-0255). */
static inline double cb_round(double x)
{
    double t = trunc(x);
    return fabs(x - t) >= 0.5 ? t + copysign(1.0, x) : t;
}
static inline float cb_roundf(float x)
{
    float t = truncf(x);
    return fabsf(x - t) >= 0.5f ? t + copysignf(1.0f, x) : t;
}
_Noreturn void cb_fault_index(uint64_t i, uint64_t n, uint32_t file, uint32_t line);   /* [Index-Out-Of-Bounds] with the index and the length (report 065) */
_Noreturn void cb_fault_range(uint64_t lo, uint64_t hi, uint64_t n, uint32_t file, uint32_t line);   /* [Index-Out-Of-Bounds] of a range, with the range and the length (report 065) */
_Noreturn void cb_fault_arith(const char *op, const char *ty, uint32_t is_signed, uint32_t bits, uint64_t a_hi, uint64_t a_lo, uint64_t b_hi, uint64_t b_lo, uint32_t file, uint32_t line);   /* [Arith-Checked-Overflow] with the operands and the type (report 065) */
_Noreturn void cb_fault_arith_c(const char *ty, uint32_t is_signed, uint32_t bits, uint64_t r_hi, uint64_t r_lo, uint64_t c_hi, uint64_t c_lo, uint32_t c_second, uint32_t file, uint32_t line);   /* [Arith-Checked-Overflow] of `*` by an odd constant, the other operand from the wrapped product */
_Noreturn void cb_fault_arith_r(const char *op, const char *ty, uint32_t is_signed, uint32_t bits, uint64_t r_hi, uint64_t r_lo, uint64_t b_hi, uint64_t b_lo, uint32_t file, uint32_t line);   /* [Arith-Checked-Overflow] from the wrapped result (+, -) or the double-width product (*) and the second operand */
_Noreturn void cb_fault_op(const char *id, const char *op, const char *ty, uint32_t is_signed, uint32_t bits, uint64_t a_hi, uint64_t a_lo, uint64_t b_hi, uint64_t b_lo, uint32_t file, uint32_t line);   /* [Arith-Checked-Overflow] of `-a` (op "neg"), [Div-Overflow], [Div-By-Zero] and [Shift-Amount-Invalid] with the values and the type (report 065) */
_Noreturn void cb_fault_narrow(const char *from, const char *to, uint32_t is_signed, uint64_t v_hi, uint64_t v_lo, uint32_t to_signed, uint32_t to_bits, uint32_t file, uint32_t line);   /* [Narrow-Overflow] with the value and the type (report 065) */
_Noreturn void cb_fault_to_int(const char *to, double v, uint32_t to_signed, uint32_t to_bits, uint32_t file, uint32_t line);   /* [Narrow-Overflow] of a float with its value (report 065) */
static inline void cb_index_check(uint64_t i, uint64_t n, uint32_t file, uint32_t line)
{
    if (__builtin_expect(i >= n, 0)) cb_fault_index(i, n, file, line);
}

/* frames and statement scopes (spec/14 §1, §1a) */
void cb_frame_push(void);   /* [Block-Enter], [Call]: pushes a frame (state.frame-stack); its pop ends what it owns */
void cb_frame_push_fn(void);   /* D-0292: [Call]: a decided body's own frame, whose references are light */
void cb_frame_push_rec(void);   /* D-0292: [Call]: the frame of a body the static pass left a conflict in (or with a point check): every reference formed or arriving in it is recorded */
void cb_frame_pop(void);   /* [Block-Exit]: ends the frame's owned objects last bound first, [Destroy] for a resource (its destructor, [Run-Destructor], [Destroy-Composite]), [Object-End] for the rest; drops the frame's holds */
void cb_frame_push_at(uint32_t file, uint32_t line);   /* [Block-Enter] with the block's location, for a destruction fault */
void cb_stmt_push(void);   /* [Stmt-Enter]: a statement scope for this statement's temporaries and unheld paths */
void cb_stmt_push_at(uint32_t file, uint32_t line);   /* [Stmt-Enter] with the statement's location */
void cb_stmt_pop(void);   /* [Stmt-Exit]: ends the scope's temporaries ([Destroy]/[Object-End]) and its unheld paths; the result was re-stamped out by cb_result */

/* objects (state.objects, state.holder, state.init, obligations) */
uint64_t cb_new(void *addr, uint32_t ty, uint32_t file, uint32_t line);         /* a temporary of this statement — [Object-Establish-Plain]/[Object-Establish-Resource] over `addr` (storage the C provides, not the runtime's) with init valid, a temporary of the current statement; assumes `addr` holds a value of `ty` */
uint64_t cb_new_uninit(void *addr, uint32_t ty, uint32_t file, uint32_t line);  /* [Let-Uninit] — [Let-Uninit]: [Object-Establish-*] with init uninitialized; assumes a whole-object [Write] before any read (definite assignment) */
uint64_t cb_bind(uint64_t obj);                     /* adopt into the current frame; the root token — [Binding-Form] and [Store-Binding-Temp]: the current frame adopts the temporary (state.holder); the root path's token is returned for the binding's accesses */
void     cb_move_to(uint64_t obj, void *addr);      /* the same object, now at this address — internal: the same object, its cells now at `addr` (the C moved the bytes; the record follows). Assumes no path's target was derived from the old address */
uint64_t cb_temp_path(uint64_t obj);                /* an owner-like path to a temporary (calling a closure temporary) — [Temp-Root]: an owner-like root path to a temporary (a closure temporary called) */
uint64_t cb_take(uint64_t root, uint32_t file, uint32_t line);   /* [Authority-Transfer] out of a binding — [Store-Binding-Place-Transfer]/[Authority-Transfer] out of a binding: solitary and authority checked; the root path ends, the object is in flight */
void     cb_absorb(uint64_t obj);                   /* [Relocate-In]: now part of a container — [Relocate-In]: the temporary's contents are now a sub-resource of a container; its record ends without destruction, its obligations move */
void     cb_absorb_refs(uint64_t obj);              /* the same for plain data holding references, moved in first: its slots stay — [Relocate-In] for plain data holding references, moved in first: its slots' holds stay */
void     cb_result(uint64_t obj);                   /* a statement's result: re-stamped outward — [Stmt-Exit]'s re-stamp: the statement's result object belongs to the parent scope */
void     cb_destroy(uint64_t root, uint32_t file, uint32_t line);   /* drop(x) — [Destroy] through the binding's root path: temporally valid, solitary, authority held; [Run-Destructor], [Destroy-Composite], [Object-End] */
void     cb_destroy_via(uint64_t tok, const void *addr, uint32_t ty, uint32_t file, uint32_t line); /* drop(*r): through a reference — [Destroy] through a reference (drop(*r)): the same premises on the referent */
void     cb_consume(uint64_t obj, uint32_t file, uint32_t line);    /* destroy a temporary now — [Destroy] of a temporary now, as [Stmt-Exit] would at the statement's end */
void     cb_end_moved_out(uint64_t obj);            /* end a temporary whose contents relocated out — [Relocate-Out]'s source after a destructuring: the container ends ([Object-End]) without destroying the parts that moved */

/* access paths (state.access-paths; spec/08, spec/10, spec/16) */
uint64_t cb_borrow(uint64_t base, const cb_proj *p, size_t n, uint32_t mode, uint32_t file, uint32_t line);   /* [Borrow] from `base` through the projections `p` ([Field-Access], [Index-Checked] steps): temporally valid, mode no stronger than the source, ¬clash, [Thread-Affine]; mints the path, held by this statement until stored */
uint64_t cb_borrow_range(uint64_t base, const void *cont, uint32_t cty, const cb_proj *p, size_t n, uint64_t lo, uint64_t hi, uint32_t mode, uint32_t file, uint32_t line);   /* a slice's range (D-0070) — [Slice-Form]: [Borrow] whose last step is the range lo..hi (D-0070) */
void     cb_read(uint64_t base, const cb_proj *p, size_t n, uint32_t file, uint32_t line);   /* [Read]'s premises on the place: temporally valid, ¬clash(shared), [Thread-Affine]; the C reads the value itself */
void     cb_write(uint64_t base, const cb_proj *p, size_t n, uint32_t target_resource, uint32_t file, uint32_t line);   /* [Write]'s premises: temporally valid, mode exclusive, ¬clash(exclusive), ¬live-resource-at when `target_resource`; the C stores the value itself */
void     cb_point_check(const uint64_t *args, size_t nargs, uint64_t base, const cb_proj *p, size_t n, uint32_t exclusive, const uint8_t *msg, uint64_t msg_len, uint32_t file, uint32_t line);   /* D-0283: a call's point check: the access the callee's summary declares through `base`, checked at the call — [Read]'s ¬clash(shared), or [Write]'s ¬clash(exclusive) when `exclusive` — the call's argument paths `args` counted as held */
void     cb_write_quiet(uint64_t base, const cb_proj *p, size_t n, void *addr, uint32_t ty, uint32_t file, uint32_t line); /* D-0194: a quiet place's old value destroyed by the write — [Write-Quiet-Replace] (D-0194): the old quiet value at `addr` is destroyed ([Destroy]) and the place written */
uint32_t cb_owns(const void *addr, uint32_t ty);   /* D-0049: the value there owns a resource now — `owns(τ, v)` of [Write]'s live-resource-at (D-0049): whether the value at `addr` owns a resource now */

/* reference data (plan D5) */
void     cb_store_ref(void *slot, uint64_t tok);   /* [Write] of a reference value: the slot's holder gains the path (held-by), keyed by the slot's address */
void     cb_hold_ref(void *slot, uint64_t tok, const void *addr, uint32_t ty, uint32_t mode, uint32_t file, uint32_t line);   /* D-0292: [Write] of a reference value with its place: a light reference becomes a holder (a path on its object, held by the slot) — [Write] of a reference value whose place cobc knows (D-0292): a light reference stored into data becomes a holder, a recorded one is stored as cb_store_ref stores it */
uint64_t cb_rec_ref(uint64_t tok, const void *addr, uint32_t ty, uint32_t mode, uint32_t kind, uint32_t file, uint32_t line);   /* D-0292: a reference arriving in a recording frame, recorded (kind 1: held by the frame, a parameter; 0: stamped into the statement, a result) — [Borrow]'s record for a light reference arriving in a body whose references the run records (D-0292): a path with the projection of its place; a recorded one is returned as it is */
uint64_t cb_load_ref(const void *slot);   /* [Read] of a reference value: the token the slot holds */
void     cb_valid(uint64_t tok, uint32_t file, uint32_t line);   /* [Swap-Places]: temporally valid, no conflict check */
void     cb_copy_datum(void *dst, const void *src, uint32_t ty);   /* [Read] then [Write] of a value holding references: the bytes and each slot's hold are copied */
void     cb_lend(void *addr, uint64_t size, uint32_t file, uint32_t line);   /* D-0213 — [Thread-Lend]: every exclusive path in the value at `addr` is lent (transit) to the thread that receives it */
void     cb_lend_kept(void);                                                /* D-0356 — [Thread-Lend] for the exclusive references a value given to a thread keeps in storage it owns */
void     cb_lend_fn(void *h, uint32_t file, uint32_t line);                 /* D-0213 — [Thread-Lend] for a closure's captures */
void     cb_spawn_lends(void);                                              /* D-0356 (decision 132) — [Terminate-Exit]: the thread spawned next is given references */
void     cb_obj_lent(uint64_t obj);                                         /* D-0356 (decision 132) — [Terminate-Exit]: the object may be lent to a thread */

/* text and hashing helpers */
/* The first position of the `nn` bytes at `n` in the `hn` bytes at `h`,
   or UINT64_MAX (`StringView::find`'s answer natively; an empty needle
   is found at 0). Pure. */
static inline uint64_t cb_find_bytes(const uint8_t *h, uint64_t hn, const uint8_t *n, uint64_t nn)
{
    if (nn == 0) return 0;
    if (nn > hn) return UINT64_MAX;
    const uint8_t *p = h, *last = h + (hn - nn);
    while (p <= last) {
        p = (const uint8_t *)memchr(p, n[0], (size_t)(last - p) + 1);
        if (!p) return UINT64_MAX;
        if (memcmp(p, n, (size_t)nn) == 0) return (uint64_t)(p - h);
        p++;
    }
    return UINT64_MAX;
}
/* `StringView::boundary`: `i` at either end, or on a byte that does not
   continue a UTF-8 sequence. Pure. */
static inline int cb_char_boundary(const uint8_t *d, uint64_t n, uint64_t i)
{
    return i == 0 || i == n || (d[i] & 0xC0u) != 0x80u;
}

/* raw storage (spec/20 §2, spec/21 §0): reclaimed objects live at raw
   addresses, owned by no frame; `reclaim` attaches or re-attaches one */
uint64_t cb_reclaim(void *addr, uint32_t ty);                    /* [Reclaim]: the object's root token */
uint64_t cb_elem_borrow(void *addr, uint32_t ty, uint32_t mode);   /* [Reclaim] of the element's cells and [Borrow] of it (Vec::index_*): a path over raw storage */
uint64_t cb_elem_borrow_here(void *addr, uint32_t ty, uint32_t mode);  /* the same, recorded in the current scope (a `…_pre` body) — [Reclaim] and [Borrow] of an element, the path recorded in the current scope (a `…_pre` body) */
void cb_deallocate_plain(uint8_t *addr, uint64_t size);   /* cells that never held a reference — [Deallocate] of cells that never held a reference: no [Release] of reference holders is needed */
void cb_elem_access_slow(void *addr, uint32_t ty, uint32_t mode, uint32_t write, uint32_t file, uint32_t line);   /* [Read]/[Write] premises on an element over raw cells where an object lies (otherwise no object, no path, no check) */
extern uintptr_t cb_reclaimed_entries;   /* entries over raw cells (an AtomicUsize); 0: no object over any element — internal: the count of reclaimed objects, the fast path's gate (0: no element has an object) */
/* D-0309: CB_QUIET_CELLS is defined before this header when no call in the
   program can put an object over raw cells or let a C thread in: no object
   lies over raw cells for the whole run (a spawned thread puts none there),
   and the count is not read. */
#ifdef CB_QUIET_CELLS
#define cb_reclaimed_any() 0
#else
#define cb_reclaimed_any() __builtin_expect(__atomic_load_n(&cb_reclaimed_entries, __ATOMIC_RELAXED) != 0, 0)
#endif
extern uint64_t  cb_live_threads;        /* threads running, the main one included (an AtomicU64); 1: this thread is alone (D-0209) — internal: the running threads, the gate of [Thread-Affine] checks (1: alone) */
extern uint8_t   cb_threaded;            /* 1 once a thread has been spawned (an AtomicU8); the generated C notes a frame's objectless locals only then (D-0269) — internal: the gate of cb_notes_push */
extern uint8_t   cb_ret_notes;           /* 1 once a thread has been spawned, or from the start in a program with a destructor of its own (an AtomicU8); the generated C notes a value being returned only then — internal: the gate of cb_ret_push */
uint64_t cb_thread_here(void);   /* the calling thread's number (1: the main thread) — [Thread-Confined]: what `cb_thread_id` asks once a thread has run */
static inline uint64_t cb_thread_id(void) { return __builtin_expect(!__atomic_load_n(&cb_threaded, __ATOMIC_RELAXED), 1) ? 1 : cb_thread_here(); }   /* `std::thread_id` — [Thread-Confined]: the running thread's number, one load while the program has had one thread; `Rc` and `Weak` fault (diag.not-thread-safe) in a thread other than the one that made their box */
struct cb_note { void *p; const uint8_t *moved; uint32_t tid; uint8_t live; };   /* D-0269: an objectless local (D-0200) of a frame: its address, its moved flag (NULL for none), its type, whether bound now (3: bound, and may be lent to a thread, D-0356) — internal: an entry of the table cb_notes_push registers */
void cb_notes_push(struct cb_note *t, uint32_t n);   /* D-0269: a function that binds objectless locals enters while threads run: its table, for [Fault-Contain]'s unwind to end its live entries ([Destroy]/[Object-End], as cb_drop_local) where the C statements that end them never run */
void cb_notes_pop(void);   /* D-0269: that function returns: its table leaves — internal: the pair of cb_notes_push */
/* Update 219: the calling thread's vector of registered tables, as
   cb_notes_push last left it, popped at once. */
struct cb_notes_head { void *p; uint64_t n; uint64_t cap; };   /* internal: the first members of a thread's vector of registered tables */
extern __thread void *cb_notes_mine;   /* internal: the calling thread's vector of registered tables (a struct cb_notes_head), NULL until it registered one */
static inline void cb_notes_pop_at_once(void)   /* internal: cb_notes_pop at once */
{
    struct cb_notes_head *v = (struct cb_notes_head *)cb_notes_mine;
    if (__builtin_expect(v != 0 && v->n != 0, 1)) { v->n--; return; }
    (cb_notes_pop)();
}
#define cb_notes_pop() cb_notes_pop_at_once()
/* Report D03 (Update 220): a native body's buffer (a merge sort's, a line
   being read, a Vec being built), which no frame owns, registered while the
   body may fault or be cancelled: an unwind that leaves the body destroys
   its first `n` elements of type `tid` (none for CB_NOTYPE; `esz` bytes
   each) and frees it (`bytes` at `align`; none while `p` is NULL). The body
   keeps `p`, `bytes` and `n` up to date as it grows the buffer. */
struct cb_scratch { void (*abort)(void *); struct cb_note note; void *p; uint64_t bytes; uint64_t align; uint64_t n; uint64_t esz; uint32_t tid; };   /* internal: the runtime's own layout (rt_refs.h) */
void cb_scratch_push(struct cb_scratch *s, void *p, uint64_t bytes, uint64_t align, uint32_t tid, uint64_t esz);   /* report D03: the buffer registered — internal: a native body's scratch */
void cb_scratch_pop(struct cb_scratch *s);   /* report D03: the body is done with it (it frees nothing) — internal: the pair of cb_scratch_push */
/* Report D09 (Update 220): a value a function is returning, while its
   frame's exit destructors run (no frame or table holds it then): a fault
   there ends it in the unwind. Pushed only while threads run. */
struct cb_retnote { struct cb_note note; struct cb_retnote *next; uint64_t depth; uint8_t on; };   /* internal: the runtime's own layout (rt_refs.c) */
void cb_ret_push(struct cb_retnote *r, void *p, uint32_t tid);   /* report D09: the returning value registered — internal: a return's note */
void cb_ret_push_obj(struct cb_retnote *r, uint64_t obj);   /* D-0356 (decision 132): the same for a returning value that has an object — internal: a return's note */
void cb_ret_pop(struct cb_retnote *r);   /* report D09: the return completes (it ends nothing) — internal: the pair of cb_ret_push */
void cb_notes_drop(struct cb_note *t);   /* D-0315: a statement's temporary with a destructor of its own ends: its registration leaves, whatever was registered after it — internal: the pair of cb_notes_push for one entry */
void cb_join_plain(uint64_t tid, void *dst);   /* D-0315: [Join] of a result with no object (a decided program's whose end frees memory alone): cb_join, nothing stamped */
extern uint8_t cb_sched_flag;            /* 1 under a schedule (`--explore`, `--schedule-seed`); an AtomicU8 — internal: whether a schedule runs the threads ([Thread-Step] under --explore) */
static inline int cb_fn_quiet(const void *h) { return !__atomic_load_n(&cb_sched_flag, __ATOMIC_RELAXED) && (h == NULL || (__atomic_load_n(&((const cb_fnbox *)h)->flags, __ATOMIC_RELAXED) & CB_FN_ITEM) != 0); }   /* D-0355 (finding 095-1): an empty fn slot, or a fn item: nothing to end or copy (not under a schedule, whose points the runtime's entries are) — internal: the test of a decided program's own glue for values holding fn values */
void cb_atomic_point(void);              /* D-0249: an atomic operation, a point where a schedule may pass the turn — [Thread-Step] under a schedule: a point where the turn may pass */
void cb_atomic_after(uint32_t what);     /* D-0355 (finding 048-1): [Thread-Step] under a schedule, after an atomic operation: 1 it wrote, 2 a compare_exchange failed (a spin: the turn passes until some thread writes) */
uint64_t cb_atomic_wait(uint64_t op, const void *addr, uint64_t seen); /* D-0253: an atomic's wake count: read, wait, notify — [Atomic-Wake-Read] (op 0), [Atomic-Wait] (1), [Atomic-Notify] (2, 3) on the atomic at `addr` */
void cb_spin_hint(void);                 /* D-0253: the processor's pause — [Spin-Hint] */
extern uint32_t cb_reclaimed_pages[4096];   /* the same by page, `(a >> 12) & 4095` (AtomicU32s) — internal: cb_reclaimed_entries by page, the gate of cb_reclaimed_near */
/* Whether an entry may lie over the `size` bytes at `addr`: an element of
   at most a page lies on at most two, and a larger one is always asked. */
static inline int cb_reclaimed_near(const void *addr, uint64_t size)   /* internal: whether a reclaimed object may lie over the cells */
{
    uintptr_t a = (uintptr_t)addr;
    if (size > 4096u) return 1;
    if (size == 0) size = 1;
    return __atomic_load_n(&cb_reclaimed_pages[(a >> 12) & 4095u], __ATOMIC_RELAXED) != 0
        || __atomic_load_n(&cb_reclaimed_pages[((a + size - 1) >> 12) & 4095u], __ATOMIC_RELAXED) != 0;
}
uint8_t  cb_cells_held(void *addr, uint64_t n);   /* CHG-0427: whether any entry lies over the n cells, live or not — internal: a decided program's drop glue frees a buffer at once where none does */
/* CHG-0427: whether a buffer of `n` bytes at `addr` must be ended by the
   runtime's general path: an object lies over its cells. The page buckets
   first, then the runtime's exact answer. */
static inline int cb_cells_busy(const void *addr, uint64_t n)   /* internal: whether an object lies over the buffer's cells (cb_cells_held behind the page buckets) */
{
    return (cb_reclaimed_any() && cb_reclaimed_near(addr, n) && cb_cells_held((void *)addr, n));
}
/* *Vec::index_*(...) or a Box's contents read or written at once, `size`
   the element's: checked only where an object lies over the element,
   and none does while the runtime holds no entry on its pages. */
static inline void cb_elem_access(void *addr, uint64_t size, uint32_t ty, uint32_t mode, uint32_t write, uint32_t file, uint32_t line)   /* [Read]/[Write] on an element: checked (cb_elem_access_slow) only where an object may lie over it; otherwise no object exists there and no rule applies */
{
    if (cb_reclaimed_any() && cb_reclaimed_near(addr, size)) cb_elem_access_slow(addr, ty, mode, write, file, line);
}
void cb_elem_step_slow(void *addr, uint32_t ty, uint32_t mode, const cb_proj *p, size_t n, uint32_t amode, uint32_t file, uint32_t line);   /* [Borrow]'s premises for a place of an element over raw cells where an object lies, the element's own borrow ended at once (otherwise no object, no path, no check) */
/* An element that is a step of a place read or written at once (`m[i]` of
   `m[i][j]`), `size` the element's: the next level's access to the place
   `p` of it is checked only where an object lies over the element. */
static inline void cb_elem_step(void *addr, uint64_t size, uint32_t ty, uint32_t mode, const cb_proj *p, size_t n, uint32_t amode, uint32_t file, uint32_t line)   /* [Borrow]'s premises for a place of an element that is a step: checked (cb_elem_step_slow) only where an object may lie over it; otherwise no object exists there and no rule applies */
{
#ifndef CB_PATHLESS
    if (cb_reclaimed_any() && cb_reclaimed_near(addr, size)) cb_elem_step_slow(addr, ty, mode, p, n, amode, file, line);
#else
    (void)addr; (void)size; (void)ty; (void)mode; (void)p; (void)n; (void)amode; (void)file; (void)line;
#endif
}
void cb_drop_local(void *addr, uint32_t ty);   /* [Destroy]/[Object-End] of an objectless local's value (D-0200): the value is destroyed as its binding's end would */
/* A block of 1 to 1024 bytes at an alignment `malloc` gives is one of 64
   classes 16 bytes apart, by its size, which [Deallocate] is given again:
   `cb_bins[(size + 15) >> 4]` is the lone thread's list of free blocks of
   that class, popped and pushed here, in line, while `cb_alloc_gate` is 0
   (no thread was ever started, the replay trace does not record
   allocations, no over-aligned block was made, no sanitizer is on). */
extern void *cb_bins[65];   /* internal: the lone thread's free blocks, a list for each class of small block */
extern uint8_t cb_alloc_gate;   /* internal: 0 while the generated C may pop and push cb_bins in line */
/* A program whose C is compiled under a sanitizer says so before `main`:
   every block is then `malloc`'s (the gate's bit 8), in line and in the
   runtime, so that the sanitizer sees each block of the program. */
#if defined(__SANITIZE_ADDRESS__) || defined(__SANITIZE_THREAD__)
#define CB_SANITIZED 1
#elif defined(__has_feature)
#if __has_feature(address_sanitizer) || __has_feature(thread_sanitizer) || __has_feature(memory_sanitizer)
#define CB_SANITIZED 1
#endif
#endif
#ifdef CB_SANITIZED
__attribute__((constructor)) static void cb_blocks_from_malloc(void) { __atomic_or_fetch(&cb_alloc_gate, 8u, __ATOMIC_RELAXED); }
/* Read as the runtime writes it, so that a thread sanitizer sees no race. */
#define cb_gate() __atomic_load_n(&cb_alloc_gate, __ATOMIC_RELAXED)
#else
#define cb_gate() cb_alloc_gate
#endif
void cb_free_block(void *addr, uint64_t size);   /* internal: a block [Allocate] returned, of `size` bytes, handed back; its cells are released already */
/* Update 219: while threads alone keep the in-line lists off (the gate is
   4: no trace, no over-aligned block, no sanitizer), each thread pops and
   pushes its own lists, in the runtime's heap it allocates from, reached
   through one thread-local pointer; out of line (one copy in the program),
   so that a program with one thread runs the code it ran before. */
/* A program whose threads start with it (entry points, a library: the C
   says CB_THREADS_AT_START before this header) has no lone thread: its
   in-line paths are these, from the start. A program that spawns
   (CB_SPAWNS) has both in line, the lone thread's first. */
struct cb_heap_head { void **bin; uint32_t cnt[65]; };   /* internal: the first members of a thread's heap of small blocks: its lists and the blocks freed into each since it last went to the central lists */
extern __thread void *cb_heap_mine;   /* internal: the calling thread's heap (a struct cb_heap_head), NULL until it has one */
void cb_heap_spill(uint32_t c);   /* internal: the calling thread's list of class c past its limit goes to the central lists */
void *cb_allocate(uint64_t size, uint64_t align);   /* 0 on failure — [Allocate]: 0 on failure (Err) */
static __attribute__((noinline, unused)) void *cb_allocate_mt(uint64_t size, uint64_t align)   /* internal: [Allocate] of a small block from the calling thread's own list while threads run, else cb_allocate */
{
    struct cb_heap_head *h = (struct cb_heap_head *)cb_heap_mine;
    if (size - 1 < 1024u && align <= 2 * sizeof(void *) && cb_gate() == 4u && h)
    {
        uint32_t c = (uint32_t)((size + 15) >> 4);
        void *p = h->bin[c];
        if (p)
        {
            h->bin[c] = *(void **)p;
            return p;
        }
    }
    return (cb_allocate)(size, align);
}
/* The block of `size` bytes on the calling thread's own list while threads
   run, its cells released already; 0 when it cannot be (the runtime's path
   then). */
static inline __attribute__((always_inline)) int cb_free_mine(void *addr, uint64_t size)   /* internal: [Deallocate]'s last step on the calling thread's own list */
{
    struct cb_heap_head *h = (struct cb_heap_head *)cb_heap_mine;
    if (!(size - 1 < 1024u && cb_gate() == 4u && h)) return 0;
    uint32_t c = (uint32_t)((size + 15) >> 4);
    *(void **)addr = h->bin[c];
    h->bin[c] = addr;
    uint32_t n = ++h->cnt[c];
    if (__builtin_expect(n > 8u && n * c > 2048u, 0)) cb_heap_spill(c);
    return 1;
}
static __attribute__((noinline, unused)) void cb_free_block_mt(void *addr, uint64_t size)   /* internal: cb_free_block, on the calling thread's own list while threads run */
{
    if (!cb_free_mine(addr, size)) cb_free_block(addr, size);
}
/* The same at once for a small block: it goes on its class's list. */
static inline void cb_block_free(void *addr, uint64_t size)   /* [Deallocate]'s last step, the cells released already: the block handed back */
{
#ifdef CB_THREADS_AT_START
    if (__builtin_expect(cb_free_mine(addr, size), 1)) return;
    cb_free_block(addr, size);
#else
    if (__builtin_expect(size - 1 < 1024u && !cb_gate(), 1))
    {
        void **b = &cb_bins[(size + 15) >> 4];
        *(void **)addr = *b;
        *b = addr;
        return;
    }
#ifdef CB_SPAWNS
    if (__builtin_expect(cb_free_mine(addr, size), 1)) return;
    cb_free_block(addr, size);
#else
    cb_free_block_mt(addr, size);
#endif
#endif
}
/* D-0200: an objectless `String` or `Vec` of plain elements at `self` ends:
   its buffer (`bytes` bytes at `buf`, never holding a reference, never
   over-aligned) freed at once while the runtime holds no entry on its
   pages; otherwise `cb_drop_local`'s general path. */
/* The general path gets a copy of the String's or Vec's header (both are
   {ptr, len, cap}, and no object or path lies over an objectless local):
   the local's own address then never leaves the frame, and the C compiler
   keeps its length in a register across the stores to its elements. */
static inline void cb_drop_plain_buf(void *self, uint32_t ty, void *buf, uint64_t bytes)   /* [Deallocate] of an objectless String's or Vec's buffer at once when no object lies over it, else cb_drop_local */
{
    if (bytes == 0) return;
    if (cb_cells_busy(buf, bytes)) { struct { void *ptr; uint64_t len; uint64_t cap; } c; __builtin_memcpy(&c, self, sizeof c); cb_drop_local(&c, ty); return; }
    cb_block_free(buf, bytes);
}
/* An element of a direct slice: checked only where the slice's entry
   test (`cb_live_in`) found an object over one of its elements. */
static inline void cb_elem_access_if(uint8_t live, void *addr, uint32_t ty, uint32_t mode, uint32_t write, uint32_t file, uint32_t line)   /* [Read]/[Write] on an element of a direct slice: checked where cb_live_in found an object */
{
    if (__builtin_expect(live != 0, 0)) cb_elem_access_slow(addr, ty, mode, write, file, line);
}
void     cb_borrow_range_unminted(uint64_t base, const void *cont, uint32_t cty, const cb_proj *p, size_t n, uint64_t lo, uint64_t hi, uint32_t mode, uint32_t file, uint32_t line); /* `&e[lo..hi]` for a pure direct slice: the checks alone — [Slice-Form]'s premises without minting a path: a direct parameter's slice (D-0209) */
void     cb_borrow_unminted(uint64_t base, const cb_proj *p, size_t n, uint32_t mode, uint32_t file, uint32_t line); /* `&p` to a pure direct parameter: the check alone — [Borrow]'s premises without minting: `&p` to a pure direct parameter (D-0191) */
void     cb_borrow_check(uint64_t base, const cb_proj *p, size_t n, uint32_t mode, uint32_t file, uint32_t line); /* `&v` straight into Vec::index_*: checks only */  /* Vec::index_*: [Reclaim] + [Borrow] + send (spec/21 §0) — [Borrow]'s premises without minting: `&v` straight into Vec::index_* */
void     cb_vec_drop_plain(void *addr, uint64_t len, uint64_t size);   /* Vec::drop element loop, plain T (spec/21 §0) — [Object-End] of every element object over the buffer, as Vec::drop's loop does for plain elements; [Deallocate] follows */
void     cb_raw_move_in(uint64_t obj, void *addr);               /* `*p = v`, v a resource: [Rawptr-Move-In] */
uint8_t  cb_live_at(void *addr);   /* internal: whether a live object lies at `addr` (a native body's gate) */
#ifdef CB_QUIET_CELLS
#define cb_live_at(a) ((void)(a), (uint8_t)0)   /* no entry lies over any cells for the whole run */
#endif
uint8_t  cb_live_in(void *addr, uint64_t n);                     /* a live object over any of n cells: a native body takes its general path — internal: whether a live object lies over any of the n cells */
uint8_t  cb_frozen_ok(uint64_t tok, const void *vec, size_t esz);/* CHG-0237: a frozen parameter's body may run — [Read]'s premises for a frozen parameter's whole body (D-0205, CHG-0237): valid, initialized, not lock-derived, no exclusive path over it */
uint8_t  cb_live_in2(void *a, void *b, uint64_t n);             /* cb_live_in of two runs of n cells — internal: cb_live_in of two runs */
/* CHG-0433: cb_live_in and cb_live_in2 behind the page buckets, as
   cb_cells_busy asks cb_cells_held: a live object over the cells has an
   entry over them, counted on the bucket of every page they share. A
   native body's entry test then costs two loads where no object lies over
   raw cells near its slice (Dijkstra's input split into words: 7% of its
   instructions in the runtime's call). */
static inline uint8_t cb_live_in_q(void *addr, uint64_t n)   /* internal: cb_live_in behind the page buckets */
{
    return (uint8_t)(n != 0 && cb_reclaimed_any() && cb_reclaimed_near(addr, n) && (cb_live_in)(addr, n));
}
static inline uint8_t cb_live_in2_q(void *a, void *b, uint64_t n)   /* internal: cb_live_in2 behind the page buckets */
{
    return (uint8_t)(n != 0 && cb_reclaimed_any() && (cb_reclaimed_near(a, n) || cb_reclaimed_near(b, n)) && (cb_live_in2)(a, b, n));
}
#define cb_live_in(a, n) cb_live_in_q((a), (n))
#define cb_live_in2(a, b, n) cb_live_in2_q((a), (b), (n))
uint64_t cb_elem_borrow_datum(void *addr, uint32_t ty, uint32_t mode); /* Some(&elem) returned as reference data — [Reclaim] and [Borrow] of an element returned as reference data (Some(&elem)) */
uint64_t cb_peek_datum_tok(size_t k, size_t n);               /* dual-body dispatch: the k-th of n data's token, left in flight — internal: dual-body dispatch (D-0188): the k-th in-flight datum's token */
uint8_t  cb_paths_disjoint(size_t n, const uint64_t *toks, const uint8_t *excl); /* dual-body dispatch: valid and pairwise disjoint — internal: dual-body dispatch: the arguments' paths valid and pairwise disjoint, so the direct body may run */
uint8_t  cb_paths_arrive(size_t n, const uint64_t *toks, const uint8_t *excl); /* D-0219: and each clash-free as it arrives — [Borrow]'s ¬clash for each argument as it arrives (D-0219), beside cb_paths_disjoint */
uint8_t  cb_ref_stands(uint64_t tok);        /* internal: a recorded reference whose referent no other running thread may end with no clash (spec/08 §4 H5, D-0356) */
uint8_t  cb_direct_ok(size_t n, const uint64_t *toks);        /* D-0209: direct parameters' paths valid, over fresh storage — [Read]/[Write] premises for direct parameters' paths (D-0209): valid, over fresh storage */
void     cb_send_tok_datum(uint64_t tok);                       /* a path formed in a native body, sent as one-reference data — internal: a path a native body formed, sent as one-reference data */
void     cb_send_datum_none(void);                               /* None returned as reference data — internal: None returned as reference data */
void     cb_frame_hold(uint64_t tok);                            /* a reference local with no object: the frame holds its path — a reference local without an object: the frame holds its path (an occurrence) until [Block-Exit] or [Ref-Binding-Last-Use] (D-0111) */
void     cb_frame_unhold(uint64_t tok);                          /* … until it ends early (D-0111) */                                 /* a live object over these cells? (native drops) — [Ref-Binding-Last-Use] (D-0111): the frame's hold ends early */
void     cb_own_stale(uint64_t tok, uint32_t file, uint32_t line);   /* Update 220: the next exclusive access at file:line to the object of tok makes the shared views held of it stale where it would conflict with them — [Write]'s ¬clash at that access (spec/14 §6, Replaced before read): views a holder keeps of its own fields, not read again before they are replaced, are no conflict; a stale view read is diag.stale-binding */
void     cb_raw_move_out(void *addr, void *dst, uint32_t ty);    /* `*p` read of a resource into dst: [Rawptr-Move-Out] */
void     cb_release(void *addr, uint64_t n);                     /* [Release]: end reclaimed objects starting in the range */
void     cb_release_plain(uint8_t *addr, uint64_t n);             /* cb_release for cells that never hold a reference — [Release] for cells that never hold a reference */
#ifdef CB_QUIET_CELLS
#define cb_release_plain(a, n) ((void)(a), (void)(n))   /* no reclaimed object lies over any cells for the whole run */
#endif
uint8_t *cb_reallocate_plain(uint8_t *addr, uint64_t old, uint64_t new_size, uint64_t align); /* Vec growth of plain elements — Vec::grow of plain elements: [Allocate], [Copy-Raw], [Deallocate] of the old cells */
extern uint8_t cb_alloc_traced;   /* internal: 1 while the replay trace (COBALTC_REPLAY_TRACE) records each allocation */
/* [Allocate] of a small block: the first of its class's free blocks, at once;
   `cb_allocate` when there is none, and for every other block. */
static inline void *cb_allocate_at_once(uint64_t size, uint64_t align)
{
#ifdef CB_THREADS_AT_START
    struct cb_heap_head *h = (struct cb_heap_head *)cb_heap_mine;
    if (__builtin_expect(size - 1 < 1024u && align <= 2 * sizeof(void *) && cb_gate() == 4u && h != 0, 1))
    {
        void **b = &h->bin[(size + 15) >> 4];
        void *p = *b;
        if (__builtin_expect(p != 0, 1)) { *b = *(void **)p; return p; }
    }
    return (cb_allocate)(size, align);
#else
    if (__builtin_expect(size - 1 < 1024u && align <= 2 * sizeof(void *) && !cb_gate(), 1))
    {
        void **b = &cb_bins[(size + 15) >> 4];
        void *p = *b;
        if (__builtin_expect(p != 0, 1)) { *b = *(void **)p; return p; }
    }
#ifdef CB_SPAWNS
    /* Update 219: a program that spawns takes the thread's own list in line
       too (cb_allocate_mt's body). */
    struct cb_heap_head *h = (struct cb_heap_head *)cb_heap_mine;
    if (__builtin_expect(size - 1 < 1024u && align <= 2 * sizeof(void *) && cb_gate() == 4u && h != 0, 1))
    {
        void **b = &h->bin[(size + 15) >> 4];
        void *p = *b;
        if (__builtin_expect(p != 0, 1)) { *b = *(void **)p; return p; }
    }
    return (cb_allocate)(size, align);
#else
    return (cb_allocate_mt)(size, align);
#endif
#endif
}
#define cb_allocate(size, align) cb_allocate_at_once((size), (align))
/* D-0315: where no object lies over raw cells and no thread was ever started,
   growing a block of plain cells is `realloc`, or nothing at all when the two
   sizes are of one class (cb_reallocate_plain's own fast paths, taken inline). */
static inline uint8_t *cb_reallocate_plain_fast(uint8_t *a, uint64_t o, uint64_t n, uint64_t al)   /* D-0315: cb_reallocate_plain's fast path inline — Vec::grow of plain elements: [Allocate], [Copy-Raw], [Deallocate] of the old cells */
{
    if (o == 0) return (uint8_t *)cb_allocate_at_once(n, al);
    if (n != 0 && al <= (sizeof(void *) == 8 ? 16u : 8u) && !cb_reclaimed_any() && !__atomic_load_n(&cb_threaded, __ATOMIC_RELAXED))
    {
        if (o > 1024u && n > 1024u) return (uint8_t *)realloc(a, (size_t)n);
        if (o <= 1024u && n <= 1024u && !cb_gate())
        {
            if (((o + 15) >> 4) == ((n + 15) >> 4)) return a;
            /* Another class: the first of its free blocks, the bytes copied,
               the old block on its own class's list. */
            void **nb = &cb_bins[(n + 15) >> 4];
            uint8_t *p = (uint8_t *)*nb;
            if (__builtin_expect(p != 0, 1))
            {
                *nb = *(void **)p;
                __builtin_memcpy(p, a, (size_t)(o < n ? o : n));
                void **ob = &cb_bins[(o + 15) >> 4];
                *(void **)a = *ob;
                *ob = a;
                return p;
            }
        }
    }
    return (cb_reallocate_plain)(a, o, n, al);
}
#define cb_reallocate_plain(a, o, n, al) cb_reallocate_plain_fast((a), (o), (n), (al))
static __attribute__((noinline, unused)) void cb_deallocate_plain_mt(uint8_t *addr, uint64_t size)   /* internal: cb_deallocate_plain, on the calling thread's own list while threads run where no object lies over raw cells */
{
    if (!cb_reclaimed_any() && cb_free_mine(addr, size)) return;
    (cb_deallocate_plain)(addr, size);
}
/* [Deallocate] of a small block of cells that never held a reference, where no
   object lies over raw cells: the block goes on its class's list, at once. */
static inline void cb_deallocate_plain_at_once(uint8_t *addr, uint64_t size)
{
#ifdef CB_THREADS_AT_START
    if (__builtin_expect(!cb_reclaimed_any() && cb_free_mine(addr, size), 1)) return;
    (cb_deallocate_plain)(addr, size);
#else
    if (__builtin_expect(size - 1 < 1024u && !cb_gate() && !cb_reclaimed_any(), 1))
    {
        void **b = &cb_bins[(size + 15) >> 4];
        *(void **)addr = *b;
        *b = addr;
        return;
    }
#ifdef CB_SPAWNS
    if (__builtin_expect(!cb_reclaimed_any() && cb_free_mine(addr, size), 1)) return;
    (cb_deallocate_plain)(addr, size);
#else
    cb_deallocate_plain_mt(addr, size);
#endif
#endif
}
#define cb_deallocate_plain(addr, size) cb_deallocate_plain_at_once((addr), (size))
void     cb_deallocate(void *addr, uint64_t size, uint64_t align);   /* [Deallocate]: [Release] of the objects over the cells, then the cells leave storage */
void     cb_copy_raw(void *dst, const void *src, uint64_t n);   /* [Copy-Raw] */
extern uint8_t cb_slots_used;   /* internal: 1 once a reference was stored into data, for the rest of the run; 0: no cell holds a reference */
#ifdef CB_SANITIZED
#define cb_slots() __atomic_load_n(&cb_slots_used, __ATOMIC_RELAXED)
#else
#define cb_slots() cb_slots_used
#endif
static __attribute__((noinline, unused)) void cb_deallocate_mt(void *addr, uint64_t size, uint64_t align)   /* internal: cb_deallocate, on the calling thread's own list while threads run where no cell holds a reference and no object lies over raw cells */
{
    if (!cb_slots() && !cb_reclaimed_any() && cb_free_mine(addr, size)) return;
    (cb_deallocate)(addr, size, align);
}
/* [Deallocate] of a small block where no object lies over raw cells and no
   cell holds a reference: nothing to release, the block goes on its class's
   list at once. */
static inline void cb_deallocate_at_once(void *addr, uint64_t size, uint64_t align)
{
#ifdef CB_THREADS_AT_START
    if (__builtin_expect(!cb_slots() && !cb_reclaimed_any() && cb_free_mine(addr, size), 1)) return;
    (cb_deallocate)(addr, size, align);
#else
    if (__builtin_expect(size - 1 < 1024u && !cb_gate() && !cb_slots() && !cb_reclaimed_any(), 1))
    {
        void **b = &cb_bins[(size + 15) >> 4];
        *(void **)addr = *b;
        *b = addr;
        return;
    }
#ifdef CB_SPAWNS
    if (__builtin_expect(!cb_slots() && !cb_reclaimed_any() && cb_free_mine(addr, size), 1)) return;
    (cb_deallocate)(addr, size, align);
#else
    cb_deallocate_mt(addr, size, align);
#endif
#endif
}
#define cb_deallocate(addr, size, align) cb_deallocate_at_once((addr), (size), (align))
/* [Copy-Raw] where no cell holds a reference and no thread was ever started:
   the bytes, at once (no holder moves with them). D-0355 (042): in a
   program that keeps no paths (CB_PATHLESS: it stores no reference into
   data), threads or not, while no cell anywhere holds one: the cells are
   the caller's alone, so no other thread's step can meet the copy. */
static inline void cb_copy_raw_at_once(void *dst, const void *src, uint64_t n)
{
#ifdef CB_PATHLESS
    if (__builtin_expect(!cb_slots(), 1))
#else
    if (__builtin_expect(!cb_slots() && !__atomic_load_n(&cb_threaded, __ATOMIC_RELAXED), 1))
#endif
    {
        if (n != 0) memmove(dst, src, (size_t)n);
        return;
    }
    (cb_copy_raw)(dst, src, n);
}
#define cb_copy_raw(dst, src, n) cb_copy_raw_at_once((dst), (src), (n))

/* values in flight across a call boundary, in argument order */
void     cb_send(uint64_t obj);   /* [Call]'s argument passing: the object is in flight from the caller to the callee's [Store-Binding-Temp] */
uint64_t cb_recv(void *addr);   /* [Store-Binding-Temp] side of a call: the in-flight object, now at `addr`, bound by the callee */
void     cb_send_ref(uint64_t tok);   void cb_recv_ref(void);   /* [Call]: a reference argument in flight, pending until [Store-Binding-Value] binds it (D-0107) */
void     cb_result_ref(uint64_t tok);                     /* a statement's reference result: re-stamped outward — [Stmt-Exit]'s re-stamp for a reference result */
void     cb_send_datum(const void *src, uint32_t ty);   /* [Call]: a value holding references in flight; its slots' holds move with it */
void     cb_recv_datum(void *dst, uint32_t ty);   /* [Store-Binding-Value] of in-flight reference data into `dst` */
uint64_t cb_recv_datum_tok(void);                         /* one reference's data, unheld: its token (0: none) — internal: one reference's in-flight data, unheld: its token */
void     cb_forget_obj(uint64_t obj);                       /* an objectless local's received object: its record ends, its value is kept — internal: an objectless local's received object (D-0200): its record ends, its value is kept by the C */
void     cb_drop_local(void *addr, uint32_t ty);            /* that local ends: its value is destroyed — internal: declared again above, [Destroy]/[Object-End] of an objectless local (D-0200) */

/* threads and mutexes (spec/19; impl/COBC-PLAN.md §9) */
void    *cb_env_alloc(uint64_t size, uint64_t align);              /* a spawned thread's argument block, zeroed, aligned as its struct — [Spawn]: the argument block, storage outside every object */
uint64_t cb_spawn(void (*body)(void *), void *env, uint64_t env_size, uint32_t res_ty);   /* [Spawn]: the thread id */
void     cb_hold(uint64_t obj);                                    /* a resource argument waiting in a block — [Spawn]: a resource argument held in the block until the new thread's [Store-Binding-Temp] */
void     cb_thread_done(uint64_t res_obj);                         /* [Thread-Body-Done]: the result is in the block */
void     cb_env_forget(void *addr, uint64_t size);                 /* the block's references stop being occurrences — [Spawn]: the block's reference cells stop counting as holders once the parameters are bound */
void     cb_drop_fn(void *handle);                                 /* destroy a fn value (a closure box) — [Destroy] of a closure box: the closure object it owns ends (D-0089) */
/* D-0204: supervised threads -- a contained fault's unwind ends at the
   trampoline's setjmp; join_status (std::try_join), cancel, a failure's text */
void     cb_thread_jmp(void *jb);   /* [Fault-Contain] (D-0204): the trampoline's jump buffer, where a contained fault's unwind ends */
void     cb_thread_start(void *env, uint64_t size, void *h);   /* [Spawn] in the new thread: registers it and binds its parameters from the block */
void     cb_thread_failed(void);   /* [Fault-Contain]: the thread's failure is recorded (threads(ℓ).value := failed) */
void     cb_thread_lent(void);   /* [Thread-Lend]'s consequence for containment: a thread lent an exclusive reference is never contained */
uint64_t cb_join_status(uint64_t tid, uint8_t mode);   /* [Try-Join] (mode 0, waits) and [Is-Finished] (mode 1) */
void     cb_cancel(uint64_t tid);   /* [Cancel] (D-0204) */
int64_t  cb_task_op(uint64_t op, uint64_t id, void *out, uint64_t cap);   /* [Failure-Text] and the supervision operations' queries */
uint64_t cb_join(uint64_t tid, void *dst);                         /* [Join]: the result's object, or 0 */
uint64_t cb_lock(uint64_t tok, void *m, uint32_t ty, uint32_t file, uint32_t line);   /* [Lock]: the lock path's token */
uint64_t cb_lock_pathless(void *m, uint32_t ty, uint32_t file, uint32_t line);   /* D-0289: [Lock] with no lock path (CB_PATHLESS); `ty`, the mutex's type, places its state cells (D-0310); under a schedule, a point where the turn may pass (CHG-0412) */
void     cb_lock_bare(void *m, uint32_t ty, uint32_t file, uint32_t line);   /* D-0200: lock without a guard — [Lock] without a guard object (D-0200, std's own bodies): sync(m) := locked-by; unlocked by cb_unlock_bare; `ty`, the mutex's type, places its state cells, 0 where nothing can fault under the lock (D-0310) */
void     cb_unlock_bare(void *m);   /* [Guard-Drop] without a guard object */
void     cb_unlock_signal(void *m, uint64_t id);   /* D-0200: event_op(3, id) then cb_unlock_bare(m) — [Atomic-Notify]-like event signal (event_op(3, id)) then [Guard-Drop] without a guard, as one step */
void     cb_chan_lock(void *m, uint64_t *cells);   /* report 385: a native channel's lock (`cells` its mutex's `state`): the cells claimed (one compare-and-swap when free), no entry among the held mutexes — [Lock] without a guard, for code that cannot fault under it */
void     cb_chan_hold(void *m, uint64_t *cells);   /* internal: report 385: that lock noted among the held mutexes while the ring grows (an allocation that may fault) */
void     cb_chan_unhold(void *m);   /* internal: report 385: ... and no longer */
void     cb_chan_unlock(void *m, uint64_t *cells, uint64_t signal, uint64_t left, uint64_t pass);   /* report 385: count `signal` one more (0: none), the lock let go, then cb_chan_wake's wake-ups (`pass`: this side's own count where the step left it values or room, else 0) — [Guard-Drop] without a guard, with the channel's signals */
void     cb_chan_release(void *m, uint64_t *cells);   /* internal: report 385: cb_chan_unlock's release where the compare-and-swap the lowering made in line failed (a waiter to wake) */
void     cb_chan_wake(uint64_t signal, uint64_t left, uint64_t pass, uint64_t pass_seen);   /* internal: report 385: cb_chan_unlock's wake-ups, called by the lowering where a thread sleeps on either count or a schedule runs: one sleeper of `signal` woken unless a waiter of it is awake, its napper is on duty (the wake-up is then owed it) or its watch has seen it served; one of `pass` unless one is awake or its napper or watch is on duty */
void     cb_chan_wait(uint64_t id, uint64_t sib, uint64_t base, uint64_t seen, uint64_t again);   /* report 385: a native send or receive's wait until count `id` differs from `seen` or the thread is woken for it (`sib` the channel's other count, `base` 0 for a receive and the capacity for a send, `again` when not the call's first wait): the other side's napper woken first, a short spin, then asleep in the kernel as the napper, the watch or deep, registered for [Deadlock] after a while — [Channel-Deadlock] */
typedef struct { uint64_t count; uint32_t spinning; uint32_t parked; } cb_event_head;   /* report 385: the head of the event count an id names (its address), read in line by a native send or receive: the count, its spinning waiters, its sleeping ones */

/* text and hashing helpers */
static inline uint8_t cb_str_eq(cb_str a, cb_str b)
{
    return a.n == b.n && (a.n == 0 || memcmp(a.p, b.p, a.n) == 0);
}

/* A hash-table key's hash (spec/21 rule.stdlib.hashmap, D-0330): a 64-bit
   state that starts from the process's seed and takes in the key's bytes
   eight at a time, each step the two halves of a 128-bit product folded
   together. The seed is drawn once, at the first hash, from the system's
   randomness (or COBALTC_HASH_SEED), so one run's hashes say nothing of
   another's; no program observes a hash (`key_hash` is std's alone). */
extern uint64_t cb_hash_seed_cell;                 /* the seed; 0 until the first hash */
uint64_t cb_hash_seed_make(void);                  /* draws the seed, once for all threads, and answers it */
/* The seed: where a hash starts. Drawn at the first call. */
static inline uint64_t cb_hash_start(void)
{
    uint64_t s = __atomic_load_n(&cb_hash_seed_cell, __ATOMIC_RELAXED);
    if (__builtin_expect(s == 0, 0))
    {
        s = cb_hash_seed_make();
    }
    return s;
}

/* One step: a times b to 128 bits, the product's two halves exclusive-ored. */
static inline uint64_t cb_hash_fold(uint64_t a, uint64_t b)
{
    cb_u128 r = (cb_u128)a * b;
    return (uint64_t)r ^ (uint64_t)(r >> 64);
}

/* The state h taken over n more bytes (a part of a composite key, D-0110):
   whole words first, then the last eight bytes (which may overlap them),
   or for fewer than eight bytes one word made of them. */
static inline uint64_t cb_hash_more(uint64_t h, const void *p, uint64_t n)
{
    const uint8_t *b = (const uint8_t *)p;
    uint64_t w = 0;
    if (n >= 8)
    {
        const uint8_t *last = b + (n - 8);
        while (b < last)
        {
            memcpy(&w, b, 8);
            h = cb_hash_fold(h ^ w, 0xA0761D6478BD642Full);
            b += 8;
        }
        memcpy(&w, last, 8);
    }
    else if (n >= 4)
    {
        uint32_t lo, hi;
        memcpy(&lo, b, 4);
        memcpy(&hi, b + (n - 4), 4);
        w = (uint64_t)lo | ((uint64_t)hi << 32);
    }
    else if (n > 0)
    {
        w = (uint64_t)b[0] | ((uint64_t)b[n >> 1] << 8) | ((uint64_t)b[n - 1] << 16);
    }
    h = cb_hash_fold(h ^ w, 0xE7037ED1A0B428DBull);
    return h;
}

/* The hash of a key of n bytes: the seed, the length, then the bytes. */
static inline uint64_t cb_hash_bytes(const void *p, uint64_t n)
{
    uint64_t h = cb_hash_start() ^ (n * 0xD6E8FEB86659FD93ull);
    h = cb_hash_more(h, p, n);
    return h;
}

/* cb_hash_bytes with the seed as it stands (D-0331): the same hash, with
   no test and no call between the key and its first cell. A native map
   body that places an entry calls cb_hash_start first; one that only
   looks a key up does not, since until the seed is drawn no map has an
   entry and an empty table answers the same for any hash. */
static inline uint64_t cb_hash_bytes_drawn(const void *p, uint64_t n)
{
    uint64_t h = __atomic_load_n(&cb_hash_seed_cell, __ATOMIC_RELAXED) ^ (n * 0xD6E8FEB86659FD93ull);
    h = cb_hash_more(h, p, n);
    return h;
}

/* D-0108: text in byte order; negative, zero or positive */
static inline int cb_bytes_cmp(const void *a, uint64_t an, const void *b, uint64_t bn)
{
    uint64_t n = an < bn ? an : bn;
    int c = n == 0 ? 0 : memcmp(a, b, n);
    return c != 0 ? c : (an < bn ? -1 : an > bn ? 1 : 0);
}

static inline uint8_t cb_bytes_eq(const void *a, uint64_t an, const void *b, uint64_t bn)
{
    return an == bn && (an == 0 || memcmp(a, b, an) == 0);
}

/* D-0293 (D-0281 phase 3 step 4): the token-kind tests inline. A token is
   `0` (no record), `CB_LIGHT | CB_ROOT | obj` (the owner's own binding),
   `CB_LIGHT | obj` (a light reference) or a path id (D-0292). A light
   reference needs no check an entry could make, and the owner's binding
   none while its object has no path on it (`cb_marks`: per heap, one byte
   per object, kept by the runtime), so the entries below test the token
   first and call the runtime only for a path, a marked owner, or under an
   oracle (`cb_inline_off`: COBALTC_RECORD=full|check). A decided body
   (cobc: `enum { cb_lf = 1 };` and `uint64_t cb_seen[4]` at its start) may
   also form a light borrow inline, and checks a recorded reference once in
   each mode (D-0353); a recording body, and the std natives that share any frame, keep
   the runtime's borrow, which records in a recording frame. */
#define CB_LIGHT (1ULL << 53)
#define CB_ROOT  (1ULL << 54)
extern uint8_t *cb_marks[256];   /* internal: per heap, one byte per object slot, nonzero while the object has paths on it (D-0293) */
extern uint8_t cb_inline_off;    /* internal: 1 under COBALTC_RECORD=full|check: the inline tests make no decision (D-0293) */
enum { cb_lf = 0, cb_seen = 0 };   /* a decided body shadows cb_lf with 1: its borrows from vouched tokens are light (D-0293); and cb_seen with four tokens, the recorded references the body has checked (D-0353) */
static inline uint8_t cb_vouched(uint64_t t)   /* internal: a token no check needs to see: a light reference, or an owner's binding whose object is unmarked (D-0293) */
{
    return !cb_inline_off && (t & CB_LIGHT) != 0 && ((t & CB_ROOT) == 0 || cb_marks[(t >> 55) & 0xffu][(uint32_t)t - 1u] == 0);
}
#ifndef CB_PATHLESS
static inline void cb_borrow_check_i(int lf, uint64_t *seen, uint64_t b, const cb_proj *p, size_t n, uint32_t m, uint32_t f, uint32_t l)   /* internal: cb_borrow_check for a token that is not vouched (D-0293); in a decided body a recorded reference is checked at its first access in a mode and not again there (D-0353): the first check finds a referent that is gone, and a holder that overlapped the reference met it at its own formation or at the reference's, where it was recorded; one whose referent another running thread may end is checked each time (D-0356); the body's own conflicts the static pass decided */
{
    if (cb_vouched(b)) return;
    if (lf && !cb_inline_off && (b & CB_LIGHT) == 0)
    {
        if (seen[2] == b || seen[3] == b) return;
        if (m != CB_EXCLUSIVE)
        {
            if (seen[0] == b || seen[1] == b) return;
            cb_borrow_check(b, p, n, m, f, l);
            if (__atomic_load_n(&cb_live_threads, __ATOMIC_ACQUIRE) != 1 && !cb_ref_stands(b)) return;
            seen[1] = seen[0];
            seen[0] = b;
            return;
        }
        cb_borrow_check(b, p, n, m, f, l);
        if (__atomic_load_n(&cb_live_threads, __ATOMIC_ACQUIRE) != 1 && !cb_ref_stands(b)) return;
        seen[3] = seen[2];
        seen[2] = b;
        return;
    }
    cb_borrow_check(b, p, n, m, f, l);
}
static inline void cb_borrow_unminted_i(uint64_t b, const cb_proj *p, size_t n, uint32_t m, uint32_t f, uint32_t l)   /* internal: cb_borrow_unminted for a token that is not vouched (D-0293) */
{
    if (!cb_vouched(b)) cb_borrow_unminted(b, p, n, m, f, l);
}
static inline void cb_borrow_range_unminted_i(uint64_t b, const void *c, uint32_t ct, const cb_proj *p, size_t n, uint64_t lo, uint64_t hi, uint32_t m, uint32_t f, uint32_t l)   /* internal: cb_borrow_range_unminted for a token that is not vouched (D-0293) */
{
    if (!cb_vouched(b)) cb_borrow_range_unminted(b, c, ct, p, n, lo, hi, m, f, l);
}
static inline void cb_read_i(uint64_t b, const cb_proj *p, size_t n, uint32_t f, uint32_t l)   /* internal: cb_read for a token that is not vouched (D-0293) */
{
    if (!cb_vouched(b)) cb_read(b, p, n, f, l);
}
static inline uint64_t cb_borrow_i(int lf, uint64_t b, const cb_proj *p, size_t n, uint32_t m, uint32_t f, uint32_t l)   /* internal: cb_borrow, light inline in a decided body from a vouched token (D-0293) */
{
    return lf && cb_vouched(b) ? (b & ~CB_ROOT) : cb_borrow(b, p, n, m, f, l);
}
static inline uint64_t cb_borrow_unstamped_i(int lf, uint64_t b, const cb_proj *p, size_t n, uint32_t m, uint32_t f, uint32_t l)   /* internal: cb_borrow_unstamped, light inline in a decided body from a vouched token (D-0293) */
{
    return lf && cb_vouched(b) ? (b & ~CB_ROOT) : cb_borrow_unstamped(b, p, n, m, f, l);
}
static inline void cb_write_i(int lf, uint64_t b, const cb_proj *p, size_t n, uint32_t tr, uint32_t f, uint32_t l)   /* internal: cb_write through a light reference in a decided body: the place holds its value, a resource target is overwritten live (D-0293) */
{
    if (lf && !cb_inline_off && (b & (CB_LIGHT | CB_ROOT)) == CB_LIGHT)
    {
        if (tr) cb_fault("diag.overwrite-of-live-resource", f, l);
        return;
    }
    cb_write(b, p, n, tr, f, l);
}
#define cb_borrow_check(...)          cb_borrow_check_i(cb_lf, (uint64_t *)(uintptr_t)(cb_seen), __VA_ARGS__)
#define cb_borrow_unminted(...)       cb_borrow_unminted_i(__VA_ARGS__)
#define cb_borrow_range_unminted(...) cb_borrow_range_unminted_i(__VA_ARGS__)
#define cb_read(...)                  cb_read_i(__VA_ARGS__)
#define cb_borrow(...)                cb_borrow_i(cb_lf, __VA_ARGS__)
#define cb_borrow_unstamped(...)      cb_borrow_unstamped_i(cb_lf, __VA_ARGS__)
#define cb_write(...)                 cb_write_i(cb_lf, __VA_ARGS__)
#endif

#ifdef CB_PATHLESS
/* D-0281 step 4c: a whole tier-S program lowered with no paths (cobc defines
   CB_PATHLESS when the program is eligible). Every reference carries token 0:
   the path entries are constants or no-ops, so the C compiler deletes the calls
   and what is computed only for them. Objects, frames, scopes and destruction
   are unchanged, and so are bounds, overflow, positions and the value tests. A
   reference in flight or an element's reference sent as data still takes its
   place in the queue of what is in flight, as token 0. */
static inline void cb_write_pathless(uint64_t base, const cb_proj *p, size_t n, uint32_t target_resource, uint32_t file, uint32_t line)
{
    /* A place reached through a reference holds its value: a resource
       target that owns something now is overwritten live. In a decided
       program every other premise of [Write] (valid, exclusive, no clash)
       was decided before the run, so only that one is asked (D-0285). */
#ifdef CB_DECIDED
    if (base != 0 && target_resource)
#else
    if (base != 0)
#endif
    {
        cb_write(base, p, n, target_resource, file, line);
    }
    else if (target_resource)
    {
        cb_fault("diag.overwrite-of-live-resource", file, line);
    }
}
#define cb_write cb_write_pathless
#define cb_borrow(b, ...)                ((void)(b), (uint64_t)0)
#define cb_borrow_range(b, ...)          ((void)(b), (uint64_t)0)
#define cb_borrow_unstamped(b, ...)      ((void)(b), (uint64_t)0)
#define cb_borrow_check(b, ...)          ((void)(b))
#define cb_borrow_unminted(b, ...)       ((void)(b))
#define cb_borrow_range_unminted(b, ...) ((void)(b))
#define cb_read(b, ...)                  ((void)(b))
#define cb_valid(t, ...)                 ((void)(t))
#define cb_store_ref(s, t)               ((void)(s), (void)(t))
#define cb_hold_ref(s, ...)              ((void)(s))
#define cb_rec_ref(t, ...)               ((void)(t), (uint64_t)0)
#define cb_load_ref(s)                   ((void)(s), (uint64_t)0)
#define cb_frame_hold(t)                 ((void)(t))
#define cb_frame_unhold(t)               ((void)(t))
#define cb_own_stale(t, ...)             ((void)(t))
#define cb_elem_borrow(a, t, m)          (cb_send_ref(0), (uint64_t)0)
#define cb_elem_borrow_here(a, t, m)     ((void)(a), (uint64_t)0)
#define cb_elem_borrow_datum(a, t, m)    (cb_send_tok_datum(0), (uint64_t)0)
/* D-0285: no reference is ever stored with a path (`cb_store_ref` above), so
   a copy of a value holding references has no hold to copy, and a call's
   token, always 0, has nothing to end. */
#define cb_copy_datum(d, s, t)           ((void)(d), (void)(s), (void)(t))
#define cb_call_done(t)                  ((void)(t))
/* A frozen parameter's token is 0: its body may run (`cb_frozen_ok`'s first
   answer), so a dual body's checked twin is never chosen. */
#define cb_frozen_ok(t, lo, n)           ((void)(t), (void)(lo), (void)(n), (uint8_t)1)
/* CHG-0431: nor a dual body's paths: every one is token 0, and every check
   its checked twin would make is a constant or a no-op (above), so the twin
   vouches for nothing the direct body does not; the direct body runs. The
   dispatcher's test for an object over raw cells (`cb_live_in`) stays. */
#define cb_paths_disjoint(n, t, e)       ((void)(n), (void)(t), (void)(e), (uint8_t)1)
#define cb_paths_arrive(n, t, e)         ((void)(n), (void)(t), (void)(e), (uint8_t)1)
/* CHG-0433: nor a native body's test of its function argument: a pure
   one is given its element references with no path, which the std body
   would have minted for any other; here neither has one, so the native
   body runs (a null one faults in the call, as in the std body). */
#define cb_fn_pure(h)                    ((void)(h), (uint8_t)1)
/* A closure call borrows no path of its box: `cb_call_done` above ends
   nothing, so one made here would never be retired (CHG-0383). */
#define cb_call_self(r)                  ((void)(r), (uint64_t)0)
#define cb_call_self_fn(h)               ((void)(h), (uint64_t)0)
/* D-0289: a lock makes no path; the guard holds the mutex's address. */
#define cb_lock(t, m, ty, f, l)          ((void)(t), cb_lock_pathless((m), (ty), (f), (l)))
#ifdef CB_DECIDED
/* D-0285: lowered knowing the program is decided (cobc's second lowering):
   a value holding references is plain data, sent and received as its bytes
   alone, so every datum's flight is empty, on both sides. A reference
   itself still takes its place in flight, as token 0. */
#undef cb_elem_borrow_datum
#define cb_elem_borrow_datum(a, t, m)    ((void)(a), (uint64_t)0)
#define cb_send_datum(s, t)              ((void)(s), (void)(t))
#define cb_send_tok_datum(t)             ((void)(t))
#define cb_send_datum_none()             ((void)0)
#define cb_recv_datum(d, t)              ((void)(d), (void)(t))
#define cb_recv_datum_tok()              ((uint64_t)0)
#define cb_peek_datum_tok(k, n)          ((void)(k), (void)(n), (uint64_t)0)
/* D-0315: nor a reference: its token is 0, nothing is ever in flight but
   references, and nothing reads one there but its receiver, so a flight and
   its receipt are nothing, as is re-stamping a result's token 0. */
#define cb_send_ref(t)                   ((void)(t))
#define cb_recv_ref()                    ((void)0)
#define cb_result_ref(t)                 ((void)(t))
/* D-0315: the runtime is told the program is decided before anything else:
   it then runs a destructor on a value with no object with token 0. */
void cb_set_decided(void);
#define cb_init(...)                     (cb_set_decided(), cb_init(__VA_ARGS__))
#endif
#endif

#endif
