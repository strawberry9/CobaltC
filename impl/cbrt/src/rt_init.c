/* The program's start and end, faults, library mode, the standard
   library's externs and the schedule: `cb_init` and the type table it
   builds; a fault's report, unwind and containment (`[Fault-Unwind]`,
   `[Fault-Contain]`, D-0204); `cb_exit` and `cb_terminate_ok`; D-0257's
   library entry points; the arguments, standard streams, number text,
   `$fmt` (D-0297), files, clocks, processes and sockets; and the schedules
   of D-0204 (`COBALTC_SCHEDULE_SEED`). Part of lib.c's translation unit. */

#include <setjmp.h>
#include <stdarg.h>
#include <stdio.h>

#include "rt.h"
#include "diagnostics.h"
#include "fmt.h"
#include "io.h"
#include "plat_io.h"

/* ---- the stamp ----

   This runtime's sources, hashed: `cobc` finds the marker in `libcbrt.a`
   and compares it with the stamp it was built with. CBRT_STAMP is given by
   the build (see build.sh): tools/stamp.c's hash of the files SOURCES
   lists. */
#ifndef CBRT_STAMP
#define CBRT_STAMP "0000000000000000"
#endif
__attribute__((used)) const char CB_RUNTIME_STAMP[27] = "CBRT-STAMP:" CBRT_STAMP;

/* ---- statics ---- */

Rt RT;
bool RT_INIT;

/* D-0292: `COBALTC_RECORD=full` makes every root a recorded path (the
   oracle light tokens are compared with); `=check` aborts where a light
   reference reaches what the lowering should have recorded. D-0315: the
   program was lowered decided. */
_Atomic bool RECORD_FULL;
_Atomic bool RECORD_CHECK;
_Atomic bool DECIDED_PROGRAM;
/* Update 219: the stack a thread uses before a derived `clone` of linked
   types goes on in a loop: 1 MiB, or `COBALTC_CLONE_LOOP_AT` bytes (the
   tests': 0 has every such `clone` made by the loop). */
static _Atomic uint64_t CLONE_LOOP_AT = (uint64_t)1 << 20;
/* D-0292: `COBALTC_RT_STATS` counters of the phase-3 runtime. */
_Atomic bool PH3_ON;
_Atomic uint64_t N_ROOT_LIGHT, N_ROOT_REC, N_PATHS, N_SLOW, N_PROJ_ADDR, N_TOK0_OWNER, N_LIGHT, N_HOLDERS, N_ARRIVALS;

/* D-0293: the marks `cbrt.h` tests inline, per heap. */
uint8_t *cb_marks[256];
uint8_t cb_inline_off;
size_t MARK_LEN[256];

/* How many entries `Reclaimed` holds (THREADS_ENTRIES while threads run),
   and the same by page: the generated code's gates. */
_Atomic size_t cb_reclaimed_entries;
_Atomic uint32_t cb_reclaimed_pages[RECLAIMED_PAGE_BUCKETS];

/* D-0249: 1 under a schedule: the compiled atomic operations call
   `cb_atomic_point`. */
_Atomic uint8_t cb_sched_flag;
_Atomic bool SCHED_ON;

/* How many threads are in a call outside the runtime (`outside`), and how
   many cancellations were ever asked (`cancel_probe` needs no lock while
   there are none). */
_Atomic size_t IN_IO;
_Atomic size_t CANCELS;

__thread bool SCHED_PENDING;

/* D-0315: the program is decided (cbrt.h, `CB_DECIDED`). */
void cb_set_decided(void)
{
    atomic_store_explicit(&DECIDED_PROGRAM, true, memory_order_relaxed);
}

/* ---- internal errors ---- */

void cbrt_internal(const char *msg)
{
    outbuf_flush();
    char line[512];
    int k = snprintf(line, sizeof line, "cbrt: internal: %s\n", msg);
    if (k > 0)
    {
        outbuf_write_err((const uint8_t *)line, (size_t)k < sizeof line ? (size_t)k : sizeof line - 1);
    }
    plat_exit(4);
}

void cbrt_internalf(const char *fmt, ...)
{
    char msg[400];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);
    cbrt_internal(msg);
}

void cbrt_oom(size_t n)
{
    cbrt_internalf("memory allocation of %llu bytes failed", (unsigned long long)n);
}

/* ---- heaps for threads (D-0202) ---- */

/* The calling thread's heap (`cur_heap`): its new objects, slots and
   reclaimed entries are recorded there. */
void set_heap(Rt *r, uint8_t h)
{
    (void)r;
    HEAP = h;
}

/* A heap for a new thread: one no running thread uses and that holds
   nothing, else a new one; when MAX_HEAPS are in use, the one with fewest
   users but the main thread's, shared from then on. */
uint8_t claim_heap(Rt *r)
{
    size_t n = r->heap_users.n;
    size_t h = NO_IDX;
    for (size_t i = 1; i < n; i++)
    {
        if (r->heap_users.p[i] == 0 && objs_heap_empty(r, i) && paths_heap_empty(r, i) && slots_heap_empty(r, i) && reclaimed_heap_empty(r, i))
        {
            h = i;
            break;
        }
    }
    if (h == NO_IDX)
    {
        if (n < MAX_HEAPS)
        {
            u64vec_push(&r->heap_users, 0);
            atomic_store_explicit(&HEAPS_N, r->heap_users.n, memory_order_release);
            h = r->heap_users.n - 1;
        }
        else
        {
            /* `min_by_key`: the first of the least used. */
            h = 0;
            uint64_t best = UINT64_MAX;
            for (size_t i = 1; i < n; i++)
            {
                if (r->heap_users.p[i] < best)
                {
                    best = r->heap_users.p[i];
                    h = i;
                }
            }
            atomic_store_explicit(&HEAP_SHARED[h], true, memory_order_release);
        }
    }
    r->heap_users.p[h]++;
    /* `ensure`: heap h's places exist in every table (each made in order). */
    size_t need = h + 1;
    while (heaps_len(&r->objs.n) < need)
    {
        HEAPS_PUSH(&r->objs, a, a->heap = (uint8_t)k_);
    }
    while (heaps_len(&r->paths.n) < need)
    {
        HEAPS_PUSH(&r->paths, a, a->heap = (uint8_t)k_);
    }
    while (heaps_len(&r->slots.n) < need)
    {
        HEAPS_PUSH(&r->slots, m, {
            m->heap = (uint8_t)k_;
            slotmap_last_none(m);
        });
    }
    while (heaps_len(&r->reclaimed.n) < need)
    {
        HEAPS_PUSH(&r->reclaimed, m, m->heap = (uint8_t)k_);
    }
    /* pool, proj_pool, slot_buf: fixed arrays of MAX_HEAPS, zero = empty. */
    return (uint8_t)h;
}

/* ---- locations, output ---- */

/* The executing statement's location (`cb_at`, a C thread-local in the
   generated program). */
void get_at(uint32_t *file, uint32_t *line)
{
    uint32_t f = NOLOC, l = 0;
    cb_where(&f, &l);
    *file = f;
    *line = l;
}

void set_at(uint32_t file, uint32_t line)
{
    cb_set_where(file, line);
}

/* D-0178: standard output's buffer, written out before a fault's report, a
   read of standard input and the program's end. */
void flush_stdout(void)
{
    outbuf_flush();
}

/* The program's end, however it ends: standard output's buffer (D-0178)
   and every file's (D-0201) written out. */
void flush_at_end(void)
{
    replay_finish();
    outbuf_flush();
    fileio_flush_all();
}

/* Standard error, unbuffered. `outbuf_write_err` writes standard output's
   buffer out first; every report here follows a `flush_stdout`, so it
   finds that buffer empty. */
static void eprint(const char *s)
{
    (void)outbuf_write_err((const uint8_t *)s, strlen(s));
}

/* ---- the program's start ---- */

/* glibc's heap as a fresh process's: the chunks carved from its top at
   addresses 16 past a multiple of 32, so a tree's 32-byte nodes do not
   cross cache lines. Where the top is off, one block of 4104 bytes carved
   from it moves it back, and is kept; a block that did not come from the
   top is freed again. */
#if defined(__linux__) && defined(__GLIBC__)
#include <malloc.h>
#include <unistd.h>
static void align_heap(void)
{
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
    uintptr_t before = (uintptr_t)sbrk(0) - (uintptr_t)mallinfo().keepcost;
    if (before % 32 != 0)
    {
        return;
    }
    void *volatile p = malloc(4104);
    uintptr_t after = (uintptr_t)sbrk(0) - (uintptr_t)mallinfo().keepcost;
#pragma GCC diagnostic pop
    if (p && after == before)
    {
        free(p);
    }
}
#else
static void align_heap(void)
{
}
#endif

static char *dup_cstr_lossy(const char *s)
{
    return diag_lossy((const uint8_t *)s, strlen(s));
}

static bool type_holds_fn(TypeInfo *ts, TypeMap *m, uint32_t id)
{
    bool f;
    size_t i = typemap_get(m, id, &f);
    return f && ts[i].holds_fn;
}

static bool type_quiet(TypeInfo *ts, TypeMap *m, uint32_t id)
{
    bool f;
    size_t i = typemap_get(m, id, &f);
    return f && ts[i].quiet;
}

/* The fixed reference offsets, as `ref_offsets` walks a value (a type
   nested too deep for it is left to the walk): false for None. */
static bool fixed(TypeInfo *ts, TypeMap *m, size_t i, uint32_t depth, u64vec *out)
{
    TypeInfo *t = &ts[i];
    if (!t->has_refs)
    {
        return true;
    }
    if (depth > 32)
    {
        return false;
    }
    switch (t->kind)
    {
    case K_REF:
    case K_GUARD:
        u64vec_push(out, 0);
        return true;
    case K_STRUCT:
        for (uint32_t k = 0; k < t->nfields; k++)
        {
            bool f;
            size_t fi = typemap_get(m, t->fields[k].ty, &f);
            if (!f)
            {
                return false;
            }
            u64vec inner = {0};
            if (!fixed(ts, m, fi, depth + 1, &inner))
            {
                u64vec_free(&inner);
                return false;
            }
            for (uint32_t j = 0; j < inner.n; j++)
            {
                u64vec_push(out, inner.p[j] + t->fields[k].off);
            }
            u64vec_free(&inner);
        }
        return true;
    case K_ARRAY:
    {
        bool f;
        size_t e = typemap_get(m, t->elem, &f);
        if (!f)
        {
            return false;
        }
        u64vec inner = {0};
        if (!fixed(ts, m, e, depth + 1, &inner))
        {
            u64vec_free(&inner);
            return false;
        }
        uint64_t esize = ts[e].size;
        for (uint64_t k = 0; k < t->count; k++)
        {
            for (uint32_t j = 0; j < inner.n; j++)
            {
                u64vec_push(out, inner.p[j] + k * esize);
            }
        }
        u64vec_free(&inner);
        return true;
    }
    case K_ENUM:
        return false;
    default:
        return true;
    }
}

typedef struct
{
    fieldref *p;
    uint32_t n;
    uint32_t cap;
} frvec;

static void frvec_push(frvec *v, uint64_t off, uint32_t ty)
{
    if (v->n == v->cap)
    {
        v->cap = v->cap ? v->cap * 2 : 4;
        v->p = (fieldref *)cb_xrealloc(v->p, v->cap * sizeof(fieldref));
    }
    v->p[v->n].off = off;
    v->p[v->n].ty = ty;
    v->n++;
}

/* Update 219: the parts of type `i` whose destruction its own reaches, by
   position, appended to `out`. */
static void deep_parts(TypeInfo *ts, TypeMap *m, size_t i, frvec *out)
{
    TypeInfo *t = &ts[i];
    bool f;
    size_t p;
    /* D-0355 (finding 011-1): an `Rc`'s or `Arc`'s value, its box's last field
       (`RcBox::value`, `ArcBox::value`). */
    if (t->rc_kind != 0)
    {
        p = typemap_get(m, t->rc_box, &f);
        if (f && ts[p].kind == K_STRUCT && ts[p].nfields > 0)
        {
            size_t q = typemap_get(m, ts[p].fields[ts[p].nfields - 1].ty, &f);
            if (f)
            {
                frvec_push(out, 0, (uint32_t)q);
            }
        }
        return;
    }
    if (t->has_box_of)
    {
        p = typemap_get(m, t->box_of, &f);
        if (f)
        {
            frvec_push(out, 0, (uint32_t)p);
        }
        return;
    }
    if (t->has_vec_elem)
    {
        p = typemap_get(m, t->vec_elem, &f);
        if (f)
        {
            frvec_push(out, 0, (uint32_t)p);
        }
        return;
    }
    switch (t->kind)
    {
    case K_STRUCT:
        for (uint32_t k = 0; k < t->nowning; k++)
        {
            p = typemap_get(m, t->owning[k].ty, &f);
            if (f)
            {
                frvec_push(out, 0, (uint32_t)p);
            }
        }
        break;
    case K_ENUM:
        for (uint32_t k = 0; k < t->nvariants; k++)
        {
            if (t->variants[k] != NOTYPE)
            {
                p = typemap_get(m, t->variants[k], &f);
                if (f)
                {
                    frvec_push(out, 0, (uint32_t)p);
                }
            }
        }
        break;
    case K_ARRAY:
        p = typemap_get(m, t->elem, &f);
        if (f)
        {
            frvec_push(out, 0, (uint32_t)p);
        }
        break;
    default:
        break;
    }
}

/* Update 219: `deep`, the types on a cycle of `deep_parts` among those whose
   destruction does something (a resource, a holder of `fn` values): the
   strongly connected parts of that graph with more than one type or an
   edge to itself (Tarjan's, with a stack of its own). */
static void mark_deep(TypeInfo *ts, TypeMap *m, size_t n)
{
    frvec *edges = (frvec *)cb_xcalloc(n ? n : 1, sizeof(frvec));
    for (size_t i = 0; i < n; i++)
    {
        if (ts[i].is_resource || ts[i].holds_fn)
        {
            deep_parts(ts, m, i, &edges[i]);
        }
    }
    size_t *index = (size_t *)cb_xcalloc(n ? n : 1, sizeof(size_t));
    size_t *low = (size_t *)cb_xcalloc(n ? n : 1, sizeof(size_t));
    bool *on = (bool *)cb_xcalloc(n ? n : 1, sizeof(bool));
    size_t *stack = (size_t *)cb_xcalloc(n ? n : 1, sizeof(size_t));
    size_t *frv = (size_t *)cb_xcalloc(n ? n : 1, sizeof(size_t));
    uint32_t *fre = (uint32_t *)cb_xcalloc(n ? n : 1, sizeof(uint32_t));
    size_t sp = 0, next = 1;
    for (size_t s = 0; s < n; s++)
    {
        if (index[s] != 0 || !(ts[s].is_resource || ts[s].holds_fn))
        {
            continue;
        }
        size_t csp = 0;
        frv[csp] = s;
        fre[csp] = 0;
        csp++;
        index[s] = low[s] = next++;
        stack[sp++] = s;
        on[s] = true;
        while (csp > 0)
        {
            size_t v = frv[csp - 1];
            if (fre[csp - 1] < edges[v].n)
            {
                size_t w = edges[v].p[fre[csp - 1]++].ty;
                if (!(ts[w].is_resource || ts[w].holds_fn))
                {
                    continue;
                }
                if (index[w] == 0)
                {
                    index[w] = low[w] = next++;
                    stack[sp++] = w;
                    on[w] = true;
                    frv[csp] = w;
                    fre[csp] = 0;
                    csp++;
                }
                else if (on[w] && index[w] < low[v])
                {
                    low[v] = index[w];
                }
                continue;
            }
            if (low[v] == index[v])
            {
                size_t top = sp;
                while (stack[sp - 1] != v)
                {
                    sp--;
                }
                sp--;
                bool cyc = top - sp > 1;
                for (uint32_t k = 0; !cyc && k < edges[v].n; k++)
                {
                    cyc = edges[v].p[k].ty == v;
                }
                for (size_t k = sp; k < top; k++)
                {
                    on[stack[k]] = false;
                    ts[stack[k]].deep = cyc;
                }
            }
            csp--;
            if (csp > 0)
            {
                size_t u = frv[csp - 1];
                if (low[v] < low[u])
                {
                    low[u] = low[v];
                }
            }
        }
    }
    for (size_t i = 0; i < n; i++)
    {
        free(edges[i].p);
    }
    free(edges);
    free(index);
    free(low);
    free(on);
    free(stack);
    free(frv);
    free(fre);
}

/* Each `tree` type's Box pointers (`box_plan`): false for None. */
static bool local_plan(TypeInfo *ts, size_t i, uint32_t depth, frvec *v)
{
    TypeInfo *t = &ts[i];
    if (!t->is_resource && !t->holds_fn)
    {
        return true;
    }
    if (depth > 8 || !t->tree)
    {
        return false;
    }
    if (t->has_box_of)
    {
        if (t->ntree_parts == 0)
        {
            return false;
        }
        uint32_t inner = t->tree_parts[0].ty;
        if (inner == NOTYPE || ts[inner].size == 0)
        {
            return false;
        }
        frvec_push(v, 0, inner);
        return true;
    }
    switch (t->kind)
    {
    case K_STRUCT:
        for (uint32_t k = 0; k < t->ntree_parts; k++)
        {
            frvec sub = {0};
            if (!local_plan(ts, t->tree_parts[k].ty, depth + 1, &sub))
            {
                free(sub.p);
                return false;
            }
            for (uint32_t j = 0; j < sub.n; j++)
            {
                frvec_push(v, t->tree_parts[k].off + sub.p[j].off, sub.p[j].ty);
            }
            free(sub.p);
        }
        return true;
    case K_ENUM:
    {
        /* Laid out as its one Box (D-0298): a null pointer is the other
           variant, which holds nothing. */
        if (!t->has_niche)
        {
            return false;
        }
        size_t some = t->niche_some, none = t->niche_none;
        if (t->payload_off != 0 || t->ntree_parts != 2 || none >= t->ntree_parts || t->tree_parts[none].ty != NOTYPE)
        {
            return false;
        }
        if (some >= t->ntree_parts)
        {
            return false;
        }
        uint32_t vv = t->tree_parts[some].ty;
        if (vv == NOTYPE || !ts[vv].has_box_of)
        {
            return false;
        }
        return local_plan(ts, vv, depth + 1, v);
    }
    case K_ARRAY:
    {
        if (t->ntree_parts == 0)
        {
            return false;
        }
        uint32_t e = t->tree_parts[0].ty;
        frvec ep = {0};
        if (!local_plan(ts, e, depth + 1, &ep))
        {
            free(ep.p);
            return false;
        }
        if (ep.n == 0)
        {
            free(ep.p);
            return true;
        }
        if (t->count > 64)
        {
            free(ep.p);
            return false;
        }
        uint64_t es = ts[e].size;
        for (uint64_t k = 0; k < t->count; k++)
        {
            for (uint32_t j = 0; j < ep.n; j++)
            {
                frvec_push(v, k * es + ep.p[j].off, ep.p[j].ty);
            }
        }
        free(ep.p);
        return true;
    }
    default:
        return false;
    }
}

void cb_init(const char *const *files, size_t nfiles, const CbType *types, size_t ntypes, const uint32_t *ids)
{
    const char *record = plat_getenv("COBALTC_RECORD");
    atomic_store_explicit(&RECORD_FULL, record && strcmp(record, "full") == 0, memory_order_relaxed);
    atomic_store_explicit(&RECORD_CHECK, record && strcmp(record, "check") == 0, memory_order_relaxed);
    /* D-0293: under either oracle every entry is the runtime's. */
    cb_inline_off = record != NULL;
    atomic_store_explicit(&PH3_ON, plat_getenv("COBALTC_RT_STATS") != NULL, memory_order_relaxed);
    netio_set_cancel_probe(cancel_probe);
    netio_wake_init();
    sched_init();
    /* Report 385: a replay, read now, sets `cb_sched_flag` before the
       program's first in-line channel lock. */
    (void)replay_on();
    {
        const char *at = plat_getenv("COBALTC_CLONE_LOOP_AT");
        if (at && *at >= '0' && *at <= '9')
        {
            atomic_store_explicit(&CLONE_LOOP_AT, strtoull(at, NULL, 10), memory_order_relaxed);
        }
    }
    set_stack_floor();
    outbuf_prepare();
    cb_alloc_traced = replay_on() ? 1 : 0;
    if (cb_alloc_traced)
    {
        alloc_gate(AL_GATE_SLOW);
    }
    Rt *r = rt();
    /* The type map: open addressing, a power-of-two size, the empty slot
       NOTYPE (never a valid id). */
    size_t cap = 16;
    while (cap < ntypes * 2)
    {
        cap *= 2;
    }
    TypeMap *m = &r->type_map;
    m->ids = (uint32_t *)cb_xmalloc(cap * sizeof(uint32_t));
    m->pos = (uint32_t *)cb_xcalloc(cap, sizeof(uint32_t));
    for (size_t i = 0; i < cap; i++)
    {
        m->ids[i] = NOTYPE;
    }
    m->mask = cap - 1;
    for (size_t i = 0; i < ntypes; i++)
    {
        uint32_t id = ids[i];
        size_t at = (size_t)(id * 0x9E3779B1u) & m->mask;
        for (;;)
        {
            if (m->ids[at] == NOTYPE)
            {
                m->ids[at] = id;
                m->pos[at] = (uint32_t)i;
                break;
            }
            if (m->ids[at] == id)
            {
                cbrt_internalf("two type descriptors share the id %u", id);
            }
            at = (at + 1) & m->mask;
        }
    }
    r->files = (char **)cb_xcalloc(nfiles, sizeof(char *));
    r->nfiles = nfiles;
    for (size_t i = 0; i < nfiles; i++)
    {
        r->files[i] = dup_cstr_lossy(files[i]);
    }
    TypeInfo *ts = (TypeInfo *)cb_xcalloc(ntypes, sizeof(TypeInfo));
    for (size_t i = 0; i < ntypes; i++)
    {
        const CbType *t = &types[i];
        TypeInfo *x = &ts[i];
        x->name = t->name ? dup_cstr_lossy(t->name) : dup_cstr_lossy("");
        x->size = t->size;
        x->kind = t->kind;
        x->is_resource = t->is_resource != 0;
        x->has_refs = t->has_refs != 0;
        x->ends_early = t->ends_early != 0;
        x->drop = t->drop;
        x->nfields = t->nfields;
        x->fields = (fieldref *)cb_xcalloc(t->nfields, sizeof(fieldref));
        for (uint32_t k = 0; k < t->nfields; k++)
        {
            x->fields[k].off = t->fields[k].off;
            x->fields[k].ty = t->fields[k].ty;
        }
        x->nvariants = t->nvariants;
        x->variants = (uint32_t *)cb_xcalloc(t->nvariants, sizeof(uint32_t));
        for (uint32_t k = 0; k < t->nvariants; k++)
        {
            x->variants[k] = t->variants[k];
        }
        x->payload_off = t->payload_off;
        x->elem = t->elem;
        x->count = t->count;
        x->owner = t->owner != 0;
        x->chain_drop = t->owner == 2 && t->kind == K_STRUCT;
        x->holds_fn = t->kind == K_FN;
        x->rc_kind = (uint8_t)(t->kind == K_STRUCT && t->elem != 0 && (t->owner == 2 || t->owner == 3) ? t->owner - 1 : 0);
        x->rc_box = x->rc_kind != 0 ? t->elem - 1 : 0;
        x->has_box_of = t->kind == K_STRUCT && t->elem != 0 && x->rc_kind == 0;
        x->box_of = x->has_box_of ? t->elem - 1 : 0;
        x->has_vec_plain = t->kind == K_STRUCT && t->count != 0 && t->nfields == 3;
        x->vec_plain = x->has_vec_plain ? t->count - 1 : 0;
        x->has_vec_elem = t->kind == K_STRUCT && t->payload_off != 0 && t->nfields == 3 && t->count == 0;
        x->vec_elem = x->has_vec_elem ? (uint32_t)(t->payload_off - 1) : 0;
        x->has_vec_of = t->kind == K_STRUCT && t->vec_of != 0 && t->nfields == 3;
        x->vec_of_ty = x->has_vec_of ? t->vec_of - 1 : 0;
        x->has_niche = t->kind == K_ENUM && t->elem != 0;
        if (x->has_niche)
        {
            x->niche_some = (size_t)t->elem - 1;
            x->niche_none = t->count > 0 ? (size_t)t->count - 1 : 0;
        }
    }
    /* D-0089: `holds_fn` through fields, elements and payloads. */
    for (;;)
    {
        bool changed = false;
        for (size_t i = 0; i < ntypes; i++)
        {
            TypeInfo *t = &ts[i];
            if (t->holds_fn)
            {
                continue;
            }
            bool inner = false;
            for (uint32_t k = 0; k < t->nfields && !inner; k++)
            {
                inner = type_holds_fn(ts, m, t->fields[k].ty);
            }
            for (uint32_t k = 0; k < t->nvariants && !inner; k++)
            {
                inner = t->variants[k] != NOTYPE && type_holds_fn(ts, m, t->variants[k]);
            }
            if (!inner && t->kind == K_ARRAY)
            {
                inner = type_holds_fn(ts, m, t->elem);
            }
            if (inner)
            {
                t->holds_fn = true;
                changed = true;
            }
        }
        if (!changed)
        {
            break;
        }
    }
    for (size_t i = 0; i < ntypes; i++)
    {
        u64vec f = {0};
        if (fixed(ts, m, i, 0, &f))
        {
            ts[i].has_fixed_refs = true;
            ts[i].fixed_refs = f.p;
            ts[i].nfixed_refs = f.n;
        }
        else
        {
            u64vec_free(&f);
        }
    }
    for (size_t i = 0; i < ntypes; i++)
    {
        TypeInfo *t = &ts[i];
        if (t->kind != K_STRUCT)
        {
            continue;
        }
        frvec v = {0};
        for (uint32_t k = 0; k < t->nfields; k++)
        {
            bool f;
            size_t fi = typemap_get(m, t->fields[k].ty, &f);
            if (f && (ts[fi].is_resource || ts[fi].holds_fn))
            {
                frvec_push(&v, t->fields[k].off, t->fields[k].ty);
            }
        }
        t->owning = v.p;
        t->nowning = v.n;
    }
    /* `tree`: the greatest set closed under its parts (a Box's referent may
       be the type itself), every type that may be one first, then each with
       a part outside struck out until none changes. */
    for (size_t i = 0; i < ntypes; i++)
    {
        TypeInfo *t = &ts[i];
        bool ok = true;
        frvec parts = {0};
        bool f;
        if (!t->is_resource && !t->holds_fn)
        {
            ok = true;
        }
        else if (t->has_box_of)
        {
            size_t p = typemap_get(m, t->box_of, &f);
            if (f)
            {
                frvec_push(&parts, 0, (uint32_t)p);
            }
            else
            {
                ok = false;
            }
        }
        else if (t->drop || t->has_vec_plain)
        {
            ok = false;
        }
        else
        {
            switch (t->kind)
            {
            case K_STRUCT:
                for (uint32_t k = 0; k < t->nowning && ok; k++)
                {
                    size_t p = typemap_get(m, t->owning[k].ty, &f);
                    if (f)
                    {
                        frvec_push(&parts, t->owning[k].off, (uint32_t)p);
                    }
                    else
                    {
                        ok = false;
                    }
                }
                break;
            case K_ENUM:
                for (uint32_t k = 0; k < t->nvariants && ok; k++)
                {
                    if (t->variants[k] == NOTYPE)
                    {
                        frvec_push(&parts, 0, NOTYPE);
                        continue;
                    }
                    size_t p = typemap_get(m, t->variants[k], &f);
                    if (f)
                    {
                        frvec_push(&parts, 0, (uint32_t)p);
                    }
                    else
                    {
                        ok = false;
                    }
                }
                break;
            case K_ARRAY:
            {
                size_t p = typemap_get(m, t->elem, &f);
                if (f)
                {
                    frvec_push(&parts, 0, (uint32_t)p);
                }
                else
                {
                    ok = false;
                }
                break;
            }
            default:
                ok = false;
                break;
            }
        }
        if (ok)
        {
            t->tree = true;
            t->tree_parts = parts.p;
            t->ntree_parts = parts.n;
        }
        else
        {
            free(parts.p);
        }
    }
    for (;;)
    {
        bool changed = false;
        for (size_t i = 0; i < ntypes; i++)
        {
            TypeInfo *t = &ts[i];
            if (!t->tree)
            {
                continue;
            }
            bool out = false;
            for (uint32_t k = 0; k < t->ntree_parts; k++)
            {
                uint32_t p = t->tree_parts[k].ty;
                if (p != NOTYPE && !ts[p].tree)
                {
                    out = true;
                    break;
                }
            }
            if (out)
            {
                t->tree = false;
                free(t->tree_parts);
                t->tree_parts = NULL;
                t->ntree_parts = 0;
                changed = true;
            }
        }
        if (!changed)
        {
            break;
        }
    }
    for (size_t i = 0; i < ntypes; i++)
    {
        if (ts[i].tree && ts[i].is_resource)
        {
            frvec v = {0};
            if (local_plan(ts, i, 0, &v))
            {
                ts[i].has_box_plan = true;
                ts[i].box_plan = v.p;
                ts[i].nbox_plan = v.n;
            }
            else
            {
                free(v.p);
            }
        }
    }
    for (;;)
    {
        bool changed = false;
        for (size_t i = 0; i < ntypes; i++)
        {
            TypeInfo *t = &ts[i];
            if (!t->has_box_plan)
            {
                continue;
            }
            bool strike = false;
            for (uint32_t k = 0; k < t->nbox_plan; k++)
            {
                TypeInfo *q = &ts[t->box_plan[k].ty];
                if (!q->has_box_plan && (q->is_resource || q->holds_fn))
                {
                    strike = true;
                    break;
                }
            }
            if (strike)
            {
                t->has_box_plan = false;
                free(t->box_plan);
                t->box_plan = NULL;
                t->nbox_plan = 0;
                changed = true;
            }
        }
        if (!changed)
        {
            break;
        }
    }
    mark_deep(ts, m, ntypes);
    /* `quiet`: the greatest set closed under its parts, as `tree`, with a
       plain `Vec` (cobc's native `Vec::drop`) a part too. */
    for (size_t i = 0; i < ntypes; i++)
    {
        TypeInfo *t = &ts[i];
        if (!t->is_resource && !t->holds_fn)
        {
            t->quiet = true;
        }
        else if (t->holds_fn || t->kind == K_HANDLE || t->kind == K_GUARD || t->kind == K_FN)
        {
            t->quiet = false;
        }
        else if (t->has_box_of || (t->has_vec_plain && t->drop))
        {
            t->quiet = true;
        }
        else
        {
            t->quiet = !t->drop && (t->kind == K_STRUCT || t->kind == K_ENUM || t->kind == K_ARRAY);
        }
    }
    for (;;)
    {
        bool changed = false;
        for (size_t i = 0; i < ntypes; i++)
        {
            TypeInfo *t = &ts[i];
            if (!t->quiet || (!t->is_resource && !t->holds_fn) || (t->has_vec_plain && t->drop))
            {
                continue;
            }
            bool out = false;
            if (t->has_box_of)
            {
                out = !type_quiet(ts, m, t->box_of);
            }
            else if (t->kind == K_STRUCT)
            {
                for (uint32_t k = 0; k < t->nowning && !out; k++)
                {
                    out = !type_quiet(ts, m, t->owning[k].ty);
                }
            }
            else if (t->kind == K_ENUM)
            {
                for (uint32_t k = 0; k < t->nvariants && !out; k++)
                {
                    out = t->variants[k] != NOTYPE && !type_quiet(ts, m, t->variants[k]);
                }
            }
            else
            {
                out = !type_quiet(ts, m, t->elem);
            }
            if (out)
            {
                t->quiet = false;
                changed = true;
            }
        }
        if (!changed)
        {
            break;
        }
    }
    /* `may_fault`: the least set closed under parts over the types with a
       destructor of their own (but std's `Vec`'s) or a `fn` value, a
       handle, a guard or a `Box`; computed as the greatest set of types
       without, from `!quiet` down. */
    for (size_t i = 0; i < ntypes; i++)
    {
        ts[i].may_fault = !ts[i].quiet;
    }
    for (;;)
    {
        bool changed = false;
        for (size_t i = 0; i < ntypes; i++)
        {
            TypeInfo *t = &ts[i];
            if (!t->may_fault || t->holds_fn || t->kind == K_HANDLE || t->kind == K_GUARD || t->kind == K_FN || t->has_box_of)
            {
                continue;
            }
            bool vec = t->has_vec_elem && t->drop;
            if (t->drop && !vec)
            {
                continue;
            }
            bool out = false;
            bool f;
            if (vec)
            {
                size_t e = typemap_get(m, t->vec_elem, &f);
                out = !f || ts[e].may_fault;
            }
            else if (t->kind == K_STRUCT)
            {
                for (uint32_t k = 0; k < t->nowning && !out; k++)
                {
                    size_t e = typemap_get(m, t->owning[k].ty, &f);
                    out = !f || ts[e].may_fault;
                }
            }
            else if (t->kind == K_ENUM)
            {
                for (uint32_t k = 0; k < t->nvariants && !out; k++)
                {
                    if (t->variants[k] != NOTYPE)
                    {
                        size_t e = typemap_get(m, t->variants[k], &f);
                        out = !f || ts[e].may_fault;
                    }
                }
            }
            else if (t->kind == K_ARRAY)
            {
                size_t e = typemap_get(m, t->elem, &f);
                out = !f || ts[e].may_fault;
            }
            else
            {
                out = true;
            }
            if (!out)
            {
                t->may_fault = false;
                changed = true;
            }
        }
        if (!changed)
        {
            break;
        }
    }
    for (size_t i = 0; i < ntypes; i++)
    {
        TypeInfo *t = &ts[i];
        uint32_t k = 0;
        while (t->kind == K_STRUCT && k < t->nowning && type_quiet(ts, m, t->owning[k].ty))
        {
            k++;
        }
        t->nquiet_owning = k;
    }
    r->types = ts;
    r->ntypes = ntypes;
    r->objs.h[0].heap = 0;
    r->paths.h[0].heap = 0;
    r->slots.h[0].heap = 0;
    slotmap_last_none(&r->slots.h[0]);
    r->reclaimed.h[0].heap = 0;
    r->unwinding = false;
    r->fault_report = NULL;
    u64vec_push(&r->heap_users, 1);
    RT_INIT = true;
    align_heap();
}

/* ---- faults ---- */

/* The diagnostic's name is borrowed from the C string (a literal in the
   generated C), not copied: a contained fault leaves this frame by a jump
   that drops nothing (CHG-0338). */
void cb_fault(const char *diag, uint32_t file, uint32_t line)
{
    (void)enter();
    const char *id = diag_utf8_ok((const uint8_t *)diag, strlen(diag)) ? diag : "diag.internal-error";
    fault(id, file, line);
}

/* A fault carrying the program's message (`assert`, D-0065). */
void cb_fault_msg(const char *diag, const uint8_t *msg, uint64_t n, uint32_t file, uint32_t line)
{
    (void)enter();
    const char *id = diag_utf8_ok((const uint8_t *)diag, strlen(diag)) ? diag : "diag.internal-error";
    cb_buf b = {0};
    cb_buf_str(&b, id);
    cb_buf_byte(&b, DETAIL_SEP);
    if (n)
    {
        char *m = diag_lossy(msg, (size_t)n);
        cb_buf_str(&b, m);
        free(m);
    }
    cb_buf_byte(&b, 0);
    fault_owned((char *)b.p, file, line);
}

/* Report 065: the checked faults with the values their check compared,
   as the static diagnostics give them. Each is out of line and cold; the
   generated code calls it only where the check failed. */
static CB_NORET void fault_detail(const char *id, const char *msg, uint32_t file, uint32_t line)
{
    size_t k = strlen(id), m = strlen(msg);
    char *raw = (char *)cb_xmalloc(k + m + 2);
    memcpy(raw, id, k);
    raw[k] = DETAIL_SEP;
    memcpy(raw + k + 1, msg, m + 1);
    (void)enter();
    fault_owned(raw, file, line);
}

void cb_fault_index(uint64_t i, uint64_t n, uint32_t file, uint32_t line)
{
    char msg[160];
    snprintf(msg, sizeof msg, "index %llu is out of bounds for length %llu", (unsigned long long)i, (unsigned long long)n);
    fault_detail("diag.index-out-of-bounds", msg, file, line);
}

void cb_fault_range(uint64_t lo, uint64_t hi, uint64_t n, uint32_t file, uint32_t line)
{
    char msg[200];
    if (lo > hi)
    {
        snprintf(msg, sizeof msg, "range %llu..%llu ends before it starts (length %llu)", (unsigned long long)lo, (unsigned long long)hi, (unsigned long long)n);
    }
    else
    {
        snprintf(msg, sizeof msg, "range %llu..%llu is out of bounds for length %llu", (unsigned long long)lo, (unsigned long long)hi, (unsigned long long)n);
    }
    fault_detail("diag.index-out-of-bounds", msg, file, line);
}

/* The bounds of an integer type of `bits` bits, as text. */
static void int_bounds(uint32_t is_signed, uint32_t bits, char *lo, char *hi)
{
    uint64_t lhi, llo, hhi, hlo;
    if (bits >= 128)
    {
        if (is_signed)
        {
            lhi = (uint64_t)1 << 63;
            llo = 0;
            hhi = ~((uint64_t)1 << 63);
            hlo = ~(uint64_t)0;
        }
        else
        {
            lhi = llo = 0;
            hhi = hlo = ~(uint64_t)0;
        }
    }
    else if (is_signed)
    {
        int64_t mn = bits >= 64 ? INT64_MIN : -((int64_t)1 << (bits - 1));
        int64_t mx = bits >= 64 ? INT64_MAX : ((int64_t)1 << (bits - 1)) - 1;
        lhi = ~(uint64_t)0;
        llo = (uint64_t)mn;
        hhi = 0;
        hlo = (uint64_t)mx;
    }
    else
    {
        lhi = llo = hhi = 0;
        hlo = bits >= 64 ? ~(uint64_t)0 : (((uint64_t)1 << bits) - 1);
    }
    lo[fmt_int_text(lhi, llo, is_signed != 0, lo)] = 0;
    hi[fmt_int_text(hhi, hlo, is_signed != 0, hi)] = 0;
}

void cb_fault_arith(const char *op, const char *ty, uint32_t is_signed, uint32_t bits, uint64_t a_hi, uint64_t a_lo, uint64_t b_hi, uint64_t b_lo, uint32_t file, uint32_t line)
{
    char a[48], b[48], lo[48], hi[48];
    a[fmt_int_text(a_hi, a_lo, is_signed != 0, a)] = 0;
    b[fmt_int_text(b_hi, b_lo, is_signed != 0, b)] = 0;
    int_bounds(is_signed, bits, lo, hi);
    char msg[320];
    snprintf(msg, sizeof msg, "%s %s %s is outside `%s` (%s to %s)", a, op, b, ty, lo, hi);
    fault_detail("diag.arith-overflow", msg, file, line);
}

/* `cb_fault_arith` from what the checked operation leaves at hand, so the
   operation's hot path keeps no copy of an operand it overwrites: for `+`
   and `-` the wrapped result `r` (in the type's width) and `b`, the first
   operand being `r - b` or `r + b` modulo 2^bits; for `*` of at most 64
   bits the product at double width and `b`, the first operand being the
   product divided by `b` exactly (`b` is not 0 when it overflowed). Each
   value is sign-extended to 128 bits when the type is signed. */
void cb_fault_arith_r(const char *op, const char *ty, uint32_t is_signed, uint32_t bits, uint64_t r_hi, uint64_t r_lo, uint64_t b_hi, uint64_t b_lo, uint32_t file, uint32_t line)
{
    cb_u128 r = ((cb_u128)r_hi << 64) | (cb_u128)r_lo;
    cb_u128 b = ((cb_u128)b_hi << 64) | (cb_u128)b_lo;
    cb_u128 a;
    if (op[0] == '+')
    {
        a = r - b;
    }
    else if (op[0] == '-')
    {
        a = r + b;
    }
    else if (b == 0)
    {
        a = 0;
    }
    else if (is_signed)
    {
        a = (cb_u128)((cb_i128)r / (cb_i128)b);
    }
    else
    {
        a = r / b;
    }
    if (bits < 128)
    {
        cb_u128 m = ((cb_u128)1 << bits) - 1;
        a &= m;
        if (is_signed && ((a >> (bits - 1)) & 1) != 0)
        {
            a |= ~m;
        }
    }
    cb_fault_arith(op, ty, is_signed, bits, (uint64_t)(a >> 64), (uint64_t)a, b_hi, b_lo, file, line);
}

/* `*` by an odd constant `c`: the other operand is the wrapped product `r`
   times `c`'s inverse modulo 2^bits (an odd number has one), which is that
   operand exactly. `c_first`: whether `c` is the first operand. */
void cb_fault_arith_c(const char *ty, uint32_t is_signed, uint32_t bits, uint64_t r_hi, uint64_t r_lo, uint64_t c_hi, uint64_t c_lo, uint32_t c_second, uint32_t file, uint32_t line)
{
    cb_u128 r = ((cb_u128)r_hi << 64) | (cb_u128)r_lo;
    cb_u128 c = ((cb_u128)c_hi << 64) | (cb_u128)c_lo;
    cb_u128 inv = c;
    for (int i = 0; i < 7; i++)
    {
        inv *= 2 - c * inv;
    }
    cb_u128 x = r * inv;
    if (bits < 128)
    {
        cb_u128 m = ((cb_u128)1 << bits) - 1;
        x &= m;
        if (is_signed && ((x >> (bits - 1)) & 1) != 0)
        {
            x |= ~m;
        }
    }
    if (c_second)
    {
        cb_fault_arith("*", ty, is_signed, bits, (uint64_t)(x >> 64), (uint64_t)x, c_hi, c_lo, file, line);
    }
    cb_fault_arith("*", ty, is_signed, bits, c_hi, c_lo, (uint64_t)(x >> 64), (uint64_t)x, file, line);
}

/* Report 065: the other checked integer faults with their values: `-a` at
   the minimum (`op` "neg", `id` diag.arith-overflow), `a / b` and `a % b`
   of the minimum by -1 (diag.div-overflow) or by zero (diag.div-by-zero),
   and `a << n`, `a >> n` with `n` at or beyond the width
   (diag.shift-amount-out-of-range, `n` a `u32`). Values are sign-extended
   to 128 bits when the type is signed. */
void cb_fault_op(const char *id, const char *op, const char *ty, uint32_t is_signed, uint32_t bits, uint64_t a_hi, uint64_t a_lo, uint64_t b_hi, uint64_t b_lo, uint32_t file, uint32_t line)
{
    char a[48], b[48], lo[48], hi[48];
    a[fmt_int_text(a_hi, a_lo, is_signed != 0, a)] = 0;
    int_bounds(is_signed, bits, lo, hi);
    char msg[512];
    if (strcmp(op, "neg") == 0)
    {
        snprintf(msg, sizeof msg, "-(%s) is outside `%s` (%s to %s)", a, ty, lo, hi);
    }
    else if (strcmp(op, "fetch_add") == 0 || strcmp(op, "fetch_sub") == 0)
    {
        /* Report 375: `Atomic::fetch_add`/`fetch_sub` by `b` of the value
           `a` the atomic held, named first, so that the caret goes under
           the call (`op_column`). */
        int add = op[6] == 'a';
        b[fmt_int_text(b_hi, b_lo, is_signed != 0, b)] = 0;
        snprintf(msg, sizeof msg, "`Atomic::%s` of %s %s %s: %s %s %s is outside `%s` (%s to %s)", op, b, add ? "to" : "from", a, a, add ? "+" : "-", b, ty, lo, hi);
    }
    else if (op[0] == '<' || op[0] == '>')
    {
        b[fmt_int_text(b_hi, b_lo, false, b)] = 0;
        snprintf(msg, sizeof msg, "%s %s %s: the shift amount %s is not below %u, the width of `%s`", a, op, b, b, (unsigned)bits, ty);
    }
    else if (strcmp(id, "diag.div-by-zero") == 0)
    {
        snprintf(msg, sizeof msg, "%s %s 0: the divisor is zero", a, op);
    }
    else
    {
        b[fmt_int_text(b_hi, b_lo, is_signed != 0, b)] = 0;
        snprintf(msg, sizeof msg, "%s %s %s is outside `%s` (%s to %s)", a, op, b, ty, lo, hi);
    }
    fault_detail(id, msg, file, line);
}

void cb_fault_narrow(const char *from, const char *to, uint32_t is_signed, uint64_t v_hi, uint64_t v_lo, uint32_t to_signed, uint32_t to_bits, uint32_t file, uint32_t line)
{
    char v[48], lo[48], hi[48];
    v[fmt_int_text(v_hi, v_lo, is_signed != 0, v)] = 0;
    int_bounds(to_signed, to_bits, lo, hi);
    char msg[320];
    snprintf(msg, sizeof msg, "the `%s` %s does not fit `%s` (%s to %s)", from, v, to, lo, hi);
    fault_detail("diag.narrowing-overflow", msg, file, line);
}

void cb_fault_to_int(const char *to, double v, uint32_t to_signed, uint32_t to_bits, uint32_t file, uint32_t line)
{
    char lo[48], hi[48], f[FMT_FLOAT_MAX + 1];
    f[fmt_format_float(v, 0, f)] = 0;
    int_bounds(to_signed, to_bits, lo, hi);
    char msg[320];
    snprintf(msg, sizeof msg, "%s does not fit `%s` (%s to %s)", f, to, lo, hi);
    fault_detail("diag.narrowing-overflow", msg, file, line);
}

/* Report 170: while an unwind (`[Fault-Unwind]`, `[Terminate-Exit]`, a
   contained fault's) runs a destructor, where a fault of that destructor
   returns to (`run_drop_guarded`), so the unwind goes on with the next
   destructor; and the reports of such faults, in the order they happened,
   reported after the fault that started the unwind. */
static __thread jmp_buf *DROP_JMP;
static __thread cb_buf LATER_FAULTS;
/* Report 277: while a contained fault unwinds its thread, that fault's
   report: a destructor that faults then ends the program, and both faults
   are reported, the first one first. */
static __thread char *CUNWIND_FIRST;

void run_drop_guarded(void (*d)(CbRef), CbRef self)
{
    jmp_buf here;
    jmp_buf *prev = DROP_JMP;
    uint32_t drops = DROPS_RUNNING;
    drop_mark *marks = DROP_MARKS;
    TState *t = ts_raw();
    size_t depth = t->stack.n;
    size_t nnotes = t->notes.n;
    struct cb_retnote *rets = RET_TOP;
    if (setjmp(here) == 0)
    {
        jump_plainly(&here);
        DROP_JMP = &here;
        d(self);
    }
    else
    {
        /* The destructor faulted: what it left open is folded as the unwind
           folds, so its caller finds the scopes it opened. */
        DROP_JMP = prev;
        DROPS_RUNNING = drops;
        DROP_MARKS = marks;
        /* Report D09: the values being returned inside the destructor end
           with it, the ones outside it are left. */
        struct cb_retnote *floor = RET_FLOOR;
        RET_FLOOR = rets;
        fold_frames_to(depth, nnotes);
        RET_FLOOR = floor;
    }
    DROP_JMP = prev;
}

/* The later faults' reports, as standard error shows them, then emptied. */
static void print_later_faults(void)
{
    if (LATER_FAULTS.n == 0)
    {
        return;
    }
    cb_buf_byte(&LATER_FAULTS, 0);
    char *s = diag_for_stderr((const char *)LATER_FAULTS.p);
    eprint(s);
    free(s);
    cb_buf_free(&LATER_FAULTS);
    memset(&LATER_FAULTS, 0, sizeof LATER_FAULTS);
}

/* D-0264: whether `cb_exit` wrote the `EV exit` event (then no `EV end`). */
static _Atomic bool EXIT_EVENT;

/* `std::exit(status)` (D-0150, `[Terminate-Exit]`): the calling thread's
   scopes and frames are folded exactly as a fault folds them, every
   destructor running, and the program ends with `status`, reporting
   nothing. */
/* Report 374 (D-0339): set by `cobc --unittest`'s runner before its first
   test; an `exit` during a test then fails the run. */
static _Atomic bool UNITTEST_RUNNER;

int64_t cb_write_out(const void *p, uint64_t n);

void cb_unittest_runner(void)
{
    atomic_store_explicit(&UNITTEST_RUNNER, true, memory_order_relaxed);
}

void cb_exit(uint8_t status)
{
    /* Report 374: an `exit` reached in a test ends the test run, so the
       test is reported FAILED and the run's status is 1 (it was the
       status given, 0 for `exit(0)`, and a CI gate passed). */
    if (atomic_exchange_explicit(&UNITTEST_RUNNER, false, memory_order_relaxed))
    {
        char line[200];
        snprintf(line, sizeof line, "FAILED\n`exit(%u)` was called during the test, which ends the test run: the tests after it did not run\n", (unsigned)status);
        (void)cb_write_out(line, strlen(line));
        status = 1;
    }
    replay_out(me(), "the program exits");
    replay_finish();
    (void)enter();
    Rt *r = rt();
    flush_stdout();
    if (trace_events_on() && !r->unwinding)
    {
        char line[32];
        snprintf(line, sizeof line, "EV exit %u\n", (unsigned)status);
        eprint(line);
        atomic_store_explicit(&EXIT_EVENT, true, memory_order_relaxed);
    }
    if (r->unwinding)
    {
        /* `exit` from a destructor already unwinding: the outcome is the
           ending in progress. */
        if (r->fault_report)
        {
            char *rep = r->fault_report;
            r->fault_report = NULL;
            char *s = diag_for_stderr(rep);
            eprint(s);
            free(s);
            free(rep);
            plat_exit(outbuf_end_status(1));
        }
        plat_exit(outbuf_end_status(status));
    }
    /* Update 220 (F12, report I01): `[Terminate-Exit]`: other threads take
       no further steps while this thread's destructors run. */
    stop_others();
    r->unwinding = true;
    EXIT_UNWINDING = true;
    fold_frames_and_notes();
    flush_at_end();
    /* Report 170: a destructor that faulted during this unwind makes the
       outcome that fault (`[Terminate-Exit]`); the unwind went on. */
    if (LATER_FAULTS.n)
    {
        print_later_faults();
        plat_exit(outbuf_end_status(1));
    }
    plat_exit(outbuf_end_status(status));
}

/* D-0257: the `_try` entry stub's jump buffer while one is active (0:
   none), and the report of the last fault this thread's `_try` contained. */
static __thread uintptr_t LIB_JMP;
#define LIB_FAULT (ts_raw()->lib_fault)

/* A fault's report, as the program prints it: located by its line
   (D-0228). The text is "id" or "id\x01message". */
char *render_fault(const char *id, uint32_t file, uint32_t line)
{
    Rt *r = rt();
    const char *f = NULL;
    if (file != NOLOC && file < r->nfiles)
    {
        f = r->files[file];
    }
    const char *sep = strchr(id, DETAIL_SEP);
    if (sep)
    {
        size_t k = (size_t)(sep - id);
        char *i = (char *)cb_xmalloc(k + 1);
        memcpy(i, id, k);
        i[k] = 0;
        char *out = diag_render(i, "dynamic", f, line, 0, sep + 1);
        free(i);
        return out;
    }
    return diag_render(id, "dynamic", f, line, 0, NULL);
}

/* The fault itself, its text borrowed (`owned` false) or the runtime's own
   (moved into a contained failure's record, CHG-0338). */
static void fault_impl(const char *id, bool owned, uint32_t file, uint32_t line) CB_NORET;

__thread uint32_t DROPS_RUNNING;
__thread drop_mark *DROP_MARKS;
bool EXIT_UNWINDING;

/* Report 337 (`spec/18`): the stack exhausted while a destructor runs (the
   recursive end of a long `Rc` chain): the program ends with that fault
   alone, as Rust's ends at a stack overflow; the unwind would end again
   the values whose destruction is under way. */
CB_NORET void fault_without_unwind(const char *id, uint32_t file, uint32_t line)
{
    void (*lock_now)(void) = HOOK(MT_fault_lock);
    if (lock_now)
    {
        lock_now();
    }
    replay_finish();
    stop_others();
    Rt *r = rt();
    r->unwinding = true;
    flush_at_end();
    char *rep = render_fault(id, file, line);
    char *s = diag_for_stderr(rep);
    eprint(s);
    free(s);
    free(rep);
    plat_exit(outbuf_end_status(1));
}

static void retired_copy_fault(loc_t at, uint32_t file, uint32_t line) CB_NORET;

void fault(const char *id, uint32_t file, uint32_t line)
{
    /* D-0355 (review 3): a stale token that a newer copy out of the same
       place retired (`view`): the conflict with that copy. */
    TState *t = ts_raw();
    if (t && t->retired_hit_on)
    {
        t->retired_hit_on = false;
        if (strcmp(id, "diag.stale-binding") == 0)
        {
            retired_copy_fault(t->retired_hit, file, line);
        }
    }
    fault_impl(id, false, file, line);
}

void fault_owned(char *id, uint32_t file, uint32_t line)
{
    fault_impl(id, true, file, line);
}

/* D-0355 (finding 021-2): `file:line` of a location, none when unknown. */
static bool put_loc(cb_buf *b, loc_t l)
{
    Rt *r = rt();
    if (l.f == NOLOC || l.f >= r->nfiles)
    {
        return false;
    }
    char at[32];
    snprintf(at, sizeof at, ":%u", (unsigned)l.l);
    cb_buf_str(b, r->files[l.f]);
    cb_buf_str(b, at);
    return true;
}

static bool loc_eq(loc_t a, loc_t b)
{
    return a.f == b.f && a.l == b.l;
}

void conflict_fault(const PathRec *p, uint32_t file, uint32_t line)
{
    static const char SUMMARY[] = "this access conflicts with a live reference";
    conflict_fault_msg(p, SUMMARY, sizeof SUMMARY - 1, file, line);
}

void conflict_fault_msg(const PathRec *p, const char *head, size_t n_head, uint32_t file, uint32_t line)
{
    conflict_fault_id("diag.aliasing-conflict", p, head, n_head, file, line);
}

/* A fault `id` over the live path `p`, with its notes. */
void conflict_fault_id(const char *id, const PathRec *p, const char *head, size_t n_head, uint32_t file, uint32_t line)
{
    /* The location the fault is reported at (`fault_impl`): a check that
       passes none is at the thread's current position. */
    if (file == NOLOC && line == 0)
    {
        get_at(&file, &line);
    }
    cb_buf msg = {0};
    cb_buf_str(&msg, id);
    cb_buf_byte(&msg, DETAIL_SEP);
    cb_buf_put(&msg, head, n_head);
    /* Where the live reference was made, and the outermost statement of
       its thread running then: said unless the reference is this thread's
       and was made by this very statement (an argument of the call being
       checked, or a statement inside a loop or block that made it). */
    loc_t here = {file, line};
    uint64_t holder = atomic_load_explicit(&p->thread, memory_order_relaxed);
    bool other = holder != me() && holder != 0;
    bool here_made = loc_eq(p->made, here) && !other && !p->spawn_lent;
    if (!here_made)
    {
    cb_buf_byte(&msg, NOTE_SEP);
    cb_buf_str(&msg, p->exclusive ? "the live reference (exclusive)" : "the live reference (shared)");
    if (p->spawn_lent)
    {
        cb_buf_str(&msg, ", lent to a thread not yet joined,");
    }
    else if (other)
    {
        cb_buf_str(&msg, ", held by another thread,");
    }
    bool at = p->made.f != NOLOC && p->made.f < rt()->nfiles;
    bool top = p->made_top.f != NOLOC && p->made_top.f < rt()->nfiles && !loc_eq(p->made_top, p->made);
    if (at)
    {
        cb_buf_str(&msg, " was made at ");
        put_loc(&msg, p->made);
        if (top)
        {
            cb_buf_str(&msg, ", while the statement at ");
            put_loc(&msg, p->made_top);
            cb_buf_str(&msg, " ran");
        }
    }
    else if (top)
    {
        cb_buf_str(&msg, " was made while the statement at ");
        put_loc(&msg, p->made_top);
        cb_buf_str(&msg, " ran");
    }
    else
    {
        cb_buf_str(&msg, " was made where no statement is recorded");
    }
    }
    /* The statements whose calls led to this access, outermost first: in
       each frame below the innermost, its statement then (the call). */
    TState *t = ts_raw();
    loc_t chain[64];
    size_t n = 0;
    loc_t last = {NOLOC, 0};
    for (size_t i = 0; i < t->stack.n; i++)
    {
        Entry *e = &t->stack.p[i];
        if (e->kind == E_SCOPE)
        {
            if (e->u.s.loc.f != NOLOC)
            {
                last = e->u.s.loc;
            }
        }
        else if (!e->block && last.f != NOLOC)
        {
            if (n < 64 && (n == 0 || !loc_eq(chain[n - 1], last)))
            {
                chain[n++] = last;
            }
            last.f = NOLOC;
        }
    }
    /* The innermost statement still running (pending or made), when the
       frames between it and this access keep no scopes of their own
       (functions that keep no record): the statement whose call led here. */
    loc_t inner = t->pend.n != 0 ? t->pend.p[t->pend.n - 1] : last;
    if (inner.f != NOLOC && n < 64 && (n == 0 || !loc_eq(chain[n - 1], inner)))
    {
        chain[n++] = inner;
    }
    if (n != 0 && loc_eq(chain[n - 1], here))
    {
        n--;
    }
    if (n != 0)
    {
        cb_buf_byte(&msg, NOTE_SEP);
        cb_buf_str(&msg, n == 1 ? "this access is reached through the call at " : "this access is reached through the calls at ");
        for (size_t i = 0; i < n; i++)
        {
            /* The outermost two and the innermost three. */
            if (n > 5 && i == 2)
            {
                cb_buf_str(&msg, " -> ...");
                i = n - 4;
                continue;
            }
            if (i != 0)
            {
                cb_buf_str(&msg, " -> ");
            }
            put_loc(&msg, chain[i]);
        }
    }
    cb_buf_byte(&msg, 0);
    fault_owned((char *)msg.p, file, line);
}

/* D-0355 (review 3): a reference copied out of a place used after a newer
   copy out of the same place retired it (`cb_borrow` with `CB_EXCL_COPY`):
   two exclusive paths to the place, the newer made at `at`. */
static void retired_copy_fault(loc_t at, uint32_t file, uint32_t line)
{
    static const char SUMMARY[] = "this reference was copied out of its place, and a newer copy out of the same place holds it now";
    PathRec fake;
    memset(&fake, 0, sizeof fake);
    fake.exclusive = true;
    fake.valid = true;
    fake.made = at;
    fake.made_top.f = NOLOC;
    atomic_init(&fake.thread, me());
    conflict_fault_id("diag.aliasing-conflict", &fake, SUMMARY, sizeof SUMMARY - 1, file, line);
}

/* Update 220 (report N01): this thread runs the unwind that ends the
   program (`r->unwinding` says some thread does). */
__thread bool UNWINDING_SELF;

/* Update 220 (F12): the threads of a program that spawned stop before the
   unwind that ends it (`plat_stop_world`); this thread is the one that
   unwinds. */
void stop_others(void)
{
    UNWINDING_SELF = true;
    if (atomic_load_explicit(&cb_threaded, memory_order_acquire))
    {
        plat_stop_world();
    }
}

/* The text a fault owns, where a library's `_try` entry contains it. */
static __thread char *LIB_OWNED_ID;

static void fault_impl(const char *id, bool owned, uint32_t file, uint32_t line)
{
    /* No lock is held, and none exists, where no thread was ever started. */
    void (*lock_now)(void) = HOOK(MT_fault_lock);
    if (lock_now)
    {
        lock_now();
    }
    replay_fault(me(), id);
    replay_finish();
    if (file == NOLOC && line == 0)
    {
        get_at(&file, &line);
    }
    /* Report 170: a destructor run by an unwind faulted: its report is kept
       and the unwind goes on with the next destructor. */
    if (DROP_JMP && UNWINDING_SELF && !ts_raw()->cunwind)
    {
        char *rep = render_fault(id, file, line);
        if (owned)
        {
            free((char *)id);
        }
        cb_buf_str(&LATER_FAULTS, rep);
        free(rep);
        longjmp(*DROP_JMP, 1);
    }
    /* D-0204 `[Fault-Contain]`: a spawned thread's fault ends that thread
       alone, unless it was lent an exclusive reference, its trampoline did
       not register, or the program is ending. */
    uint64_t m = me();
    /* D-0257: a fault inside a library's `_try` entry point ends that call
       alone. */
    uintptr_t lj = LIB_JMP;
    if (lj != 0 && !UNWINDING_SELF && !ts_raw()->cunwind)
    {
        /* LIB_JMP is set by a library's `_try` entry, after `cb_lib_enter`.
           The call does not return: a text this fault owns is freed by it,
           once the report is rendered. */
        LIB_OWNED_ID = owned ? (char *)id : NULL;
        HOOK(LIB_contained_fault)(id, file, line, m, lj);
    }
    if (m != 1 && !UNWINDING_SELF && !ts_raw()->cunwind && ts_raw()->jmp != 0)
    {
        Book *b = book();
        bool lent = hset_has(&b->lent, m);
        book_unlock();
        if (!lent)
        {
            char *raw;
            if (owned)
            {
                raw = (char *)id;
            }
            else
            {
                size_t k = strlen(id);
                raw = (char *)cb_xmalloc(k + 1);
                memcpy(raw, id, k + 1);
            }
            /* A spawned thread (m != 1): `go_multi` ran. */
            HOOK(MT_contained_fault)(raw, file, line, m);
        }
    }
    /* The runtime is never released again: `[Fault-Unwind]` -- other threads
       take no further steps and their frames are not unwound. */
    Rt *r = rt();
    flush_stdout();
    if (r->unwinding)
    {
        /* A destructor faulting during the unwind: the program's outcome is
           the first fault; during an `exit`'s unwind (no report kept), this
           fault. */
        char *rep = r->fault_report;
        r->fault_report = NULL;
        if (!rep)
        {
            rep = render_fault(id, file, line);
        }
        char *s = diag_for_stderr(rep);
        eprint(s);
        free(s);
        free(rep);
        print_later_faults();
        plat_exit(outbuf_end_status(1));
    }
    r->fault_report = render_fault(id, file, line);
    if (ts_raw()->cunwind && CUNWIND_FIRST && strcmp(CUNWIND_FIRST, r->fault_report) == 0)
    {
        /* The destructor's fault is the thread's own again (an `Rc` of
           another thread, cloned and then dropped): reported once. */
        CUNWIND_FIRST = NULL;
    }
    else if (ts_raw()->cunwind && CUNWIND_FIRST)
    {
        cb_buf both = {0};
        cb_buf_str(&both, CUNWIND_FIRST);
        cb_buf_str(&both, r->fault_report);
        cb_buf_byte(&both, 0);
        free(r->fault_report);
        r->fault_report = (char *)both.p;
        CUNWIND_FIRST = NULL;
    }
    if (trace_events_on())
    {
        const char *sep = strchr(id, DETAIL_SEP);
        size_t k = sep ? (size_t)(sep - id) : strlen(id);
        cb_buf b = {0};
        cb_buf_str(&b, "EV fault ");
        cb_buf_put(&b, id, k);
        cb_buf_str(&b, "\n");
        cb_buf_byte(&b, 0);
        eprint((const char *)b.p);
        cb_buf_free(&b);
    }
    /* Update 220 (F12, report I01): `[Fault-Unwind]`: other threads take no
       further steps while this thread's destructors run. */
    stop_others();
    r->unwinding = true;
    /* [Fault-Unwind]: fold every open scope and frame, innermost first. */
    fold_frames_and_notes();
    flush_at_end();
    if (rt()->fault_report)
    {
        char *rep = rt()->fault_report;
        rt()->fault_report = NULL;
        char *s = diag_for_stderr(rep);
        eprint(s);
        free(s);
        free(rep);
    }
    print_later_faults();
    /* Report 171: `[Print-Failure]`'s line too, after the fault's report. */
    plat_exit(outbuf_end_status(1));
}

/* The keys of the mutexes thread `m` (this thread) holds, let go and their
   state cells poisoned (D-0310), in key order; the order is not observable
   (each is poisoned and signalled). Under the book's lock, so a waiter's
   look at the cells (under it too) is before or after it. */
static u64vec release_locks_of(uint64_t m, const char *why)
{
    u64vec ks = {0};
    u64vec cs = {0};
    Book *b = book();
    /* Report 315: the mutexes this thread locked, from its own list. */
    poison_held(m, &ks, &cs);
    for (uint32_t i = 0; i < ks.n; i++)
    {
        struct
        {
            uintptr_t cells;
        } h = {(uintptr_t)cs.p[i]};
        {
            /* Report 070: which failure poisoned it, for the fault of the
               next `lock`. */
            if (why && h.cells != 0)
            {
                size_t k = strlen(why);
                char *copy = (char *)cb_xmalloc(k + 1);
                memcpy(copy, why, k + 1);
                void *old = NULL;
                if (map_ptr_insert(&b->poisoned_by, (uint64_t)h.cells, copy, &old) && old)
                {
                    free(old);
                }
            }
        }
    }
    book_unlock();
    u64vec_free(&cs);
    return ks;
}

static void clear_thread_state(TState *t)
{
    t->scopes.n = 0;
    t->pend.n = 0;
    /* Report 337: no destructor runs any more; the `Rc`s that waited for
       one are abandoned with the frames the fault left. */
    t->chain_top = false;
    t->chain_flat_next = false;
    t->nchain = 0;
    Inflight x;
    while (infq_pop_front(&t->inflight, &x))
    {
        if (x.kind == IF_DATUM)
        {
            u64vec_free(&x.datum);
        }
    }
}

/* D-0204 `[Fault-Contain]`: the thread's mutexes released and poisoned,
   its scopes and frames folded as `[Fault-Unwind]` folds them, the failure
   recorded, every hold on the runtime given up, and control back to the
   trampoline's `setjmp` (`cb_thread_jmp`), which ends the thread
   (`cb_thread_failed`). `id` is moved into the failure's record. */
void contained_fault(char *id, uint32_t file, uint32_t line, uint64_t m)
{
    char *text = render_fault(id, file, line);
    /* The failure's record first, its text once the unwind is over: the
       mutexes it poisons name it (report 070). A freed record's index is
       reused (report 238). */
    uint64_t fid;
    {
        Book *b = book();
        Failure f = {id, file, line, NULL};
        if (b->free_failures.n)
        {
            fid = b->free_failures.p[--b->free_failures.n];
            b->failures.p[fid] = f;
        }
        else
        {
            failvec_push(&b->failures, f);
            fid = b->failures.n - 1;
        }
        book_unlock();
    }
    ts()->cunwind = true;
    cb_buf why = {0};
    fault_brief(&why, id, file, line);
    cb_buf_byte(&why, 0);
    u64vec keys = release_locks_of(m, (const char *)why.p);
    cb_buf_free(&why);
    for (uint32_t i = 0; i < keys.n; i++)
    {
        signal_key(mutex_key((uintptr_t)keys.p[i]));
    }
    u64vec_free(&keys);
    /* D-0269, D-0315: the frames and the noted locals, which the C
       statements this jump leaves behind would have ended, folded together. */
    CUNWIND_FIRST = text;
    /* Report 312: a `join` this fault ended (a `cancel` of a supervisor)
       had consumed the handle: the thread it waited for is cancelled and
       waited for here, as the handle's destruction does. Report I04
       (Update 220): before the frames are folded (the handle was bound
       after what it may borrow, so it ends first), and likewise a handle
       whose own end was waiting (`handle_destructor`), or a wait a
       `diag.deadlock` ended. */
    uint64_t joined = ts()->joining;
    if (joined != 0)
    {
        ts()->joining = 0;
        handle_destructor(joined);
    }
    fold_frames_and_notes();
    CUNWIND_FIRST = NULL;
    if (LATER_FAULTS.n)
    {
        cb_buf all = {0};
        cb_buf_str(&all, text);
        cb_buf_put(&all, (const char *)LATER_FAULTS.p, LATER_FAULTS.n);
        cb_buf_byte(&all, 0);
        free(text);
        text = (char *)all.p;
        cb_buf_free(&LATER_FAULTS);
        memset(&LATER_FAULTS, 0, sizeof LATER_FAULTS);
    }
    TState *t = ts();
    clear_thread_state(t);
    {
        Book *b = book();
        b->failures.p[fid].text = text;
        book_unlock();
    }
    t->has_failed = true;
    t->failed = fid;
    t->cunwind = false;
    DROPS_RUNNING = 0;
    DROP_MARKS = NULL;
    if (atomic_load_explicit(&OWNER, memory_order_relaxed) == m)
    {
        (void)lock_release_all();
    }
    longjmp(*(jmp_buf *)t->jmp, 1);
}

/* ---- Update 219: the door (report 001's race) ----

   A program with entry points, and a library, may be called by a C thread
   the runtime did not start, at any moment. Their first thread runs alone,
   with no locking, as a program that spawns nothing does, while it holds
   the door: a mutex it takes whenever it runs the program's code and gives
   back whenever it leaves it -- a call out to C (`cb_door_out`), a wait on
   input, a socket, a process or the clock (`OUTSIDE`, `cb_sleep_ns`), the
   end of a library's entry (`cb_lib_leave`) -- and at an atomic operation
   while a thread waits at the door (`cb_atomic_point`, reached through
   `cb_sched_flag`). A C thread that arrives (`register_foreign`) asks for
   the door and takes it, so the first thread is outside the program's code
   when it does; it turns locking on there (`go_multi_with`), as a spawn
   does before the second thread exists, and retires the door. The first
   thread, back at the door, finds it retired and goes on with locking on.
   So no thread is ever inside the runtime unlocked while another is in
   it, and a program no C thread calls pays nothing for it but a mutex
   taken and given back at each call out to C. A C thread waits at the door
   while the first thread runs without calling out (its arrival is a wait
   for the first thread's next step outside the program's code); every
   way for the first thread to wait for that C thread is such a step, so
   the wait never closes a cycle.

   Each take of the door by the first thread is remembered on a stack of
   bits (`DOOR_BITS`): a take that found the door held already (a nested
   entry, a callback from C) gives nothing back. */
static plat_mutex DOOR = PLAT_MUTEX_INIT;
_Atomic bool DOOR_ON;
static _Atomic bool DOOR_WANTED;
/* This thread is the first one (the door's), and holds the door now. */
static __thread bool DOOR_THREAD;
static __thread bool DOOR_HELD;
static __thread uint64_t DOOR_BITS[4];
static __thread uint32_t DOOR_DEPTH;

static void door_push(bool took)
{
    if (DOOR_DEPTH >= 256)
    {
        cbrt_internal("entry points nested too deeply on the first thread");
    }
    uint32_t d = DOOR_DEPTH++;
    if (took)
    {
        DOOR_BITS[d >> 6] |= 1ull << (d & 63);
    }
    else
    {
        DOOR_BITS[d >> 6] &= ~(1ull << (d & 63));
    }
}

static bool door_pop(void)
{
    if (DOOR_DEPTH == 0)
    {
        return false;
    }
    uint32_t d = --DOOR_DEPTH;
    return (DOOR_BITS[d >> 6] >> (d & 63)) & 1;
}

/* The first thread takes the door, unless it holds it or the door is
   retired. Whether it took it. */
static bool door_take(void)
{
    if (!DOOR_THREAD || DOOR_HELD || !atomic_load_explicit(&DOOR_ON, memory_order_acquire))
    {
        return false;
    }
    /* A C thread waiting at the door goes first (a mutex need not go to the
       thread that waited longest). */
    while (atomic_load_explicit(&DOOR_WANTED, memory_order_acquire))
    {
        plat_thread_yield();
    }
    plat_mutex_lock(&DOOR);
    if (!atomic_load_explicit(&DOOR_ON, memory_order_acquire))
    {
        /* Retired while this thread was outside: locking is on. */
        plat_mutex_unlock(&DOOR);
        return false;
    }
    DOOR_HELD = true;
    return true;
}

static bool door_give(void)
{
    if (!DOOR_HELD)
    {
        return false;
    }
    DOOR_HELD = false;
    plat_mutex_unlock(&DOOR);
    return true;
}

void door_enter(void)
{
    if (DOOR_THREAD)
    {
        door_push(door_take());
    }
}

void door_leave(void)
{
    if (DOOR_THREAD && door_pop())
    {
        (void)door_give();
    }
}

/* A call out to C begins: the door given back if this thread held it
   (whether it did, for `door_in`). */
static uint8_t door_out(void)
{
    return DOOR_THREAD ? (uint8_t)door_give() : 0;
}

static void door_in(uint8_t held)
{
    if (held)
    {
        (void)door_take();
    }
}

static uint8_t sched_extern_out(void);
static void sched_extern_in(void);

/* `[Extern-Call]` of the program's own (`unsafe extern fn`): the door, and
   under a schedule the call is noted (bit 2), so that the turn can be taken
   from a call that lasts (round 11, finding 232-1: `sched_extern_out`). */
uint8_t cb_door_out(void)
{
    uint8_t held = door_out();
    if (UNLIKELY(sched_on()))
    {
        held |= sched_extern_out();
    }
    return held;
}

void cb_door_in(uint8_t held)
{
    if (UNLIKELY((held & 2) != 0))
    {
        sched_extern_in();
    }
    door_in(held & 1);
}

/* This thread turns locking on itself (`go_multi_with`, a spawn): if it is
   the door's, the door is retired and given back. */
void door_retire_mine(void)
{
    if (DOOR_THREAD && atomic_load_explicit(&DOOR_ON, memory_order_acquire))
    {
        atomic_store_explicit(&DOOR_ON, false, memory_order_release);
        (void)door_give();
    }
}

static __thread uint32_t LIB_DOOR_DEPTH;

/* A fault's jump left entries nested above `depth`: their takes undone. */
static void door_unwind(uint32_t depth)
{
    while (DOOR_DEPTH > depth)
    {
        if (door_pop())
        {
            (void)door_give();
        }
    }
}

/* A point where the first thread lets a waiting C thread through. */
void door_point(void)
{
    if (DOOR_HELD && atomic_load_explicit(&DOOR_WANTED, memory_order_acquire))
    {
        /* Handed over: taken again only once the waiting thread is through
           (a mutex need not go to the thread that waits longest). */
        (void)door_give();
        (void)door_take();
    }
}

/* A C thread arrives: through the door, and locking on behind it. */
void door_arrive(void)
{
    if (!atomic_load_explicit(&DOOR_ON, memory_order_acquire))
    {
        return;
    }
    atomic_store_explicit(&DOOR_WANTED, true, memory_order_release);
    atomic_store_explicit(&cb_sched_flag, 1, memory_order_release);
    plat_mutex_lock(&DOOR);
    if (atomic_load_explicit(&DOOR_ON, memory_order_acquire))
    {
        /* The first thread is outside the program's code, and stays out
           until this lets go: the step it would take alone at a spawn. */
        alloc_threads_on();
        if (!multi())
        {
            go_multi_with(1);
            lock_release();
        }
        atomic_store_explicit(&DOOR_ON, false, memory_order_release);
    }
    /* Retired here or before (the first thread spawned one): no thread need
       wait at the door, and the atomics and channels go back to their own
       paths (but under a schedule or a replay, which set the flag). */
    atomic_store_explicit(&DOOR_WANTED, false, memory_order_release);
    if (!sched_on() && !replay_on())
    {
        atomic_store_explicit(&cb_sched_flag, 0, memory_order_release);
    }
    plat_mutex_unlock(&DOOR);
}

/* ---- D-0257: library mode (`cobc --lib`) ----

   A library has no `main`: C calls its entry points, on threads the runtime
   did not start. The first call starts the runtime once; the first thread
   to enter is the runtime's main thread (id 1, MAIN_TS); every other
   foreign thread is registered on its first call as a spawned thread is,
   and released when it ends, by a thread-exit hook. */
static plat_mutex LIB_INIT_LOCK = PLAT_MUTEX_INIT;
static _Atomic bool LIB_INIT_DONE;
static _Atomic bool LIB_FIRST;
static _Atomic bool LIB_MODE;

typedef struct
{
    uint64_t tid;
    uint8_t heap;
    TState *own;
    void *blocks; /* its heap of small blocks (`alloc_heap_mine`) */
} LibReg;

static __thread bool LIB_REGISTERED;
static __thread LibReg LIB_REG;

static void register_foreign(void);

/* The foreign thread ends: as a spawned thread's end, from a thread-exit
   hook, when the thread's other locals may already be gone: nothing here
   touches one. The runtime's write lock and every heap's are taken
   directly; the thread's state and heap are released; its id leaves the
   book. */
static void lib_reg_drop(void *p)
{
    LibReg reg = *(LibReg *)p;
    free(p);
    if (reg.tid == 1)
    {
        return;
    }
    lock_write_spinning();
    size_t n = atomic_load_explicit(&HEAPS_N, memory_order_acquire);
    for (size_t h = 0; h < n; h++)
    {
        hlock(h);
    }
    atomic_fetch_sub_explicit(&cb_live_threads, 1, memory_order_acq_rel);
    size_t h = reg.heap;
    if (h != 0)
    {
        Rt *r = rt();
        if (r->heap_users.p[h] > 0)
        {
            r->heap_users.p[h]--;
        }
        if (r->heap_users.p[h] <= 1)
        {
            atomic_store_explicit(&HEAP_SHARED[h], false, memory_order_release);
        }
    }
    if (atomic_load_explicit(&cb_live_threads, memory_order_acquire) == 1)
    {
        atomic_store_explicit(&SOLO_PENDING, true, memory_order_relaxed);
    }
    for (size_t k = n; k-- > 0;)
    {
        hunlock(k);
    }
    plat_rw_write_unlock(&RTLOCK);
    /* Report 141: its whole state, the frames and scopes in it too. */
    if (reg.own)
    {
        held_unregister(reg.tid);
        cb_notes_mine = NULL;
        tstate_free(reg.own);
    }
    alloc_heap_end(reg.blocks);
    Book *b = book();
    map_u64_remove(&b->os, reg.tid, NULL);
    book_unlock();
}

/* A library entry point begins: the runtime started once (`init` is the
   program's `cb_init` call), this thread registered. */
void cb_lib_enter(void (*init)(void))
{
    if (!atomic_load_explicit(&LIB_INIT_DONE, memory_order_acquire))
    {
        plat_mutex_lock(&LIB_INIT_LOCK);
        if (!atomic_load_explicit(&LIB_INIT_DONE, memory_order_relaxed))
        {
            atomic_store_explicit(&LIB_MODE, true, memory_order_release);
            HOOK_SET(LIB_contained_fault, lib_contained_fault);
            /* Any thread may call a library: each its own heap of small
               blocks, from the start. */
            alloc_threads_on();
            init();
            /* Update 219 (report 001's race): a second C thread may call in
               while the first runs inside the library; it must never find
               it running unlocked (it turned locking on itself, under the
               first one's feet, before). The first thread holds the door
               while it runs the library's code (`door`, below). */
            atomic_store_explicit(&CB_ENTRIES_ON, true, memory_order_release);
            atomic_store_explicit(&DOOR_ON, true, memory_order_release);
            atomic_store_explicit(&LIB_INIT_DONE, true, memory_order_release);
        }
        plat_mutex_unlock(&LIB_INIT_LOCK);
    }
    if (LIB_REGISTERED)
    {
        door_enter();
        return;
    }
    if (!atomic_exchange_explicit(&LIB_FIRST, true, memory_order_acq_rel))
    {
        /* The main thread: `cb_init` set its stack floor if this thread ran
           it; otherwise set it now. */
        set_stack_floor();
        LIB_REG.tid = 1;
        LIB_REG.heap = 0;
        LIB_REG.own = NULL;
        LIB_REG.blocks = NULL;
        LIB_REGISTERED = true;
        DOOR_THREAD = true;
        door_enter();
        return;
    }
    register_foreign();
    door_enter();
}

/* A C thread the runtime did not start, on its first call: given an id, a
   record in the book, a heap and a state of its own, and counted among the
   running threads, as a spawned thread is (`run_job`); released by a
   thread-exit hook (`lib_reg_drop`). */
static void register_foreign(void)
{
    door_arrive();
    if (atomic_load_explicit(&CB_ENTRIES_ON, memory_order_acquire))
    {
        /* D-0269: from here on a function notes its objectless locals, as
           after a spawn. */
        atomic_store_explicit(&cb_threaded, 1, memory_order_release);
        atomic_store_explicit(&cb_ret_notes, 1, memory_order_release);
    }
    Entered e = multi() ? ENT_GONE : enter();
    uint64_t tid = atomic_fetch_add_explicit(&NEXT_TID, 1, memory_order_acq_rel);
    TID = tid;
    {
        Book *b = book();
        map_u64_insert(&b->os, tid, netio_os_thread(), NULL);
        book_unlock();
    }
    atomic_fetch_add_explicit(&cb_live_threads, 1, memory_order_acq_rel);
    go_multi();
    entered_drop(e);
    uint8_t heap;
    {
        Entered e2 = enter();
        uint8_t h = claim_heap(rt());
        HEAP = h;
        set_heap(rt(), h);
        heap = h;
        entered_drop(e2);
    }
    TState *own = (TState *)cb_xcalloc(1, sizeof(TState));
    own->dloc.f = NOLOC;
    own->dloc.l = 0;
    TSP = own;
    held_register(tid, own);
    set_at(NOLOC, 0);
    set_stack_floor();
    LIB_REG.tid = tid;
    LIB_REG.heap = heap;
    LIB_REG.own = own;
    LIB_REG.blocks = alloc_heap_mine();
    LIB_REGISTERED = true;
    LibReg *keep = (LibReg *)cb_xmalloc(sizeof(LibReg));
    *keep = LIB_REG;
    plat_thread_at_exit(lib_reg_drop, keep);
}

/* [Extern-Entry] in a program with `main` (CHG-0475, 001): `main` runs this
   after `cb_init` when the program has entry points. A C thread the program
   did not start may call one at any moment; Update 219: `main` holds the
   door meanwhile (above), so it runs unlocked until such a thread arrives,
   and locking, once on, stays on (`go_solo` keeps it while
   `CB_ENTRIES_ON`). The main thread is known. */
_Atomic bool CB_ENTRIES_ON;

void cb_entries_on(void)
{
    LIB_REG.tid = 1;
    LIB_REG.heap = 0;
    LIB_REG.own = NULL;
    LIB_REG.blocks = NULL;
    LIB_REGISTERED = true;
    atomic_store_explicit(&LIB_FIRST, true, memory_order_release);
    atomic_store_explicit(&CB_ENTRIES_ON, true, memory_order_release);
    /* Update 219: the main thread runs alone, with no locking, holding the
       door until a C thread arrives (`door`, below). A program that spawned
       a thread first is multi already: its threads lock as any do. */
    if (!multi())
    {
        DOOR_THREAD = true;
        atomic_store_explicit(&DOOR_ON, true, memory_order_release);
        door_enter();
    }
}

/* An entry point of a program begins: a thread the runtime knows (the main
   one, a spawned one, one registered before) goes on; any other is
   registered as a library's foreign thread is. Update 219: the main thread
   called back from C while outside the program takes the door again
   (`cb_entry_leave` gives it back). */
void cb_entry_enter(void)
{
    if (LIKELY(LIB_REGISTERED))
    {
        door_enter();
        return;
    }
    register_foreign();
    door_enter();
}

void cb_entry_leave(void)
{
    door_leave();
}

/* A thread the runtime started (`worker`): its calls of entry points need no
   registration. */
void thread_known(void)
{
    LIB_REGISTERED = true;
}

/* A library entry point returns to C: what it printed is written out, so
   that C's own output keeps its order with it. */
void cb_lib_leave(void)
{
    flush_stdout();
    door_leave();
}

/* `cobalt_shutdown`: every buffered output written. */
void cb_lib_shutdown(void)
{
    if (atomic_load_explicit(&LIB_INIT_DONE, memory_order_acquire))
    {
        flush_at_end();
    }
}

/* The `_try` stub's jump buffer (0 when the call is over). */
/* The buffer a generated `setjmp` filled, made a plain jump's. On 64-bit
   Windows `setjmp` records the frame, and `longjmp` then unwinds the stack
   frame by frame to it (`RtlUnwindEx`), reading each function's unwind
   table. Nothing between a fault and the `setjmp` that contains it needs
   that (C frames, the runtime's holds given up before the jump), and it
   is not safe: for a function with a frame pointer and saved XMM registers
   GCC's table places those registers above the function's frame, so the
   unwinder reads past the end of a thread's stack when that function runs
   near its top (an access violation in about a third of the runs of
   `conf.discarded-noted-results-end-with-statement` on Windows, CHG-0460).
   With no frame recorded `longjmp` restores the registers and jumps. */
void jump_plainly(void *jb)
{
#if defined(_WIN64)
    ((_JUMP_BUFFER *)jb)->Frame = 0;
#else
    (void)jb;
#endif
}

void cb_lib_jmp(void *jb)
{
    jump_plainly(jb);
    LIB_JMP = (uintptr_t)jb;
    /* Update 219: the door's stack as the `_try` entry left it, for a
       fault's jump past entries nested in it (`cb_lib_fault_code`). */
    LIB_DOOR_DEPTH = DOOR_DEPTH;
}

/* The code of the fault a `_try` call just contained: 1 (a fault), 0. */
int cb_lib_fault_code(void)
{
    door_unwind(LIB_DOOR_DEPTH);
    /* Bug 032: a stack overflow's fault lifted the floor. */
    restore_stack_floor();
    return LIB_FAULT ? 1 : 0;
}

/* `cobalt_last_fault(buf, n)`: the last contained fault's report, at most
   `n - 1` bytes of it, NUL-terminated; the whole report's length, or 0. */
int cb_lib_last_fault(char *buf, size_t n)
{
    if (!LIB_FAULT)
    {
        return 0;
    }
    size_t len = strlen(LIB_FAULT);
    if (n > 0 && buf)
    {
        size_t k = len < n - 1 ? len : n - 1;
        memcpy(buf, LIB_FAULT, k);
        buf[k] = 0;
    }
    return (int)len;
}

/* The report a thread still holds when the C program ends is freed by the
   thread that ends it (a thread that ends earlier frees its own with its
   state): the host's leak check finds nothing of the library's. */
static void lib_fault_free(void)
{
    TState *t = ts_raw();
    if (t)
    {
        free(t->lib_fault);
        t->lib_fault = NULL;
    }
}
static void lib_fault_free_at_exit(void)
{
    static atomic_bool asked;
    if (!atomic_exchange(&asked, true))
    {
        atexit(lib_fault_free);
    }
}

/* A fault inside a `_try` entry point: the thread's frames unwind, the
   report is kept, and the stub's `setjmp` resumes. */
void lib_contained_fault(const char *id, uint32_t file, uint32_t line, uint64_t m, uintptr_t jb)
{
    char *text = render_fault(id, file, line);
    free(LIB_OWNED_ID);
    LIB_OWNED_ID = NULL;
    ts()->cunwind = true;
    u64vec keys = release_locks_of(m, NULL);
    for (uint32_t i = 0; i < keys.n; i++)
    {
        signal_key(mutex_key((uintptr_t)keys.p[i]));
    }
    u64vec_free(&keys);
    fold_frames_and_notes();
    fileio_line_abandon();
    TState *t = ts();
    clear_thread_state(t);
    t->cunwind = false;
    free(LIB_FAULT);
    LIB_FAULT = diag_for_stderr(text);
    lib_fault_free_at_exit();
    free(text);
    LIB_JMP = 0;
    flush_stdout();
    if (atomic_load_explicit(&OWNER, memory_order_relaxed) == m)
    {
        (void)lock_release_all();
    }
    longjmp(*(jmp_buf *)jb, 1);
}

/* `[Terminate-Ok]`: `ok(s)`, reported as exit status `s`. */
void cb_terminate_ok(uint8_t status)
{
    /* Report 134: no thread outlives the program's normal end. */
    void (*at_end)(void) = HOOK(THREADS_AT_END);
    if (at_end)
    {
        /* Report 317 (`[Print-Buffer]`): what `main` wrote is written out
           when it returns, before the wait for the threads still running. */
        outbuf_flush();
        at_end();
    }
    flush_at_end();
    /* D-0264: a normal end; an `exit` wrote its own event. */
    if (trace_events_on() && !atomic_load_explicit(&EXIT_EVENT, memory_order_relaxed))
    {
        char line[32];
        snprintf(line, sizeof line, "EV end %u\n", (unsigned)status);
        eprint(line);
    }
    /* A test hook (CHG-0093): what the runtime still records once the
       program has ended normally. */
    if (plat_getenv("COBALTC_RT_STATS"))
    {
        Rt *r = rt();
        uint64_t objects = 0, paths = 0;
        size_t hn = heaps_len(&r->objs.n);
        for (size_t h = 0; h < hn; h++)
        {
            ObjArena *a = &r->objs.h[h];
            for (size_t i = 0; i < a->n; i++)
            {
                if (a->slots[i].some && a->slots[i].v.alive)
                {
                    objects++;
                }
            }
        }
        hn = heaps_len(&r->paths.n);
        for (size_t h = 0; h < hn; h++)
        {
            PathArena *a = &r->paths.h[h];
            for (size_t i = 0; i < a->n; i++)
            {
                if (a->slots[i].some)
                {
                    paths++;
                }
            }
        }
        char buf[1024];
        snprintf(buf, sizeof buf, "cbrt: live at exit: %llu objects, %llu paths\n", (unsigned long long)objects, (unsigned long long)paths);
        eprint(buf);
        snprintf(buf, sizeof buf, "cbrt: entries while threads ran: %llu local, %llu exclusive; %llu objects migrated\n",
                 (unsigned long long)atomic_load(&N_LOCAL), (unsigned long long)atomic_load(&N_EXCL), (unsigned long long)atomic_load(&N_MIGRATED));
        eprint(buf);
        snprintf(buf, sizeof buf,
                 "cbrt: roots: %llu light, %llu recorded; light references: %llu; paths minted: %llu (%llu holders at stores, %llu recorded on arrival); marked-owner checks: %llu; projections from addresses: %llu; owners from token 0: %llu\n",
                 (unsigned long long)atomic_load(&N_ROOT_LIGHT), (unsigned long long)atomic_load(&N_ROOT_REC), (unsigned long long)atomic_load(&N_LIGHT),
                 (unsigned long long)atomic_load(&N_PATHS), (unsigned long long)atomic_load(&N_HOLDERS), (unsigned long long)atomic_load(&N_ARRIVALS),
                 (unsigned long long)atomic_load(&N_SLOW), (unsigned long long)atomic_load(&N_PROJ_ADDR), (unsigned long long)atomic_load(&N_TOK0_OWNER));
        eprint(buf);
    }
    plat_exit(outbuf_end_status(status));
}

/* ---- the program's arguments and standard streams ---- */

/* `argv` without the program's own name, copied once at startup. */
static uint8_t **ARGS;
static size_t *ARG_LENS;
static size_t NARGS;
static bool ARGS_SET;

/* The program's arguments, and the runtime's start-up: a write to a pipe
   whose reader is gone must fail with `Err(Io)`, not end the program by
   SIGPIPE (D-0143). */
void cb_set_args(int argc, char **argv)
{
    procio_ignore_sigpipe();
    if (ARGS_SET)
    {
        return;
    }
    /* Report 167: a standard descriptor closed at start is not given to the
       first file the program opens. */
    os_std_reserve();
    plat_args(argc, (const char *const *)argv, &ARGS, &ARG_LENS, &NARGS);
    ARGS_SET = true;
}

/* `std::arg_bytes`: up to `n` bytes of argument `i` into `p`; the
   argument's whole length, or -1 when there is no argument `i`. */
int64_t cb_arg_bytes(uint64_t i, void *p, uint64_t n)
{
    if (!ARGS_SET || i >= NARGS)
    {
        return -1;
    }
    size_t len = ARG_LENS[i];
    size_t k = len < n ? len : (size_t)n;
    if (k)
    {
        memcpy(p, ARGS[i], k);
    }
    return (int64_t)len;
}

/* Report 102 (`[Print-Failure]`): standard output is a pipe whose reader
   has gone (`prog | head`): the program ends as `exit(1)` ends it, its
   destructors run and nothing reported, as a C program ends by SIGPIPE --
   not while it already ends, nor in a library (the host program's own
   standard output). */
static void stdout_refused(void)
{
    if (outbuf_reader_gone() && RT_INIT && !rt()->unwinding && !ts_raw()->cunwind && !atomic_load_explicit(&LIB_MODE, memory_order_relaxed))
    {
        cb_exit(1);
    }
}

/* Reports 323, 324 (io.h). */
void stdout_before_wait(void)
{
    if (outbuf_flush() != 0)
    {
        stdout_refused();
    }
}

int64_t cb_write_out(const void *p, uint64_t n)
{
    if (outbuf_write((const uint8_t *)p, (size_t)n) == 0)
    {
        return (int64_t)n;
    }
    stdout_refused();
    return -1;
}

/* `std::stdout_flush` (D-0178). */
int64_t cb_flush_out(void)
{
    if (outbuf_flush() == 0)
    {
        return 0;
    }
    stdout_refused();
    return -1;
}

/* `std::stderr_write` (D-0040): to standard error, unbuffered; standard
   output's buffer written out first (D-0178). */
int64_t cb_write_err(const void *p, uint64_t n)
{
    /* Report 323: the flush before `eprintf` that finds the reader of
       standard output's pipe gone ends the program, as a `printf` would. */
    stdout_before_wait();
    return outbuf_write_err((const uint8_t *)p, (size_t)n) == 0 ? (int64_t)n : -1;
}

/* `outside`: a call that may wait outside the runtime (D-0204): while it
   lasts, no deadlock is declared; under a schedule it is made out of turn
   (unless this thread holds the runtime, a destructor's call). */
static bool outside_enter(void)
{
    if (!multi())
    {
        return false;
    }
    /* Report 385: a wake-up owed a channel's napper, before a wait outside
       (none is owed while the program has had one thread: no napper). */
    chan_settle();
    uint64_t m = TID;
    if (sched_on() && HELD == 0 && LHELD == 0 && atomic_load_explicit(&OWNER, memory_order_relaxed) != m)
    {
        sched_io(m, true);
        atomic_fetch_add_explicit(&IN_IO, 1, memory_order_acq_rel);
        return true;
    }
    /* A count, not the book: every socket operation of every thread passes
       here. */
    atomic_fetch_add_explicit(&IN_IO, 1, memory_order_acq_rel);
    return false;
}

static void outside_leave(bool m_on, bool sched)
{
    if (!m_on)
    {
        return;
    }
    atomic_fetch_sub_explicit(&IN_IO, 1, memory_order_acq_rel);
    if (sched)
    {
        sched_io(TID, false);
    }
}

#define OUTSIDE(EXPR)                         \
    ({                                        \
        uint8_t door_ = door_out();           \
        bool on_ = multi();                   \
        bool sch_ = outside_enter();          \
        __typeof__(EXPR) r_ = (EXPR);         \
        outside_leave(on_, sch_);             \
        door_in(door_);                       \
        r_;                                   \
    })

/* `std::stdin_read`: up to `n` bytes of standard input; 0 at its end, -1 on
   an error. Standard output's buffer is written out before the program
   waits (`io_stdin_read`), so a prompt is on the screen. */
int64_t cb_read_in(void *p, uint64_t n)
{
    if (n == 0)
    {
        return 0;
    }
    int64_t r = OUTSIDE(io_stdin_read((uint8_t *)p, (size_t)n));
    if (r == STDIN_CANCELLED)
    {
        fault("diag.thread-cancelled", NOLOC, 0);
    }
    return r;
}

/* Report 332 (io.h): a read of standard input is a wait `cancel` ends
   (`spec/19`), as a socket's is: while threads run, the thread waits in
   `poll` (woken by `cancel`'s signal; elsewhere in slices, asking between
   them) before the read itself. */
int stdin_wait_cancelled(void)
{
    if (!multi() || ts_raw()->cunwind)
    {
        return 0;
    }
    int wake = os_wake_enabled();
    int slice = 50;
    for (;;)
    {
        if (cancel_probe())
        {
            return 1;
        }
        int ready = 0;
        int k = os_stdin_wait(wake ? -1 : slice, &ready);
        if (k != OS_OK && k != OS_INTERRUPTED)
        {
            return 0;
        }
        if (k == OS_OK && ready)
        {
            return 0;
        }
        slice = slice * 2 > 250 ? 250 : slice * 2;
    }
}

/* `std::stdin_read_line`: up to `n` bytes, through the next `\n`. */
int64_t cb_read_line_in(void *p, uint64_t n)
{
    if (n == 0)
    {
        return 0;
    }
    /* Report 401: a line already buffered is taken without the `outside`
       bracket, which only a read that may wait needs (no deadlock is
       declared while it lasts; under a schedule it is made out of turn, so
       there the bracket stays). */
    int64_t r;
    if (multi())
    {
        if (!sched_on())
        {
            int64_t b = fileio_read_line_buffered((uint8_t *)p, (size_t)n);
            if (b != -2)
            {
                return b;
            }
        }
        r = OUTSIDE(fileio_read_line_chunk_shared((uint8_t *)p, (size_t)n));
    }
    else
    {
        /* One thread: no line is another's, no bias can be in use. */
        r = OUTSIDE(fileio_read_line_chunk((uint8_t *)p, (size_t)n));
    }
    if (r == STDIN_CANCELLED)
    {
        fault("diag.thread-cancelled", NOLOC, 0);
    }
    return r;
}

/* ---- print and text (`rule.stdlib.print`, `rule.stdlib.text`) ---- */

static void print_text(const char *t, size_t n)
{
    if (outbuf_write((const uint8_t *)t, n) != 0)
    {
        stdout_refused();
    }
}

void cb_print_int(uint64_t hi, uint64_t lo, uint32_t is_signed)
{
    char b[48];
    size_t n = fmt_int_text(hi, lo, is_signed != 0, b);
    print_text(b, n);
}

void cb_print_f64(double v)
{
    char b[64];
    size_t n = fmt_format_float(v, 0, b);
    print_text(b, n);
}

void cb_print_f32(float v)
{
    char b[64];
    size_t n = fmt_format_float((double)v, 1, b);
    print_text(b, n);
}

void cb_print_bool(uint32_t b)
{
    if (b)
    {
        print_text("true", 4);
    }
    else
    {
        print_text("false", 5);
    }
}

/* `String::append`'s `text(v)`: written to `buf`, which holds 64 bytes. */
uint64_t cb_text_int(uint64_t hi, uint64_t lo, uint32_t is_signed, void *buf)
{
    return fmt_int_text(hi, lo, is_signed != 0, (char *)buf);
}

uint64_t cb_text_f64(double v, void *buf)
{
    return fmt_format_float(v, 0, (char *)buf);
}

uint64_t cb_text_f32(float v, void *buf)
{
    return fmt_format_float((double)v, 1, (char *)buf);
}

uint64_t cb_text_bool(uint32_t b, void *buf)
{
    if (b)
    {
        memcpy(buf, "true", 4);
        return 4;
    }
    memcpy(buf, "false", 5);
    return 5;
}

/* ---- `$fmt` (`rule.stdlib.format`) ---- */

typedef struct
{
    uint32_t kind; /* 0 unsigned integer, 1 signed integer, 2 float, 3 text */
    uint32_t width;
    uint64_t hi;
    uint64_t lo;
    double f;
    const uint8_t *p;
    uint64_t n;
} CbFmtArg;

typedef struct
{
    const uint8_t *p;
    uint64_t n;
} CbStr;

typedef struct
{
    uint8_t *key;
    size_t keyn;
    fmt_pieces pieces;
} fmt_cached;

/* `cb_format`'s state, one per thread: the last `$fmt` text (valid until
   its next `$fmt`), the parsed formats (most recent last, at most 64), and
   the arguments copied out of the call, each text argument's bytes in its
   slot's own buffer, kept between calls. */
typedef struct
{
    cb_buf out;
    fmt_cached cache[64];
    size_t ncache;
    fmt_arg *args;
    cb_buf *texts;
    size_t args_cap;
    cb_buf space; /* D-0297: a literal format's text, apart from `out` */
} FmtState;

static __thread FmtState *FMT;

static FmtState *fmt_state(void)
{
    if (UNLIKELY(!FMT))
    {
        FMT = (FmtState *)cb_xcalloc(1, sizeof(FmtState));
    }
    return FMT;
}

void cb_format(const uint8_t *f, uint64_t fn, const CbFmtArg *cargs, uint64_t n, CbStr *out)
{
    FmtState *st = fmt_state();
    size_t na = (size_t)n;
    if (na > st->args_cap)
    {
        size_t c = st->args_cap ? st->args_cap : 4;
        while (c < na)
        {
            c *= 2;
        }
        st->args = (fmt_arg *)cb_xrealloc(st->args, c * sizeof(fmt_arg));
        st->texts = (cb_buf *)cb_xrealloc(st->texts, c * sizeof(cb_buf));
        memset(st->texts + st->args_cap, 0, (c - st->args_cap) * sizeof(cb_buf));
        st->args_cap = c;
    }
    for (size_t i = 0; i < na; i++)
    {
        const CbFmtArg *a = &cargs[i];
        fmt_arg *v = &st->args[i];
        memset(v, 0, sizeof *v);
        if (a->kind == 0 || a->kind == 1)
        {
            v->kind = FMT_ARG_INT;
            v->bits = ((cb_u128)a->hi << 64) | a->lo;
            v->is_signed = a->kind == 1;
            v->width = a->width;
        }
        else if (a->kind == 2)
        {
            v->kind = FMT_ARG_FLOAT;
            v->f = a->f;
            v->is_f32 = a->width == 32;
        }
        else
        {
            /* The bytes copied into the slot's own buffer: a text argument
               that was the previous result is not overwritten under it. */
            cb_buf *t = &st->texts[i];
            cb_buf_clear(t);
            cb_buf_put(t, a->p, (size_t)a->n);
            v->kind = FMT_ARG_TEXT;
            v->p = t->p;
            v->n = t->n;
        }
    }
    /* The format's pieces, parsed once per distinct format (by its bytes),
       the most recent first. */
    size_t fl = (size_t)fn;
    size_t at = SIZE_MAX;
    for (size_t i = st->ncache; i-- > 0;)
    {
        if (st->cache[i].keyn == fl && (fl == 0 || memcmp(st->cache[i].key, f, fl) == 0))
        {
            at = i;
            break;
        }
    }
    if (at == SIZE_MAX)
    {
        if (st->ncache >= 64)
        {
            free(st->cache[0].key);
            fmt_pieces_free(&st->cache[0].pieces);
            memmove(&st->cache[0], &st->cache[1], 63 * sizeof(fmt_cached));
            st->ncache--;
        }
        fmt_cached *c = &st->cache[st->ncache];
        c->key = (uint8_t *)cb_xmalloc(fl ? fl : 1);
        if (fl)
        {
            memcpy(c->key, f, fl);
        }
        c->keyn = fl;
        memset(&c->pieces, 0, sizeof c->pieces);
        (void)fmt_parse(f, fl, &c->pieces);
        at = st->ncache++;
    }
    cb_buf_clear(&st->out);
    fmt_render_into(&st->cache[at].pieces, st->args, na, &st->out);
    out->p = st->out.p;
    out->n = st->out.n;
}

/* D-0297: room for `n` bytes of a literal format's text, this thread's,
   valid until its next call. */
uint8_t *cb_fmt_space(uint64_t n)
{
    FmtState *st = fmt_state();
    cb_buf_clear(&st->space);
    cb_buf_reserve(&st->space, (size_t)n ? (size_t)n : 1);
    return st->space.p;
}

/* ---- files (`rule.stdlib.file`, `rule.stdlib.file-handle`) ---- */

int64_t cb_file_read(const void *path, uint64_t path_len, void *buf, uint64_t cap)
{
    cb_buf data = {0};
    int64_t c = fileio_read(path, (size_t)path_len, &data);
    if (c != 0)
    {
        cb_buf_free(&data);
        return c;
    }
    size_t k = data.n < cap ? data.n : (size_t)cap;
    if (k)
    {
        memcpy(buf, data.p, k);
    }
    int64_t len = (int64_t)data.n;
    cb_buf_free(&data);
    return len;
}

int64_t cb_file_write(const void *path, uint64_t path_len, const void *buf, uint64_t len)
{
    return fileio_write(path, (size_t)path_len, buf, (size_t)len);
}

/* What a file operation gave back, this thread's, kept between calls. */
static __thread cb_buf FILE_OUT;
static __thread cb_buf FILE_AT_OUT;

int64_t cb_file_op(uint64_t op, uint64_t h, void *buf, uint64_t n)
{
    cb_buf *out = &FILE_OUT;
    cb_buf_clear(out);
    int takes = fileio_takes_input(op);
    int64_t r = fileio_call(op, h, takes ? buf : NULL, takes ? (size_t)n : 0, n, out);
    if (out->n)
    {
        memcpy(buf, out->p, out->n);
    }
    return r;
}

/* An OS thread of the runtime ends (`worker`): what its thread-local
   pointers and buffers hold is freed: the formatting state (`cb_format`,
   `cb_fmt_space`), the renderer's buffer (`fmt.c`) and the file
   operations' buffers. (The scheduler's parker, made only under
   `COBALTC_SCHEDULE_SEED`, stays.) */
void thread_locals_free(void)
{
    FmtState *st = FMT;
    if (st)
    {
        cb_buf_free(&st->out);
        for (size_t i = 0; i < st->ncache; i++)
        {
            free(st->cache[i].key);
            fmt_pieces_free(&st->cache[i].pieces);
        }
        for (size_t i = 0; i < st->args_cap; i++)
        {
            cb_buf_free(&st->texts[i]);
        }
        free(st->args);
        free(st->texts);
        cb_buf_free(&st->space);
        free(st);
        FMT = NULL;
    }
    cb_buf_free(&FILE_OUT);
    cb_buf_free(&FILE_AT_OUT);
    fmt_thread_end();
}

/* `std::file_at`: `seek` and `len`, whose number is a position. */
int64_t cb_file_at(uint64_t op, uint64_t h, uint64_t pos)
{
    cb_buf *out = &FILE_AT_OUT;
    cb_buf_clear(out);
    return fileio_call(op, h, NULL, 0, pos, out);
}

/* ---- sorts (D-0062, D-0297) ---- */

#define SORT_PLAIN(NAME, T)                                    \
    static void NAME##_ins(T *a, size_t n)                     \
    {                                                          \
        for (size_t i = 1; i < n; i++)                         \
        {                                                      \
            T x = a[i];                                        \
            size_t j = i;                                      \
            while (j > 0 && a[j - 1] > x)                      \
            {                                                  \
                a[j] = a[j - 1];                               \
                j--;                                           \
            }                                                  \
            a[j] = x;                                          \
        }                                                      \
    }                                                          \
    static void NAME##_heap(T *a, size_t n)                    \
    {                                                          \
        for (size_t s = n / 2; s-- > 0;)                       \
        {                                                      \
            size_t r = s;                                      \
            for (;;)                                           \
            {                                                  \
                size_t c = 2 * r + 1;                          \
                if (c >= n)                                    \
                {                                              \
                    break;                                     \
                }                                              \
                if (c + 1 < n && a[c] < a[c + 1])              \
                {                                              \
                    c++;                                       \
                }                                              \
                if (!(a[r] < a[c]))                            \
                {                                              \
                    break;                                     \
                }                                              \
                T t = a[r];                                    \
                a[r] = a[c];                                   \
                a[c] = t;                                      \
                r = c;                                         \
            }                                                  \
        }                                                      \
        for (size_t e = n; e-- > 1;)                           \
        {                                                      \
            T t = a[0];                                        \
            a[0] = a[e];                                       \
            a[e] = t;                                          \
            size_t r = 0;                                      \
            for (;;)                                           \
            {                                                  \
                size_t c = 2 * r + 1;                          \
                if (c >= e)                                    \
                {                                              \
                    break;                                     \
                }                                              \
                if (c + 1 < e && a[c] < a[c + 1])              \
                {                                              \
                    c++;                                       \
                }                                              \
                if (!(a[r] < a[c]))                            \
                {                                              \
                    break;                                     \
                }                                              \
                T u = a[r];                                    \
                a[r] = a[c];                                   \
                a[c] = u;                                      \
                r = c;                                         \
            }                                                  \
        }                                                      \
    }                                                          \
    static void NAME##_q(T *a, size_t n, int depth)            \
    {                                                          \
        while (n > 24)                                         \
        {                                                      \
            if (depth-- == 0)                                  \
            {                                                  \
                NAME##_heap(a, n);                             \
                return;                                        \
            }                                                  \
            T x = a[0], y = a[n / 2], z = a[n - 1], p;         \
            if (x < y)                                         \
            {                                                  \
                p = y < z ? y : (x < z ? z : x);               \
            }                                                  \
            else                                               \
            {                                                  \
                p = x < z ? x : (y < z ? z : y);               \
            }                                                  \
            size_t i = 0, j = n - 1;                           \
            for (;;)                                           \
            {                                                  \
                while (a[i] < p)                               \
                {                                              \
                    i++;                                       \
                }                                              \
                while (p < a[j])                               \
                {                                              \
                    j--;                                       \
                }                                              \
                if (i >= j)                                    \
                {                                              \
                    break;                                     \
                }                                              \
                T t = a[i];                                    \
                a[i] = a[j];                                   \
                a[j] = t;                                      \
                i++;                                           \
                j--;                                           \
            }                                                  \
            size_t k = j + 1;                                  \
            if (k < n - k)                                     \
            {                                                  \
                NAME##_q(a, k, depth);                         \
                a += k;                                        \
                n -= k;                                        \
            }                                                  \
            else                                               \
            {                                                  \
                NAME##_q(a + k, n - k, depth);                 \
                n = k;                                         \
            }                                                  \
        }                                                      \
        NAME##_ins(a, n);                                      \
    }                                                          \
    static void NAME(T *a, size_t n)                           \
    {                                                          \
        int d = 0;                                             \
        for (size_t m = n; m > 1; m >>= 1)                     \
        {                                                      \
            d += 2;                                            \
        }                                                      \
        NAME##_q(a, n, d);                                     \
    }

SORT_PLAIN(sort_u8, uint8_t)
SORT_PLAIN(sort_u16, uint16_t)
SORT_PLAIN(sort_u32, uint32_t)
SORT_PLAIN(sort_u64, uint64_t)
SORT_PLAIN(sort_u128, cb_u128)
SORT_PLAIN(sort_i8, int8_t)
SORT_PLAIN(sort_i16, int16_t)
SORT_PLAIN(sort_i32, int32_t)
SORT_PLAIN(sort_i64, int64_t)
SORT_PLAIN(sort_i128, cb_i128)

/* Report 048: a float's key for `[Sort-Float]`'s order as an unsigned
   integer: by value, `-0.0` as `0.0`, every NaN after every other value
   (one key for all). */
static uint64_t f64_order_key(uint64_t b)
{
    if ((b & 0x7FF0000000000000ull) == 0x7FF0000000000000ull && (b & 0x000FFFFFFFFFFFFFull) != 0)
    {
        return ~(uint64_t)0;
    }
    if (b == 0x8000000000000000ull)
    {
        b = 0;
    }
    return (b >> 63) ? ~b : (b | 0x8000000000000000ull);
}

static uint64_t f32_order_key(uint32_t b)
{
    if ((b & 0x7F800000u) == 0x7F800000u && (b & 0x007FFFFFu) != 0)
    {
        return ~(uint64_t)0;
    }
    if (b == 0x80000000u)
    {
        b = 0;
    }
    return (uint64_t)((b >> 31) ? ~b : (b | 0x80000000u));
}

/* `Vec::sort` of `f32` or `f64` elements (`width` 4 or 8), stably: each
   element's key with its position, sorted as integers, then the elements
   moved to the order found. */
static void sort_floats(void *p, size_t n, unsigned width)
{
    cb_u128 *t = (cb_u128 *)cb_xmalloc(n * sizeof(cb_u128));
    uint8_t *was = (uint8_t *)cb_xmalloc(n * width);
    memcpy(was, p, n * width);
    for (size_t i = 0; i < n; i++)
    {
        uint64_t k;
        if (width == 8)
        {
            uint64_t b;
            memcpy(&b, was + i * 8, 8);
            k = f64_order_key(b);
        }
        else
        {
            uint32_t b;
            memcpy(&b, was + i * 4, 4);
            k = f32_order_key(b);
        }
        t[i] = ((cb_u128)k << 64) | (cb_u128)i;
    }
    sort_u128(t, n);
    for (size_t i = 0; i < n; i++)
    {
        size_t from = (size_t)(uint64_t)t[i];
        memcpy((uint8_t *)p + i * width, was + from * width, width);
    }
    free(t);
    free(was);
}

/* `Vec::sort` (D-0062) of a plain integer or `bool` element type: the
   elements sorted in place. Equal elements of a plain type cannot be told
   apart, so a stable sort and this unstable one leave the same bytes.
   `kind`: the element's width in bytes, plus 256 when it is signed; 0 for
   `bool`. */
void cb_sort_plain(void *p, uint64_t n, uint32_t kind)
{
    size_t k = (size_t)n;
    switch (kind)
    {
    case 0:
    case 1:
        sort_u8((uint8_t *)p, k);
        break;
    case 2:
        sort_u16((uint16_t *)p, k);
        break;
    case 4:
        sort_u32((uint32_t *)p, k);
        break;
    case 8:
        sort_u64((uint64_t *)p, k);
        break;
    case 16:
        sort_u128((cb_u128 *)p, k);
        break;
    case 257:
        sort_i8((int8_t *)p, k);
        break;
    case 258:
        sort_i16((int16_t *)p, k);
        break;
    case 260:
        sort_i32((int32_t *)p, k);
        break;
    case 264:
        sort_i64((int64_t *)p, k);
        break;
    case 272:
        sort_i128((cb_i128 *)p, k);
        break;
    case 516:
        sort_floats(p, k, 4);
        break;
    case 520:
        sort_floats(p, k, 8);
        break;
    default:
        break;
    }
}

/* Byte order, a prefix first (`[u8]`'s `Ord`). */
static inline int bytes_cmp(const uint8_t *a, uint64_t an, const uint8_t *b, uint64_t bn)
{
    uint64_t m = an < bn ? an : bn;
    /* The first eight bytes as one big-endian word each: texts that differ
       there (most of a sort's comparisons) need no call to `memcmp`. */
    if (m >= 8)
    {
        uint64_t x, y;
        memcpy(&x, a, 8);
        memcpy(&y, b, 8);
        if (x != y)
        {
            x = __builtin_bswap64(x);
            y = __builtin_bswap64(y);
            return x < y ? -1 : 1;
        }
    }
    else
    {
        /* Short texts byte by byte, with no call. */
        for (uint64_t i = 0; i < m; i++)
        {
            if (a[i] != b[i])
            {
                return a[i] < b[i] ? -1 : 1;
            }
        }
        return an < bn ? -1 : (an > bn ? 1 : 0);
    }
    int c = m ? memcmp(a, b, (size_t)m) : 0;
    if (c != 0)
    {
        return c;
    }
    return an < bn ? -1 : (an > bn ? 1 : 0);
}

/* A stable merge sort of `n` records of W words (2: `str`, 3: `String`),
   keyed by the text at words 0 (pointer) and 1 (length). One copy for each
   width, so a record moves as a fixed-size struct the C compiler inlines
   (a `memcpy` of a width known only at run time is a call per move). */
#define TEXT_MERGE(NAME, W)                                                                                    \
    typedef struct                                                                                             \
    {                                                                                                          \
        uint64_t w[W];                                                                                         \
    } NAME##_rec;                                                                                              \
    static inline int NAME##_cmp(const NAME##_rec *x, const NAME##_rec *y)                                     \
    {                                                                                                          \
        return bytes_cmp((const uint8_t *)(uintptr_t)x->w[0], x->w[1], (const uint8_t *)(uintptr_t)y->w[0], y->w[1]); \
    }                                                                                                          \
    static void NAME(NAME##_rec *a, NAME##_rec *tmp, size_t n)                                                 \
    {                                                                                                          \
        if (n < 2)                                                                                             \
        {                                                                                                      \
            return;                                                                                            \
        }                                                                                                      \
        if (n <= 12)                                                                                           \
        {                                                                                                      \
            for (size_t i = 1; i < n; i++)                                                                     \
            {                                                                                                  \
                NAME##_rec x = a[i];                                                                           \
                size_t j = i;                                                                                  \
                while (j > 0 && NAME##_cmp(&a[j - 1], &x) > 0)                                                 \
                {                                                                                              \
                    a[j] = a[j - 1];                                                                           \
                    j--;                                                                                       \
                }                                                                                              \
                a[j] = x;                                                                                      \
            }                                                                                                  \
            return;                                                                                            \
        }                                                                                                      \
        size_t h = n / 2;                                                                                      \
        NAME(a, tmp, h);                                                                                       \
        NAME(a + h, tmp, n - h);                                                                               \
        /* Already in order: nothing to merge. */                                                              \
        if (NAME##_cmp(&a[h - 1], &a[h]) <= 0)                                                                 \
        {                                                                                                      \
            return;                                                                                            \
        }                                                                                                      \
        memcpy(tmp, a, h * sizeof(NAME##_rec));                                                                \
        size_t i = 0, j = h, k = 0;                                                                            \
        while (i < h && j < n)                                                                                 \
        {                                                                                                      \
            if (NAME##_cmp(&a[j], &tmp[i]) < 0)                                                                \
            {                                                                                                  \
                a[k++] = a[j++];                                                                               \
            }                                                                                                  \
            else                                                                                               \
            {                                                                                                  \
                a[k++] = tmp[i++];                                                                             \
            }                                                                                                  \
        }                                                                                                      \
        while (i < h)                                                                                          \
        {                                                                                                      \
            a[k++] = tmp[i++];                                                                                 \
        }                                                                                                      \
    }

TEXT_MERGE(text_merge2, 2)
TEXT_MERGE(text_merge3, 3)

/* A sort by keys, for TEXT_KEYED_MIN texts or more. Each text gets a key
   of two words: eight of its bytes as one big-endian word (zero after the
   text's end), and a tag holding the count of bytes from there on (nine
   for nine or more) above the record's index. Keys order as their texts
   do by the word, then by the count: where the words are the same and a
   count is under nine, the shorter text is a prefix of the other (the
   word's zeros are its end, or the other's own zero bytes), and comes
   first. So a merge reads the keys alone, in order, and picks without a
   jump; the records move once, at the end.

   Texts that agree in the eight bytes and both go on (the same word, count
   nine) end next to one another, in the order they came in: a tied run,
   which gets keys from its next bytes and is sorted the same way, until no
   run is left.

   The order is `bytes_cmp`'s, and the sort is stable. */
typedef struct
{
    uint64_t word;
    uint64_t tag;
} text_key;

#define TEXT_KEYED_MIN 32
#define TEXT_KEY_SHIFT 60
#define TEXT_KEY_INDEX ((UINT64_C(1) << TEXT_KEY_SHIFT) - 1)
/* A tied run shorter than this is sorted by comparing its texts. */
#define TEXT_RUN_MIN 12
/* Keys are made again, past the bytes all the texts share, when they share
   this many of a key's eight. */
#define TEXT_KEY_SHARED 3

typedef struct
{
    const uint64_t *recs; /* the records, `width` words each: pointer, length, … */
    size_t width;
} text_recs;

/* A tied run still to sort: keys `lo` up to `hi`, alike in their texts'
   first `skip` bytes. */
typedef struct
{
    size_t lo;
    size_t hi;
    uint64_t skip;
} text_run;

static inline const uint8_t *text_of(const text_recs *t, const text_key *k, uint64_t *len)
{
    const uint64_t *r = t->recs + (size_t)(k->tag & TEXT_KEY_INDEX) * t->width;
    *len = r[1];
    return (const uint8_t *)(uintptr_t)r[0];
}

/* Whether `x` comes before `y`: the word, then the count, then the index,
   as one 128-bit comparison (a subtraction with borrow, no jump). The
   index keeps keys alike in word and count in the order they came in. */
static inline size_t text_key_less(const text_key *x, const text_key *y)
{
    return (size_t)((((unsigned __int128)x->word << 64) | x->tag) < (((unsigned __int128)y->word << 64) | y->tag));
}

static void text_key_sort(text_key *a, text_key *tmp, size_t n)
{
    if (n <= 8)
    {
        for (size_t i = 1; i < n; i++)
        {
            text_key x = a[i];
            size_t j = i;
            while (j > 0 && text_key_less(&x, &a[j - 1]))
            {
                a[j] = a[j - 1];
                j--;
            }
            a[j] = x;
        }
        return;
    }
    size_t h = n / 2;
    text_key_sort(a, tmp, h);
    text_key_sort(a + h, tmp, n - h);
    /* Already in order: nothing to merge. */
    if (!text_key_less(&a[h], &a[h - 1]))
    {
        return;
    }
    memcpy(tmp, a, h * sizeof(text_key));
    size_t i = 0, j = h, k = 0;
    while (i < h && j < n)
    {
        /* The right one when it comes first; the choice is arithmetic on
           the two addresses, not a jump the processor has to guess. */
        size_t right = text_key_less(&a[j], &tmp[i]);
        uintptr_t left_at = (uintptr_t)&tmp[i], right_at = (uintptr_t)&a[j];
        const text_key *from = (const text_key *)(left_at ^ ((left_at ^ right_at) & ((uintptr_t)0 - right)));
        a[k++] = *from;
        j += right;
        i += 1 - right;
    }
    while (i < h)
    {
        a[k++] = tmp[i++];
    }
}

/* The bytes the texts of the `n` keys share after their first `skip`. */
static uint64_t text_keys_common(const text_recs *t, const text_key *keys, size_t n, uint64_t skip)
{
    uint64_t len;
    const uint8_t *first = text_of(t, &keys[0], &len) + skip;
    uint64_t common = len - skip;
    for (size_t r = 1; r < n && common > 0; r++)
    {
        const uint8_t *p = text_of(t, &keys[r], &len) + skip;
        len -= skip;
        if (len >= common && memcmp(p, first, (size_t)common) == 0)
        {
            continue;
        }
        uint64_t m = len < common ? len : common;
        uint64_t i = 0;
        while (i < m && p[i] == first[i])
        {
            i++;
        }
        common = i;
    }
    return common;
}

/* The keys of `n` texts from their byte `skip` on; each keeps its index.
   The result is how many of the eight bytes all the texts share (eight
   when every text has them and they are the same). */
static uint64_t text_keys_make(const text_recs *t, text_key *keys, size_t n, uint64_t skip)
{
    uint64_t differ = 0, shortest = UINT64_MAX, first = 0;
    for (size_t r = 0; r < n; r++)
    {
        uint64_t len;
        const uint8_t *p = text_of(t, &keys[r], &len) + skip;
        len -= skip;
        uint64_t word = 0;
        if (len >= 8)
        {
            memcpy(&word, p, 8);
            word = __builtin_bswap64(word);
        }
        else
        {
            for (uint64_t i = 0; i < len; i++)
            {
                word |= (uint64_t)p[i] << (56 - 8 * i);
            }
        }
        if (r == 0)
        {
            first = word;
        }
        differ |= word ^ first;
        shortest = len < shortest ? len : shortest;
        keys[r].word = word;
        keys[r].tag = ((len < 9 ? len : 9) << TEXT_KEY_SHIFT) | (keys[r].tag & TEXT_KEY_INDEX);
    }
    uint64_t shared = differ ? (uint64_t)__builtin_clzll(differ) / 8 : 8;
    return shared < shortest ? shared : shortest;
}

/* A short tied run, by its texts from their byte `skip` on. */
static void text_keys_insertion(const text_recs *t, text_key *keys, size_t n, uint64_t skip)
{
    for (size_t i = 1; i < n; i++)
    {
        text_key x = keys[i];
        uint64_t xn;
        const uint8_t *xp = text_of(t, &x, &xn);
        size_t j = i;
        while (j > 0)
        {
            uint64_t yn;
            const uint8_t *yp = text_of(t, &keys[j - 1], &yn);
            if (bytes_cmp(yp + skip, yn - skip, xp + skip, xn - skip) <= 0)
            {
                break;
            }
            keys[j] = keys[j - 1];
            j--;
        }
        keys[j] = x;
    }
}

/* Puts the `n` keys, each holding its record's index, in their texts'
   order. `tmp` has room for half of them. */
static void text_keys_order(const text_recs *t, text_key *keys, text_key *tmp, size_t n)
{
    text_run *runs = NULL;
    size_t nruns = 0, cap = 0;
    text_run cur = {0, n, 0};
    for (;;)
    {
        text_key *run = keys + cur.lo;
        size_t m = cur.hi - cur.lo;
        /* Keys from where the run's texts are known to be alike; again from
           further on when most of a key's bytes turn out to be shared. */
        uint64_t skip = cur.skip;
        uint64_t shared = text_keys_make(t, run, m, skip);
        if (shared >= TEXT_KEY_SHARED)
        {
            skip += shared == 8 ? 8 + text_keys_common(t, run, m, skip + 8) : shared;
            text_keys_make(t, run, m, skip);
        }
        text_key_sort(run, tmp, m);
        for (size_t i = 0; i < m;)
        {
            size_t j = i + 1;
            if ((run[i].tag >> TEXT_KEY_SHIFT) == 9)
            {
                while (j < m && run[j].word == run[i].word && (run[j].tag >> TEXT_KEY_SHIFT) == 9)
                {
                    j++;
                }
                if (j - i >= TEXT_RUN_MIN)
                {
                    if (nruns == cap)
                    {
                        cap = cap ? cap * 2 : 16;
                        runs = (text_run *)cb_xrealloc(runs, cap * sizeof(text_run));
                    }
                    runs[nruns].lo = cur.lo + i;
                    runs[nruns].hi = cur.lo + j;
                    runs[nruns].skip = skip + 8;
                    nruns++;
                }
                else if (j - i > 1)
                {
                    text_keys_insertion(t, run + i, j - i, skip + 8);
                }
            }
            i = j;
        }
        if (nruns == 0)
        {
            break;
        }
        cur = runs[--nruns];
    }
    free(runs);
}

/* `NAME##_keyed` orders the keys of `n` records, then writes each record
   to its place from a copy: the reads are scattered but do not wait for
   one another, as the steps of a walk round the permutation's cycles
   would. Records already in place at the front (all of them, when the
   texts came in order) are left. */
#define TEXT_KEYED(NAME)                                                                                       \
    static void NAME##_keyed(NAME##_rec *a, size_t n)                                                          \
    {                                                                                                          \
        text_key *keys = (text_key *)cb_xmalloc(n * sizeof(text_key));                                         \
        text_key *tmp = (text_key *)cb_xmalloc((n / 2 + 1) * sizeof(text_key));                                \
        text_recs t;                                                                                           \
        t.recs = (const uint64_t *)a;                                                                          \
        t.width = sizeof(NAME##_rec) / sizeof(uint64_t);                                                       \
        for (size_t i = 0; i < n; i++)                                                                         \
        {                                                                                                      \
            keys[i].tag = (uint64_t)i;                                                                         \
        }                                                                                                      \
        text_keys_order(&t, keys, tmp, n);                                                                     \
        free(tmp);                                                                                             \
        size_t placed = 0;                                                                                     \
        while (placed < n && (size_t)(keys[placed].tag & TEXT_KEY_INDEX) == placed)                            \
        {                                                                                                      \
            placed++;                                                                                          \
        }                                                                                                      \
        if (placed < n)                                                                                        \
        {                                                                                                      \
            NAME##_rec *copy = (NAME##_rec *)cb_xmalloc((n - placed) * sizeof(NAME##_rec));                    \
            memcpy(copy, a + placed, (n - placed) * sizeof(NAME##_rec));                                       \
            for (size_t i = placed; i < n; i++)                                                                \
            {                                                                                                  \
                a[i] = copy[(size_t)(keys[i].tag & TEXT_KEY_INDEX) - placed];                                  \
            }                                                                                                  \
            free(copy);                                                                                        \
        }                                                                                                      \
        free(keys);                                                                                            \
    }

TEXT_KEYED(text_merge2)
TEXT_KEYED(text_merge3)

/* D-0297: `Vec::sort` of `String` (`kind` 0: pointer, length, capacity) or
   `str` (1: pointer and length) holding no reference, stably in byte
   order. */
void cb_sort_text(void *p, uint64_t n, uint32_t kind)
{
    size_t k = (size_t)n;
    if (k < 2)
    {
        return;
    }
    if (kind == 0)
    {
        if (k >= TEXT_KEYED_MIN)
        {
            text_merge3_keyed((text_merge3_rec *)p, k);
            return;
        }
        text_merge3_rec *tmp = (text_merge3_rec *)cb_xmalloc((k / 2 + 1) * sizeof(text_merge3_rec));
        text_merge3((text_merge3_rec *)p, tmp, k);
        free(tmp);
    }
    else
    {
        if (k >= TEXT_KEYED_MIN)
        {
            text_merge2_keyed((text_merge2_rec *)p, k);
            return;
        }
        text_merge2_rec *tmp = (text_merge2_rec *)cb_xmalloc((k / 2 + 1) * sizeof(text_merge2_rec));
        text_merge2((text_merge2_rec *)p, tmp, k);
        free(tmp);
    }
}

/* `key_less` (D-0062) on text: byte order, a prefix first. */
uint8_t cb_bytes_less(const void *a, uint64_t an, const void *b, uint64_t bn)
{
    return bytes_cmp(a, an, b, bn) < 0;
}

/* ---- the filesystem, the environment and the clocks (D-0061) ---- */

int64_t cb_fs_op(uint64_t op, const void *a, uint64_t an, const void *b, uint64_t bn)
{
    return fileio_fs_op(op, a, (size_t)an, b, (size_t)bn);
}

int64_t cb_fs_query(uint64_t op, const void *a, uint64_t an, void *buf, uint64_t cap)
{
    cb_buf out = {0};
    int64_t c = fileio_fs_query(op, a, (size_t)an, &out);
    if (c != 0)
    {
        cb_buf_free(&out);
        return c;
    }
    size_t k = out.n < cap ? out.n : (size_t)cap;
    if (k)
    {
        memcpy(buf, out.p, k);
    }
    int64_t len = (int64_t)out.n;
    cb_buf_free(&out);
    return len;
}

int64_t cb_clock_read(uint64_t which)
{
    return fileio_clock_read(which);
}

/* `std::tz_offset` (D-0147). */
int64_t cb_tz_offset(int64_t t)
{
    return fileio_tz_offset(t);
}

static bool timer_ready(Book *b, void *ctx)
{
    (void)b;
    return plat_now_ns() >= *(uint64_t *)ctx;
}

/* `std::sleep_ns` (D-0124). D-0204: while threads run, a wait on the
   clock, which `cancel` ends; it never counts as stuck. */
int64_t cb_sleep_ns(uint64_t ns)
{
    if (!multi())
    {
        /* Update 219: a C thread may come in while this one sleeps. */
        uint8_t d = door_out();
        fileio_sleep_ns(ns);
        door_in(d);
        return 0;
    }
    uint64_t now = plat_now_ns();
    uint64_t deadline = now + ns < now ? UINT64_MAX : now + ns;
    uint64_t m = me();
    HAS_TIMER_DEADLINE = true;
    TIMER_DEADLINE = deadline;
    Wait w = {W_TIMER, 0, 0};
    wait_until(m | (3ull << 62), w, timer_ready, &deadline);
    HAS_TIMER_DEADLINE = false;
    return 0;
}

/* ---- paths, processes, sockets (D-0141, D-0143, D-0144) ---- */

static int64_t byte_call(io_byte_call f, uint64_t op, uint64_t h, const uint8_t *a, uint64_t an, const uint8_t *b, uint64_t bn, uint8_t *out, uint64_t cap)
{
    cb_buf v = {0};
    int64_t r = f(op, h, an ? a : NULL, (size_t)an, bn ? b : NULL, (size_t)bn, cap, &v);
    size_t k = v.n < cap ? v.n : (size_t)cap;
    if (k)
    {
        memcpy(out, v.p, k);
    }
    cb_buf_free(&v);
    return r;
}

int64_t cb_path_op(uint64_t op, uint64_t h, const void *a, uint64_t an, const void *b, uint64_t bn, void *out, uint64_t cap)
{
    return byte_call(fileio_path_call, op, h, a, an, b, bn, out, cap);
}

int64_t cb_proc_op(uint64_t op, uint64_t h, const void *a, uint64_t an, const void *b, uint64_t bn, void *out, uint64_t cap)
{
    return OUTSIDE(byte_call(procio_call, op, h, a, an, b, bn, out, cap));
}

int64_t cb_net_op(uint64_t op, uint64_t h, const void *a, uint64_t an, const void *b, uint64_t bn, void *out, uint64_t cap)
{
    int64_t r = OUTSIDE(byte_call(netio_call, op, h, a, an, b, bn, out, cap));
    /* D-0204: a thread asked to stop leaves its socket's wait. */
    if (r == NETIO_CANCELLED)
    {
        fault("diag.thread-cancelled", NOLOC, 0);
    }
    return r;
}

/* D-0204: `netio`'s question while a socket waits: has this thread been
   asked to stop (and can it be)? */
int cancel_probe(void)
{
    if (atomic_load_explicit(&CANCELS, memory_order_acquire) == 0 || !multi() || ts_raw()->cunwind)
    {
        return 0;
    }
    uint64_t m = me();
    Book *b = book();
    int r = hset_has(&b->cancel, m) && !hset_has(&b->lent, m);
    book_unlock();
    return r;
}

/* `std::os_random` (D-0142). */
int64_t cb_os_random(void *out, uint64_t n)
{
    if (n == 0)
    {
        return 0;
    }
    return osrand_fill(out, (size_t)n);
}

/* ---- parse (`rule.stdlib.text` `[Parse]`) ---- */

int64_t cb_parse_int(const void *p, uint64_t n, uint32_t is_signed, uint32_t bits, uint64_t *out)
{
    cb_u128 v;
    int64_t c = numtext_parse_int(p, (size_t)n, is_signed != 0, bits, &v);
    if (c == -1 && out)
    {
        out[0] = (uint64_t)(v >> 64);
        out[1] = (uint64_t)v;
    }
    return c;
}

int64_t cb_parse_float(const void *p, uint64_t n, uint32_t is_f32, double *out)
{
    double v;
    int64_t c = numtext_parse_float(p, (size_t)n, is_f32 != 0, &v);
    if (c == -1 && out)
    {
        *out = v;
    }
    return c;
}

/* D-0181: `parse_check`/`parse_value` for `bool`. */
int64_t cb_parse_bool(const void *p, uint64_t n, uint8_t *out)
{
    uint8_t v;
    int64_t c = numtext_parse_bool(p, (size_t)n, &v);
    if (c == -1 && out)
    {
        *out = v;
    }
    return c;
}

/* ---- schedules (D-0204: `cobc --explore`, `--schedule-seed`) ----

   With `COBALTC_SCHEDULE_SEED` set, one program thread runs at a time: the
   one holding the turn. The turn passes, to a thread the seed's sequence
   chooses, wherever a thread could be preempted without holding the
   runtime: a `spawn`, every wait, a thread's end, a call outside the
   runtime, after a mutex is released, and now and then at any such entry.
   One seed gives one order. */
/* The scheduler's park and unpark (the turn): a word to sleep on in the
   kernel (`word_wait`); an unpark before the park is kept. D-0355
   (048-1): a lock and a condition variable made each switch of the turn
   two more contended locks; the word wakes the one sleeper directly, and
   an unpark wakes only a thread that sleeps. */
typedef struct
{
    /* 1: unparked; 2: asleep, or about to be. */
    _Atomic uint32_t word;
} plat_parker;

static plat_parker *plat_parker_new(void)
{
    plat_parker *p = (plat_parker *)cb_xcalloc(1, sizeof(plat_parker));
    return p;
}

/* Sleeps until unparked, for `ns` nanoseconds at most: whether the token
   was taken (false: the time passed; a token given later is kept). */
static bool plat_park_for(plat_parker *p, uint64_t ns)
{
    uint32_t w = atomic_load_explicit(&p->word, memory_order_seq_cst);
    while (true)
    {
        if (w == 1)
        {
            if (atomic_compare_exchange_weak_explicit(&p->word, &w, 0, memory_order_seq_cst, memory_order_seq_cst))
            {
                return true;
            }
            continue;
        }
        if (w == 0 && !atomic_compare_exchange_weak_explicit(&p->word, &w, 2, memory_order_seq_cst, memory_order_seq_cst))
        {
            continue;
        }
        int k = word_wait(&p->word, 2, ns);
        w = atomic_load_explicit(&p->word, memory_order_seq_cst);
        if (k == 0 && w != 1)
        {
            return false;
        }
    }
}

static void plat_unpark(plat_parker *p)
{
    if (atomic_exchange_explicit(&p->word, 1, memory_order_seq_cst) == 2)
    {
        (void)word_wake(&p->word, false);
    }
}

typedef struct
{
    uint64_t id;
    plat_parker *t;
} parked_t;

VEC(parkedvec, parked_t)

typedef struct SchedSt
{
    uint64_t turn;
    u64vec members;
    u64vec io;
    uint64_t rng;
    /* Each waiting thread's parker, to wake the one whose turn it is. */
    parkedvec parked;
    /* D-0355 (finding 048-1): the atomic writes so far, and the threads whose
       last `compare_exchange` failed (spinning), with the count of writes
       when it did: such a thread is not given the turn again until some
       thread has written an atomic since (`sched_pick`), unless none other
       can take it or `SPIN_PICKS` turns have passed (a thread that waits
       on a spinning one with reads alone is not livelocked). */
    uint64_t writes;
    uint64_t picks;
    u64vec spin_ids;
    u64vec spin_at;
    u64vec spin_pick;
    /* Round 11 (finding 232-1): the thread that holds the turn inside a
       call of the program's to C (`unsafe extern fn`), 0 when none, and how
       many such calls have begun (`sched_extern_out`); the threads whose
       call lost the turn and has not returned (`sched_wait`). */
    uint64_t ext_m;
    uint64_t ext_seq;
    u64vec ext_taken;
} SchedSt;

static plat_mutex SCHED_LOCK = PLAT_MUTEX_INIT;
static SchedSt SCHED = {.turn = 1};

SchedSt *sched_lock(void)
{
    plat_mutex_lock(&SCHED_LOCK);
    return &SCHED;
}

static void sched_unlock(void)
{
    plat_mutex_unlock(&SCHED_LOCK);
}

/* splitmix64 */
static uint64_t sched_next(SchedSt *s)
{
    s->rng += 0x9e3779b97f4a7c15ull;
    uint64_t z = s->rng;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebull;
    return z ^ (z >> 31);
}

static void sched_wake(SchedSt *s)
{
    for (size_t i = 0; i < s->parked.n; i++)
    {
        if (s->parked.p[i].id == s->turn)
        {
            plat_unpark(s->parked.p[i].t);
            return;
        }
    }
}

#define SPIN_PICKS 64u

/* D-0355 (finding 048-1): whether `t` spins with nothing written since, for
   fewer than `SPIN_PICKS` turns. */
static bool sched_stalled(SchedSt *s, uint64_t t)
{
    for (size_t i = 0; i < s->spin_ids.n; i++)
    {
        if (s->spin_ids.p[i] == t)
        {
            return s->spin_at.p[i] == s->writes && s->picks - s->spin_pick.p[i] < SPIN_PICKS;
        }
    }
    return false;
}

static void sched_unspin(SchedSt *s, uint64_t t)
{
    size_t j = 0;
    for (size_t i = 0; i < s->spin_ids.n; i++)
    {
        if (s->spin_ids.p[i] != t)
        {
            s->spin_ids.p[j] = s->spin_ids.p[i];
            s->spin_at.p[j] = s->spin_at.p[i];
            s->spin_pick.p[j] = s->spin_pick.p[i];
            j++;
        }
    }
    s->spin_ids.n = j;
    s->spin_at.n = j;
    s->spin_pick.n = j;
}

/* Whether member `t` may take the turn: not outside the runtime, and, when
   `skip_stalled`, not spinning on what nothing has changed since. */
static bool sched_can(SchedSt *s, uint64_t t, bool skip_stalled)
{
    return !u64vec_contains(&s->io, t) && !(skip_stalled && sched_stalled(s, t));
}

/* The next turn: a member not outside the runtime, or none (0) when every
   one is; the first back then takes it. D-0355 (finding 048-1): a member that
   spins with nothing written since is passed over while another can take
   the turn. */
static void sched_pick(SchedSt *s)
{
    s->picks++;
    bool skip = s->spin_ids.n > 0;
    size_t n = 0;
    for (int pass = 0; pass < 2 && n == 0; pass++)
    {
        if (pass == 1)
        {
            if (!skip)
            {
                break;
            }
            skip = false;
        }
        for (uint32_t i = 0; i < s->members.n; i++)
        {
            if (sched_can(s, s->members.p[i], skip))
            {
                n++;
            }
        }
    }
    if (n == 0)
    {
        s->turn = 0;
        return;
    }
    size_t k = (size_t)(sched_next(s) % n);
    for (uint32_t i = 0; i < s->members.n; i++)
    {
        if (sched_can(s, s->members.p[i], skip))
        {
            if (k == 0)
            {
                s->turn = s->members.p[i];
                break;
            }
            k--;
        }
    }
    sched_wake(s);
}

void sched_init(void)
{
    const char *v = plat_getenv("COBALTC_SCHEDULE_SEED");
    uint64_t seed = 0;
    if (v)
    {
        /* `trim().parse::<u64>()`: decimal digits, an optional `+`. */
        size_t n = strlen(v), a = 0, b = n;
        while (a < b && (v[a] == ' ' || (v[a] >= '\t' && v[a] <= '\r')))
        {
            a++;
        }
        while (b > a && (v[b - 1] == ' ' || (v[b - 1] >= '\t' && v[b - 1] <= '\r')))
        {
            b--;
        }
        if (a < b && v[a] == '+')
        {
            a++;
        }
        bool ok = a < b;
        uint64_t x = 0;
        for (size_t i = a; i < b && ok; i++)
        {
            if (v[i] < '0' || v[i] > '9')
            {
                ok = false;
                break;
            }
            if (__builtin_mul_overflow(x, 10, &x) || __builtin_add_overflow(x, (uint64_t)(v[i] - '0'), &x))
            {
                ok = false;
            }
        }
        seed = ok ? x : 0;
    }
    if (seed != 0)
    {
        SchedSt *g = sched_lock();
        g->rng = seed;
        g->members.n = 0;
        u64vec_push(&g->members, 1);
        g->turn = 1;
        sched_unlock();
        atomic_store_explicit(&SCHED_ON, true, memory_order_relaxed);
        atomic_store_explicit(&cb_sched_flag, 1, memory_order_relaxed);
    }
}

static __thread plat_parker *MY_PARKER;

/* Round 11 (finding 232-1): how often a thread waiting for the turn looks
   whether its holder is still inside the same call to C; the turn is taken
   from a call seen twice, so from one that lasts between one tick and two.
   A call that returns sooner keeps the turn, and the order stays the
   seed's. */
#define EXT_TICK_NS 20000000ull

/* Waits for this thread's turn (taking it when no one has it); called with
   the schedule's lock held, returns with it released. */
void sched_wait(uint64_t m, SchedSt *g)
{
    if (g->turn != m && g->turn != 0)
    {
        if (!MY_PARKER)
        {
            MY_PARKER = plat_parker_new();
        }
        parked_t pk = {m, MY_PARKER};
        parkedvec_push(&g->parked, pk);
        /* Round 11 (finding 232-1): the call to C seen in progress, by the
           thread holding the turn, when this wait last looked. */
        uint64_t seen = 0;
        while (g->turn != m && g->turn != 0)
        {
            sched_unlock();
            bool woken = plat_park_for(MY_PARKER, EXT_TICK_NS);
            g = sched_lock();
            if (woken || g->ext_m == 0 || g->turn != g->ext_m)
            {
                seen = 0;
            }
            else if (seen != g->ext_seq)
            {
                seen = g->ext_seq;
            }
            else
            {
                /* The same call a whole tick later: it waits (perhaps for
                   another thread of the program: a pipe's other end). The
                   call goes on out of turn, as a wait outside the runtime
                   does (`outside_enter`), and the turn passes. */
                u64vec_push(&g->io, g->ext_m);
                u64vec_push(&g->ext_taken, g->ext_m);
                g->ext_m = 0;
                atomic_fetch_add_explicit(&IN_IO, 1, memory_order_acq_rel);
                sched_pick(g);
                seen = 0;
            }
        }
        size_t j = 0;
        for (size_t i = 0; i < g->parked.n; i++)
        {
            if (g->parked.p[i].id != m)
            {
                g->parked.p[j++] = g->parked.p[i];
            }
        }
        g->parked.n = j;
    }
    g->turn = m;
    if (g->spin_ids.n > 0)
    {
        sched_unspin(g, m);
    }
    sched_unlock();
}

/* Round 11 (finding 232-1): a call of the program's to C begins under a
   schedule (`cb_door_out`). A thread blocked in C kept the turn, so a call
   that waited for another thread of the program (a pipe read while the
   other thread is to write it) never returned. The thread holding the turn
   notes its call (2: noted); a thread waiting for the turn that finds the
   same call in progress a tick later takes the turn from it (`sched_wait`).
   Not where this thread holds the runtime (a destructor's call), as
   `outside_enter`. */
static uint8_t sched_extern_out(void)
{
    if (!multi())
    {
        return 0;
    }
    uint64_t m = TID;
    if (HELD != 0 || LHELD != 0 || atomic_load_explicit(&OWNER, memory_order_relaxed) == m)
    {
        return 0;
    }
    SchedSt *g = sched_lock();
    uint8_t noted = 0;
    if (g->turn == m)
    {
        g->ext_m = m;
        g->ext_seq++;
        noted = 2;
    }
    sched_unlock();
    return noted;
}

/* The call has returned (`cb_door_in`): still this thread's note: taken
   back, the turn kept. The turn was taken meanwhile (this thread is among
   those outside): it waits for its turn, as after a wait outside the
   runtime (`outside_leave`). Neither (an inner call of a function C called
   back ended the note): nothing. */
static void sched_extern_in(void)
{
    uint64_t m = TID;
    SchedSt *g = sched_lock();
    if (g->ext_m == m)
    {
        g->ext_m = 0;
        sched_unlock();
        return;
    }
    /* (Not by `io` alone: a wait outside the runtime made inside the call,
       by a function C called back, has put this thread back in turn.) */
    bool taken = u64vec_contains(&g->ext_taken, m);
    if (taken)
    {
        u64vec_remove_all(&g->ext_taken, m);
    }
    sched_unlock();
    if (taken)
    {
        atomic_fetch_sub_explicit(&IN_IO, 1, memory_order_acq_rel);
        sched_io(m, false);
    }
}

/* Gives the turn to the seed's choice (maybe this thread again) and waits
   for it to come back. Only where this thread holds nothing. */
void rt_sched_yield(void)
{
    SCHED_PENDING = false;
    uint64_t m = TID;
    SchedSt *g = sched_lock();
    /* Round 11 (finding 232-1): a thread whose call to C lost the turn
       (`sched_wait`) and that runs the program's code again inside that
       call (a function C calls back) is outside the schedule until the
       call returns: it has no turn to give, and waiting for one here could
       wait on threads that wait for what this one is to do. */
    if (UNLIKELY(g->io.n != 0) && u64vec_contains(&g->io, m))
    {
        sched_unlock();
        return;
    }
    sched_pick(g);
    sched_wait(m, g);
}

/* Whether this thread runs outside the schedule now (its call to C lost
   the turn): a wait of its own then sleeps between its looks. */
bool sched_outside(uint64_t m)
{
    SchedSt *g = sched_lock();
    bool out = u64vec_contains(&g->io, m);
    sched_unlock();
    return out;
}

/* At an entry: the switch a release asked for, or one in 32 by the seed,
   when this thread holds nothing. */
CB_COLD void sched_entry(void)
{
    uint64_t m = TID;
    if (HELD != 0 || LHELD != 0 || atomic_load_explicit(&OWNER, memory_order_relaxed) == m)
    {
        return;
    }
    bool pending = SCHED_PENDING;
    bool go = pending;
    if (!go)
    {
        SchedSt *g = sched_lock();
        go = sched_next(g) % 32 == 0;
        sched_unlock();
    }
    if (go)
    {
        rt_sched_yield();
    }
}

/* D-0249: an atomic operation is a synchronization point; under a schedule
   the turn may pass at each one. */
void cb_atomic_point(void)
{
    if (!sched_on())
    {
        /* Update 219: `cb_sched_flag` is also set while a C thread waits at
           the door. */
        door_point();
        return;
    }
    uint64_t m = TID;
    if (HELD != 0 || LHELD != 0 || atomic_load_explicit(&OWNER, memory_order_relaxed) == m)
    {
        return;
    }
    SchedSt *g = sched_lock();
    bool go = sched_next(g) % 2 == 0;
    sched_unlock();
    if (go)
    {
        rt_sched_yield();
    }
}

/* D-0355 (finding 048-1): after an atomic operation under a schedule: 1 it
   wrote, 2 it was a `compare_exchange` that failed. A failed one spins on
   what another thread must change, so the turn passes to another thread,
   and comes back to this one only once some thread has written an atomic
   (or no other can run): a spin lock explored costs a switch per write,
   not one per turn of the loop. */
void cb_atomic_after(uint32_t what)
{
    if (!sched_on())
    {
        return;
    }
    uint64_t m = TID;
    SchedSt *g = sched_lock();
    if (what == 1)
    {
        g->writes++;
        sched_unlock();
        return;
    }
    if (what != 2 || HELD != 0 || LHELD != 0 || atomic_load_explicit(&OWNER, memory_order_relaxed) == m)
    {
        sched_unlock();
        return;
    }
    sched_unspin(g, m);
    u64vec_push(&g->spin_ids, m);
    u64vec_push(&g->spin_at, g->writes);
    u64vec_push(&g->spin_pick, g->picks);
    sched_unlock();
    rt_sched_yield();
}

bool sched_alone(uint64_t m)
{
    SchedSt *g = sched_lock();
    bool other = false;
    for (uint32_t i = 0; i < g->members.n; i++)
    {
        if (g->members.p[i] != m && !u64vec_contains(&g->io, g->members.p[i]))
        {
            other = true;
            break;
        }
    }
    sched_unlock();
    return !other;
}

void sched_add(uint64_t t)
{
    SchedSt *g = sched_lock();
    u64vec_push(&g->members, t);
    sched_unlock();
}

void sched_leave(uint64_t m)
{
    SchedSt *g = sched_lock();
    u64vec_remove_all(&g->members, m);
    /* Round 11 (finding 232-1): a thread ended by a fault inside a call to C
       (in a function C called back) leaves no note behind. */
    if (g->ext_m == m)
    {
        g->ext_m = 0;
    }
    if (UNLIKELY(g->ext_taken.n != 0) && u64vec_contains(&g->ext_taken, m))
    {
        u64vec_remove_all(&g->ext_taken, m);
        u64vec_remove_all(&g->io, m);
        atomic_fetch_sub_explicit(&IN_IO, 1, memory_order_acq_rel);
    }
    /* D-0355 (finding 048-1): a thread's end changes what others wait on. */
    sched_unspin(g, m);
    g->writes++;
    if (g->turn == m)
    {
        sched_pick(g);
    }
    sched_unlock();
}

void sched_io(uint64_t m, bool on)
{
    SchedSt *g = sched_lock();
    if (on)
    {
        u64vec_push(&g->io, m);
        if (g->turn == m)
        {
            sched_pick(g);
        }
        sched_unlock();
    }
    else
    {
        u64vec_remove_all(&g->io, m);
        sched_wait(m, g);
    }
}
