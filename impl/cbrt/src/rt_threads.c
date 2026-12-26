/* Threads, mutexes and the whole-state check: the stack floor and the
   program's own stack (D-0077); spawned threads, an OS thread kept for the
   next job (D-0202 phase 4); joins, failures and cancellation (D-0204);
   channels' event counts (spec/19 §3, D-0063); atomics' waits (spec/19
   §2a, D-0253); mutexes and guards (spec/19 §2, D-0200, D-0289, D-0310);
   the trace events (D-0264) and the whole-state check (D-0261). Part of
   lib.c's translation unit. */

#include <stdio.h>

#include "io.h"
#include "rt.h"

/* ---- text without printf (the C library's integer formats differ on
   Windows' msvcrt) ---- */

static void buf_u64(cb_buf *b, uint64_t v)
{
    char t[24];
    int i = 24;
    do
    {
        t[--i] = (char)('0' + v % 10);
        v /= 10;
    } while (v);
    cb_buf_put(b, t + i, (size_t)(24 - i));
}

/* `std::env::var`: the value when set and valid UTF-8, else NULL (Rust's
   `Err` for a value that is not Unicode). */
static bool utf8_ok(const uint8_t *s, size_t n)
{
    size_t i = 0;
    while (i < n)
    {
        uint8_t c = s[i];
        if (c < 0x80)
        {
            i++;
            continue;
        }
        size_t k;
        uint32_t cp;
        if (c >= 0xC2 && c <= 0xDF)
        {
            k = 1;
            cp = c & 0x1F;
        }
        else if (c >= 0xE0 && c <= 0xEF)
        {
            k = 2;
            cp = c & 0x0F;
        }
        else if (c >= 0xF0 && c <= 0xF4)
        {
            k = 3;
            cp = c & 0x07;
        }
        else
        {
            return false;
        }
        for (size_t j = 1; j <= k; j++)
        {
            if (i + j >= n || (s[i + j] & 0xC0) != 0x80)
            {
                return false;
            }
            cp = (cp << 6) | (s[i + j] & 0x3F);
        }
        if ((k == 2 && cp < 0x800) || (k == 3 && (cp < 0x10000 || cp > 0x10FFFF)) || (cp >= 0xD800 && cp <= 0xDFFF))
        {
            return false;
        }
        i += k + 1;
    }
    return true;
}

static const char *env_var(const char *name)
{
    const char *v = plat_getenv(name);
    if (!v || !utf8_ok((const uint8_t *)v, strlen(v)))
    {
        return NULL;
    }
    return v;
}

/* ---- the stack (D-0077) ---- */

/* The program's own stack, while it runs on one (`find_stack_floor`). */
static _Atomic uintptr_t OWN_STACK_BASE;
static _Atomic size_t OWN_STACK_SIZE;

/* The floor of a stack whose lowest address is `base` and whose size is
   `size`: a margin above `base` for the frames the runtime and foreign
   code make, which carry no check: a sixteenth of the stack, at least
   256 KiB, at most 16 MiB. */
uintptr_t floor_above(uintptr_t base, size_t size)
{
    size_t margin = size / 16;
    if (margin < ((size_t)256 << 10))
    {
        margin = (size_t)256 << 10;
    }
    if (margin > ((size_t)16 << 20))
    {
        margin = (size_t)16 << 20;
    }
    return base + margin;
}

/* D-0077: the lowest address this thread's stack may reach, less a margin
   (1: unknown, so unchecked). The program's own stack (`run_on_own_stack`)
   is not the thread's; otherwise the platform's account of the thread's
   stack (Linux: its attributes; Windows: the reservation `VirtualQuery`
   finds under a local, up to it). */
uintptr_t find_stack_floor(void)
{
    uintptr_t base = atomic_load_explicit(&OWN_STACK_BASE, memory_order_relaxed);
    size_t size = atomic_load_explicit(&OWN_STACK_SIZE, memory_order_relaxed);
    uintptr_t here = (uintptr_t)__builtin_frame_address(0);
    if (size != 0 && here > base && here < base + size)
    {
        return floor_above(base, size);
    }
    uintptr_t lo;
    size_t n;
    if (!plat_thread_stack(&lo, &n))
    {
        return 1;
    }
    return floor_above(lo, n);
}

/* Bug 032: the floor this thread had when an overflow its stack probes
   found was raised as `diag.stack-exhausted` (0: none). The fault is raised
   on the signal stack with the floor lifted, so that the unwind's own checks
   there pass; a contained fault puts it back (`cb_thread_failed`). */
static __thread uintptr_t LIFTED_FLOOR;
static __thread uintptr_t THREAD_FLOOR;
/* Report N02 (Update 220): this thread's stack's lowest address (0:
   unknown), for the floor of the unwind after an overflow. */
static __thread uintptr_t THREAD_LO;
/* The end of this thread's stack above that (0: unknown). */
static __thread uintptr_t THREAD_HI;

/* This thread's stack, `[lo, hi)`: empty where the platform gave none. */
void own_stack(uintptr_t *lo, uintptr_t *hi)
{
    *lo = THREAD_LO;
    *hi = THREAD_HI;
}

CB_NORET void cb_stack_exhausted(void);

static void stack_overflowed(void)
{
    LIFTED_FLOOR = THREAD_FLOOR;
    /* Report N02 (Update 220): the unwind runs on the signal stack: its
       probes stay on, with the floor near that stack's end (running out
       there ends the program with `diag.stack-exhausted`, unwound no
       further: `DROPS_RUNNING`, `cb_stack_exhausted`). */
    uintptr_t alt = plat_alt_stack_floor();
    cb_set_stack_floor(alt != 0 ? alt : 1);
    cb_stack_exhausted();
}

/* Gives the generated program this thread's floor (`cb_stack_check`), and
   has an access below it that the system refuses (a frame too large for
   what is left) raise `diag.stack-exhausted` too. */
void set_stack_floor(void)
{
    uintptr_t f = find_stack_floor();
    if (f > 1)
    {
        cb_set_stack_floor(f);
        THREAD_FLOOR = f;
        uintptr_t lo = f;
        uintptr_t base = atomic_load_explicit(&OWN_STACK_BASE, memory_order_relaxed);
        size_t size = atomic_load_explicit(&OWN_STACK_SIZE, memory_order_relaxed);
        uintptr_t here = (uintptr_t)__builtin_frame_address(0);
        size_t n = 0;
        if (size != 0 && here > base && here < base + size)
        {
            lo = base;
            n = size;
        }
        else if (!plat_thread_stack(&lo, &n))
        {
            lo = f;
            n = 0;
        }
        /* Update 219: where a derived `clone` of linked types leaves its
           calls for a loop (`cb_clone_now`): `CLONE_LOOP_AT` bytes of stack
           used, or half of what is above the floor where that is less. */
        if (n != 0 && lo + n > f)
        {
            uintptr_t top = lo + n;
            uintptr_t used = (top - f) / 2;
            uint64_t at = atomic_load_explicit(&CLONE_LOOP_AT, memory_order_relaxed);
            if (used > at)
            {
                used = (uintptr_t)at;
            }
            cb_set_stack_deep(top - used);
        }
        THREAD_LO = n != 0 ? lo : 0;
        THREAD_HI = n != 0 ? lo + n : 0;
        plat_watch_stack(lo, f, stack_overflowed);
    }
}

/* A contained fault ended the thread's job (or a library entry's `_try`
   call): its floor as it was, and on Windows the stack's guard. */
void restore_stack_floor(void)
{
    if (LIFTED_FLOOR != 0)
    {
        cb_set_stack_floor(LIFTED_FLOOR);
        LIFTED_FLOOR = 0;
        plat_stack_recovered();
    }
}

#define PROGRAM_STACK ((size_t)(sizeof(void *) == 8 ? (256u << 20) : (64u << 20)))

/* A larger stack for the program than `PROGRAM_STACK`, asked for by the
   program's own C code before `main` starts (a constructor): the compiler
   does (impl/cobc/host.c), whose checker and lowering recurse on the
   nesting of the program they read. Reserved like the usual one, so only
   what is used is committed; where it cannot be reserved the usual one is.
   Not part of cbrt.h: generated C never calls it. */
static _Atomic size_t REQUESTED_STACK;

void cbrt_request_stack(size_t bytes)
{
    atomic_store_explicit(&REQUESTED_STACK, bytes, memory_order_relaxed);
}

static size_t program_stack(void)
{
    size_t r = atomic_load_explicit(&REQUESTED_STACK, memory_order_relaxed);
    return r > PROGRAM_STACK ? r : PROGRAM_STACK;
}

typedef struct
{
    void (*start)(void);
} program_job;

static void program_thread(void *arg)
{
    program_job *j = (program_job *)arg;
    /* Update 220 (F12): the program's main thread, which a stop of the
       world that another thread makes (`exit`) parks. */
    plat_stop_join(0);
    j->start();
}

static void run_on_own_stack(uintptr_t job);

/* D-0077: the whole program runs on a large stack, reserved rather than
   committed, so that a deep recursion has room. On Linux
   (x86-64, AArch64) that is a stack of its own on the main thread
   (`own_stack` set): a process that has started a thread pays for it in
   every `malloc` and `free` from then on, so the program starts none until
   it spawns. Elsewhere, and in a build under a sanitizer, it is a thread
   with that stack. `start` ends the process itself (`cb_terminate_ok`, or
   a fault). */
CB_NORET void cb_run_program(void (*start)(void), int own_stack)
{
    if (own_stack != 0)
    {
        plat_stop_join(0);
        run_on_own_stack((uintptr_t)start);
    }
    static program_job job;
    job.start = start;
    plat_thread t;
    int made = plat_thread_spawn(&t, program_thread, &job, program_stack());
    if (made != 0 && program_stack() != PROGRAM_STACK)
    {
        made = plat_thread_spawn(&t, program_thread, &job, PROGRAM_STACK);
    }
    if (made == 0)
    {
        plat_thread_join(t);
        flush_at_end();
        plat_exit(101);
    }
    /* No thread could be made: run where we are. */
    start();
    plat_exit(0);
}

/* The first C frame on the program's own stack: as the thread's body, and
   as its `join` if `start` ever returned (RT-001: nothing can unwind
   through it). */
CB_NORET __attribute__((used)) void cbrt_own_stack_entry(uintptr_t job);
CB_NORET __attribute__((used)) void cbrt_own_stack_entry(uintptr_t job)
{
    void (*f)(void) = (void (*)(void))job;
    f();
    flush_at_end();
    plat_exit(101);
}

#if defined(__linux__) && (defined(__x86_64__) || defined(__aarch64__))
/* RT-001: the outermost frame of the program's own stack (first argument
   the job, second the stack's top). Its call frame information marks the
   return address undefined, so a walk of the stack (a debugger's or
   profiler's backtrace) ends here, at the end of the stack, instead of
   reading `cb_run_program`'s frame off a stack it is not on. */
#if defined(__x86_64__)
__asm__(".text\n"
        ".p2align 4\n"
        ".type cbrt_own_stack_trampoline,@function\n"
        "cbrt_own_stack_trampoline:\n"
        ".cfi_startproc\n"
        ".cfi_undefined rip\n"
        "mov %rsi, %rsp\n"
        "xor %ebp, %ebp\n"
        "call cbrt_own_stack_entry@PLT\n"
        "ud2\n"
        ".cfi_endproc\n"
        ".size cbrt_own_stack_trampoline, .-cbrt_own_stack_trampoline\n");
#else
__asm__(".text\n"
        ".p2align 4\n"
        ".type cbrt_own_stack_trampoline,%function\n"
        "cbrt_own_stack_trampoline:\n"
        ".cfi_startproc\n"
        ".cfi_undefined x30\n"
        "mov sp, x1\n"
        "mov x29, xzr\n"
        "mov x30, xzr\n"
        "bl cbrt_own_stack_entry\n"
        "brk #1\n"
        ".cfi_endproc\n"
        ".size cbrt_own_stack_trampoline, .-cbrt_own_stack_trampoline\n");
#endif
CB_NORET void cbrt_own_stack_trampoline(uintptr_t job, uintptr_t top);

/* Reserves the stack (a guard below it) and moves this thread onto it;
   returns only if the reservation failed, for the thread to be made
   instead. */
static void run_on_own_stack(uintptr_t job)
{
    const size_t guard = (size_t)64 << 10;
    size_t size = program_stack();
    uintptr_t base = plat_reserve_stack(size, guard);
    if (base == 0 && size != PROGRAM_STACK)
    {
        size = PROGRAM_STACK;
        base = plat_reserve_stack(size, guard);
    }
    if (base == 0)
    {
        return;
    }
    atomic_store_explicit(&OWN_STACK_BASE, base, memory_order_relaxed);
    atomic_store_explicit(&OWN_STACK_SIZE, size, memory_order_relaxed);
    uintptr_t top = (base + size) & ~(uintptr_t)15;
    cbrt_own_stack_trampoline(job, top);
}
#else
static void run_on_own_stack(uintptr_t job)
{
    (void)job;
}
#endif

/* D-0077: `cb_stack_check` found the stack exhausted: the fault is at the
   statement making the call. */
CB_NORET void cb_stack_exhausted(void)
{
    uint32_t f, l;
    get_at(&f, &l);
    /* Report 166: the unwind that follows runs destructors, whose calls
       check the floor too: it is lifted, so they run in the margin below it
       (a sixteenth of the stack, at least 256 KiB), as on the signal stack
       after an overflow the probes found; a contained fault puts it back
       (`restore_stack_floor`). */
    if (LIFTED_FLOOR == 0 && THREAD_FLOOR > 1)
    {
        LIFTED_FLOOR = THREAD_FLOOR;
        /* Report N02 (Update 220): lifted, not taken away: 64 KiB above the
           stack's end, so that the unwind running out of the margin too is
           `diag.stack-exhausted` again (unwound no further), not an access
           past the stack. */
        cb_set_stack_floor(THREAD_LO != 0 && THREAD_LO + ((uintptr_t)64 << 10) < THREAD_FLOOR ? THREAD_LO + ((uintptr_t)64 << 10) : 1);
    }
    if (DROPS_RUNNING > 0)
    {
        fault_without_unwind("diag.stack-exhausted", f, l);
    }
    fault("diag.stack-exhausted", f, l);
}

/* ---- threads (spec/19 §1) ---- */

/* A spawned thread's argument block, zeroed; its result goes at offset 0.
   Aligned as its C struct is (D-0255); the block's own allocation is kept
   for `free_env` (`ENV_LAYOUTS`: the address of the block `malloc` gave,
   which the aligned block lies in). */
/* D-0355: the argument block this thread made last, for the spawn it is
   about to make (`spawn_env_pending`). */
static __thread uintptr_t SPAWN_ENV_PENDING;
static plat_mutex ENV_LOCK = PLAT_MUTEX_INIT;
static map_u64 ENV_LAYOUTS;

void *cb_env_alloc(uint64_t size, uint64_t align)
{
    uint64_t sz = size ? size : 1;
    uint64_t al = align < 16 ? 16 : align;
    /* `Layout::from_size_align`: a power-of-two alignment, and a size that
       rounded up to it stays within `isize::MAX`. */
    if ((al & (al - 1)) != 0 || sz > (uint64_t)INTPTR_MAX - (al - 1))
    {
        return NULL;
    }
    size_t total = (size_t)sz + (size_t)al;
    uint8_t *raw = (uint8_t *)calloc(1, total);
    if (!raw)
    {
        return NULL;
    }
    uintptr_t p = ((uintptr_t)raw + (uintptr_t)al - 1) & ~(uintptr_t)(al - 1);
    /* Update 219: a spawn begins here; holds left by one whose `cb_spawn`
       never came (a fault between) are let go. */
    spawn_holds_begin(0);
    SPAWN_ENV_PENDING = p;
    plat_mutex_lock(&ENV_LOCK);
    map_u64_insert(&ENV_LAYOUTS, p, (uint64_t)(uintptr_t)raw, NULL);
    plat_mutex_unlock(&ENV_LOCK);
    return (void *)p;
}

/* Whether `p` is a spawned thread's argument block (`cb_env_alloc`). */
bool env_block(uintptr_t p)
{
    plat_mutex_lock(&ENV_LOCK);
    bool r = map_u64_get(&ENV_LAYOUTS, p) != NULL;
    plat_mutex_unlock(&ENV_LOCK);
    return r;
}

/* ---- Update 219: a spawn's lent paths, held by its handle ----

   spec/19 `[Thread-Lend]`: a reference lent to a thread by `spawn` stays
   lent until the thread is joined through its handle (`join`, `try_join`,
   the handle's end), as the static analysis has it (spec/14, D-0071: the
   handle holds what its spawn lent until `join`), so the spawner's own copy
   clashes with it whether or not the thread has already finished, and a
   second lend of it before that join is `diag.aliasing-conflict` in every
   run. Each reference a spawn passes (in its argument block, and in the
   captures of a `move` closure it runs), the lent paths among them, gets
   one holder more (its `occ`) when it is lent (`lend_in`); the paths are
   gathered here, in this thread, from the spawn's argument block
   (`cb_env_alloc`, `spawn_holds_begin`) to the `cb_spawn` that takes them
   into the thread's record (`spawn_holds_adopt`), and let go
   (`spawn_holds_end`) at the join. */
static __thread u64vec SPAWN_HOLDS;
static __thread uintptr_t SPAWN_HOLDS_ENV;

/* D-0355: a closure's captures lent for a spawn (`cb_lend_fn`) are held
   by the handle of the spawn whose argument block was made last
   (`cb_env_alloc`), until its join. */
uintptr_t spawn_env_pending(void)
{
    return SPAWN_ENV_PENDING;
}

static void holds_release(u64vec *v)
{
    if (v->n == 0)
    {
        u64vec_free(v);
        return;
    }
    Entered e = enter();
    Rt *r = rt();
    for (uint32_t i = 0; i < v->n; i++)
    {
        PathRec *p = paths_get(r, v->p[i]);
        if (p && p->spawn_lent)
        {
            p->spawn_lent--;
            atomic_fetch_sub_explicit(&SPAWN_LENT_N, 1, memory_order_relaxed);
        }
        drop_occ(r, v->p[i]);
    }
    entered_drop(e);
    u64vec_free(v);
}

/* Lends for the argument block at `env` begin: holds gathered for another
   block whose spawn never came (a fault between) are let go. */
void spawn_holds_begin(uintptr_t env)
{
    if (SPAWN_HOLDS_ENV != env)
    {
        if (SPAWN_HOLDS.n)
        {
            u64vec v = SPAWN_HOLDS;
            memset(&SPAWN_HOLDS, 0, sizeof SPAWN_HOLDS);
            holds_release(&v);
        }
        SPAWN_HOLDS_ENV = env;
    }
}

/* Under the runtime's hold (`lend_in`). */
void spawn_hold(uint64_t tok)
{
    u64vec_push(&SPAWN_HOLDS, tok);
}

/* `cb_spawn` of the block at `env`, thread `tid`: the holds gathered for it
   go into the book. */
static void spawn_holds_adopt(uint64_t tid, uintptr_t env)
{
    if (SPAWN_HOLDS.n == 0)
    {
        SPAWN_HOLDS_ENV = 0;
        SPAWN_ENV_PENDING = 0;
        return;
    }
    SPAWN_ENV_PENDING = 0;
    u64vec v = SPAWN_HOLDS;
    memset(&SPAWN_HOLDS, 0, sizeof SPAWN_HOLDS);
    bool mine = SPAWN_HOLDS_ENV == env;
    SPAWN_HOLDS_ENV = 0;
    if (!mine)
    {
        holds_release(&v);
        return;
    }
    u64vec *keep = (u64vec *)cb_xmalloc(sizeof(u64vec));
    *keep = v;
    Book *b = book();
    map_ptr_insert(&b->spawn_holds, tid, keep, NULL);
    book_unlock();
}

/* Thread `tid` is joined (or its record leaves): its lent paths let go. */
void spawn_holds_end(uint64_t tid)
{
    void *p = NULL;
    {
        Book *b = book();
        if (b->spawn_holds.n == 0 || !map_ptr_remove(&b->spawn_holds, tid, &p))
        {
            p = NULL;
        }
        book_unlock();
    }
    if (p)
    {
        u64vec *v = (u64vec *)p;
        holds_release(v);
        free(v);
    }
}

static bool has_tok(const uint64_t *p, size_t n, uint64_t x)
{
    for (size_t i = 0; i < n; i++)
    {
        if (p[i] == x)
        {
            return true;
        }
    }
    return false;
}

/* D-0356 (126): whether `tok`, or a path it was made from, was lent to this
   thread by its own `spawn`: held until this thread is joined, so what it refers to cannot
   end while this thread runs (`destroy_core` faults its lender). The list
   is made before the thread starts and let go at its join. */
bool lent_to_me(uint64_t tok, const uint64_t *ancestors, size_t n)
{
    static __thread uint64_t of_tid;
    static __thread const u64vec *mine;
    uint64_t m = me();
    if (of_tid != m)
    {
        Book *b = book();
        void **p = b->spawn_holds.n ? map_ptr_get(&b->spawn_holds, m) : NULL;
        mine = p ? (const u64vec *)*p : NULL;
        book_unlock();
        of_tid = m;
    }
    if (!mine)
    {
        return false;
    }
    for (uint32_t i = 0; i < mine->n; i++)
    {
        uint64_t t = mine->p[i];
        if (t == tok || has_tok(ancestors, n, t))
        {
            return true;
        }
    }
    return false;
}

/* D-0356 (126): while a contained fault unwinds this thread, an object ends
   that spawns not yet joined were lent (`toks`, its paths): their threads
   are cancelled and waited for first, as at their handles' ends
   (`handle_destructor`). */
void lent_wait(const u64vec *toks)
{
    for (;;)
    {
        uint64_t tid = 0;
        Book *b = book();
        for (size_t i = 0; tid == 0 && i < b->spawn_holds.cap; i++)
        {
            if (!b->spawn_holds.used[i])
            {
                continue;
            }
            ThreadRec *t = threadmap_get(&b->threads, b->spawn_holds.e[i].k);
            const u64vec *v = (const u64vec *)b->spawn_holds.e[i].v;
            if (!t || t->status != ST_RUNNING)
            {
                continue;
            }
            for (uint32_t k = 0; k < v->n; k++)
            {
                if (has_tok(toks->p, toks->n, v->p[k]))
                {
                    tid = b->spawn_holds.e[i].k;
                    break;
                }
            }
        }
        book_unlock();
        if (tid == 0 || tid == me())
        {
            return;
        }
        request_cancel(tid);
        wait_done(tid);
    }
}

/* Update 220 (report I05): a thread the unwinding thread starts while the
   program ends (a destructor's `spawn`, with or without other threads to
   stop): it runs, and its handle's end joins it. */
static bool spawned_by_ending(void)
{
    /* Round 11 (U5): or by a thread the ending started (a destructor's
       thread that spawns another): once the world has stopped, the only
       threads that take steps are the ending one and those started since. */
    return plat_stop_mine() != 0 || UNWINDING_SELF || plat_world_stopped() != 0;
}

/* The threads running, the main one included, and the next thread's id
   (the main thread's is 1). Exported (D-0209); `cb_threaded` (D-0269): 1
   once a thread has been spawned. `cb_ret_notes`: 1 from then on too, or
   from the start in a program with a destructor of its own (its C sets it). */
_Atomic uint64_t cb_live_threads = 1;
_Atomic uint8_t cb_threaded;
_Atomic uint8_t cb_ret_notes;
_Atomic uint64_t NEXT_TID = 2;

/* `cb_thread_id`'s slow half: the calling thread's number (`TID`) once a thread has been spawned. */
uint64_t cb_thread_here(void)
{
    return TID;
}

/* A program thread's job: what `spawn` hands an OS thread (`worker`). */
typedef struct
{
    uint64_t tid;
    void (*body)(void *);
    void *env;
    loc_t at;
    /* Update 220 (F12, report I05): spawned by the thread that stopped the
       world, during its unwind: it runs, and its handle's end joins it. */
    bool after_stop;
    /* D-0356 (decision 132): it was given references (`cb_spawn_lends`). */
    bool lent;
} Job;

/* An OS thread waiting for its next job. */
typedef struct
{
    plat_mutex m;
    plat_cond cv;
    bool has;
    Job job;
} Idle;

typedef struct
{
    Job first;
    Idle *me;
} worker_start;

VEC(idlevec, Idle *)

static plat_mutex IDLE_LOCK = PLAT_MUTEX_INIT;
static idlevec IDLE;

/* How many finished OS threads wait for more work at most; more end. */
#define IDLE_MAX 64

static void worker(void *arg);
static void forget_thread(uint64_t tid);
static void threads_at_end(void);

/* `[Spawn]`: the arguments are already in the block; the new thread runs
   `body(env)`, which makes the call and reports its result (on an OS
   thread that finished an earlier job, if one waits: `worker`). */
/* D-0356 (decision 132): the threads now running that were given references,
   and whether the one this thread runs, or spawns next, is such a one. */
static _Atomic uint64_t LENT_RUNNING;
static __thread bool LENT_ME;
static __thread bool LENT_NEXT;

void cb_spawn_lends(void)
{
    LENT_NEXT = true;
}

/* Whether the unwind that ends the program goes on beside a stopped thread
   that was given references: what may have been lent to it is left as it is
   (`[Terminate-Exit]`), since the thread may have stopped in the middle of
   a change of it. */
bool lent_out(void)
{
    return UNWINDING_SELF && atomic_load_explicit(&LENT_RUNNING, memory_order_acquire) > (LENT_ME ? 1u : 0u);
}

uint64_t cb_spawn(void (*body)(void *), void *env, uint64_t env_size, uint32_t res_ty)
{
    replay_out(me(), "threads");
    /* D-0269: from here on a function notes its objectless locals. */
    atomic_store_explicit(&cb_threaded, 1, memory_order_release);
    atomic_store_explicit(&cb_ret_notes, 1, memory_order_release);
    /* Each thread its own heap of small blocks from here on. */
    alloc_threads_on();
    /* The handle this returns is ended by: */
    if (!HOOK(HANDLE_END))
    {
        HOOK_SET(HANDLE_END, handle_destructor);
        HOOK_SET(THREADS_AT_END, threads_at_end);
    }
    /* D-0204: the thread's id, its record in the book and the count of
       running threads need no hold on the runtime; only the first spawn,
       which turns locking on (`go_multi`), enters it. */
    ENTERED_SCOPE e = ENT_GONE;
    if (!multi())
    {
        e = enter();
    }
    uint64_t tid = atomic_fetch_add_explicit(&NEXT_TID, 1, memory_order_acq_rel);
    if (sched_on())
    {
        sched_add(tid);
        SCHED_PENDING = true;
    }
    {
        Book *b = book();
        ThreadRec rec = {ST_RUNNING, 0, (uintptr_t)env, env_size, res_ty, 0, false, spawned_by_ending()};
        threadmap_insert(&b->threads, tid, rec, NULL);
        book_unlock();
    }
    spawn_holds_adopt(tid, (uintptr_t)env);
    atomic_fetch_add_explicit(&cb_live_threads, 1, memory_order_acq_rel);
    go_multi();
    Job job;
    job.tid = tid;
    job.body = body;
    job.env = env;
    job.after_stop = spawned_by_ending();
    job.lent = LENT_NEXT;
    LENT_NEXT = false;
    if (job.lent)
    {
        atomic_fetch_add_explicit(&LENT_RUNNING, 1, memory_order_acq_rel);
    }
    get_at(&job.at.f, &job.at.l);
    /* D-0202 phase 4: an OS thread that finished a job takes this one, if
       one waits; otherwise a new thread. */
    Idle *w = NULL;
    /* Round 11 (U5): not while the program ends. The stop of the world
       parked the idle threads with the others, for good: a job handed to
       one would never run, and the destructor that spawned it would wait
       at its join for ever. A thread of its own, as the first spawn's. */
    if (!job.after_stop)
    {
        plat_mutex_lock(&IDLE_LOCK);
        if (IDLE.n)
        {
            w = IDLE.p[--IDLE.n];
        }
        plat_mutex_unlock(&IDLE_LOCK);
    }
    if (w)
    {
        plat_mutex_lock(&w->m);
        w->job = job;
        w->has = true;
        plat_mutex_unlock(&w->m);
        plat_cond_signal(&w->cv);
    }
    else
    {
        Idle *n = (Idle *)cb_xcalloc(1, sizeof(Idle));
        plat_mutex_init(&n->m);
        plat_cond_init(&n->cv);
        worker_start *s = (worker_start *)cb_xmalloc(sizeof(worker_start));
        s->first = job;
        s->me = n;
        /* A program thread recurses as the main one does: a generous stack,
           reserved rather than committed (D-0077 checks its floor). */
        plat_thread t;
        size_t stack = sizeof(void *) == 8 ? ((size_t)64 << 20) : ((size_t)16 << 20);
        if (plat_thread_spawn(&t, worker, s, stack) == 0)
        {
            plat_thread_detach(t);
        }
        else
        {
            free(s);
            free(n);
        }
    }
    (void)e;
    return tid;
}

static void run_job(Job job);

/* An OS thread: its first job, then each one handed to it while it waits
   in `IDLE`. Every job starts as a new thread did and leaves nothing
   behind. */
static void worker(void *arg)
{
    worker_start *s = (worker_start *)arg;
    Job job = s->first;
    Idle *self = s->me;
    free(s);
    /* Update 220 (F12): a program thread, which a stop of the world parks. */
    plat_stop_join(job.after_stop);
    set_stack_floor();
    thread_known();
    for (;;)
    {
        if (job.after_stop)
        {
            plat_stop_unpark();
        }
        run_job(job);
        plat_mutex_lock(&IDLE_LOCK);
        if (IDLE.n >= IDLE_MAX)
        {
            plat_mutex_unlock(&IDLE_LOCK);
            free(self);
            alloc_thread_end();
            thread_locals_free();
            plat_unwatch_stack();
            plat_stop_leave();
            return;
        }
        idlevec_push(&IDLE, self);
        plat_mutex_unlock(&IDLE_LOCK);
        plat_mutex_lock(&self->m);
        while (!self->has)
        {
            plat_cond_wait(&self->cv, &self->m);
        }
        job = self->job;
        self->has = false;
        plat_mutex_unlock(&self->m);
    }
}

TState *tstate_new(void)
{
    TState *t = (TState *)cb_xcalloc(1, sizeof(TState));
    t->dloc.f = NOLOC;
    t->dloc.l = 0;
    return t;
}

void tstate_free(TState *t)
{
    for (size_t i = 0; i < t->stack.n; i++)
    {
        Entry *e = &t->stack.p[i];
        if (e->kind == E_FRAME)
        {
            u64vec_free(&e->u.owned);
        }
        else
        {
            u64vec_free(&e->u.s.temps);
            u64vec_free(&e->u.s.toks);
        }
    }
    entryvec_free(&t->stack);
    sizevec_free(&t->scopes);
    for (size_t i = 0; i < t->inflight.n; i++)
    {
        Inflight *f = infq_at(&t->inflight, i);
        if (f->kind == IF_DATUM)
        {
            u64vec_free(&f->datum);
        }
    }
    free(t->inflight.p);
    locvec_free(&t->pend);
    notevec_free(&t->notes);
    free(t->box_more);
    free(t->chain);
    held_free(t);
    free(t->lib_fault);
    free(t);
}

static void run_job(Job job)
{
    TID = job.tid;
    {
        Book *b = book();
        map_u64_insert(&b->os, job.tid, netio_os_thread(), NULL);
        book_unlock();
    }
    if (sched_on())
    {
        sched_wait(job.tid, sched_lock());
    }
    /* D-0202: the thread's own heap. */
    {
        Entered e = enter();
        uint8_t h = claim_heap(rt());
        HEAP = h;
        set_heap(rt(), h);
        entered_drop(e);
    }
    TState *own = tstate_new();
    set_at(job.at.f, job.at.l);
    TSP = own;
    held_register(job.tid, own);
    LENT_ME = job.lent;
    job.body(job.env);
    if (job.lent)
    {
        LENT_ME = false;
        atomic_fetch_sub_explicit(&LENT_RUNNING, 1, memory_order_acq_rel);
    }
    /* Report 385: a channel napper this thread owes a wake-up, and its
       place among a channel's waiters that are up. */
    chan_thread_end();
    /* Report 315: its list of held mutexes no longer found by others. */
    held_unregister(job.tid);
    Entered e = enter();
    atomic_fetch_sub_explicit(&cb_live_threads, 1, memory_order_acq_rel);
    /* D-0202: its heap is free for another thread once empty; used by one
       thread again, it is no longer shared. */
    size_t h = HEAP;
    if (h != 0)
    {
        Rt *r = rt();
        uint64_t u = r->heap_users.p[h];
        r->heap_users.p[h] = u ? u - 1 : 0;
        if (r->heap_users.p[h] <= 1)
        {
            atomic_store_explicit(&HEAP_SHARED[h], false, memory_order_release);
        }
    }
    /* `live` counts the main thread: 1 is none spawned still running. */
    if (atomic_load_explicit(&cb_live_threads, memory_order_acquire) == 1)
    {
        atomic_store_explicit(&SOLO_PENDING, true, memory_order_relaxed);
    }
    TSP = NULL;
    cb_notes_mine = NULL;
    tstate_free(own);
    entered_drop(e);
    {
        Book *b = book();
        map_u64_remove(&b->os, job.tid, NULL);
        book_unlock();
    }
    if (sched_on())
    {
        sched_leave(job.tid);
    }
    /* Update 219: the small blocks this job's heap holds, to every thread. */
    alloc_job_end();
}

/* `[Thread-Body-Done]`: the result (and its object, for a resource) is in
   the block, waiting to be claimed. */
void cb_thread_done(uint64_t res_obj)
{
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, me());
        if (t)
        {
            t->status = ST_DONE;
            t->res_obj = res_obj;
        }
        /* `[Deadlock]` (b) is judged over the threads still running: one
           fewer now, and the rest may all wait (D-0219). */
        book_find_deadlock(b);
        book_unlock();
    }
    signal_key(me());
}

/* A resource argument waiting in a spawned thread's block: detached from
   the spawning statement, owned by nothing until the new thread sends it
   to the callee. */
void cb_hold(uint64_t obj)
{
    ENTERED_SCOPE e = enter();
    detach(rt(), obj);
    (void)e;
}

/* The argument block's references stop being occurrences once the call
   that received them has returned. */
void cb_env_forget(void *addr, uint64_t size)
{
    ENTERED_SCOPE e = enter();
    forget_slots(rt(), (uintptr_t)addr, size);
    (void)e;
}

/* The spawned callee, a `fn` value, is destroyed once its call is over. */
void cb_drop_fn(void *handle)
{
    /* D-0355 (finding 095-1): an empty slot, or a fn item's box (made once,
       never changed or freed, owning nothing), ends with nothing done and
       no hold on the runtime taken; a plain box (`cb_fn_box_plain`) as
       `cb_drop_value` ends one. Not under a schedule, whose points the
       runtime's entries are: the same points as before. */
    if (!sched_on())
    {
        if (handle == NULL)
        {
            return;
        }
        uint32_t fl = __atomic_load_n(&((CbFnBox *)handle)->flags, __ATOMIC_RELAXED);
        if (fl & FN_ITEM)
        {
            return;
        }
        if ((fl & FN_PLAIN) && !atomic_load_explicit(&RECORD_FULL, memory_order_relaxed) && !replay_on())
        {
            fn_plain_drop((CbFnBox *)handle);
            return;
        }
    }
    ENTERED_SCOPE e = enter();
    drop_fn_handle((uintptr_t)handle);
    (void)e;
}

static bool done_ready(Book *b, void *ctx)
{
    uint64_t tid = *(uint64_t *)ctx;
    ThreadRec *t = threadmap_get(&b->threads, tid);
    return !t || t->status != ST_RUNNING;
}

void wait_done(uint64_t tid)
{
    Wait w = {W_JOIN, tid, 0};
    wait_until(tid, w, done_ready, &tid);
}

/* The block's remaining references stop being occurrences, the block is
   freed, and the result counts as taken. */
void free_env(uint64_t tid)
{
    /* Update 219: the thread is joined; what its spawn lent ends. */
    spawn_holds_end(tid);
    Rt *r = rt();
    uintptr_t env;
    uint64_t size;
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        if (!t)
        {
            book_unlock();
            return;
        }
        env = t->env;
        size = t->env_size;
        book_unlock();
    }
    forget_slots(r, env, size);
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        if (t)
        {
            t->status = ST_TAKEN;
            t->env = 0;
        }
        book_unlock();
    }
    if (env != 0)
    {
        uint64_t raw;
        plat_mutex_lock(&ENV_LOCK);
        bool had = map_u64_remove(&ENV_LAYOUTS, env, &raw);
        plat_mutex_unlock(&ENV_LOCK);
        if (had)
        {
            free((void *)(uintptr_t)raw);
        }
    }
}

/* `[Join]`: waits, claims the result into `dst` (its object, if any,
   moving with it into this statement), and frees the block. Returns the
   result's object, or 0. */
uint64_t cb_join(uint64_t tid, void *dst)
{
    ENTERED_SCOPE e = enter();
    (void)e;
    ts()->joining = tid;
    wait_done(tid);
    ts()->joining = 0;
    /* D-0204: `[Join-Failed]`: the thread's contained fault, raised again
       here. */
    bool failed = false;
    uint64_t fid = 0;
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        if (t && t->status == ST_FAILED)
        {
            failed = true;
            fid = t->failed;
        }
        book_unlock();
    }
    if (failed)
    {
        free_env(tid);
        forget_thread(tid);
        reraise(fid);
    }
    Rt *r = rt();
    uintptr_t env;
    uint32_t res_ty;
    uint64_t res_obj;
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        if (!t || t->status != ST_DONE)
        {
            book_unlock();
            cbrt_internal("join of a thread whose result was already taken");
        }
        env = t->env;
        res_ty = t->res_ty;
        res_obj = t->res_obj;
        book_unlock();
    }
    uint64_t size = rt_typ(r, res_ty)->size;
    if (size > 0)
    {
        memcpy(dst, (const void *)env, (size_t)size);
    }
    res_obj = res_obj != 0 ? migrate(r, res_obj) : 0;
    if (res_obj != 0)
    {
        cb_move_to(res_obj, dst);
        Rt *r2 = rt();
        size_t scope = top_scope(r2);
        stamp_temp(r2, res_obj, scope);
    }
    else
    {
        rekey_slots(r, env, (uintptr_t)dst, size);
    }
    free_env(tid);
    /* Report 236: the handle is consumed: its record leaves the book now,
       not when a handle's destructor (which a decided program does not run
       for a joined handle) finds it. */
    forget_thread(tid);
    return res_obj;
}

/* `[Handle-Destructor]`: waits; an unclaimed result is discarded. During a
   fault's (or `exit`'s) unwind nothing waits: the other threads take no
   further steps (`[Fault-Unwind]`); the thread is abandoned with the
   process. */
void handle_destructor(uint64_t tid)
{
    /* Update 220 (F12, reports I01, I05, N01): while the program ends, a
       thread that was running when the world stopped is parked for good:
       its handle's end waits for nothing. One that the unwinding thread
       started since (a destructor's `spawn`) runs, and is joined as at any
       handle's end. */
    if (rt()->unwinding)
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        bool after = t != NULL && t->after_stop;
        if (!after)
        {
            threadmap_remove(&b->threads, tid, NULL);
            book_unlock();
            return;
        }
        book_unlock();
    }
    /* Report 134: the handle is destroyed on the thread it names (the
       thread held it, through an `Arc`): waiting would be waiting for
       itself. Nothing waits for the thread now but the program's end
       (`threads_at_end`), which raises a failure of it. */
    if (tid == me())
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        if (t)
        {
            t->self_owned = true;
        }
        book_unlock();
        return;
    }
    /* D-0204: while a contained fault unwinds this thread, its threads are
       cancelled first, then waited for: none outlives its handle. */
    bool unwinding = ts_raw()->cunwind;
    if (unwinding)
    {
        request_cancel(tid);
        wait_done(tid);
    }
    else
    {
        /* Report I04 (Update 220): a fault that ends this wait (a cancel of
           this thread, `diag.deadlock`) finds the handle here, mid-way
           through its end: the contained unwind cancels its thread and
           waits for it first (`contained_fault`). */
        uint64_t was = ts()->joining;
        ts()->joining = tid;
        wait_done(tid);
        ts()->joining = was;
    }
    Rt *r = rt();
    uint32_t status;
    uint64_t fid, res_obj;
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        if (!t)
        {
            book_unlock();
            return;
        }
        status = t->status;
        fid = t->failed;
        res_obj = t->res_obj;
        book_unlock();
    }
    /* D-0340 §6: a handle ended without `join` whose thread gave a
       `Result`'s `Err` loses it: that is the fault `diag.result-discarded`
       (a handle binding is refused statically; one in a container is
       decided here). */
    bool discarded = false;
    if (status == ST_DONE && !unwinding)
    {
        uintptr_t at = 0;
        uint32_t rty = NOTYPE;
        if (res_obj != 0)
        {
            Obj *o = objs_get(r, res_obj);
            if (o != NULL)
            {
                at = o->addr;
                rty = o->ty;
            }
        }
        else
        {
            Book *b = book();
            ThreadRec *t = threadmap_get(&b->threads, tid);
            if (t)
            {
                at = t->env;
                rty = t->res_ty;
            }
            book_unlock();
        }
        if (at != 0 && rty != NOTYPE)
        {
            TypeInfo *info = rt_typ(r, rty);
            if (info->kind == K_ENUM && info->name != NULL && strncmp(info->name, "std__Result_L", 13) == 0 && enum_tag(info, at) == 1)
            {
                discarded = true;
            }
        }
    }
    if (status == ST_DONE && res_obj != 0 && objs_get(r, res_obj) != NULL)
    {
        destroy_obj(res_obj, 0);
    }
    /* D-0315 (step 4): a decided program's result whose end frees memory
       alone came back as its bytes, with no object (`cb_thread_done(0)`):
       unclaimed, it ends by its type's drop (the block holds it first). */
    if (status == ST_DONE && res_obj == 0 && atomic_load_explicit(&DECIDED_PROGRAM, memory_order_relaxed))
    {
        bool found = false;
        uintptr_t env = 0;
        uint32_t res_ty = 0;
        {
            Book *b = book();
            ThreadRec *t = threadmap_get(&b->threads, tid);
            if (t)
            {
                found = true;
                env = t->env;
                res_ty = t->res_ty;
            }
            book_unlock();
        }
        if (found && env != 0 && rt_typ(r, res_ty)->is_resource)
        {
            drop_in_place(env, res_ty, 0);
        }
    }
    if (status == ST_DONE || status == ST_FAILED)
    {
        free_env(tid);
    }
    bool asked;
    {
        Book *b = book();
        asked = hset_has(&b->cancel, tid);
        book_unlock();
    }
    {
        Book *b = book();
        threadmap_remove(&b->threads, tid, NULL);
        book_unlock();
    }
    /* A failure nobody took is the destroyer's, raised again here -- unless
       this thread is unwinding already, or asked for the stop. */
    if (status == ST_FAILED)
    {
        bool cancelled;
        {
            Book *b = book();
            const char *raw = b->failures.p[fid].raw;
            cancelled = strncmp(raw, "diag.thread-cancelled", 21) == 0;
            book_unlock();
        }
        if (!unwinding && !(asked && cancelled))
        {
            reraise(fid);
        }
        Book *b = book();
        failure_free(b, fid);
        book_unlock();
    }
    /* Update 220: raised once the handle has ended (its thread's result
       destroyed, its environment freed, the thread forgotten): raised
       first, it left what the thread was lent still recorded as lent, and
       the unwind then found the lender aliased. */
    if (discarded)
    {
        cb_fault("diag.result-discarded", 0, 0);
    }
}

/* Reports 070, 169: a contained failure in a few words, for a fault it
   caused in another thread: "`diag.x`: its message, at FILE:LINE". Under
   the book's lock. */
void failure_brief(cb_buf *b, Book *bk, uint64_t fid)
{
    if (fid >= bk->failures.n || bk->failures.p[fid].raw == NULL)
    {
        cb_buf_str(b, "a fault");
        return;
    }
    Failure *f = &bk->failures.p[fid];
    fault_brief(b, f->raw, f->file, f->line);
}

/* The same of a fault's raw text and location. */
void fault_brief(cb_buf *b, const char *raw, uint32_t file, uint32_t line)
{
    const char *sep = strchr(raw, DETAIL_SEP);
    cb_buf_str(b, "`");
    cb_buf_put(b, raw, sep ? (size_t)(sep - raw) : strlen(raw));
    cb_buf_str(b, "`");
    if (sep)
    {
        /* D-0355 (finding 021-2): the message's first line, without its notes. */
        const char *notes = strchr(sep + 1, NOTE_SEP);
        cb_buf_str(b, " (");
        cb_buf_put(b, sep + 1, notes ? (size_t)(notes - (sep + 1)) : strlen(sep + 1));
        cb_buf_str(b, ")");
    }
    Rt *r = rt();
    if (file != NOLOC && file < r->nfiles)
    {
        char at[64];
        snprintf(at, sizeof at, ":%u", (unsigned)line);
        cb_buf_str(b, " at ");
        cb_buf_str(b, r->files[file]);
        cb_buf_str(b, at);
    }
}

/* Report 238: a failure nothing can name any more (raised again, or
   discarded, or its `ThreadFailure` dropped): its texts freed and its
   index free for the next failure. */
void failure_free(Book *b, uint64_t fid)
{
    if (fid >= b->failures.n || b->failures.p[fid].raw == NULL)
    {
        return;
    }
    Failure *f = &b->failures.p[fid];
    free(f->raw);
    free(f->text);
    f->raw = NULL;
    f->text = NULL;
    u64vec_push(&b->free_failures, fid);
}

/* Report 236: a thread's record leaves the book once its handle is
   consumed. */
static void forget_thread(uint64_t tid)
{
    spawn_holds_end(tid);
    Book *b = book();
    threadmap_remove(&b->threads, tid, NULL);
    hset_remove(&b->cancel, tid, NULL);
    hset_remove(&b->lent, tid, NULL);
    book_unlock();
}

/* Report 134 (`[Terminate-Ok]`: no other thread is live at the end): the
   threads still running when `main` has returned are those whose handle
   no frame of the main thread owns (one the thread held itself, through an
   `Arc`): each is waited for, and a failure of one is the program's. */
static void threads_at_end(void)
{
    for (;;)
    {
        uint64_t tid = 0;
        uint64_t fid = 0;
        bool failed = false;
        {
            Book *b = book();
            for (size_t i = 0; i < b->threads.cap; i++)
            {
                if (!b->threads.used[i])
                {
                    continue;
                }
                ThreadRec *t = &b->threads.e[i].v;
                if (t->status == ST_RUNNING)
                {
                    tid = b->threads.e[i].k;
                    break;
                }
                if (t->status == ST_FAILED && t->self_owned)
                {
                    tid = b->threads.e[i].k;
                    fid = t->failed;
                    failed = true;
                    break;
                }
            }
            book_unlock();
        }
        if (tid == 0)
        {
            return;
        }
        if (failed)
        {
            forget_thread(tid);
            reraise(fid);
        }
        ENTERED_SCOPE e = enter();
        (void)e;
        wait_done(tid);
        bool keep = false;
        {
            Book *b = book();
            ThreadRec *t = threadmap_get(&b->threads, tid);
            keep = t && t->status == ST_FAILED && t->self_owned;
            book_unlock();
        }
        if (!keep)
        {
            free_env(tid);
            forget_thread(tid);
        }
    }
}

/* A contained failure raised again in this thread (`[Join-Failed]`): the
   same fault, at its own location. */
CB_NORET void reraise(uint64_t fid)
{
    char *raw;
    uint32_t file, line;
    {
        Book *b = book();
        Failure *f = &b->failures.p[fid];
        size_t n = strlen(f->raw);
        raw = (char *)cb_xmalloc(n + 1);
        memcpy(raw, f->raw, n + 1);
        file = f->file;
        line = f->line;
        failure_free(b, fid);
        book_unlock();
    }
    fault_owned(raw, file, line);
}

/* D-0204: `std::try_join`'s and `std::is_finished`'s primitive: 0 while
   the thread runs, 1 when it finished, its failure's id plus 2 when it
   failed. Mode 0 waits for the end and takes a failure; mode 1 only
   looks. */
uint64_t cb_join_status(uint64_t tid, uint8_t mode)
{
    if (mode == 1)
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        uint64_t v = 1;
        if (t && t->status == ST_FAILED)
        {
            v = t->failed + 2;
        }
        else if (t && t->status == ST_RUNNING)
        {
            v = 0;
        }
        book_unlock();
        return v;
    }
    ENTERED_SCOPE e = enter();
    (void)e;
    if (mode == 0)
    {
        ts()->joining = tid;
        wait_done(tid);
        ts()->joining = 0;
    }
    bool has = false;
    ThreadRec st;
    {
        Book *b = book();
        ThreadRec *t = threadmap_get(&b->threads, tid);
        if (t)
        {
            has = true;
            st = *t;
        }
        book_unlock();
    }
    if (has && st.status == ST_FAILED)
    {
        if (mode == 0)
        {
            free_env(tid);
        }
        return st.failed + 2;
    }
    if (has && st.status == ST_RUNNING)
    {
        return 0;
    }
    return 1;
}

/* D-0204: `cancel(&h)`: the thread's current or next wait faults
   (`diag.thread-cancelled`), unless it was lent an exclusive reference. */
void cb_cancel(uint64_t tid)
{
    request_cancel(tid);
}

/* Marks `tid` cancelled and wakes it: a runtime wait through its event key,
   a socket wait through its OS thread (under the book's lock, so the
   thread cannot have ended in between). */
void request_cancel(uint64_t tid)
{
    atomic_fetch_add_explicit(&CANCELS, 1, memory_order_acq_rel);
    bool has;
    uint64_t key = 0;
    {
        Book *b = book();
        hset_add(&b->cancel, tid);
        uint64_t *t = map_u64_get(&b->os, tid);
        if (t)
        {
            netio_wake_thread(*t);
        }
        uint64_t *k = map_u64_get(&b->wake, tid);
        has = k != NULL;
        if (k)
        {
            key = *k;
        }
        book_unlock();
    }
    if (has)
    {
        signal_key(key);
    }
}

/* D-0204: a spawned thread's trampoline gives the runtime the buffer its
   `setjmp` filled: a contained fault's unwind ends there. */
void cb_thread_jmp(void *jb)
{
    jump_plainly(jb);
    ts()->jmp = (uintptr_t)jb;
}

typedef struct
{
    Rt *r;
    bool lent;
} lent_ctx;

static void lent_each(uint64_t t, void *c)
{
    lent_ctx *x = (lent_ctx *)c;
    /* A guard's lock path is not lent, and stays its locking thread's
       (D-0240): holding one does not make the thread lent (CHG-0304). */
    PathRec *p = paths_get(x->r, t);
    if (p && p->exclusive && !p->has_lock_of)
    {
        x->lent = true;
    }
}

/* D-0204: as the thread starts, whether it was lent an exclusive
   reference: one held in its argument block, or in the captures of the
   closure it runs. */
void cb_thread_start(void *env, uint64_t size, void *h)
{
    ENTERED_SCOPE e = enter();
    (void)e;
    Rt *r = rt();
    lent_ctx c = {r, false};
    uintptr_t lo = (uintptr_t)env;
    slots_each_in(r, lo, lo + (uintptr_t)size, lent_each, &c);
    if (h && map_u64_has(&r->fn_boxes, (uint64_t)(uintptr_t)h))
    {
        const CbFnBox *b = (const CbFnBox *)h;
        uintptr_t d = (uintptr_t)b->data;
        slots_each_in(r, d, d + (uintptr_t)rt_typ(r, b->ty)->size, lent_each, &c);
    }
    if (c.lent)
    {
        uint64_t m = me();
        Book *b = book();
        hset_add(&b->lent, m);
        book_unlock();
    }
}

/* D-0204: this thread locked a mutex whose interior may hold an exclusive
   reference: it may now change data that is not its own, so it is never
   cancelled and its fault is not contained. */
void cb_thread_lent(void)
{
    uint64_t m = me();
    if (m != 1)
    {
        Book *b = book();
        hset_add(&b->lent, m);
        book_unlock();
    }
}

/* D-0204: the trampoline's last step after a contained fault: the thread's
   result is the failure. */
void cb_thread_failed(void)
{
    restore_stack_floor();
    /* Update 219: a line of standard input it left half read. */
    fileio_line_abandon();
    TState *t = ts();
    uint64_t fid = t->has_failed ? t->failed : 0;
    t->has_failed = false;
    t->failed = 0;
    {
        Book *b = book();
        ThreadRec *rec = threadmap_get(&b->threads, me());
        if (rec)
        {
            rec->status = ST_FAILED;
            rec->failed = fid;
        }
        book_find_deadlock(b); /* as `cb_thread_done` (D-0219) */
        book_unlock();
    }
    signal_key(me());
}

/* D-0204: `std::task_op`: a contained failure's report (op 0) or its
   diagnostic's name (op 1), at most `cap` bytes at `out`; the whole length
   back. */
int64_t cb_task_op(uint64_t op, uint64_t id, void *out, uint64_t cap)
{
    /* Report 238: op 2, the failure's `ThreadFailure` is dropped. */
    if (op == 2)
    {
        Book *b = book();
        failure_free(b, id);
        book_unlock();
        return 0;
    }
    cb_buf text = {0};
    {
        Book *b = book();
        if (id < b->failures.n && b->failures.p[id].raw != NULL)
        {
            Failure *f = &b->failures.p[id];
            if (op == 0)
            {
                cb_buf_str(&text, f->text ? f->text : "");
            }
            else
            {
                const char *s = f->raw;
                const char *sep = strchr(s, '\x01');
                cb_buf_put(&text, s, sep ? (size_t)(sep - s) : strlen(s));
            }
        }
        book_unlock();
    }
    if ((uint64_t)text.n <= cap && text.n)
    {
        memcpy(out, text.p, text.n);
    }
    int64_t n = (int64_t)text.n;
    cb_buf_free(&text);
    return n;
}

/* ---- channels' event counts (spec/19 §3, D-0063) ---- */

uint64_t event_key(uint64_t id)
{
    return id | (1ull << 62);
}

typedef struct
{
    uint64_t id;
    uint64_t seen;
    bool is_main;
    /* Set when the wait ends because the main thread waits alone
       (`[Channel-Deadlock]`), not because the count moved. */
    bool alone;
} event_ctx;

static bool event_ready(Book *b, void *ctx)
{
    event_ctx *c = (event_ctx *)ctx;
    if (event_count(c->id) != c->seen)
    {
        return true;
    }
    if (c->is_main && !hset_has(&b->deadlocked, 1))
    {
        for (size_t i = 0; i < b->threads.cap; i++)
        {
            if (b->threads.used[i] && b->threads.e[i].v.status == ST_RUNNING)
            {
                return false;
            }
        }
        c->alone = true;
        return true;
    }
    return false;
}

/* Report 132: a waiter's wake-up after a change made with no lock of the
   book: the book is taken and let go, so a waiter that found nothing changed
   under it has registered for the signal (`wait_until`), and then the key
   is signalled. (An event count's waiters are the book's only under a
   schedule.) */
static void wake_waiters(uint64_t key)
{
    Book *b = book();
    (void)b;
    book_unlock();
    signal_key(key);
}

/* ---- report 385 (Update 219): how a channel's waiters wait and are woken ----

   A channel has two counts: `can_recv`, which every put moves and receivers
   wait on, and `can_send`, which every take moves and senders wait on
   (`close` moves both). The two sides are one piece of code; below "value"
   stands for what a side waits for (a value for receivers, room for
   senders), "put" for the change that brings one, "take" for the side's own
   step that uses one up.

   A waiter of a native send or receive (`cb_chan_wait`) is *awake for the
   ring* while it spins on the count, or has been woken (it took a token, was
   claimed, or left a nap for the ring) and is not yet back from its wait.
   Otherwise it *sleeps* in the kernel (`word_wait`), in one of three ways:
   - the side's *napper*: the last waiter of the side that went to sleep
     after working (`self`), for its first naps (NAP_NS each): it looks at
     both counts after each nap;
   - the side's *watch*: a waiter that was woken and found the value gone,
     or found another already spinning for it, or a napper that saw others
     serve the side; it naps too, on a word of its own, for as long as the
     counts move;
   - *deep*: on the token word, with no time-out but the book's.

   INVARIANT. Whenever the ring holds a value and a waiter of that side
   sleeps, (a) a waiter of the side is awake for the ring, or (b) the side's
   napper or its watch is on duty. Under (a) the value is taken as soon as
   that waiter has the lock; under (b) within two naps unless it is taken
   before. So no value waits on a sleeper that nobody is going to wake.

   What keeps it, and what each rule is for:
   R1. A put that finds sleepers and none awake (`cb_chan_wake`, `signal`):
       the napper claimed, if the side has one -- unless it went to sleep
       on the putter's own processor, or the putter met a napper asleep a
       moment ago (a stream of values): then nothing, and the putter owes
       it the wake-up (R5); nothing where the watch is on duty and has seen
       the side served (`cover`: takes during its last nap, and a waiter of
       the side up, that is, back from a wait and not asleep since); else
       one wake-up token. (b) holds where nothing is done, (a) after a
       claim or a token.
   R2. A take that leaves values behind, with sleepers of its own side and
       none awake (`cb_chan_wake`, `pass`): nothing where the napper or the
       watch is on duty (b); else one token (a). A waiter awake for the
       ring stops being so only by coming back to the lock, where it takes
       a value -- R2 then speaks for what it leaves -- or finds none and
       waits again (R4).
   R3. A napper or the watch sees to it that a waiter goes to the ring
       when values wait that waited a whole nap, or wait with no take
       during the nap or within WATCH_VERIFY_NS of its end: the napper goes
       itself; the watch hands out a token and stays on duty where a deep
       sleeper takes it, and goes itself otherwise. Either way a waiter is
       awake for the ring (a), and R2 covers what its take leaves. A
       napper or the watch leaves for a deep sleep only after looking at
       both counts again once the duty is given up: a put or a take that
       counted on it moved one, and then it goes to the ring instead.
   R4. A waiter that will sleep says so first (`sleepers`) and then looks
       at the count once more; the changer moves the count first and then
       reads `sleepers`. Both are sequentially consistent, so the waiter
       sees the change or the changer sees the sleeper. A spinner counts
       itself a sleeper before it stops counting as a spinner.
   R5. A thread that must wait -- on a channel (`cb_chan_wait`), for a
       thread, a mutex, input (`chan_settle`) -- first claims the napper it
       owes a wake-up, and a waiter of a channel the napper of the
       channel's other side; and a waiter whose spin failed hands the other
       side a token whatever its watch saw (`chan_starved`: nothing moved
       there for the length of the spin). Not needed for the invariant
       (the napper comes by itself; the watch looks); it is R1's wake-up
       made at the moment it costs least. A thread woken on its waker's
       processor runs at once in its place, so a wake-up at the first value
       of a batch hands the processor over after one value (two switches a
       value, measured on a loaded machine, where the system puts the two
       threads on one processor), and one made when the waker must wait
       anyway hands it over after a whole ring.
   Tokens. A token is taken exactly once (`token_take`), and no deep
       sleeper goes to sleep while one is there (the sleep is on the token
       word and expects it without tokens); the watch is woken for one
       where no deep sleeper was (`event_token`) and takes one that a whole
       nap left there. So a token handed out while such a sleeper exists is
       a waiter awake for the ring, or the watch on duty with a token to
       take within a nap. Taking it marks the taker as arriving in the same
       word, in one step. A napper is claimed through the side's `self`
       (its cell taken out by one compare-and-swap, so by one claimer,
       which counts it arriving before it tells it).
   Processors. A waker that goes on running leaves its processor's number
       (`wake_from`); the thread it woke, if the system put it there, moves
       itself to another (`woken_leave`). A waker about to sleep leaves
       none: the woken thread takes its place.
   The generic class (`event_op` 2 and 5: `recv_timeout_ms`, channels of
       types with no native send and receive, any wait under a schedule or
       with no second thread) is never counted awake and is woken, all of
       it, by every change; `event_op` 3 (`close`, the generic bodies' puts
       and takes) wakes every sleeper of every class.
   The book. A deep sleeper registers its wait (`[Deadlock]`, cancel) after
       EVENT_NAP_NS asleep, and asks the book again every 50 ms and when a
       cancel or a deadlock found signals its key, as every blocking wait
       does. Its registered count is brought up to date at each round while
       no token is about: by the invariant the ring then holds nothing for a
       side whose threads all sleep registered, so "the count has not moved
       and no token is about" (`book_still_waits`) means stuck. Nappers, the
       watch and spinners are not registered: a program is found deadlocked
       once they have gone deep (the napper after NAPPER_NAPS naps without a
       change, the watch after WATCH_IDLE_NS).
   Naps need a system whose timed waits end within a fraction of a
       millisecond of the time asked (`plat_nap_ok`: not Windows, whose
       waits count in milliseconds and end up to a clock tick late). Where
       it does not, nobody naps: a waiter sleeps deep at once, there is no
       napper and no watch, and R1 and R2 hand out a token whenever none is
       awake.

   Why a wake-up is rationed: on the machine this was measured on, waking a
   sleeping thread costs the waker 6-15 us and the sleeper runs 20-40 us
   later; a job through a channel takes 0.4 us. A pool whose one running
   worker keeps the ring served must not wake the others at all. */

/* How long a native waiter spins before it sleeps: about what a sleep and
   its wake-up cost the two threads, so a spin that fails loses at most as
   much again. */
#define EVENT_SPIN_NS 40000u
/* How long a deep sleeper sleeps before it registers in the book. */
#define EVENT_NAP_NS 1000000u
/* A nap, and the watch's longest (its nap doubles while the side is
   served: each nap's end is a thread put on a processor the working
   threads may be using; a side that stops being served while its feeder
   still runs is seen sooner, by the feeder, `chan_starved`). */
#define NAP_NS 100000u
#define WATCH_NAP_MAX_NS 2000000u
/* How long a napper or the watch looks for a take when values wait at a
   nap's end (a taker that is waking another thread is away about this
   long). */
#define WATCH_VERIFY_NS 20000u
/* The watch goes deep after this long without a change of either count;
   the napper after this many naps. */
#define WATCH_IDLE_NS 5000000u
#define NAPPER_NAPS 3u
/* A napper's cell, on its own stack: what it sleeps on, and what whoever
   takes it out of the side's `self` writes there. */
enum
{
    NAP_ASLEEP = 0,
    NAP_CLAIMED = 1,
    NAP_REPLACED = 2
};
typedef struct
{
    _Atomic uint32_t state;
} NapCell;
/* What `self` holds while a claimer has taken the napper's cell out and has
   not yet counted it arriving (`nap_claim`). */
#define NAP_BUSY ((uintptr_t)1)

/* The count this thread last came back from woken (`cb_chan_wait`): if its
   next wait is on the same count in the same call, it was woken for a value
   another took. */
static __thread uint64_t EV_ARRIVED;
/* The count whose napper this thread last left a value to without waking
   it (R1), or 0: claimed when this thread must wait (R5). */
static __thread uint64_t EV_OWED;
/* The count this thread is counted up on (`up`): it came back from a wait
   on it and has not gone to sleep on it since. */
static __thread uint64_t EV_UP;
/* When this thread last put a value for a napper it found asleep (R1), and
   how soon after that the next such put counts as a stream: sooner than a
   waiter spins. (Values further apart find the waiter asleep each time
   and are worth a wake-up each; closer together they would cost the putter
   a wake-up a value for a waiter that sleeps again at once.) */
#define NAP_BURST_NS EVENT_SPIN_NS
static __thread uint64_t NAP_MET_NS;
/* When this thread last moved itself off its waker's processor
   (`woken_leave`), when it last asked a thread it woke to (`chan_feed`),
   and how often either may be. */
#define CPU_LEAVE_EVERY_NS 2000000u
static __thread uint64_t CPU_LEFT_NS;
static __thread uint64_t CPU_ASKED_NS;
/* Whether waiters nap (see "Naps need" above). */
static bool naps_ok(void)
{
    return plat_nap_ok() != 0;
}

/* One token of `e` taken, if there is one: the taker counts as arriving
   from the same step on. */
static bool token_take(CbEvent *e)
{
    uint32_t w = atomic_load_explicit(&e->tokens, memory_order_seq_cst);
    while ((w & EV_TOKENS) != 0)
    {
        if (atomic_compare_exchange_weak_explicit(&e->tokens, &w, w - 1 + EV_ARRIVING, memory_order_seq_cst, memory_order_seq_cst))
        {
            return true;
        }
    }
    return false;
}

/* What a waker leaves for the waiter it wakes on `e`: its own processor
   when it goes on running (`keep`: the woken thread, if the system put it
   on that processor, moves off it, `woken_leave`), nothing when it is about
   to sleep and the processor is free for the woken thread. */
static void wake_from(CbEvent *e, bool keep)
{
    atomic_store_explicit(&e->wake_cpu, keep ? (uint16_t)plat_cpu_now() : (uint16_t)PLAT_CPU_UNKNOWN, memory_order_relaxed);
}

/* One token to the sleepers of `e`, and one of them woken: a deep sleeper
   if one sleeps on the token word, else the watch (which sleeps on its own
   word, so that it keeps its duty while deep sleepers can take the token).
   `keep` as `wake_from`. */
static void event_token(CbEvent *e, bool keep)
{
    wake_from(e, keep);
    atomic_fetch_add_explicit(&e->tokens, 1, memory_order_seq_cst);
    if (word_wake(&e->tokens, false) != 1 && atomic_load_explicit(&e->watch, memory_order_seq_cst) != 0)
    {
        (void)word_wake(&e->watch, true);
    }
}

/* Whether a native waiter of `e` is awake for the ring: a token about, a
   woken waiter arriving, or a spinner. */
static bool event_awake(CbEvent *e)
{
    return atomic_load_explicit(&e->tokens, memory_order_seq_cst) != 0 || atomic_load_explicit(&e->spinners, memory_order_seq_cst) != 0;
}

/* Whether native waiters of `e` sleep and none is awake for the ring. */
static bool event_asleep(CbEvent *e)
{
    uint32_t n = atomic_load_explicit(&e->sleepers, memory_order_seq_cst);
    return n != 0 && n > atomic_load_explicit(&e->gsleepers, memory_order_seq_cst) && !event_awake(e);
}

/* Whether the watch of `e` is on duty and has seen the side served, and a
   waiter of the side is up (came back from a wait and has not gone to sleep
   since: while none is, what the watch saw says nothing; when one is back,
   it holds again). */
static bool cover_valid(CbEvent *e)
{
    return atomic_load_explicit(&e->watch, memory_order_seq_cst) != 0 && atomic_load_explicit(&e->served, memory_order_seq_cst) != 0 &&
           atomic_load_explicit(&e->up, memory_order_seq_cst) != 0;
}

/* This thread is no longer up on the count it was up on (it goes to sleep
   on it, or waits on another). An ended count's place may have been given
   to a new channel: the count of waiters up is a hint, kept from going
   below nothing. */
static void up_end(void)
{
    if (EV_UP != 0)
    {
        CbEvent *e = event_at(EV_UP);
        EV_UP = 0;
        uint32_t n = atomic_load_explicit(&e->up, memory_order_seq_cst);
        while (n != 0 && !atomic_compare_exchange_weak_explicit(&e->up, &n, n - 1, memory_order_seq_cst, memory_order_seq_cst))
        {
        }
    }
}

/* This thread comes back from a wait on count `id`: it is up on it. */
static void up_begin(uint64_t id)
{
    if (EV_UP != id)
    {
        up_end();
        EV_UP = id;
        atomic_fetch_add_explicit(&event_at(id)->up, 1, memory_order_seq_cst);
    }
}

/* The napper of `e` claimed, if it has one: its cell taken out of `self`
   by one compare-and-swap (so by this thread alone), the napper counted
   arriving, told and woken. `self` holds NAP_BUSY from the swap until the
   napper counts as arriving, so that a put in between still finds the side
   seen to (R1) and hands out no token of its own. The cell is on the
   napper's stack and may be gone once it is told; the wake-up uses the
   address only. `keep` as `wake_from`. */
static bool nap_claim(CbEvent *e, bool keep)
{
    uintptr_t c = atomic_load_explicit(&e->self, memory_order_seq_cst);
    do
    {
        if (c == 0 || c == NAP_BUSY)
        {
            return false;
        }
    } while (!atomic_compare_exchange_weak_explicit(&e->self, &c, NAP_BUSY, memory_order_seq_cst, memory_order_seq_cst));
    wake_from(e, keep);
    atomic_fetch_add_explicit(&e->tokens, EV_ARRIVING, memory_order_seq_cst);
    /* A waiter that became the napper meanwhile put its cell there: kept. */
    uintptr_t busy = NAP_BUSY;
    (void)atomic_compare_exchange_strong_explicit(&e->self, &busy, 0, memory_order_seq_cst, memory_order_seq_cst);
    NapCell *cell = (NapCell *)c;
    atomic_store_explicit(&cell->state, NAP_CLAIMED, memory_order_seq_cst);
    (void)word_wake(&cell->state, true);
    return true;
}

/* R5 for a thread about to wait on something that is not a channel (a
   join, a mutex, input, a sleep): the napper it owes a wake-up claimed.
   And the thread is no longer up on the count it was up on: held here, it
   is not serving that channel (`cover_valid`). */
void chan_settle(void)
{
    uint64_t owed = EV_OWED;
    if (owed != 0)
    {
        EV_OWED = 0;
        (void)nap_claim(event_at(owed), false);
    }
    up_end();
}

/* A thread ends: R5 once more. */
void chan_thread_end(void)
{
    chan_settle();
}

/* A thread woken on `e` has come back from its wait. Where its waker went
   on running and the system put the woken thread on the waker's processor
   (on a loaded machine it does so often enough that a sender and a
   receiver, or a sender and the pool's surplus workers, end up taking
   turns on one processor for the rest of the run: measured), it moves
   itself to another (`plat_cpu_leave`), not more often than
   CPU_LEAVE_EVERY_NS. */
static void woken_leave(CbEvent *e)
{
    uint32_t from = atomic_load_explicit(&e->wake_cpu, memory_order_relaxed);
    if (from != PLAT_CPU_UNKNOWN && from == plat_cpu_now())
    {
        uint64_t now = plat_now_ns();
        if (now - CPU_LEFT_NS > CPU_LEAVE_EVERY_NS)
        {
            CPU_LEFT_NS = now;
            (void)plat_cpu_leave();
        }
    }
}

static uint32_t event_spin_limit(void);

/* R5 for a thread about to wait on a count of the channel whose other count
   is `o`: the napper it owes a wake-up claimed, and the napper of `o`.
   `spin` is whether this thread is going to spin, that is, to go on
   running for a while.

   True when this thread should spin although its spins have failed: the
   napper of `o` went to sleep on this thread's own processor, where it
   could not run while this thread did (so the spins failed), and is now
   told to move off it (not more often than CPU_LEAVE_EVERY_NS a thread):
   the two may then run at once. */
static bool chan_feed(CbEvent *o, bool spin)
{
    uint64_t owed = EV_OWED;
    if (owed != 0)
    {
        EV_OWED = 0;
        if (event_at(owed) != o)
        {
            (void)nap_claim(event_at(owed), spin);
        }
    }
    if (!event_asleep(o) || atomic_load_explicit(&o->self, memory_order_seq_cst) == 0)
    {
        return false;
    }
    bool apart = false;
    if (!spin && event_spin_limit() != 0)
    {
        uint32_t there = atomic_load_explicit(&o->nap_cpu, memory_order_relaxed);
        uint64_t now = plat_now_ns();
        if (there != PLAT_CPU_UNKNOWN && there == plat_cpu_now() && now - CPU_ASKED_NS > CPU_LEAVE_EVERY_NS)
        {
            CPU_ASKED_NS = now;
            apart = true;
        }
    }
    return nap_claim(o, spin || apart) && apart;
}

/* A waiter's spin for the other side of its channel, count `o`, has
   failed: for EVENT_SPIN_NS nothing was taken (put) there, so whatever the
   watch of `o` saw, the side is not served now. Its napper is claimed, or a
   token handed out, where waiters of it sleep and none is awake. This
   waiter is about to sleep. */
static void chan_starved(CbEvent *o)
{
    if (event_asleep(o) && !nap_claim(o, false))
    {
        event_token(o, false);
    }
}

/* Every sleeper of count `id` woken, of every class: the napper claimed, a
   token for each other native one, the generic ones' word moved. For
   `close`, the generic bodies' changes, a cancel, a deadlock found. */
void event_wake_all(uint64_t id)
{
    CbEvent *e = event_at(id);
    uint32_t n = atomic_load_explicit(&e->sleepers, memory_order_seq_cst);
    if (n == 0)
    {
        return;
    }
    uint32_t g = atomic_load_explicit(&e->gsleepers, memory_order_seq_cst);
    if (g != 0)
    {
        atomic_fetch_add_explicit(&e->gseq, 1, memory_order_seq_cst);
        (void)word_wake(&e->gseq, true);
    }
    if (n > g)
    {
        (void)nap_claim(e, false);
        uint32_t w = atomic_load_explicit(&e->tokens, memory_order_seq_cst);
        for (;;)
        {
            uint32_t have = w & EV_TOKENS;
            uint32_t add = n - g;
            if (add > EV_TOKENS - have)
            {
                add = EV_TOKENS - have;
            }
            if (atomic_compare_exchange_weak_explicit(&e->tokens, &w, w + add, memory_order_seq_cst, memory_order_seq_cst))
            {
                break;
            }
        }
        (void)word_wake(&e->tokens, true);
        (void)word_wake(&e->watch, true);
    }
}

/* A change of count `id` made by a generic body or under a schedule: its
   sleepers woken, all of them. */
static void event_changed(uint64_t id)
{
    if (sched_on())
    {
        if (atomic_load_explicit(&event_at(id)->sleepers, memory_order_seq_cst) != 0)
        {
            wake_waiters(event_key(id));
        }
        else
        {
            SCHED_PENDING = true;
        }
        return;
    }
    event_wake_all(id);
}

/* Event count `id` one more; its sleepers woken. */
static uint64_t event_add(uint64_t id)
{
    uint64_t c = atomic_fetch_add_explicit(&event_at(id)->count, 1, memory_order_seq_cst) + 1;
    event_changed(id);
    return c;
}

/* How many threads may spin on one event count at a time (report 385): one
   on a machine of up to five processors, about half of them on a larger
   one, none on a single processor (the spinner would only keep the thread
   it waits for off the processor). The others sleep at once. */
static uint32_t event_spin_limit(void)
{
    static _Atomic uint32_t lim = UINT32_MAX;
    uint32_t v = atomic_load_explicit(&lim, memory_order_relaxed);
    if (v == UINT32_MAX)
    {
        uint64_t n = plat_cpu_count();
        v = n <= 1 ? 0 : (n <= 5 ? 1 : (uint32_t)(n / 2 - 1));
        atomic_store_explicit(&lim, v, memory_order_relaxed);
    }
    return v;
}

/* Whether a wait on `e` should try a spin: not after two in a row ended
   asleep (the thread waited for is not running: spinning only takes its
   processor time), except every eighth wait, which finds out whether that
   is over. */
static bool spin_wanted(CbEvent *e)
{
    if (atomic_load_explicit(&e->spin_fail, memory_order_relaxed) < 2)
    {
        return true;
    }
    return (atomic_fetch_add_explicit(&e->spin_skip, 1, memory_order_relaxed) & 7) == 7;
}

/* Looks at count `e` until it differs from `seen`, at most EVENT_SPIN_NS and
   not past `deadline` (0: none); whether it differs. */
static bool spin_on(CbEvent *e, uint64_t seen, uint64_t deadline)
{
    uint64_t start = plat_now_ns();
    for (uint32_t i = 1;; i++)
    {
        if (atomic_load_explicit(&e->count, memory_order_acquire) != seen)
        {
            atomic_store_explicit(&e->spin_fail, 0, memory_order_relaxed);
            return true;
        }
        plat_spin_hint();
        if ((i & 63) == 0)
        {
            uint64_t now = plat_now_ns();
            if (now - start > EVENT_SPIN_NS || (deadline != 0 && now >= deadline))
            {
                break;
            }
        }
    }
    uint32_t f = atomic_load_explicit(&e->spin_fail, memory_order_relaxed);
    if (f < 2)
    {
        atomic_store_explicit(&e->spin_fail, (uint8_t)(f + 1), memory_order_relaxed);
    }
    return false;
}

/* Whether this thread's wait may spin and sleep outside the book: other
   threads run, no schedule decides the turns, and it does not hold the
   runtime. */
static bool wait_plain(void)
{
    return multi() && !sched_on() && atomic_load_explicit(&OWNER, memory_order_relaxed) != TID;
}

/* The generic class's short wait with no lock: one spinner of the class at
   a time, not counted awake. */
static bool generic_spin(CbEvent *e, uint64_t seen, uint64_t deadline)
{
    if (!wait_plain() || event_spin_limit() == 0 || !spin_wanted(e))
    {
        return false;
    }
    bool changed = false;
    if (atomic_fetch_add_explicit(&e->gspin, 1, memory_order_relaxed) < event_spin_limit())
    {
        changed = spin_on(e, seen, deadline);
    }
    atomic_fetch_sub_explicit(&e->gspin, 1, memory_order_relaxed);
    return changed;
}

/* A sleeper stops counting as one (its wait is over, or ends in a fault: a
   cancel, a deadlock). */
static void event_leave(CbEvent *e, bool generic)
{
    if (generic)
    {
        atomic_fetch_sub_explicit(&e->gsleepers, 1, memory_order_seq_cst);
    }
    atomic_fetch_sub_explicit(&e->sleepers, 1, memory_order_seq_cst);
}

/* The generic class's sleep on count `id` until `ready` (asked under the
   book's lock) or, before the wait is registered, until the count differs
   from `seen`. Registered in the book as every blocking wait is (the
   deadlock finder, cancellation, `stop_reason`) after EVENT_NAP_NS; asleep
   on the count's `gseq`, which every change, a cancel and a deadlock found
   move. Each round asks the book again, and wakes by itself every 50 ms, as
   `wait_until` does. A timed wait's deadline (`W_TIMER`,
   `HAS_TIMER_DEADLINE`) ends it. Under a schedule it is `wait_until`. */
static void event_sleep_generic(uint64_t id, uint64_t seen, Wait kind, ready_fn ready, void *ctx)
{
    CbEvent *e = event_at(id);
    chan_settle();
    if (sched_on())
    {
        atomic_fetch_add_explicit(&e->sleepers, 1, memory_order_seq_cst);
        wait_until_with(event_key(id), kind, ready, ctx, false);
        atomic_fetch_sub_explicit(&e->sleepers, 1, memory_order_seq_cst);
        return;
    }
    bool has_deadline = kind.k == W_TIMER && HAS_TIMER_DEADLINE;
    uint64_t deadline = has_deadline ? TIMER_DEADLINE : 0;
    uint64_t m = TID;
    uint64_t key = event_key(id);
    atomic_fetch_add_explicit(&e->sleepers, 1, memory_order_seq_cst);
    atomic_fetch_add_explicit(&e->gsleepers, 1, memory_order_seq_cst);
    /* A short sleep first on the count's word alone: a wait that a change
       ends soon costs no lock of the book. Not alone (the main thread
       waiting with no other thread is answered at once), nor holding the
       runtime. */
    if (multi() && atomic_load_explicit(&OWNER, memory_order_relaxed) != m)
    {
        uint64_t until = plat_now_ns() + EVENT_NAP_NS;
        if (has_deadline && deadline < until)
        {
            until = deadline;
        }
        for (;;)
        {
            uint32_t g = atomic_load_explicit(&e->gseq, memory_order_seq_cst);
            if (event_count(id) != seen)
            {
                event_leave(e, true);
                return;
            }
            uint64_t now = plat_now_ns();
            if (now >= until)
            {
                break;
            }
            word_wait(&e->gseq, g, until - now);
        }
        if (has_deadline && plat_now_ns() >= deadline)
        {
            event_leave(e, true);
            return;
        }
    }
    bool registered = false;
    for (;;)
    {
        Book *bk = book();
        if (ready(bk, ctx))
        {
            if (registered)
            {
                waitmap_remove(&bk->waits, m, NULL);
                map_u64_remove(&bk->wake, m, NULL);
            }
            book_unlock();
            event_leave(e, true);
            return;
        }
        const char *d = stop_reason(bk, m);
        if (!d && !registered && book_closes_cycle(bk, m, &kind))
        {
            d = "diag.deadlock";
        }
        if (d)
        {
            if (registered)
            {
                waitmap_remove(&bk->waits, m, NULL);
                map_u64_remove(&bk->wake, m, NULL);
            }
            book_unlock();
            event_leave(e, true);
            fault(d, NOLOC, 0);
        }
        if (!registered)
        {
            waitmap_insert(&bk->waits, m, kind, NULL);
            map_u64_insert(&bk->wake, m, key, NULL);
            book_find_deadlock(bk);
            registered = true;
            /* Found deadlocked by its own registration: said at the next
               round. */
            book_unlock();
            continue;
        }
        /* The word as it is before the book is let go: a cancel or a
           deadlock found after this moves it. */
        uint32_t g = atomic_load_explicit(&e->gseq, memory_order_seq_cst);
        book_unlock();
        uint32_t held = atomic_load_explicit(&OWNER, memory_order_relaxed) == m ? lock_release_all() : 0;
        uint64_t wait = 50000000ull;
        bool sleep = true;
        if (has_deadline)
        {
            uint64_t t = plat_now_ns();
            if (t >= deadline)
            {
                sleep = false;
            }
            else if (deadline - t < wait)
            {
                wait = deadline - t;
            }
        }
        if (sleep && event_count(id) == seen)
        {
            word_wait(&e->gseq, g, wait);
        }
        if (held > 0)
        {
            lock_acquire(held);
        }
    }
}

/* `[Channel-Deadlock]`: the main thread waits on a count no other thread is
   running to change. Report 169: a thread that could have changed it ended
   by a fault (not yet joined): that fault, named. */
static void channel_deadlock(void)
{
    cb_buf msg = {0};
    cb_buf_str(&msg, "diag.channel-deadlock");
    {
        Book *b = book();
        for (size_t i = 0; i < b->threads.cap; i++)
        {
            if (b->threads.used[i] && b->threads.e[i].v.status == ST_FAILED)
            {
                cb_buf_byte(&msg, DETAIL_SEP);
                cb_buf_str(&msg, "the only running thread waits on a channel nothing else can change: a thread that could have changed it failed first: ");
                failure_brief(&msg, b, b->threads.e[i].v.failed);
                break;
            }
        }
        book_unlock();
    }
    cb_buf_byte(&msg, 0);
    fault_owned((char *)msg.p, NOLOC, 0);
}

/* A native waiter's deep sleep on count `id`, already counted a sleeper:
   until it takes a token (true: it is arriving) or the book says the wait
   is over (false, with `*alone`: the main thread waits alone). It sleeps on
   the token word; after EVENT_NAP_NS it registers its wait in the book,
   with the count as it is now, and brings that up to date at each round
   while no token is about (see "The book" above). */
static bool event_deep(uint64_t id, bool *alone)
{
    CbEvent *e = event_at(id);
    uint64_t m = TID;
    uint64_t until = plat_now_ns() + EVENT_NAP_NS;
    for (;;)
    {
        if (token_take(e))
        {
            event_leave(e, false);
            return true;
        }
        uint64_t now = plat_now_ns();
        if (now >= until)
        {
            break;
        }
        uint32_t w = atomic_load_explicit(&e->tokens, memory_order_seq_cst);
        if ((w & EV_TOKENS) == 0)
        {
            word_wait(&e->tokens, w, until - now);
        }
    }
    event_ctx c = {id, event_count(id), me() == 1, false};
    uint64_t key = event_key(id);
    bool registered = false;
    for (;;)
    {
        Book *bk = book();
        if (atomic_load_explicit(&e->tokens, memory_order_seq_cst) == 0)
        {
            c.seen = event_count(id);
            if (registered)
            {
                Wait *r = waitmap_get(&bk->waits, m);
                if (r)
                {
                    r->b = c.seen;
                }
            }
        }
        const char *d = stop_reason(bk, m);
        bool over = !d && c.is_main && event_ready(bk, &c) && c.alone;
        if (d || over)
        {
            if (registered)
            {
                waitmap_remove(&bk->waits, m, NULL);
                map_u64_remove(&bk->wake, m, NULL);
            }
            book_unlock();
            event_leave(e, false);
            if (d)
            {
                fault(d, NOLOC, 0);
            }
            *alone = true;
            return false;
        }
        if (!registered)
        {
            /* The low bit marks a native sleeper's wait (`book_still_waits`). */
            Wait kind = {W_EVENT, id | 1, c.seen};
            waitmap_insert(&bk->waits, m, kind, NULL);
            map_u64_insert(&bk->wake, m, key, NULL);
            book_find_deadlock(bk);
            registered = true;
            book_unlock();
            continue;
        }
        book_unlock();
        if (token_take(e))
        {
            bk = book();
            waitmap_remove(&bk->waits, m, NULL);
            map_u64_remove(&bk->wake, m, NULL);
            book_unlock();
            event_leave(e, false);
            return true;
        }
        uint32_t w = atomic_load_explicit(&e->tokens, memory_order_seq_cst);
        if ((w & EV_TOKENS) == 0)
        {
            word_wait(&e->tokens, w, 50000000ull);
        }
    }
}

/* What a napper or the watch finds at a nap's end (R3). */
typedef struct
{
    uint64_t c, t; /* the two counts */
    int64_t units; /* what waits for the side */
    bool served;   /* takes were made during the nap */
    bool join;     /* the side needs this waiter at the ring */
} NapLook;

/* The two counts of a side as they are: `id` the count its waiters wait
   on, `sib` the channel's other count (the side's takes), `base` what the
   side has when the two are equal (0 for receivers, the capacity for
   senders), so `base + count(id) - count(sib)` values wait. */
static NapLook nap_first(uint64_t id, uint64_t sib, uint64_t base)
{
    NapLook n = {event_count(id), event_count(sib), 0, false, false};
    n.units = (int64_t)(base + n.c - n.t);
    return n;
}

static NapLook nap_look(uint64_t id, uint64_t sib, uint64_t base, const NapLook *before)
{
    NapLook n = nap_first(id, sib, base);
    n.served = n.t != before->t;
    /* Something that waited at the nap's start still does. */
    bool waited = before->units > 0 && n.t - before->t < (uint64_t)before->units;
    n.join = n.units > 0 && (waited || !n.served);
    if (n.units > 0 && !n.join)
    {
        /* Values wait and takes were made: one more within a moment, or
           the taker has stopped coming. */
        uint64_t start = plat_now_ns();
        n.join = true;
        for (uint32_t i = 1; n.join; i++)
        {
            if (event_count(sib) != n.t)
            {
                n.join = false;
            }
            else
            {
                plat_spin_hint();
                if ((i & 15) == 0 && plat_now_ns() - start > WATCH_VERIFY_NS)
                {
                    break;
                }
            }
        }
    }
    return n;
}

/* A napper or the watch that has given its duty up and would sleep deep:
   whether it must go to the ring instead (R3: a count moved since `seen`'s
   look, or something waits). */
static bool nap_must_look(uint64_t id, uint64_t sib, uint64_t base, const NapLook *seen)
{
    NapLook n = nap_first(id, sib, base);
    return n.c != seen->c || n.t != seen->t || n.units > 0;
}

/* A napper or the watch leaves for the ring by itself: it is arriving. */
static bool nap_join(CbEvent *e)
{
    atomic_fetch_add_explicit(&e->tokens, EV_ARRIVING, memory_order_seq_cst);
    event_leave(e, false);
    return true;
}

/* The watch of count `id` (R3), already counted a sleeper and holding the
   duty (`watch` holds this thread). True when it comes back arriving (a
   token, or values it must see to); false as `event_deep`, into which it
   falls after WATCH_IDLE_NS idle. */
static bool event_watch(uint64_t id, uint64_t sib, uint64_t base, bool *alone)
{
    CbEvent *e = event_at(id);
    uint32_t duty = (uint32_t)TID;
    /* It was woken for a value another took, or saw others take: the side
       is served. */
    bool served = true;
    atomic_store_explicit(&e->served, 1, memory_order_seq_cst);
    NapLook at = nap_first(id, sib, base);
    uint64_t nap = NAP_NS;
    uint64_t last = plat_now_ns();
    for (;;)
    {
        /* Asleep on its own word (which holds this thread while it has the
           duty). It takes a token when it was woken for one
           (`event_token` found no deep sleeper), or when one that was
           there before the nap still is: the deep sleeper a token wakes
           takes it within microseconds, and the watch that took it first
           would leave its duty for nothing. */
        uint32_t before = atomic_load_explicit(&e->tokens, memory_order_seq_cst) & EV_TOKENS;
        int how = word_wait(&e->watch, duty, nap);
        if ((how == 1 || (before != 0 && (atomic_load_explicit(&e->tokens, memory_order_seq_cst) & EV_TOKENS) >= before)) && token_take(e))
        {
            atomic_store_explicit(&e->watch, 0, memory_order_seq_cst);
            event_leave(e, false);
            return true;
        }
        NapLook now = nap_look(id, sib, base, &at);
        bool sent = false;
        if (now.join)
        {
            /* The side needs a waiter at the ring. A deep sleeper, if one
               takes a token now (the watch then keeps its duty, and looks
               again after a short nap); else the watch itself. */
            wake_from(e, false);
            atomic_fetch_add_explicit(&e->tokens, 1, memory_order_seq_cst);
            if (word_wake(&e->tokens, false) != 1 && token_take(e))
            {
                atomic_store_explicit(&e->watch, 0, memory_order_seq_cst);
                event_leave(e, false);
                return true;
            }
            sent = true;
        }
        /* No takes while no waiter is up says nothing new: what was seen
           before stands until one is back. */
        if (sent || now.served || atomic_load_explicit(&e->up, memory_order_seq_cst) != 0)
        {
            served = sent || now.served;
        }
        atomic_store_explicit(&e->served, served ? 1u : 0u, memory_order_seq_cst);
        uint64_t t = plat_now_ns();
        if (sent || now.served || now.c != at.c)
        {
            last = t;
        }
        if (t - last > WATCH_IDLE_NS)
        {
            atomic_store_explicit(&e->watch, 0, memory_order_seq_cst);
            if (nap_must_look(id, sib, base, &now))
            {
                event_leave(e, false);
                return false;
            }
            return event_deep(id, alone);
        }
        nap = sent || !now.served ? NAP_NS : (nap < WATCH_NAP_MAX_NS ? nap * 2 : nap);
        at = now;
    }
}

/* A napper's cell taken back out of `self` by the napper itself: NAP_ASLEEP
   when it was still there (nobody else holds it now), else what the thread
   that took it wrote, waited for. */
static uint32_t nap_leave(CbEvent *e, NapCell *c)
{
    uintptr_t mine = (uintptr_t)c;
    if (atomic_compare_exchange_strong_explicit(&e->self, &mine, 0, memory_order_seq_cst, memory_order_seq_cst))
    {
        return NAP_ASLEEP;
    }
    uint32_t st;
    while ((st = atomic_load_explicit(&c->state, memory_order_seq_cst)) == NAP_ASLEEP)
    {
        word_wait(&c->state, NAP_ASLEEP, 50000);
    }
    return st;
}

/* The napper of count `id`: a waiter that worked and now sleeps, already
   counted a sleeper. It puts its cell in `self` (the napper before it, if
   any, is told it is replaced and sleeps deep from its nap's end), naps,
   and looks (R3). Claimed, or a token about: it arrives. Others serve the
   side: it is the watch if the side has none, else sleeps deep.
   NAPPER_NAPS naps without a change: deep. Results as `event_watch`. */
static bool event_nap(uint64_t id, uint64_t sib, uint64_t base, bool *alone)
{
    CbEvent *e = event_at(id);
    NapCell cell = {NAP_ASLEEP};
    NapLook at = nap_first(id, sib, base);
    atomic_store_explicit(&e->nap_cpu, (uint16_t)plat_cpu_now(), memory_order_relaxed);
    uintptr_t old = atomic_exchange_explicit(&e->self, (uintptr_t)&cell, memory_order_seq_cst);
    if (old != 0 && old != NAP_BUSY)
    {
        atomic_store_explicit(&((NapCell *)old)->state, NAP_REPLACED, memory_order_seq_cst);
    }
    for (uint32_t naps = 1;; naps++)
    {
        /* A token handed out before the cell was there, or to the side as a
           whole: this napper takes it as a deep sleeper would. */
        bool token = token_take(e);
        if (!token && atomic_load_explicit(&cell.state, memory_order_seq_cst) == NAP_ASLEEP)
        {
            word_wait(&cell.state, NAP_ASLEEP, NAP_NS);
            token = token_take(e);
        }
        uint32_t st = atomic_load_explicit(&cell.state, memory_order_seq_cst);
        bool looked = false;
        NapLook now = at;
        if (st == NAP_ASLEEP && !token)
        {
            now = nap_look(id, sib, base, &at);
            looked = true;
            if (!now.join && !now.served && now.c == at.c && naps < NAPPER_NAPS)
            {
                continue;
            }
        }
        if (st == NAP_ASLEEP)
        {
            st = nap_leave(e, &cell);
        }
        if (token || st == NAP_CLAIMED)
        {
            if (token && st == NAP_CLAIMED)
            {
                /* Counted arriving twice. */
                atomic_fetch_sub_explicit(&e->tokens, EV_ARRIVING, memory_order_seq_cst);
            }
            event_leave(e, false);
            return true;
        }
        if (!looked)
        {
            /* Replaced by a later napper, which is on duty in its place. */
            return event_deep(id, alone);
        }
        if (now.join)
        {
            return nap_join(e);
        }
        uint32_t free_duty = 0;
        if (now.served && atomic_compare_exchange_strong_explicit(&e->watch, &free_duty, (uint32_t)TID, memory_order_seq_cst, memory_order_seq_cst))
        {
            return event_watch(id, sib, base, alone);
        }
        if (atomic_load_explicit(&e->watch, memory_order_seq_cst) == 0 && nap_must_look(id, sib, base, &now))
        {
            event_leave(e, false);
            return false;
        }
        return event_deep(id, alone);
    }
}

/* A native send or receive's wait (the lowering's `native_channel`): until
   count `id` differs from `seen` or this thread is woken for it. `sib` and
   `base` as `nap_first`; `again` when this is not the first wait of the
   call. Where the wait cannot be a plain one (a schedule, no second thread,
   the runtime held) it is the generic class's. */
void cb_chan_wait(uint64_t id, uint64_t sib, uint64_t base, uint64_t seen, uint64_t again)
{
    CbEvent *e = event_at(id);
    if (event_count(id) != seen)
    {
        return;
    }
    bool fruitless = again != 0 && EV_ARRIVED == id;
    EV_ARRIVED = 0;
    if (!wait_plain())
    {
        event_ctx c = {id, seen, me() == 1, false};
        Wait w = {W_EVENT, id, seen};
        event_sleep_generic(id, seen, w, event_ready, &c);
        if (c.alone && event_count(id) == seen)
        {
            channel_deadlock();
        }
        return;
    }
    /* R4. A waiter woken for a value another took does not spin: it is the
       watch, or sleeps deep. */
    bool spin = !fruitless && event_spin_limit() != 0 && spin_wanted(e);
    /* R5. */
    if (chan_feed(event_at(sib), spin) && !fruitless)
    {
        /* The thread this one woke is leaving the processor the two
           shared: they can run at once now, so this one spins for it. */
        atomic_store_explicit(&e->spin_fail, 0, memory_order_relaxed);
        spin = true;
    }
    bool counted = false;
    /* A waiter that finds another spinning on the count is one too many for
       the values that come: like one woken for nothing, it is the watch or
       sleeps deep. */
    bool surplus = fruitless;
    if (spin)
    {
        counted = true;
        if (atomic_fetch_add_explicit(&e->spinners, 1, memory_order_seq_cst) >= event_spin_limit())
        {
            surplus = true;
        }
        else if (spin_on(e, seen, 0))
        {
            atomic_fetch_sub_explicit(&e->spinners, 1, memory_order_seq_cst);
            up_begin(id);
            return;
        }
        else
        {
            chan_starved(event_at(sib));
        }
    }
    atomic_fetch_add_explicit(&e->sleepers, 1, memory_order_seq_cst);
    /* Going to sleep: no longer up (`cover_valid`). */
    up_end();
    if (counted)
    {
        atomic_fetch_sub_explicit(&e->spinners, 1, memory_order_seq_cst);
    }
    if (event_count(id) != seen)
    {
        event_leave(e, false);
        up_begin(id);
        return;
    }
    bool alone = false;
    bool arrived;
    uint32_t duty = 0;
    if (!naps_ok())
    {
        arrived = event_deep(id, &alone);
    }
    else if (!surplus)
    {
        arrived = event_nap(id, sib, base, &alone);
    }
    else if (atomic_compare_exchange_strong_explicit(&e->watch, &duty, (uint32_t)TID, memory_order_seq_cst, memory_order_seq_cst))
    {
        arrived = event_watch(id, sib, base, &alone);
    }
    else
    {
        /* One too many, with the watch on duty: the side is served, which
           the watch would only see at its nap's end. Said for it now, so
           that the puts until then wake nobody else for nothing. */
        atomic_store_explicit(&e->served, 1, memory_order_seq_cst);
        arrived = event_deep(id, &alone);
    }
    if (alone)
    {
        channel_deadlock();
    }
    up_begin(id);
    if (arrived)
    {
        EV_ARRIVED = id;
        woken_leave(e);
        atomic_fetch_sub_explicit(&e->tokens, EV_ARRIVING, memory_order_seq_cst);
    }
}

/* ---- report 315: the mutexes each thread locked ----

   Kept in the thread's own state (`TState::held`), for `[Fault-Contain]`,
   which poisons them (`poison_held`). The thread alone adds and removes
   its entries, with no lock. A guard may be moved to another thread and
   ended there (`conf.guard-moved-to-thread-and-dropped`): that thread
   clears the locking thread's entry (its key set to 0) under the book's
   lock, before it lets the mutex go, so no entry outlives its lock and
   `poison_held`, under the book's lock too, never meets a mutex that has
   ended. An entry's key is atomic for that reason; the thread that owns
   the list drops cleared entries at its top. */
static HeldMx *held_at(TState *t, uint32_t i)
{
    HeldChunk *c = &t->held;
    while (i >= HELD_CHUNK)
    {
        c = __atomic_load_n(&c->next, __ATOMIC_ACQUIRE);
        i -= HELD_CHUNK;
    }
    return &c->e[i];
}

static CB_COLD HeldMx *held_grow(TState *t, uint32_t i)
{
    HeldChunk *c = &t->held;
    while (i >= HELD_CHUNK)
    {
        HeldChunk *n = __atomic_load_n(&c->next, __ATOMIC_ACQUIRE);
        if (!n)
        {
            n = (HeldChunk *)cb_xcalloc(1, sizeof(HeldChunk));
            __atomic_store_n(&c->next, n, __ATOMIC_RELEASE);
        }
        c = n;
        i -= HELD_CHUNK;
    }
    return &c->e[i];
}

uint64_t mutex_holder(uintptr_t cells)
{
    return __atomic_load_n((uint64_t *)cells, __ATOMIC_ACQUIRE) & MX_HOLDER;
}

static inline void held_push(uintptr_t key, uintptr_t cells, uint64_t m)
{
    (void)m;
    TState *t = ts_raw();
    uint32_t n = __atomic_load_n(&t->nheld, __ATOMIC_RELAXED);
    /* Entries cleared by another thread at the top go first. */
    while (n > 0 && __atomic_load_n(&held_at(t, n - 1)->key, __ATOMIC_ACQUIRE) == 0)
    {
        n--;
    }
    HeldMx *h = LIKELY(n < HELD_CHUNK) ? &t->held.e[n] : held_grow(t, n);
    h->cells = cells;
    __atomic_store_n(&h->key, key, __ATOMIC_RELEASE);
    __atomic_store_n(&t->nheld, n + 1, __ATOMIC_RELEASE);
}

/* This thread's entry for the mutex at `key`, cleared; its state cells,
   or 0 when this thread has none (a guard moved here from the thread that
   locked it). */
static inline uintptr_t held_pop(uintptr_t key)
{
    TState *t = ts_raw();
    uint32_t n = __atomic_load_n(&t->nheld, __ATOMIC_RELAXED);
    for (uint32_t i = n; i-- > 0;)
    {
        HeldMx *h = held_at(t, i);
        if (__atomic_load_n(&h->key, __ATOMIC_ACQUIRE) == key)
        {
            uintptr_t c = h->cells;
            __atomic_store_n(&h->key, 0, __ATOMIC_RELEASE);
            while (n > 0 && __atomic_load_n(&held_at(t, n - 1)->key, __ATOMIC_ACQUIRE) == 0)
            {
                n--;
            }
            __atomic_store_n(&t->nheld, n, __ATOMIC_RELEASE);
            return c;
        }
    }
    return 0;
}

/* The state of thread `tid`, for clearing its entry, or NULL once it has
   ended. Under the book's lock. */
static TState *held_owner(Book *b, uint64_t tid)
{
    if (tid == 1)
    {
        return &MAIN_TS;
    }
    void **p = map_ptr_get(&b->held_lists, tid);
    return p ? (TState *)*p : NULL;
}

/* A thread's state, findable by its id while it runs (`held_owner`). */
void held_register(uint64_t tid, TState *t)
{
    Book *b = book();
    map_ptr_insert(&b->held_lists, tid, t, NULL);
    book_unlock();
}

/* ... and no longer: called before the state is freed. */
void held_unregister(uint64_t tid)
{
    Book *b = book();
    map_ptr_remove(&b->held_lists, tid, NULL);
    book_unlock();
}

void held_free(TState *t)
{
    HeldChunk *c = t->held.next;
    while (c)
    {
        HeldChunk *n = c->next;
        free(c);
        c = n;
    }
    t->held.next = NULL;
    t->nheld = 0;
}

/* Under the book's lock (`release_locks_of`). */
void poison_held(uint64_t m, u64vec *keys, u64vec *cells)
{
    TState *t = ts_raw();
    uint32_t n = __atomic_load_n(&t->nheld, __ATOMIC_ACQUIRE);
    for (uint32_t i = 0; i < n; i++)
    {
        HeldMx *h = held_at(t, i);
        uintptr_t key = __atomic_load_n(&h->key, __ATOMIC_ACQUIRE);
        if (key == 0)
        {
            continue;
        }
        uint64_t *c = (uint64_t *)h->cells;
        uint64_t old = __atomic_load_n(c, __ATOMIC_ACQUIRE);
        while ((old & MX_HOLDER) == m)
        {
            if (__atomic_compare_exchange_n(c, &old, (old & ~MX_HOLDER) | MX_POISON, true, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
            {
                u64vec_push(keys, (uint64_t)key);
                u64vec_push(cells, (uint64_t)h->cells);
                break;
            }
        }
        __atomic_store_n(&h->key, 0, __ATOMIC_RELEASE);
    }
    __atomic_store_n(&t->nheld, 0, __ATOMIC_RELEASE);
    /* Key order: the order is not observable (each is poisoned and
       signalled), as before. */
    for (uint32_t i = 1; i < keys->n; i++)
    {
        uint64_t x = keys->p[i], y = cells->p[i];
        uint32_t j = i;
        while (j > 0 && keys->p[j - 1] > x)
        {
            keys->p[j] = keys->p[j - 1];
            cells->p[j] = cells->p[j - 1];
            j--;
        }
        keys->p[j] = x;
        cells->p[j] = y;
    }
}

/* The state cells let go (a poisoned mutex stays poisoned, [Guard-Drop]);
   what they held before. */
static inline uint64_t cells_clear(uintptr_t cells)
{
    uint64_t *c = (uint64_t *)cells;
    uint64_t old = __atomic_load_n(c, __ATOMIC_RELAXED);
    while (!__atomic_compare_exchange_n(c, &old, old & MX_POISON, true, __ATOMIC_RELEASE, __ATOMIC_RELAXED))
    {
    }
    return old;
}

/* The mutex at `key`, its state cells at `cells`, let go; a thread waiting
   for it woken. One compare-and-swap when no thread registered to wait. */
static void mutex_release_cells(uintptr_t key, uintptr_t cells)
{
    uint64_t old = cells_clear(cells);
    if (old & MX_WAITED)
    {
        wake_waiters(mutex_key(key));
    }
    else if (sched_on())
    {
        SCHED_PENDING = true;
    }
}

/* The mutex at `key` let go by a thread other than the one that locked it
   (a guard moved here): the locker's entry cleared and the cells let go in
   one hold of the book's lock (see above). */
static CB_COLD void release_moved(uintptr_t key, uintptr_t cells)
{
    Book *b = book();
    uint64_t holder = mutex_holder(cells);
    TState *t = holder ? held_owner(b, holder) : NULL;
    if (t)
    {
        uint32_t n = __atomic_load_n(&t->nheld, __ATOMIC_ACQUIRE);
        for (uint32_t i = 0; i < n; i++)
        {
            HeldMx *h = held_at(t, i);
            uintptr_t k = key;
            if (__atomic_compare_exchange_n(&h->key, &k, 0, false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED))
            {
                break;
            }
        }
    }
    uint64_t old = cells_clear(cells);
    book_unlock();
    /* The book was held while the cells changed: a waiter's look at them,
       under it too, came before (and it registered) or comes after. */
    if (old & MX_WAITED)
    {
        signal_key(mutex_key(key));
    }
    else if (sched_on())
    {
        SCHED_PENDING = true;
    }
}

/* The mutex at `key` let go by the thread that locked it (a bare guard). */
static void release_mutex(uintptr_t key)
{
    uintptr_t cells = held_pop(key);
    if (UNLIKELY(cells == 0))
    {
        cbrt_internal("a mutex released by a thread that holds no lock of it");
    }
    mutex_release_cells(key, cells);
}

/* Report 377: the longest a timed wait (`event_op` 5) may last, in
   nanoseconds, set by `event_op` 6 just before it, in this thread. */
static __thread uint64_t EVENT_WAIT_NS;

typedef struct
{
    uint64_t id;
    uint64_t seen;
    uint64_t deadline;
} timed_event_ctx;

static bool timed_event_ready(Book *b, void *ctx)
{
    (void)b;
    timed_event_ctx *c = (timed_event_ctx *)ctx;
    return event_count(c->id) != c->seen || plat_now_ns() >= c->deadline;
}

/* `std::event_op`: 0 makes a count (its id), 1 reads one, 2 waits until
   one differs from `seen`, 3 adds one to it and wakes its waiters, 4 frees
   it; report 377: 6 sets how long (`id` nanoseconds) the next timed wait of
   this thread may last, and 5 waits until the count differs from `seen` or
   that time has passed, woken by the change itself (`event_op` 3), not
   polled. Report 385: a count is read and changed with no lock; these
   waits are the generic class's (see "how a channel's waiters wait" above):
   a short spin, then asleep on the count's own word, registered in the book
   after a while. */
uint64_t cb_event_op(uint64_t op, uint64_t id, uint64_t seen)
{
    switch (op)
    {
    case 6:
        EVENT_WAIT_NS = id;
        return 0;
    case 5:
    {
        uint64_t now = plat_now_ns();
        uint64_t ns = EVENT_WAIT_NS;
        uint64_t deadline = now + ns < now ? UINT64_MAX : now + ns;
        EVENT_WAIT_NS = 0;
        if (!multi())
        {
            /* No other thread: nothing can change the count before the
               time is up (as `cb_sleep_ns`). */
            if (event_count(id) == seen && ns > 0)
            {
                fileio_sleep_ns(ns);
            }
            return event_count(id);
        }
        if (event_count(id) != seen || generic_spin(event_at(id), seen, deadline))
        {
            return event_count(id);
        }
        /* A wait on the clock as much as on the count (`W_TIMER`): it ends
           by itself, so it never counts as stuck ([Deadlock]); a change of
           the count wakes it at once. */
        timed_event_ctx c = {id, seen, deadline};
        Wait w = {W_TIMER, 0, 0};
        HAS_TIMER_DEADLINE = true;
        TIMER_DEADLINE = deadline;
        event_sleep_generic(id, seen, w, timed_event_ready, &c);
        HAS_TIMER_DEADLINE = false;
        return event_count(id);
    }
    case 0:
        return event_new();
    case 1:
        return event_count(id);
    case 2:
    {
        if (event_count(id) != seen)
        {
            return event_count(id);
        }
        /* Report 385: a short wait with no lock first. */
        if (generic_spin(event_at(id), seen, 0))
        {
            return event_count(id);
        }
        /* `[Channel-Deadlock]`: the main thread waits on a count no other
           thread is running to change -- checked when the wait starts and
           whenever it wakes. Not when `[Deadlock]` (b) already made the main
           thread an end of a chain of waits (D-0219). */
        event_ctx c = {id, seen, me() == 1, false};
        Wait w = {W_EVENT, id, seen};
        event_sleep_generic(id, seen, w, event_ready, &c);
        uint64_t now = event_count(id);
        if (c.alone && now == seen)
        {
            channel_deadlock();
        }
        return now;
    }
    case 3:
        return event_add(id);
    default:
        event_free(id);
        return 0;
    }
}

/* ---- atomics' waits (spec/19 §2a, D-0253) ---- */

/* The atomics share this many wake counts, by address: a notify wakes the
   waiters on every atomic of its bucket, and each checks its own value
   again, so sharing costs a spurious wake-up, never a lost one. */
#define ATOMIC_BUCKETS 256u

static uint64_t atomic_bucket(uintptr_t addr)
{
    uint64_t a = (uint64_t)addr;
    return ((a >> 3) ^ (a >> 11) ^ (a >> 19)) % ATOMIC_BUCKETS;
}

static uint64_t atomic_key(uint64_t bucket)
{
    return bucket | (1ull << 61);
}

typedef struct
{
    uint64_t bucket;
    uint64_t seen;
} atomic_ctx;

static uint64_t atomic_count(Book *b, uint64_t bucket)
{
    uint64_t *v = map_u64_get(&b->atomic_counts, bucket);
    return v ? *v : 0;
}

static bool atomic_ready(Book *b, void *ctx)
{
    atomic_ctx *c = (atomic_ctx *)ctx;
    return atomic_count(b, c->bucket) != c->seen;
}

/* `std::atomic_wait_op`: 0 reads the wake count of the atomic at `addr`, 1
   waits until it differs from `seen`, 2 and 3 add one to it and wake its
   waiters. A wait no thread can end is `[Deadlock]`. */
uint64_t cb_atomic_wait(uint64_t op, const void *addr, uint64_t seen)
{
    uint64_t bucket = atomic_bucket((uintptr_t)addr);
    switch (op)
    {
    case 0:
    {
        Book *b = book();
        uint64_t v = atomic_count(b, bucket);
        book_unlock();
        return v;
    }
    case 1:
    {
        atomic_ctx c = {bucket, seen};
        Wait w = {W_ATOMIC, bucket, seen};
        wait_until(atomic_key(bucket), w, atomic_ready, &c);
        Book *b = book();
        uint64_t v = atomic_count(b, bucket);
        book_unlock();
        return v;
    }
    default:
    {
        uint64_t c;
        {
            Book *b = book();
            bool had;
            uint64_t *v = map_u64_slot(&b->atomic_counts, bucket, &had);
            if (!had)
            {
                *v = 0;
            }
            *v += 1;
            c = *v;
            book_unlock();
        }
        signal_key(atomic_key(bucket));
        return c;
    }
    }
}

/* D-0253: `spin_hint()`, the processor's pause. */
void cb_spin_hint(void)
{
    plat_spin_hint();
}

/* ---- mutexes (spec/19 §2) ---- */

static void claim_checked(uintptr_t key, uintptr_t cells, uint64_t m, uint32_t file, uint32_t line);

/* Whether thread `m` holds the mutex whose state cells are at `cells`. */
static bool held_by(uintptr_t cells, uint64_t m)
{
    return mutex_holder(cells) == m;
}

static void lock_path_plan(Plan *p, Rt *r, void *ctx)
{
    plan_lock_path(p, r, *(uint64_t *)ctx);
}

/* `[Lock]`: `tok` is the shared reference to the mutex at `m`. Returns the
   lock path's token, which the guard holds. */
uint64_t cb_lock(uint64_t tok, void *m, uint32_t ty, uint32_t file, uint32_t line)
{
    replay_out(me(), "mutexes");
    if (UNLIKELY(!HOOK(GUARD_END)))
    {
        HOOK_SET(GUARD_END, guard_drop);
    }
    uintptr_t key = (uintptr_t)m;
    uint64_t mine = me();
    /* D-0292: through a light reference: the mutex's place from its address
       and type; the guard's path lists no ancestor. */
    if (light_ref(tok))
    {
        uint64_t obj = tok & ~TOK_FLAGS;
        {
            HELD_SCOPE h = enter_on(heap_of(tok));
            (void)h;
            if (held_by(state_cells(m, ty), mine))
            {
                fault("diag.mutex-reentrant-lock", file, line);
            }
            Obj *o = objs_get(rt(), obj);
            if (!(o && o->alive))
            {
                fault("diag.stale-binding", file, line);
            }
        }
        claim_mutex(key, state_cells(m, ty), mine, file, line);
        HELD_SCOPE h = enter_on(heap_of(tok));
        (void)h;
        projvec proj = proj_of_addr(obj, (uintptr_t)m, ty);
        projvec gproj = projvec_clone(&proj);
        projvec_push(&gproj, proj_field(0));
        u64vec none = {0};
        return mint_locked(rt(), obj, gproj, true, false, none, &proj);
    }
    /* D-0202: the checks and the guard's path under a local hold on the heaps
       of the reference to the mutex and the paths it was formed through;
       the wait under none (only the book's lock). */
    {
        HELD_SCOPE h = enter_planned(lock_path_plan, &tok);
        (void)h;
        /* [Lock-Reentrant]: a fault, not a deadlock. */
        if (held_by(state_cells(m, ty), mine))
        {
            fault("diag.mutex-reentrant-lock", file, line);
        }
        path_target_ret pt = path_target(rt(), tok, file, line);
        projvec_free(&pt.proj);
        u64vec_free(&pt.excludes);
    }
    /* Claimed in the same hold of the book that finds it free. */
    claim_mutex(key, state_cells(m, ty), mine, file, line);
    HELD_SCOPE h = enter_planned(lock_path_plan, &tok);
    (void)h;
    Rt *r = rt();
    path_target_ret pt = path_target(r, tok, file, line);
    u64vec anc = u64vec_clone(&pt.excludes);
    for (uint32_t i = 0; i < pt.excludes.n; i++)
    {
        PathRec *pe = paths_get(r, pt.excludes.p[i]);
        if (pe)
        {
            for (uint32_t j = 0; j < pe->ancestors.n; j++)
            {
                uint64_t a = pe->ancestors.p[j];
                if (!u64vec_contains(&anc, a))
                {
                    u64vec_push(&anc, a);
                }
            }
        }
    }
    if (!u64vec_contains(&anc, tok))
    {
        u64vec_push(&anc, tok);
    }
    u64vec_free(&pt.excludes);
    projvec gproj = projvec_clone(&pt.proj);
    projvec_push(&gproj, proj_field(0));
    return mint_locked(r, pt.of, gproj, true, false, anc, &pt.proj);
}

/* D-0289: `[Lock]` in a program lowered pathless (`CB_PATHLESS`): no lock
   path; the guard holds the mutex's address, which is all its drop needs.
   Under a schedule, a point where the turn may pass, and must when a
   release has made a switch pending (session finding 001-A1). */
uint64_t cb_lock_pathless(void *m, uint32_t ty, uint32_t file, uint32_t line)
{
    if (UNLIKELY(!HOOK(GUARD_END)))
    {
        HOOK_SET(GUARD_END, guard_drop);
    }
    if (sched_on())
    {
        sched_entry();
    }
    uintptr_t key = (uintptr_t)m;
    uint64_t mine = me();
    claim_checked(key, state_cells(m, ty), mine, file, line);
    return 0;
}

typedef struct
{
    uintptr_t key;
    uintptr_t cells;
    uint64_t me;
    bool poisoned;
    /* Report 315: whether the claim also looks for the mutex held by this
       thread (`[Lock-Reentrant]`), in the same hold of its stripe, and
       found it so. */
    bool check_self;
    bool reentrant;
} claim_ctx;

/* Report 315: the claim itself, in the mutex's state cells: its poison,
   then whether it is free; a free one is claimed by one compare-and-swap.
   `wait` (under the book's lock, the waiter about to register for the
   mutex's signal): a held one is marked waited for, in the same
   compare-and-swap that finds it held, so its release wakes this thread. */
static bool try_claim_cells(claim_ctx *c, bool wait)
{
    uint64_t *cells = (uint64_t *)c->cells;
    uint64_t old = __atomic_load_n(cells, __ATOMIC_RELAXED);
    for (;;)
    {
        if (old & MX_POISON)
        {
            c->poisoned = true;
            return true;
        }
        uint64_t holder = old & MX_HOLDER;
        if (holder != 0)
        {
            if (c->check_self && holder == c->me)
            {
                c->reentrant = true;
                return true;
            }
            if (!wait || (old & MX_WAITED))
            {
                return false;
            }
            if (__atomic_compare_exchange_n(cells, &old, old | MX_WAITED, true, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED))
            {
                return false;
            }
            continue;
        }
        if (__atomic_compare_exchange_n(cells, &old, old | c->me, true, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
        {
            held_push(c->key, c->cells, c->me);
            return true;
        }
    }
}

static bool try_claim(claim_ctx *c)
{
    return try_claim_cells(c, false);
}

static bool claim_ready(Book *b, void *ctx)
{
    (void)b;
    return try_claim_cells((claim_ctx *)ctx, true);
}

/* The mutex at `key` claimed by `me`. D-0204: a poisoned mutex
   (`[Lock-Poisoned]`) is not claimed; locking it faults. D-0310: its
   holder and poison are in its own state cells at `cells`. */
static void claim_mutex_with(uintptr_t key, uintptr_t cells, uint64_t m, uint32_t file, uint32_t line, bool check_self);

void claim_mutex(uintptr_t key, uintptr_t cells, uint64_t m, uint32_t file, uint32_t line)
{
    claim_mutex_with(key, cells, m, file, line, false);
}

/* Report 315: `[Lock-Reentrant]`'s check and the claim in one look at the
   mutex's cells; under a schedule the check comes first, as before, so a
   reentrant lock is not taken for a wait. */
static void claim_checked(uintptr_t key, uintptr_t cells, uint64_t m, uint32_t file, uint32_t line)
{
    if (sched_on())
    {
        if (held_by(cells, m))
        {
            fault("diag.mutex-reentrant-lock", file, line);
        }
        claim_mutex_with(key, cells, m, file, line, false);
        return;
    }
    /* The uncontended lock: one compare-and-swap of free cells. */
    uint64_t free_cells = 0;
    if (LIKELY(m <= MX_HOLDER && __atomic_compare_exchange_n((uint64_t *)cells, &free_cells, m, false, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)))
    {
        held_push(key, cells, m);
        return;
    }
    claim_mutex_with(key, cells, m, file, line, true);
}

static void claim_mutex_with(uintptr_t key, uintptr_t cells, uint64_t m, uint32_t file, uint32_t line, bool check_self)
{
    if (UNLIKELY(cells == 0 || m > MX_HOLDER))
    {
        cbrt_internal(cells == 0 ? "a lock without its mutex's state cells" : "too many threads for a mutex's holder");
    }
    claim_ctx c = {key, cells, m, false, check_self, false};
    /* Held by another thread, it is asked again a while first (a lock is
       held for a short time), before this thread registers to wait. */
    if (!sched_on())
    {
        for (uint32_t i = 0; i < 64; i++)
        {
            if (try_claim(&c))
            {
                goto claimed;
            }
            if (!multi())
            {
                break;
            }
            /* Report 385: a short pause first, growing to 32 hints: a lock
               held for a few dozen instructions (a channel's ring) is
               asked again soon after it is let go. */
            uint32_t hints = i < 5 ? 1u << i : 32u;
            for (uint32_t k = 0; k < hints; k++)
            {
                plat_spin_hint();
            }
            if (i % 16 == 15)
            {
                plat_thread_yield();
            }
        }
    }
    {
        /* The deadlock finder reads the holder from the cells (`b`). */
        Wait w = {W_LOCK, (uint64_t)key, (uint64_t)cells};
        wait_until(mutex_key(key), w, claim_ready, &c);
    }
claimed:
    if (c.reentrant)
    {
        fault("diag.mutex-reentrant-lock", file, line);
    }
    if (c.poisoned)
    {
        /* Report 070: the failure that poisoned it, named. */
        cb_buf msg = {0};
        cb_buf_str(&msg, "diag.mutex-poisoned");
        {
            Book *b = book();
            void **why = map_ptr_get(&b->poisoned_by, (uint64_t)cells);
            if (why && *why)
            {
                cb_buf_byte(&msg, DETAIL_SEP);
                cb_buf_str(&msg, "a thread failed while holding this lock: ");
                cb_buf_str(&msg, (const char *)*why);
            }
            book_unlock();
        }
        cb_buf_byte(&msg, 0);
        fault_owned((char *)msg.p, file, line);
    }
}

/* D-0200: `[Lock]` for compiled code that reaches the mutex's interior only
   between this call and `cb_unlock_bare` (a native `Channel::send`/`recv`):
   no lock path. `ty` is the mutex's type (D-0310), or 0 where nothing can
   fault while the lock is held. D-0202: the book alone. */
void cb_lock_bare(void *m, uint32_t ty, uint32_t file, uint32_t line)
{
    if (UNLIKELY(!HOOK(GUARD_END)))
    {
        HOOK_SET(GUARD_END, guard_drop);
    }
    replay_out(me(), "mutexes");
    /* Under a schedule, a point where the turn may pass, as in
       `cb_lock_pathless`: a guard the program holds through `auto` is
       claimed here, between an unlock and its next lock nothing else
       enters the runtime, and `cobc --explore` never ran another thread
       there (the guide's counter example showed one outcome of two). */
    if (sched_on())
    {
        sched_entry();
    }
    uintptr_t key = (uintptr_t)m;
    uint64_t mine = me();
    claim_checked(key, state_cells(m, ty), mine, file, line);
}

/* The address of the state cells of the mutex at `m`, of type `ty`
   (`struct { τ inner; uint64_t state; }`, `[Sizeof-Mutex]`: the cells at
   the next multiple of 8 after `inner`), or 0 for `ty` 0. */
uintptr_t state_cells(void *m, uint32_t ty)
{
    if (ty == 0)
    {
        return 0;
    }
    /* Report 315: the last type's offset, kept: a lock in a loop looked its
       type up twice each time. Types never change once the program runs. */
    static __thread uint32_t last_ty;
    static __thread uintptr_t last_off;
    if (ty == last_ty)
    {
        return (uintptr_t)m + last_off;
    }
    Rt *r = rt();
    TypeInfo *t = rt_typ(r, ty);
    uintptr_t off;
    if (t->nfields > 0)
    {
        off = ((uintptr_t)t->fields[0].off + (uintptr_t)rt_typ(r, t->fields[0].ty)->size + 7) & ~(uintptr_t)7;
    }
    else
    {
        off = (uintptr_t)t->size - 8;
    }
    last_ty = ty;
    last_off = off;
    return (uintptr_t)m + off;
}

/* D-0200: `event_op(3, id, 0)` and the mutex at `m` released, in one entry:
   a native `Channel::send`/`recv`'s last steps under the lock. */
void cb_unlock_signal(void *m, uint64_t id)
{
    (void)event_add(id);
    release_mutex((uintptr_t)m);
}

/* Report 385 (Update 219): a native `Channel::send`/`recv`'s lock. It is
   held for a few dozen instructions of the lowering's own, which cannot
   fault but where the ring grows (`cb_chan_hold` notes the lock for that
   while), so it takes no entry in the thread's list of held mutexes: one
   compare-and-swap of its state cells when it is free, as `claim_checked`
   makes. Taken otherwise (held, poisoned, under a schedule or a replay) by
   `cb_lock_bare`, whose entry is then dropped. `TID` is `me()`: 1 on the
   main thread whether or not others run. */
void cb_chan_lock(void *m, uint64_t *cells)
{
    if (LIKELY(!sched_on()) && LIKELY(!replay_on()))
    {
        uint64_t z = 0;
        if (LIKELY(__atomic_compare_exchange_n(cells, &z, TID, false, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)))
        {
            return;
        }
    }
    /* `cb_lock_bare` with the cells given (the mutex's `state`). */
    if (UNLIKELY(!HOOK(GUARD_END)))
    {
        HOOK_SET(GUARD_END, guard_drop);
    }
    replay_out(me(), "mutexes");
    if (sched_on())
    {
        sched_entry();
    }
    claim_checked((uintptr_t)m, (uintptr_t)cells, me(), NOLOC, 0);
    (void)held_pop((uintptr_t)m);
}

/* The lock of `cb_chan_lock` noted in the thread's list while its ring
   grows (an allocation that may fault: [Fault-Contain] then poisons the
   channel as for any mutex a failing thread holds), and no longer. */
void cb_chan_hold(void *m, uint64_t *cells)
{
    held_push((uintptr_t)m, (uintptr_t)cells, TID);
}

void cb_chan_unhold(void *m)
{
    (void)held_pop((uintptr_t)m);
}

/* `cb_chan_lock`'s cells let go when the compare-and-swap that expected
   only this thread there failed: a thread registered to wait (woken), or a
   schedule's turn. */
void cb_chan_release(void *m, uint64_t *cells)
{
    uint64_t mine = TID;
    if (!__atomic_compare_exchange_n(cells, &mine, 0, false, __ATOMIC_RELEASE, __ATOMIC_RELAXED))
    {
        uint64_t old = cells_clear((uintptr_t)cells);
        if (old & MX_WAITED)
        {
            wake_waiters(mutex_key((uintptr_t)m));
        }
    }
}

/* The wake-ups after a native send or receive let the lock go (report 385;
   R1 and R2 of "how a channel's waiters wait" above). Count `signal` was
   made one more under the lock (0: none): the put the other side waits
   for. `pass`, when not 0, is this side's own count, where the step left
   values (room) behind for it. The lowering calls this only where a thread
   sleeps on either count or a schedule runs; `left` and `pass_seen` are not
   used. */
void cb_chan_wake(uint64_t signal, uint64_t left, uint64_t pass, uint64_t pass_seen)
{
    (void)left;
    (void)pass_seen;
    if (sched_on())
    {
        if (signal != 0 && atomic_load_explicit(&event_at(signal)->sleepers, memory_order_seq_cst) != 0)
        {
            wake_waiters(event_key(signal));
        }
        else
        {
            SCHED_PENDING = true;
        }
        return;
    }
    if (signal != 0)
    {
        CbEvent *e = event_at(signal);
        if (atomic_load_explicit(&e->gsleepers, memory_order_seq_cst) != 0)
        {
            atomic_fetch_add_explicit(&e->gseq, 1, memory_order_seq_cst);
            (void)word_wake(&e->gseq, true);
        }
        /* R1. The commonest answer first: the watch has seen the side
           served. */
        if (!cover_valid(e) && event_asleep(e))
        {
            if (atomic_load_explicit(&e->self, memory_order_seq_cst) != 0)
            {
                /* A napper asleep on this thread's own processor could not
                   run before this thread stops, and one this thread met
                   asleep less than NAP_BURST_NS ago is being fed a stream:
                   waking it for each value would cost the putter more than
                   the values (a wake-up a value was measured under load,
                   where the waiter sleeps again at once).
                   Either is woken when this thread must wait (R5), and
                   comes by itself at its nap's end otherwise. Any other is
                   woken now. */
                uint64_t now = plat_now_ns();
                bool stream = now - NAP_MET_NS < NAP_BURST_NS;
                NAP_MET_NS = now;
                uint32_t there = atomic_load_explicit(&e->nap_cpu, memory_order_relaxed);
                if (stream || (there != PLAT_CPU_UNKNOWN && there == plat_cpu_now()))
                {
                    EV_OWED = signal;
                }
                else
                {
                    (void)nap_claim(e, true);
                }
            }
            else
            {
                event_token(e, true);
            }
        }
    }
    if (pass != 0)
    {
        /* R2. (The generic sleepers of this side were woken by the put that
           brought what is left.) */
        CbEvent *p = event_at(pass);
        if (atomic_load_explicit(&p->watch, memory_order_seq_cst) == 0 && atomic_load_explicit(&p->self, memory_order_seq_cst) == 0 && event_asleep(p))
        {
            event_token(p, true);
        }
    }
}

/* `cb_chan_lock`'s release: event count `signal` one more first, when not
   0 (the other side's: `can_recv` after a send); the cells let go (one
   compare-and-swap when no thread registered to wait); then the wake-ups
   (`cb_chan_wake`), outside the lock. `pass`, when not 0, is this side's
   count where what this side waits for is left (values after a receive,
   room after a send). */
void cb_chan_unlock(void *m, uint64_t *cells, uint64_t signal, uint64_t left, uint64_t pass)
{
    if (signal != 0)
    {
        (void)atomic_fetch_add_explicit(&event_at(signal)->count, 1, memory_order_seq_cst);
    }
    cb_chan_release(m, cells);
    cb_chan_wake(signal, left, pass, 0);
}

/* The lowering reads an event count's head in line (`cb_event_head`). */
_Static_assert(offsetof(CbEvent, count) == offsetof(cb_event_head, count) && offsetof(CbEvent, spinners) == offsetof(cb_event_head, spinning) &&
                   offsetof(CbEvent, sleepers) == offsetof(cb_event_head, parked) && sizeof(CbEvent) == 64,
               "an event count's head as cbrt.h states it");

/* D-0200: the mutex at `m` released, as a guard's drop releases it. */
void cb_unlock_bare(void *m)
{
    release_mutex((uintptr_t)m);
}

/* `[Guard-Drop]`: the guard at `addr` holds the address of the mutex's
   interior (its first field, so the mutex's own address) and, in the slot
   table, the lock path. */
void guard_drop(uintptr_t addr, uint64_t cells_off, uint32_t inner)
{
    Rt *r = rt();
    uint64_t tok = slots_get(r, addr);
    /* Round 11 (203-3): a reference reached through the guard is live
       (`[Destroy-Not-Solitary]`): the mutex is let go first, then the
       fault. Not in an unwind, which ends what it meets. */
    bool bad = false;
    if (tok && !r->unwinding && !EXIT_UNWINDING && !ts_raw()->cunwind)
    {
        PathRec *live = guard_aliased(r, tok, *(const uintptr_t *)addr, inner);
        if (live)
        {
            /* Stale from here: the unwind's ends do not meet it again. */
            live->valid = false;
            bad = true;
        }
    }
    if (tok)
    {
        invalidate(rt(), tok);
    }
    guard_release(addr, cells_off);
    if (bad)
    {
        loc_t d = ts()->dloc;
        fault("diag.destroy-while-aliased", d.f, d.l);
    }
}

/* Report 315: the mutex a guard at `addr` holds let go, by whichever thread
   ends the guard (it may have been moved to another thread): the entry of
   the thread that locked it ends too. Needs no hold on the runtime: a
   decided program's guard ends here directly (`cb_drop_local`). */
void guard_release(uintptr_t addr, uint64_t cells_off)
{
    uintptr_t key = *(const uintptr_t *)addr;
    uintptr_t cells = key + (uintptr_t)cells_off;
    if (LIKELY(held_pop(key) != 0))
    {
        mutex_release_cells(key, cells);
    }
    else
    {
        release_moved(key, cells);
    }
}

/* ---- D-0261: the whole-state check ----

   With `COBALTC_VERIFY` set, `cb_stmt_pop` re-derives, from the whole of
   the runtime's tables and independently of the per-access checks that
   built them, what those checks rely on: every live path's object exists
   and lists it; every object's token lists name paths of that object, and
   its exclusive list is the non-root exclusive ones among them; every
   ancestors list is closed. A violation is a defect of the runtime or of
   `cobc`'s lowering, never of the program. */

/* D-0264: `COBALTC_TRACE_EVENTS`, read once: one `EV` line on standard
   error per event the trace comparison matches between the tools. */
bool trace_events_on(void)
{
    static _Atomic int on = -1;
    int v = atomic_load_explicit(&on, memory_order_relaxed);
    if (v < 0)
    {
        const char *s = env_var("COBALTC_TRACE_EVENTS");
        v = s && s[0] && strcmp(s, "0") != 0;
        atomic_store_explicit(&on, v, memory_order_relaxed);
    }
    return v != 0;
}

/* Rust's `str::trim` then `parse::<u64>`: an optional `+`, decimal digits,
   no overflow. */
static bool parse_u64_trimmed(const char *s, uint64_t *out)
{
    size_t n = strlen(s);
    size_t i = 0;
    while (i < n && (s[i] == ' ' || (s[i] >= '\t' && s[i] <= '\r')))
    {
        i++;
    }
    while (n > i && (s[n - 1] == ' ' || (s[n - 1] >= '\t' && s[n - 1] <= '\r')))
    {
        n--;
    }
    if (i < n && s[i] == '+')
    {
        i++;
    }
    if (i >= n)
    {
        return false;
    }
    uint64_t v = 0;
    for (; i < n; i++)
    {
        if (s[i] < '0' || s[i] > '9')
        {
            return false;
        }
        uint64_t d = (uint64_t)(s[i] - '0');
        if (v > (UINT64_MAX - d) / 10)
        {
            return false;
        }
        v = v * 10 + d;
    }
    *out = v;
    return true;
}

/* The stride: `COBALTC_VERIFY=1` (or any non-number) checks at every
   statement's end, `COBALTC_VERIFY=N` at every Nth; 0 or unset is off. */
_Atomic int64_t VERIFY_STRIDE = -1;

uint64_t verify_stride(void)
{
    int64_t v = atomic_load_explicit(&VERIFY_STRIDE, memory_order_relaxed);
    if (v < 0)
    {
        const char *s = env_var("COBALTC_VERIFY");
        uint64_t x;
        if (!s || s[0] == 0 || strcmp(s, "0") == 0)
        {
            x = 0;
        }
        else
        {
            if (!parse_u64_trimmed(s, &x))
            {
                x = 1;
            }
            if (x < 1)
            {
                x = 1;
            }
        }
        /* kept below 2^63 so the cache's sign marks "unread" */
        if (x > (uint64_t)INT64_MAX)
        {
            x = (uint64_t)INT64_MAX;
        }
        v = (int64_t)x;
        atomic_store_explicit(&VERIFY_STRIDE, v, memory_order_relaxed);
    }
    return (uint64_t)v;
}

/* A check scans the tables, so it is made no more often than every
   (entries / 64)th statement, whatever the stride asks. */
bool verify_on(void)
{
    uint64_t stride = verify_stride();
    if (stride == 0)
    {
        return false;
    }
    static _Atomic uint64_t count;
    Rt *r = rt();
    uint64_t len = 0;
    size_t no = heaps_len(&r->objs.n), np = heaps_len(&r->paths.n);
    for (size_t h = 0; h < no; h++)
    {
        len += r->objs.h[h].n;
    }
    for (size_t h = 0; h < np; h++)
    {
        len += r->paths.h[h].n;
    }
    uint64_t n = len / 64;
    if (n < stride)
    {
        n = stride;
    }
    return atomic_fetch_add_explicit(&count, 1, memory_order_relaxed) % n == n - 1;
}

/* A violation: one line on standard error, `cbrt verify: {} (thread
   {}{})`, and exit status 4 (internal errors). */
CB_NORET static void verify_fail(cb_buf *what, const cb_buf *at)
{
    cb_buf line = {0};
    cb_buf_str(&line, "cbrt verify: ");
    cb_buf_put(&line, what->p, what->n);
    cb_buf_str(&line, " (thread ");
    buf_u64(&line, me());
    cb_buf_put(&line, at->p, at->n);
    cb_buf_str(&line, ")\n");
    fwrite(line.p, 1, line.n, stderr);
    fflush(stderr);
    plat_exit(4);
}

static bool toklist_has(const toklist *l, uint64_t t)
{
    return u64vec_contains(&l->v, t);
}

/* Each piece of a message: text, or a number (NULL text). */
static void msg(cb_buf *b, const char *s)
{
    cb_buf_str(b, s);
}

CB_COLD void verify_state(void)
{
    ENTERED_SCOPE e = enter();
    (void)e;
    Rt *r = rt();
    TState *t = ts_raw();
    bool has_loc = false;
    loc_t loc = {0, 0};
    if (t->pend.n)
    {
        has_loc = true;
        loc = t->pend.p[t->pend.n - 1];
    }
    else if (t->scopes.n)
    {
        size_t i = t->scopes.p[t->scopes.n - 1];
        if (i < t->stack.n && t->stack.p[i].kind == E_SCOPE)
        {
            has_loc = true;
            loc = t->stack.p[i].u.s.loc;
        }
    }
    cb_buf at = {0};
    if (has_loc && loc.f != NOLOC)
    {
        cb_buf_str(&at, " at ");
        cb_buf_str(&at, loc.f < r->nfiles ? r->files[loc.f] : "?");
        cb_buf_byte(&at, ':');
        buf_u64(&at, loc.l);
    }
    cb_buf w = {0};
    /* Paths: a valid path's object exists and lists the path; ancestors
       lists are closed. In id order: heap by heap, slot by slot. */
    size_t np = heaps_len(&r->paths.n);
    for (size_t h = 0; h < np; h++)
    {
        PathArena *a = &r->paths.h[h];
        for (size_t i = 0; i < a->n; i++)
        {
            if (!a->slots[i].some)
            {
                continue;
            }
            uint64_t tok = PathArena_id_at(a, i);
            PathRec *p = &a->slots[i].v;
            if (!p->valid)
            {
                continue;
            }
            Obj *o = objs_get(r, p->of);
            if (!o)
            {
                msg(&w, "path ");
                buf_u64(&w, tok);
                msg(&w, " (of object ");
                buf_u64(&w, p->of);
                msg(&w, ") is valid but its object has no entry");
                verify_fail(&w, &at);
            }
            if (!toklist_has(&o->toks, tok))
            {
                msg(&w, "path ");
                buf_u64(&w, tok);
                msg(&w, " is a valid path of object ");
                buf_u64(&w, p->of);
                msg(&w, " but the object's token list does not hold it");
                verify_fail(&w, &at);
            }
            if (p->exclusive && !p->is_root && !toklist_has(&o->xtoks, tok))
            {
                msg(&w, "path ");
                buf_u64(&w, tok);
                msg(&w, " is a valid exclusive path of object ");
                buf_u64(&w, p->of);
                msg(&w, " but the object's exclusive list does not hold it");
                verify_fail(&w, &at);
            }
            for (uint32_t k = 0; k < p->ancestors.n; k++)
            {
                uint64_t an = p->ancestors.p[k];
                PathRec *pa = paths_get(r, an);
                if (!pa)
                {
                    continue;
                }
                for (uint32_t j = 0; j < pa->ancestors.n; j++)
                {
                    uint64_t x = pa->ancestors.p[j];
                    if (!u64vec_contains(&p->ancestors, x))
                    {
                        msg(&w, "path ");
                        buf_u64(&w, tok);
                        msg(&w, "'s ancestors list is not closed: it holds ");
                        buf_u64(&w, an);
                        msg(&w, " but not ");
                        buf_u64(&w, an);
                        msg(&w, "'s ancestor ");
                        buf_u64(&w, x);
                        verify_fail(&w, &at);
                    }
                }
            }
        }
    }
    /* Objects: every token listed names a path of this object; the
       exclusive list is the non-root exclusive ones. */
    size_t no = heaps_len(&r->objs.n);
    for (size_t h = 0; h < no; h++)
    {
        ObjArena *a = &r->objs.h[h];
        for (size_t i = 0; i < a->n; i++)
        {
            if (!a->slots[i].some)
            {
                continue;
            }
            uint64_t id = ObjArena_id_at(a, i);
            Obj *o = &a->slots[i].v;
            for (uint32_t k = 0; k < o->toks.v.n; k++)
            {
                uint64_t tk = o->toks.v.p[k];
                PathRec *p = paths_get(r, tk);
                if (!p)
                {
                    msg(&w, "object ");
                    buf_u64(&w, id);
                    msg(&w, " lists token ");
                    buf_u64(&w, tk);
                    msg(&w, ", which names no path");
                    verify_fail(&w, &at);
                }
                if (p->of != id)
                {
                    msg(&w, "object ");
                    buf_u64(&w, id);
                    msg(&w, " lists token ");
                    buf_u64(&w, tk);
                    msg(&w, ", which is a path of object ");
                    buf_u64(&w, p->of);
                    verify_fail(&w, &at);
                }
            }
            for (uint32_t k = 0; k < o->xtoks.v.n; k++)
            {
                uint64_t tk = o->xtoks.v.p[k];
                if (!toklist_has(&o->toks, tk))
                {
                    msg(&w, "object ");
                    buf_u64(&w, id);
                    msg(&w, "'s exclusive list holds token ");
                    buf_u64(&w, tk);
                    msg(&w, ", which its token list does not");
                    verify_fail(&w, &at);
                }
                PathRec *p = paths_get(r, tk);
                if (!(p && p->exclusive && !p->is_root))
                {
                    msg(&w, "object ");
                    buf_u64(&w, id);
                    msg(&w, "'s exclusive list holds token ");
                    buf_u64(&w, tk);
                    msg(&w, ", which is not a non-root exclusive path");
                    verify_fail(&w, &at);
                }
            }
        }
    }
    cb_buf_free(&at);
    cb_buf_free(&w);
}
