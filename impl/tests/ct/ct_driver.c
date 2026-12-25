/* The C side of the constant-time harness (impl/tests/ct): marks bytes as
   secret for valgrind's memcheck, which then reports every conditional jump
   and every memory address that depends on them ("uninitialised value").
   Outside valgrind every function here does nothing. */
#include <stddef.h>
#include <stdint.h>
#include <valgrind/valgrind.h>
#include <valgrind/memcheck.h>

static int random_is_secret = 0;

/* Marks the n bytes at p as secret. */
void ct_secret(uint8_t *p, size_t n)
{
    (void)VALGRIND_MAKE_MEM_UNDEFINED(p, n);
}

/* Marks the n bytes at p as public again (an output, or a value the
   algorithm publishes). */
void ct_public(uint8_t *p, size_t n)
{
    (void)VALGRIND_MAKE_MEM_DEFINED(p, n);
}

/* 1 when the program runs under valgrind, else 0. */
int32_t ct_running(void)
{
    return RUNNING_ON_VALGRIND ? 1 : 0;
}

/* Writes a line "ct-phase N" to valgrind's log, so that the script can tell
   which part of a target a report belongs to. */
void ct_phase(int32_t n)
{
    VALGRIND_PRINTF("ct-phase %d\n", (int)n);
}

/* From now on (on != 0) every byte the runtime's secure random source gives
   is secret; with 0, public again. */
void ct_random_secret(int32_t on)
{
    random_is_secret = on;
}

/* Wraps the runtime's cb_os_random(buf, n) under valgrind: the bytes it
   wrote are marked secret while ct_random_secret is on. */
intptr_t I_WRAP_SONAME_FNNAME_ZU(NONE, cb_os_random)(uint8_t *buf, size_t n)
{
    OrigFn fn;
    intptr_t r;
    VALGRIND_GET_ORIG_FN(fn);
    CALL_FN_W_WW(r, fn, buf, n);
    if (random_is_secret)
    {
        (void)VALGRIND_MAKE_MEM_UNDEFINED(buf, n);
    }
    return r;
}
