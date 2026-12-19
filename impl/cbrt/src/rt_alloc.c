/* The program's small blocks (`[Allocate]`, `[Deallocate]`): 1 to AL_MAX
   bytes at an alignment `malloc` gives. `[Deallocate]` is given the size
   `[Allocate]` was (its side-condition, spec/21), so a block carries no
   header: its size names its class, 16 bytes apart, and a heap is one list
   of free blocks per class. A block is carved from a slab `malloc` gave, a
   batch at a time in address order, and goes back on its class's list when
   it is freed; a slab is never returned.

   One thread: the lone heap, whose lists `cbrt.h` exports (`cb_bins`) so
   that the generated C pops and pushes in line while `cb_alloc_gate` is 0.
   Threads: each its own heap, found through one thread-local pointer, here;
   the thread that turns threads on (the first spawn's, or a library's
   first caller) keeps the lone heap. A block freed goes on the freeing
   thread's own list, whichever thread allocated it; a list longer than its
   limit moves to a central list, which an empty list is filled from before
   a slab is carved, so one thread freeing what another allocates (a
   channel of boxes) stays bounded. When a job of a spawned thread ends,
   its lists go to the central lists (`alloc_job_end`), and a heap whose
   thread ended keeps only its slab for the next thread. While nothing but
   threads keeps the in-line paths off (the gate is AL_GATE_THREADS alone),
   the generated C's calls take this thread's list at once
   (`al_pop_mine`, `al_push_mine`; Update 219).

   Under a sanitizer every block is `malloc`'s, so that the sanitizer sees
   each one: when the runtime itself is built under one (AL_SYSTEM), and
   when the program is (its C says so before `main`, `cbrt.h`: the gate's
   AL_GATE_SYSTEM). `cb_alloc_gate` is then never 0.
   Part of lib.c's translation unit. */

#include "rt.h"

#define AL_MAX 1024u
#define AL_CLASSES 65u /* a block of n bytes: class (n + 15) >> 4, 1..64 */
#define AL_SLAB ((size_t)64 * 1024)

#if defined(CBRT_SAN_KEEP_ALLOC)
/* A test of the allocator itself under a sanitizer (ThreadSanitizer on its
   lists): the blocks stay the allocator's, the program's "every block is
   malloc's" bit ignored. Never in a build that is shipped. */
#define AL_SYSTEM 0
#elif defined(__SANITIZE_ADDRESS__) || defined(__SANITIZE_THREAD__) || defined(CBRT_SYSTEM_ALLOC)
#define AL_SYSTEM 1
#elif defined(__has_feature)
#if __has_feature(address_sanitizer) || __has_feature(thread_sanitizer) || __has_feature(memory_sanitizer)
#define AL_SYSTEM 1
#endif
#endif
#ifndef AL_SYSTEM
#define AL_SYSTEM 0
#endif

/* Why the generated C's inline paths are off (`cb_alloc_gate`). */
#define AL_GATE_SLOW 1u    /* the trace records allocations */
#define AL_GATE_ALIGNED 2u /* an over-aligned block was made: a free asks the map */
#define AL_GATE_THREADS 4u /* more than one thread may allocate: each its own heap */
#define AL_GATE_SYSTEM 8u  /* every block is malloc's */

void *cb_bins[AL_CLASSES];
uint8_t cb_alloc_gate = AL_SYSTEM ? AL_GATE_SYSTEM : 0;
#ifdef CBRT_SAN_KEEP_ALLOC
#define AL_GATE_SEEN ((uint8_t)~AL_GATE_SYSTEM)
#else
#define AL_GATE_SEEN ((uint8_t)0xFF)
#endif

/* Its first two members are `cbrt.h`'s `struct cb_heap_head`, which the
   generated C's thread paths read through `cb_heap_mine`. */
typedef struct AlHeap
{
    void **bin;               /* the lists, by class */
    uint32_t cnt[AL_CLASSES]; /* with threads: blocks freed into each list since it last went to the central lists */
    uint8_t *cur;             /* the slab being carved */
    uint8_t *end;
    struct AlHeap *next;      /* among the heaps whose thread ended */
    void *own[AL_CLASSES];    /* the lists of a heap that is not the lone one */
} AlHeap;

static AlHeap AL_HEAP0 = {.bin = cb_bins};
_Static_assert(offsetof(AlHeap, cnt) == sizeof(void *), "AlHeap begins as cbrt.h's struct cb_heap_head");
/* The calling thread's heap (exported as `void *` for `cbrt.h`). */
__thread void *cb_heap_mine;
#define AL_MINE (*(AlHeap **)&cb_heap_mine)
/* More than one thread may allocate: set before a second one can (a spawn;
   a library, whose entry points any thread may call, from its start). */
static _Atomic bool AL_THREADS;
static _Atomic bool AL_HEAP0_TAKEN;
static plat_mutex AL_LOCK = PLAT_MUTEX_INIT;
static AlHeap *AL_ENDED;            /* under AL_LOCK */
static void *AL_CENTRAL[AL_CLASSES]; /* written under AL_LOCK; read without it as a hint */

/* Whether every block is `malloc`'s. */
CB_ALWAYS bool al_system(void)
{
    return AL_SYSTEM || (__atomic_load_n(&cb_alloc_gate, __ATOMIC_RELAXED) & AL_GATE_SYSTEM & AL_GATE_SEEN) != 0;
}

void alloc_gate(uint8_t why)
{
    __atomic_or_fetch(&cb_alloc_gate, why, __ATOMIC_RELAXED);
}

/* From here on each thread allocates from its own heap, out of line. Called
   by the one thread there is, before another exists. */
void alloc_threads_on(void)
{
    if (!atomic_load_explicit(&AL_THREADS, memory_order_relaxed))
    {
        /* The lone heap stays the caller's: the blocks it freed in line are
           its own still. */
        if (!atomic_exchange_explicit(&AL_HEAP0_TAKEN, true, memory_order_acq_rel))
        {
            AL_MINE = &AL_HEAP0;
        }
        atomic_store_explicit(&AL_THREADS, true, memory_order_release);
        alloc_gate(AL_GATE_THREADS);
    }
}

/* Whether a list of class `c` holding `n` blocks freed is past its limit:
   more than 32 KiB of blocks, and more than 8 (a multiplication, not a
   division, on every free). */
static inline bool al_over(uint32_t n, unsigned c)
{
    return n > 8 && n * (uint32_t)c > 2048u;
}

CB_COLD static AlHeap *al_attach(void)
{
    AlHeap *h = NULL;
    if (!atomic_exchange_explicit(&AL_HEAP0_TAKEN, true, memory_order_acq_rel))
    {
        h = &AL_HEAP0;
    }
    else
    {
        plat_mutex_lock(&AL_LOCK);
        h = AL_ENDED;
        if (h)
        {
            AL_ENDED = h->next;
        }
        plat_mutex_unlock(&AL_LOCK);
        if (!h)
        {
            h = (AlHeap *)cb_xcalloc(1, sizeof(AlHeap));
            h->bin = h->own;
        }
    }
    h->next = NULL;
    AL_MINE = h;
    return h;
}

/* The central lists are, by class, a stack of chains: a chain is a list
   as a heap holds it, and the second word of its first block (every block
   is 16 bytes or more) names the next chain. A list goes there whole and
   comes back whole, without a walk to its end. Called with AL_LOCK held. */
static inline void al_central_put(unsigned c, void *head)
{
    ((void **)head)[1] = AL_CENTRAL[c];
    __atomic_store_n(&AL_CENTRAL[c], head, __ATOMIC_RELAXED);
}

static inline void *al_central_take(unsigned c)
{
    void *p = AL_CENTRAL[c];
    if (p)
    {
        __atomic_store_n(&AL_CENTRAL[c], ((void **)p)[1], __ATOMIC_RELAXED);
    }
    return p;
}

/* The heap's lists, all of them, to the central lists; called with AL_LOCK
   held. */
static void al_give_back(AlHeap *h)
{
    for (unsigned c = 1; c < AL_CLASSES; c++)
    {
        void *head = h->bin[c];
        if (head)
        {
            al_central_put(c, head);
            h->bin[c] = NULL;
            h->cnt[c] = 0;
        }
    }
}

/* A heap whose thread ended: its free blocks to the central lists, where
   every thread finds them; the heap with what is left of its slab waits
   for the next thread. */
void alloc_heap_end(void *heap)
{
    AlHeap *h = (AlHeap *)heap;
    if (!h || h == &AL_HEAP0)
    {
        return;
    }
    /* Told by the ending thread itself (a library's caller's exit hook): what
       it frees after this goes through a heap of its own again, not this
       one, which the next thread may take. */
    if (AL_MINE == h)
    {
        AL_MINE = NULL;
    }
    plat_mutex_lock(&AL_LOCK);
    al_give_back(h);
    h->next = AL_ENDED;
    AL_ENDED = h;
    plat_mutex_unlock(&AL_LOCK);
}

/* A spawned thread's job ended (its OS thread may wait for another): the
   blocks its heap holds go to the central lists, so that the threads still
   running, the main one among them, use them. */
void alloc_job_end(void)
{
    AlHeap *h = AL_MINE;
    if (!h || h == &AL_HEAP0)
    {
        return;
    }
    plat_mutex_lock(&AL_LOCK);
    al_give_back(h);
    plat_mutex_unlock(&AL_LOCK);
}

/* This OS thread ends. */
void alloc_thread_end(void)
{
    AlHeap *h = AL_MINE;
    AL_MINE = NULL;
    alloc_heap_end(h);
}

/* This thread's heap, made now: for a thread whose end is told through
   `alloc_heap_end`, when its thread-locals may be gone. */
void *alloc_heap_mine(void)
{
    AlHeap *h = AL_MINE;
    return h ? h : al_attach();
}

CB_ALWAYS bool al_threads(void)
{
    return atomic_load_explicit(&AL_THREADS, memory_order_relaxed);
}

CB_ALWAYS AlHeap *al_heap(bool threads)
{
    if (LIKELY(!threads))
    {
        return &AL_HEAP0;
    }
    AlHeap *h = AL_MINE;
    return LIKELY(h != NULL) ? h : al_attach();
}

/* A block of class `c` when its list is empty: the central list's blocks,
   with threads; else a batch carved from the slab, in address order, the
   first returned and the rest on the list. NULL: no memory. */
static __attribute__((noinline)) void *al_refill(AlHeap *h, unsigned c, bool threads)
{
    if (threads && __atomic_load_n(&AL_CENTRAL[c], __ATOMIC_RELAXED) != NULL)
    {
        plat_mutex_lock(&AL_LOCK);
        void *p = al_central_take(c);
        plat_mutex_unlock(&AL_LOCK);
        if (p)
        {
            h->bin[c] = *(void **)p;
            return p;
        }
    }
    size_t sz = (size_t)c << 4;
    size_t have = (size_t)(h->end - h->cur);
    if (have < sz)
    {
        /* What is left of the slab is one block of a smaller class. */
        if (have)
        {
            void **b = &h->bin[have >> 4];
            *(void **)h->cur = *b;
            *b = h->cur;
        }
        uint8_t *s = (uint8_t *)malloc(AL_SLAB);
        if (!s)
        {
            h->cur = NULL;
            h->end = NULL;
            return NULL;
        }
        h->cur = s;
        h->end = s + AL_SLAB;
        have = AL_SLAB;
    }
    size_t n = 4096 / sz;
    if (n > 32)
    {
        n = 32;
    }
    if (n > have / sz)
    {
        n = have / sz;
    }
    uint8_t *first = h->cur;
    h->cur += n * sz;
    void *head = NULL;
    for (size_t i = n - 1; i >= 1; i--)
    {
        uint8_t *b = first + i * sz;
        *(void **)b = head;
        head = b;
    }
    h->bin[c] = head;
    return first;
}

/* A list past its limit, with threads: all of it to the central lists. */
static __attribute__((noinline)) void al_spill(AlHeap *h, unsigned c)
{
    void *head = h->bin[c];
    h->bin[c] = NULL;
    h->cnt[c] = 0;
    plat_mutex_lock(&AL_LOCK);
    al_central_put(c, head);
    plat_mutex_unlock(&AL_LOCK);
}

/* A block of `size` bytes, 1..AL_MAX; NULL: no memory. */
static inline void *al_alloc(size_t size)
{
    if (UNLIKELY(al_system()))
    {
        return malloc(size);
    }
    unsigned c = (unsigned)((size + 15) >> 4);
    bool threads = al_threads();
    AlHeap *h = al_heap(threads);
    void *p = h->bin[c];
    if (LIKELY(p != NULL))
    {
        h->bin[c] = *(void **)p;
        return p;
    }
    return al_refill(h, c, threads);
}

/* The block of `size` bytes, 1..AL_MAX, at `p` is free. */
static inline void al_free(void *p, size_t size)
{
    if (UNLIKELY(al_system()))
    {
        free(p);
        return;
    }
    unsigned c = (unsigned)((size + 15) >> 4);
    bool threads = al_threads();
    AlHeap *h = al_heap(threads);
    *(void **)p = h->bin[c];
    h->bin[c] = p;
    if (threads && al_over(++h->cnt[c], c))
    {
        al_spill(h, c);
    }
}

/* `cbrt.h`'s thread path: the calling thread's list of class `c` past its
   limit. */
void cb_heap_spill(uint32_t c)
{
    al_spill(AL_MINE, (unsigned)c);
}

/* Whether nothing but threads keeps the generated C's in-line paths off:
   no trace, no over-aligned block, no sanitizer. */
CB_ALWAYS bool al_threads_only(void)
{
    return (__atomic_load_n(&cb_alloc_gate, __ATOMIC_RELAXED) & AL_GATE_SEEN) == AL_GATE_THREADS;
}

/* With `al_threads_only`: a block of `size` bytes, 1..AL_MAX, from the
   calling thread's own list at once; NULL when it has no heap yet or the
   list is empty (`al_alloc` then). */
CB_ALWAYS void *al_pop_mine(size_t size)
{
    AlHeap *h = AL_MINE;
    if (UNLIKELY(h == NULL))
    {
        return NULL;
    }
    unsigned c = (unsigned)((size + 15) >> 4);
    void *p = h->bin[c];
    if (LIKELY(p != NULL))
    {
        h->bin[c] = *(void **)p;
    }
    return p;
}

/* With `al_threads_only`: the block of `size` bytes, 1..AL_MAX, at `p` on
   the calling thread's own list; false when it has no heap yet. */
CB_ALWAYS bool al_push_mine(void *p, size_t size)
{
    AlHeap *h = AL_MINE;
    if (UNLIKELY(h == NULL))
    {
        return false;
    }
    unsigned c = (unsigned)((size + 15) >> 4);
    *(void **)p = h->bin[c];
    h->bin[c] = p;
    if (UNLIKELY(al_over(++h->cnt[c], c)))
    {
        al_spill(h, c);
    }
    return true;
}

/* Whether blocks of `a` and of `b` bytes are of one class (a block of one
   size serves as the other). */
static inline bool al_same(size_t a, size_t b)
{
    return !al_system() && a <= AL_MAX && b <= AL_MAX && ((a + 15) >> 4) == ((b + 15) >> 4);
}

/* A block of `size` bytes, > 0, at an alignment `malloc` gives. */
static inline void *block_alloc(size_t size)
{
    return size <= AL_MAX ? al_alloc(size) : malloc(size);
}

/* The same handed back, given its size. */
static inline void block_free(void *p, size_t size)
{
    if (size <= AL_MAX)
    {
        al_free(p, size);
    }
    else
    {
        free(p);
    }
}

/* `realloc` for such a block, from `old` to `size` bytes, both > 0: NULL
   and the old block untouched when there is no memory. */
static inline void *block_realloc(void *p, size_t old, size_t size)
{
    if (al_system() || (old > AL_MAX && size > AL_MAX))
    {
        return realloc(p, size);
    }
    if (al_same(old, size))
    {
        return p;
    }
    void *q = block_alloc(size);
    if (q)
    {
        memcpy(q, p, old < size ? old : size);
        block_free(p, old);
    }
    return q;
}
