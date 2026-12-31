PRELUDE = r"""/* Generado por Tenaxo """ + VERSION + r""" */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#ifndef __wasi__
#include <signal.h>
#include <sys/resource.h>
#endif
typedef __int128 kdec;
struct kobj;
typedef struct ktbuf ktbuf;
/* Text: bytes inmutables. b == NULL: texto estático del programa. b != NULL: p apunta dentro de b->data;
   el búfer tiene conteo de referencias y solo se le añaden bytes más allá de 'used' (nunca cambia lo ya escrito). */
typedef struct { const unsigned char *p; int64_t n; ktbuf *b; } ktext;
#define K_EMPTY ((ktext){ (const unsigned char *)"", 0, NULL })
#define KD_SCALE ((kdec)1000000000000LL)
#define KD_MAX ((kdec)(((unsigned __int128)1 << 127) - 1))
#ifndef TENAXO_MEM_LIMIT
#define TENAXO_MEM_LIMIT ((size_t)1 << 30)
#endif

/* ---------- memoria: objetos con conteo de referencias (los valores son inmutables: no hay ciclos) ----------
   Cada objeto del montón empieza por kobj. La liberación es iterativa (lista de muertos), sin recursión:
   una lista enlazada de 10 millones de nodos se libera sin agotar la pila. */
typedef struct kobj { int64_t rc; size_t bytes; void (*drop)(struct kobj *); struct kobj *next; } kobj;
/* (v0.5) par_map: un programa que lo usa se compila con K_THREADS y cada hilo tiene su propia contabilidad de memoria, su
   lista de objetos por liberar, su búfer de texto y su pila (K_TLS); sin par_map, K_TLS no es nada y el binario es el de siempre */
#ifdef K_THREADS
#define K_TLS _Thread_local
#else
#define K_TLS
#endif
#ifdef K_THREADS
/* (v0.7) con par_map, un solo contador para todos los hilos (atómico): el programa entero tiene el mismo límite que con map(),
   sin cuotas por hilo que fallen antes de tiempo, y un objeto reservado en un hilo puede soltarse en otro */
static size_t k_mem_used = 0;
#define K_MEM_USED __atomic_load_n(&k_mem_used, __ATOMIC_RELAXED)
static inline bool k_mem_take(size_t n, size_t slack) {    /* reserva n bytes si caben n + slack */
    size_t u = __atomic_load_n(&k_mem_used, __ATOMIC_RELAXED);
    do { if (n > TENAXO_MEM_LIMIT || slack > TENAXO_MEM_LIMIT - n || u > TENAXO_MEM_LIMIT - n - slack) return false; }
    while (!__atomic_compare_exchange_n(&k_mem_used, &u, u + n, true, __ATOMIC_RELAXED, __ATOMIC_RELAXED));
    return true;
}
#define k_mem_give(n) __atomic_fetch_sub(&k_mem_used, (size_t)(n), __ATOMIC_RELAXED)
#else
static K_TLS size_t k_mem_used = 0;     /* bytes vivos (estimación con K_OVERHEAD por objeto) */
#define K_MEM_USED k_mem_used
#endif
#ifdef K_THREADS
/* (v0.8) par_map puede devolver textos, listas o structs: un objeto creado en un hilo se suelta en otro, así que la cuenta de
   objetos vivos (la que comprueba --sanitize al terminar) es una sola y atómica */
static int64_t k_live = 0;
#define K_LIVE_INC() __atomic_fetch_add(&k_live, 1, __ATOMIC_RELAXED)
#define K_LIVE_DEC() __atomic_fetch_sub(&k_live, 1, __ATOMIC_RELAXED)
#else
static int64_t k_live = 0;        /* objetos vivos */
#define K_LIVE_INC() (k_live++)
#define K_LIVE_DEC() (k_live--)
#endif
#define K_OVERHEAD ((size_t)32)
#define KCLEAN(f) __attribute__((cleanup(f)))
/* #10: llamada de cola entre dos funciones con la misma firma C (fuera de todo cleanup). Con clang es obligatoria: sin
   ella, LLVM no la hace porque los locales con cleanup dan su dirección. gcc la hace solo con -O2 (su musttail falla
   con ASan): la decide su optimizador */
#if defined(__clang__) && defined(__has_attribute) && (!defined(__wasi__) || defined(__wasm_tail_call__))
#if __has_attribute(musttail)
#define K_MUSTTAIL __attribute__((musttail))
#endif
#endif
#ifndef K_MUSTTAIL
#define K_MUSTTAIL
#endif
#ifdef __wasi__
/* (v0.7, árbitro r2) Node/uvwasi da stdin, stdout y stderr NO bloqueantes cuando son tuberías: EAGAIN no es un error,
   hay que esperar un poco y reintentar (antes: salida cortada con código 74 y líneas largas leídas como K094) */
#include <errno.h>
#include <poll.h>
#include <time.h>
/* (r3) la espera no es activa: poll() (poll_oneoff de WASI) duerme hasta que el descriptor está listo; si la máquina no lo
   admite, se duerme con espera creciente de 1 a 64 ms */
static bool k_again_fd(int fd, short ev) {
    if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) return false;
    static int k_back = 1;
    struct pollfd p = { .fd = fd, .events = ev, .revents = 0 };
    if (poll(&p, 1, -1) >= 0) { k_back = 1; return true; }
    struct timespec ts = { 0, (long)k_back * 1000000L }; nanosleep(&ts, NULL);
    if (k_back < 64) k_back *= 2;
    return true;
}
#define K_AGAIN(w) ((w) < 0 && k_again_fd(1, POLLOUT))
#define K_AGAIN_FD(w, fd) ((w) < 0 && k_again_fd(fd, POLLOUT))
#else
#define K_AGAIN(w) 0
#define K_AGAIN_FD(w, fd) 0
#endif
static void k_write_all(int fd, const char *s, size_t n) { while (n) { ssize_t w = write(fd, s, n); if (w <= 0) return; s += w; n -= (size_t)w; } }
/* ---------- salida estándar: búfer propio (v0.3 H5/H6, arreglo m1) ----------
   print escribe en k_obuf (estático, nunca se libera ni se mueve) y se vacía con write(). k_obuf_n solo crece
   DESPUÉS de copiar los bytes, y k_obuf_off avanza tras cada write(): en cualquier instante, k_obuf[k_obuf_off ..
   k_obuf_n) son bytes de print ya terminados y aún no escritos. Por eso el manejador de SIGSEGV (desbordamiento
   de pila) puede vaciarlos con write(), que es seguro dentro de una señal, sin tocar stdio. */
static unsigned char k_obuf[1 << 16];
static volatile size_t k_obuf_n = 0, k_obuf_off = 0;
static bool k_tty = false;      /* stdout es una terminal: se vacía tras cada print (salida interactiva) */
static int k_flush_raw(void) {
    while (k_obuf_off < k_obuf_n) {
        ssize_t w = write(1, k_obuf + k_obuf_off, k_obuf_n - k_obuf_off);
        if (K_AGAIN(w)) continue;
        if (w <= 0) return -1;
        k_obuf_off += (size_t)w;
    }
    k_obuf_n = 0; k_obuf_off = 0;
    return 0;
}
/* solo desde un manejador de señal: escribe lo pendiente sin modificar el estado */
static void k_flush_signal(void) {
    size_t off = k_obuf_off, n = k_obuf_n;
    while (off < n) { ssize_t w = write(1, k_obuf + off, n - off); if (w <= 0) return; off += (size_t)w; }
}
#ifdef K_MODFILES
static const char *const k_modfiles[] = { K_MODFILES };
#endif
__attribute__((noreturn)) static void k_panic(int line, const char *m) {
#ifdef K_THREADS
    static int k_pan_once = 0;
    if (__atomic_exchange_n(&k_pan_once, 1, __ATOMIC_SEQ_CST)) { for (;;) pause(); }   /* otro hilo ya está informando */
#endif
    if (k_flush_raw() != 0) { k_write_all(2, "tenaxo: error al escribir la salida\n", sizeof "tenaxo: error al escribir la salida\n" - 1); }
    char b[512];
#ifdef K_MODFILES
    int n = (line >> 24) > 0 ? snprintf(b, sizeof b, "tenaxo: error en %s, línea %d: %s\n", k_modfiles[line >> 24], line & 0xFFFFFF, m)
          : line > 0 ? snprintf(b, sizeof b, "tenaxo: error en línea %d: %s\n", line, m) : snprintf(b, sizeof b, "tenaxo: error: %s\n", m);
#else
    int n = line > 0 ? snprintf(b, sizeof b, "tenaxo: error en línea %d: %s\n", line, m) : snprintf(b, sizeof b, "tenaxo: error: %s\n", m);
#endif
    k_write_all(2, b, n > 0 ? (size_t)n : 0);
    _exit(70);
}
__attribute__((noreturn)) static void k_panic_index(int line, int64_t i, int64_t n, bool is_set) {
    /* la pista de push() solo tiene sentido en set(xs, len(xs), v); al leer xs[n] no */
    if (is_set && i == n) { char b[160]; snprintf(b, sizeof b, "índice %lld fuera de la lista (tamaño %lld); set() no añade al final, usa push()", (long long)i, (long long)n); k_panic(line, b); }
    char b[160]; snprintf(b, sizeof b, "índice %lld fuera de la lista (tamaño %lld)", (long long)i, (long long)n); k_panic(line, b);
}
/* reserva head + elem*n bytes con cabecera kobj (rc = 1), contando su coste contra el límite */
static void *k_alloc_obj(size_t head, size_t elem, int64_t n, void (*drop)(kobj *)) {
    size_t body, total, real;
    if (n < 0 || __builtin_mul_overflow(elem, (size_t)n, &body) || __builtin_add_overflow(head, body, &total)
#ifdef K_THREADS
        || __builtin_add_overflow(total, K_OVERHEAD, &real) || !k_mem_take(real, 0))
        k_panic(0, "memoria agotada (límite de Tenaxo)");
    kobj *o = malloc(total);
    if (!o) k_panic(0, "memoria agotada");
    K_LIVE_INC();
#else
        || __builtin_add_overflow(total, K_OVERHEAD, &real) || real > TENAXO_MEM_LIMIT - k_mem_used)
        k_panic(0, "memoria agotada (límite de Tenaxo)");
    kobj *o = malloc(total);
    if (!o) k_panic(0, "memoria agotada");
    k_mem_used += real; k_live++;
#endif
    o->rc = 1; o->bytes = real; o->drop = drop; o->next = NULL;
    return o;
}
static uint64_t k_seed0 = 0x243f6a8885a308d3ULL, k_seed1 = 0x13198a2e03707344ULL;
static inline uint64_t k_rotl(uint64_t x, int b) { return (x << b) | (x >> (64 - b)); }
static uint64_t k_mix64(uint64_t z) {
    z += 0x9e3779b97f4a7c15ULL; z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL; z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL; return z ^ (z >> 31);
}
static K_TLS kobj *k_dead = NULL;
static K_TLS bool k_draining = false;
/* (v0.7) con par_map, las lambdas pueden capturar listas, textos y mapas (de solo lectura) que varios hilos retienen y
   sueltan a la vez: el contador es atómico. K_RC lee el contador (dueño único = 1); K_USED lee lo usado de un búfer que
   otro hilo puede ampliar; k_claim reserva el hueco tras `used` (push/concatenación que comparten el prefijo).
   Sin K_THREADS todo es la operación normal y el binario no cambia. */
#ifdef K_THREADS
static inline void k_inc(kobj *o) { __atomic_fetch_add(&o->rc, 1, __ATOMIC_RELAXED); }
#define K_RC(o) __atomic_load_n(&(o)->rc, __ATOMIC_ACQUIRE)
#define K_USED(b) __atomic_load_n(&(b)->used, __ATOMIC_ACQUIRE)
static inline bool k_claim(int64_t *u, int64_t from, int64_t to) {
    return __atomic_compare_exchange_n(u, &from, to, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE);
}
#else
static inline void k_inc(kobj *o) { o->rc++; }
#define K_RC(o) ((o)->rc)
#define K_USED(b) ((b)->used)
#endif
static void k_dec(kobj *o) {
#ifdef K_THREADS
    if (__atomic_sub_fetch(&o->rc, 1, __ATOMIC_ACQ_REL) > 0) return;
#else
    if (--o->rc > 0) return;
#endif
    o->next = k_dead; k_dead = o;
    if (k_draining) return;
    k_draining = true;
    while (k_dead) {
        kobj *x = k_dead; k_dead = x->next;
        if (x->drop) x->drop(x);          /* suelta sus hijos: los que llegan a 0 entran en k_dead */
#ifdef K_THREADS
        k_mem_give(x->bytes); K_LIVE_DEC();
#else
        k_mem_used -= x->bytes; k_live--;
#endif
        free(x);
    }
    k_draining = false;
}

/* ---------- señales y arranque ---------- */
static void k_out_free(void);
static K_TLS char *k_stack_top;
static K_TLS size_t k_stack_size;
#ifndef __wasi__
static void k_segv(int sig, siginfo_t *si, void *ctx) {
    (void)sig; (void)ctx;
    char *a = (char *)si->si_addr;
    if (a <= k_stack_top + 65536 && a >= k_stack_top - k_stack_size - ((size_t)1 << 20)) {
        static const char m[] = "tenaxo: error: desbordamiento de pila (recursión demasiado profunda)\n";
        k_flush_signal();
        k_write_all(2, m, sizeof m - 1); _exit(70);
    }
    static const char m2[] = "tenaxo: error: fallo de memoria inesperado (bug de Tenaxo, por favor repórtalo)\n";
    k_write_all(2, m2, sizeof m2 - 1); _exit(71);
}
#endif
/* (v0.4) clang no define __SANITIZE_ADDRESS__ con -fsanitize=address: lo dice con __has_feature */
#if !defined(__SANITIZE_ADDRESS__) && defined(__has_feature)
#if __has_feature(address_sanitizer)
#define __SANITIZE_ADDRESS__ 1
#endif
#endif
#ifdef __SANITIZE_ADDRESS__
/* m3 (arreglo 4): con --sanitize la pila desbordada la detecta ASan (informe «stack-overflow»); se termina con
   el mismo mensaje y código 70 que el binario normal. Cualquier otro error de ASan sigue saliendo con código 1. */
#include <sanitizer/asan_interface.h>
static void k_asan_death(void) {
    const char *d = __asan_get_report_description();
    if (d && strcmp(d, "stack-overflow") == 0) {
        static const char m[] = "tenaxo: error: desbordamiento de pila (recursión demasiado profunda)\n";
        k_flush_signal();
        k_write_all(2, m, sizeof m - 1); _exit(70);
    }
}
#endif
static void k_init(void) {
    char here; k_stack_top = &here;
#ifdef __SANITIZE_ADDRESS__
    __asan_set_death_callback(k_asan_death);
#endif
    k_seed0 = k_mix64((uint64_t)(uintptr_t)&here ^ ((uint64_t)(uintptr_t)&k_init << 13));
    k_seed1 = k_mix64(k_seed0 ^ (uint64_t)(uintptr_t)&k_seed0);
#ifdef __wasi__
    /* v0.4 (--wasm): sin señales ni límites del sistema. La pila va al principio de la memoria (--stack-first): un
       desbordamiento sale de la memoria y la máquina WebAssembly lo detiene (trap), nunca pisa datos. */
    k_stack_size = 0;
    atexit(k_out_free);
    k_tty = isatty(1) != 0;
#else
    struct rlimit rl;
    const size_t cap = (size_t)256 << 20;     /* la pila nunca puede crecer sin límite */
    if (getrlimit(RLIMIT_STACK, &rl) != 0) { rl.rlim_cur = 8 << 20; rl.rlim_max = RLIM_INFINITY; }
    if (rl.rlim_cur == RLIM_INFINITY || rl.rlim_cur > cap) { rl.rlim_cur = cap; setrlimit(RLIMIT_STACK, &rl); }
    k_stack_size = (size_t)rl.rlim_cur;
    atexit(k_out_free);
    k_tty = isatty(1) != 0;
    signal(SIGPIPE, SIG_IGN);                  /* escribir en una tubería cerrada -> error 74, no muerte silenciosa */
    signal(SIGXFSZ, SIG_IGN);                  /* ulimit -f: write() devuelve EFBIG (Err K092 «archivo demasiado grande»), no muerte por señal */
#ifndef TENAXO_NO_SIGNALS
    static char alt[1 << 16]; stack_t ss = { .ss_sp = alt, .ss_size = sizeof alt, .ss_flags = 0 };
    sigaltstack(&ss, NULL);
    struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_sigaction = k_segv; sa.sa_flags = SA_ONSTACK | SA_SIGINFO;
    sigaction(SIGSEGV, &sa, NULL); sigaction(SIGBUS, &sa, NULL);
    /* red de seguridad del sistema: el proceso no puede reservar mucho más que el límite de Tenaxo */
    struct rlimit dl = { TENAXO_MEM_LIMIT + ((size_t)256 << 20), TENAXO_MEM_LIMIT + ((size_t)256 << 20) };
    setrlimit(RLIMIT_DATA, &dl);
#endif
#endif
}

/* ---------- salida ---------- */
static void k_flush_out(void) {
    if (k_flush_raw() != 0) { k_write_all(2, "tenaxo: error al escribir la salida\n", sizeof "tenaxo: error al escribir la salida\n" - 1); _exit(74); }
}
/* copia por trozos a k_obuf: nunca se escribe directamente desde un búfer que el manejador no conoce */
static void k_write_out(const unsigned char *p, int64_t n) {
    while (n > 0) {
        size_t room = sizeof k_obuf - k_obuf_n;
        if (room == 0) { k_flush_out(); continue; }
        size_t c = (size_t)n < room ? (size_t)n : room;
        memcpy(k_obuf + k_obuf_n, p, c);
        k_obuf_n += c;                 /* después de copiar: el manejador nunca ve bytes a medias */
        p += c; n -= (int64_t)c;
    }
    if (k_tty) k_flush_out();
}
static int k_finish(void) {
    k_flush_out();
#ifdef TENAXO_CHECK_LEAKS
    if (k_live != 0) { char b[96]; int n = snprintf(b, sizeof b, "tenaxo: fuga interna: %lld objetos vivos al terminar\n", (long long)k_live); k_write_all(2, b, n > 0 ? (size_t)n : 0); _exit(71); }
#endif
    return 0;
}

/* main(...) -> Int: código de salida. 0..63 (el resto lo usa el propio Tenaxo: 70 error de ejecución, 71 bug, 74 error de
   escritura, 75 señal de `tenaxo run`); fuera de rango es un error de ejecución (K088, código 70), no un código truncado. */
static int k_finish_code(int64_t rc) {
    if (rc < 0 || rc > 63) {
        char b[128]; snprintf(b, sizeof b, "K088: main devolvió %lld: el código de salida debe estar entre 0 y 63", (long long)rc);
        k_panic(0, b);
    }
    k_finish();
    return (int)rc;
}

/* ---------- texto ---------- */
/* longitud no negativa para memcpy/memcmp: gcc ve un rango [0, INT64_MAX] y no puede alegar tamaños «negativos»
   (-Werror=stringop-overread/overflow) al integrar los helpers en el código generado (B1 del árbitro v0.3 H5/H6) */
static inline size_t k_sz(int64_t n) { return n > 0 ? (size_t)n : 0; }
struct ktbuf { kobj h; int64_t used, cap; unsigned char data[]; };
static inline ktext k_ret_Text(ktext t) { if (t.b) k_inc(&t.b->h); return t; }
static inline void k_rel_Text(ktext t) { if (t.b) k_dec(&t.b->h); }
static inline void k_relp_Text(const ktext *t) { k_rel_Text(*t); }
static ktbuf *k_new_tbuf(int64_t cap) {
    ktbuf *nb = k_alloc_obj(sizeof(ktbuf), 1, cap, NULL);
    nb->cap = cap; nb->used = 0; return nb;
}
static ktext k_static(const unsigned char *p, int64_t n) { return (ktext){ p, n, NULL }; }
static ktext k_copy(const unsigned char *s, int64_t n) {
    if (n == 0) return K_EMPTY;
    ktbuf *nb = k_new_tbuf(n); memcpy(nb->data, s, k_sz(n)); nb->used = n; return (ktext){ nb->data, n, nb };
}
/* a + b: si a es dueño de un búfer cuyo final es justo a.n y cabe b, se añade en el sitio (a no cambia: sus n bytes
   siguen iguales). Si no, búfer nuevo con crecimiento geométrico: concatenar en un bucle cuesta O(n) total. */
static ktext kt_cat(ktext a, ktext b, int line) {
    int64_t n;
    if (__builtin_add_overflow(a.n, b.n, &n)) k_panic(line, "texto demasiado grande");
    if (b.n == 0) return k_ret_Text(a);
    if (a.n == 0) return k_ret_Text(b);
#ifdef K_THREADS
    if (a.b && a.p == a.b->data && n <= a.b->cap && k_claim(&a.b->used, a.n, n)) {
        memcpy(a.b->data + k_sz(a.n), b.p, k_sz(b.n)); k_inc(&a.b->h); return (ktext){ a.b->data, n, a.b };
    }
#else
    if (a.b && a.p == a.b->data && a.b->used == a.n && n <= a.b->cap) {
        memcpy(a.b->data + k_sz(a.n), b.p, k_sz(b.n)); a.b->used = n; k_inc(&a.b->h); return (ktext){ a.b->data, n, a.b };
    }
#endif
    int64_t cap = n < 32 ? 32 : n;
    if (a.b && cap <= INT64_MAX / 2) cap *= 2;     /* solo crece geométricamente si ya se estaba concatenando */
    ktbuf *nb = k_new_tbuf(cap);
    nb->used = n;
    if (a.n > 0) memcpy(nb->data, a.p, k_sz(a.n));
    memcpy(nb->data + k_sz(a.n), b.p, k_sz(b.n));
    return (ktext){ nb->data, n, nb };
}
/* Comparaciones de Int/Dec/Bool como funciones: el C generado nunca contiene `a == a` literal
   (gcc lo rechazaría con -Werror=tautological-compare). Con -O2 se integran: mismo código máquina. */
#define K_CMP(T, s) \
    static inline bool k_eq_##s(T a, T b) { return a == b; } static inline bool k_ne_##s(T a, T b) { return a != b; } \
    static inline bool k_lt_##s(T a, T b) { return a < b; } static inline bool k_le_##s(T a, T b) { return a <= b; } \
    static inline bool k_gt_##s(T a, T b) { return a > b; } static inline bool k_ge_##s(T a, T b) { return a >= b; }
K_CMP(int64_t, i)
K_CMP(kdec, d)
K_CMP(bool, b)
static bool kt_eq(ktext a, ktext b) { return a.n == b.n && (a.n <= 0 || memcmp(a.p, b.p, k_sz(a.n)) == 0); }
/* orden de bytes (sort de Text y < <= > >=): para UTF-8 válido coincide con el orden de los puntos de código */
static int kt_cmp(ktext a, ktext b) {
    int64_t n = a.n < b.n ? a.n : b.n;
    int c = n > 0 ? memcmp(a.p, b.p, k_sz(n)) : 0;
    if (c) return c < 0 ? -1 : 1;
    return a.n < b.n ? -1 : (a.n > b.n ? 1 : 0);
}
static bool k_text_less(ktext a, ktext b) { return kt_cmp(a, b) < 0; }
/* s[a..b]: copia los bytes [a, b). Los índices son posiciones en bytes y deben caer en el límite de un carácter
   UTF-8: un byte de continuación (10xxxxxx) en a o en b corta un carácter (K082). Para un texto UTF-8 válido el
   resultado es siempre UTF-8 válido. Un Text que venga de la entrada con bytes no válidos se trata igual. */
/* (kt_slice usa ktbuf: se define en la sección de texto, antes de este punto) */
static ktext kt_slice(ktext t, int64_t a, int64_t b, int line) {
    if (a < 0 || b < a || b > t.n) {
        char m[200]; snprintf(m, sizeof m, "K083: rango [%lld..%lld] fuera del texto (tamaño %lld bytes)", (long long)a, (long long)b, (long long)t.n);
        k_panic(line, m);
    }
    for (int w = 0; w < 2; w++) {
        int64_t ix = w ? b : a;
        if ((uint64_t)ix < (uint64_t)t.n && (t.p[k_sz(ix)] & 0xC0) == 0x80) {
            char m[200]; snprintf(m, sizeof m, "K082: el índice %lld corta un carácter UTF-8 por la mitad", (long long)ix);
            k_panic(line, m);
        }
    }
    if (a == 0 && b == t.n) return k_ret_Text(t);
    if (b == a) return K_EMPTY;
    /* sin copiar si el recorte es texto estático o cubre al menos la mitad de lo usado del búfer (así `s = s[1..len(s)]`
       en un bucle es O(1) por vuelta y un recorte nunca retiene más del doble de sus bytes); si no, copia */
    if (!t.b) return (ktext){ t.p + k_sz(a), b - a, NULL };
    if ((b - a) * 2 >= K_USED(t.b)) { k_inc(&t.b->h); return (ktext){ t.p + k_sz(a), b - a, t.b }; }
    return k_copy(t.p + k_sz(a), b - a);
}
/* UTF-8 estricto (RFC 3629: sin formas largas, sin sustitutos D800–DFFF, máximo U+10FFFF). k_u8_len: longitud
   (1..4) del carácter válido que empieza en p con n bytes disponibles, o 0 si no empieza ahí un carácter válido. */
static int k_u8_len(const unsigned char *p, int64_t n) {
    if (n <= 0) return 0;
    unsigned c = p[0];
    if (c < 0x80) return 1;
    if (c >= 0xC2 && c <= 0xDF) return (n >= 2 && (p[1] & 0xC0) == 0x80) ? 2 : 0;
    if (c >= 0xE0 && c <= 0xEF) {
        if (n < 3 || (p[1] & 0xC0) != 0x80 || (p[2] & 0xC0) != 0x80) return 0;
        if (c == 0xE0 && p[1] < 0xA0) return 0;
        if (c == 0xED && p[1] > 0x9F) return 0;
        return 3;
    }
    if (c >= 0xF0 && c <= 0xF4) {
        if (n < 4 || (p[1] & 0xC0) != 0x80 || (p[2] & 0xC0) != 0x80 || (p[3] & 0xC0) != 0x80) return 0;
        if (c == 0xF0 && p[1] < 0x90) return 0;
        if (c == 0xF4 && p[1] > 0x8F) return 0;
        return 4;
    }
    return 0;
}
static bool k_utf8_valid(const unsigned char *p, int64_t n) {
    int64_t i = 0;
    while (i < n) {
        if (p[k_sz(i)] < 0x80) { i++; continue; }
        int l = k_u8_len(p + k_sz(i), n - i);
        if (!l) return false;
        i += l;
    }
    return true;
}
/* hash de claves de Map: SipHash-1-3 (Text) y splitmix64 (Int) con semilla secreta por proceso, tomada de
   direcciones de memoria aleatorizadas (ASLR): sin llamadas al sistema ni fuentes de aleatoriedad importadas. */
#define K_SIPROUND do { v0 += v1; v1 = k_rotl(v1, 13); v1 ^= v0; v0 = k_rotl(v0, 32); v2 += v3; v3 = k_rotl(v3, 16); v3 ^= v2; \
    v0 += v3; v3 = k_rotl(v3, 21); v3 ^= v0; v2 += v1; v1 = k_rotl(v1, 17); v1 ^= v2; v2 = k_rotl(v2, 32); } while (0)
static uint64_t k_hash_Text(ktext t) {
    uint64_t v0 = k_seed0 ^ 0x736f6d6570736575ULL, v1 = k_seed1 ^ 0x646f72616e646f6dULL;
    uint64_t v2 = k_seed0 ^ 0x6c7967656e657261ULL, v3 = k_seed1 ^ 0x7465646279746573ULL;
    uint64_t b = ((uint64_t)t.n) << 56; int64_t i = 0;
    for (; i + 8 <= t.n; i += 8) { uint64_t m; memcpy(&m, t.p + k_sz(i), 8); v3 ^= m; K_SIPROUND; v0 ^= m; }
    uint64_t last = 0;
    for (int j = 0; i + j < t.n; j++) last |= (uint64_t)t.p[k_sz(i + j)] << (8 * j);
    b |= last; v3 ^= b; K_SIPROUND; v0 ^= b; v2 ^= 0xff; K_SIPROUND; K_SIPROUND; K_SIPROUND;
    return v0 ^ v1 ^ v2 ^ v3;
}
static uint64_t k_hash_Int(int64_t x) { return k_mix64((uint64_t)x ^ k_seed0); }

/* kbuf: búfer de construcción con crecimiento geométrico (formatear cuesta O(n)) */
/* heap = 1: búfer de malloc contado contra el límite (salida de print, text()); heap = 2: fijo en la pila */
typedef struct { unsigned char *p; int64_t n, cap; int heap; } kbuf;
static void kb_put(kbuf *b, const unsigned char *s, int64_t n) {
    if (n <= 0) return;
    int64_t need;
    if (__builtin_add_overflow(b->n, n, &need)) k_panic(0, "texto demasiado grande");
    if (need > b->cap) {
        if (b->heap != 1) k_panic(0, "error interno de formato");
        int64_t cap = b->cap < 64 ? 64 : b->cap;
        while (cap < need) { if (cap > INT64_MAX / 2) { cap = need; break; } cap *= 2; }
        {
#ifdef K_THREADS
            if ((size_t)cap > TENAXO_MEM_LIMIT || !k_mem_take((size_t)cap - (size_t)b->cap, K_OVERHEAD)) k_panic(0, "memoria agotada (límite de Tenaxo)");
            unsigned char *q = realloc(b->p, (size_t)cap);
            if (!q) k_panic(0, "memoria agotada");
#else
            size_t used = k_mem_used + K_OVERHEAD;
            if ((size_t)cap > TENAXO_MEM_LIMIT || used > TENAXO_MEM_LIMIT - (size_t)cap + (size_t)b->cap) k_panic(0, "memoria agotada (límite de Tenaxo)");
            unsigned char *q = realloc(b->p, (size_t)cap);
            if (!q) k_panic(0, "memoria agotada");
            k_mem_used = k_mem_used - (size_t)b->cap + (size_t)cap;
#endif
            b->p = q;
        }
        b->cap = cap;
    }
    memcpy(b->p + k_sz(b->n), s, k_sz(n)); b->n = need;
}
static K_TLS kbuf k_out = { NULL, 0, 0, 1 };
static void k_out_free(void) { free(k_out.p); k_out.p = NULL; }
static void kb_lit(kbuf *b, const char *s) { kb_put(b, (const unsigned char *)s, (int64_t)strlen(s)); }
static void kb_text(kbuf *b, ktext t) { kb_put(b, t.p, t.n); }
#ifdef K_THREADS
static void kb_free(kbuf *b) { if (b->heap == 1 && b->p) { free(b->p); k_mem_give(b->cap); b->p = NULL; b->cap = b->n = 0; } }
#else
static void kb_free(kbuf *b) { if (b->heap == 1 && b->p) { free(b->p); k_mem_used -= (size_t)b->cap; b->p = NULL; b->cap = b->n = 0; } }
#endif
static void kb_quote(kbuf *b, ktext t) {
    kb_lit(b, "\"");
    int64_t run = 0;
    for (int64_t i = 0; i < t.n; i++) {
        unsigned char c = t.p[k_sz(i)];
        if (c >= 32 && c != 127 && c != '"' && c != '\\') continue;
        kb_put(b, t.p + k_sz(run), i - run); run = i + 1;
        char e[8];
        if (c == '"' || c == '\\') { e[0] = '\\'; e[1] = (char)c; e[2] = 0; }
        else if (c == '\n') strcpy(e, "\\n"); else if (c == '\t') strcpy(e, "\\t");
        else snprintf(e, sizeof e, "\\x%02x", c);
        kb_lit(b, e);
    }
    kb_put(b, t.p + k_sz(run), t.n - run);
    kb_lit(b, "\"");
}

/* ---------- Int ---------- */
static int64_t k_add(int64_t a, int64_t b, int l) { int64_t r; if (__builtin_add_overflow(a, b, &r)) k_panic(l, "desbordamiento en + (Int)"); return r; }
static int64_t k_sub(int64_t a, int64_t b, int l) { int64_t r; if (__builtin_sub_overflow(a, b, &r)) k_panic(l, "desbordamiento en - (Int)"); return r; }
static int64_t k_mul(int64_t a, int64_t b, int l) { int64_t r; if (__builtin_mul_overflow(a, b, &r)) k_panic(l, "desbordamiento en * (Int)"); return r; }
static int64_t k_div(int64_t a, int64_t b, int l) { if (b == 0) k_panic(l, "división por cero"); if (a == INT64_MIN && b == -1) k_panic(l, "desbordamiento en / (Int)"); return a / b; }
static int64_t k_mod(int64_t a, int64_t b, int l) { if (b == 0) k_panic(l, "módulo por cero"); if (b == -1) return 0; return a % b; }
static int64_t k_neg(int64_t a, int l) { if (a == INT64_MIN) k_panic(l, "desbordamiento en - (Int)"); return -a; }

/* ---------- Dec: rango simétrico [-KD_MAX, KD_MAX]; el valor -2^127 nunca existe ---------- */
static kdec kd_chk(kdec r, int l, const char *m) { if (r < -KD_MAX) k_panic(l, m); return r; }
static kdec kd_add(kdec a, kdec b, int l) { kdec r; if (__builtin_add_overflow(a, b, &r)) k_panic(l, "desbordamiento en + (Dec)"); return kd_chk(r, l, "desbordamiento en + (Dec)"); }
static kdec kd_sub(kdec a, kdec b, int l) { kdec r; if (__builtin_sub_overflow(a, b, &r)) k_panic(l, "desbordamiento en - (Dec)"); return kd_chk(r, l, "desbordamiento en - (Dec)"); }
static kdec kd_neg(kdec a, int l) { (void)l; return -a; }
typedef unsigned __int128 kud;
static kud kd_abs(kdec a) { return a < 0 ? (kud)0 - (kud)a : (kud)a; }
static kdec kd_signed(kud m, bool neg, int l, const char *msg) { if (m > (kud)KD_MAX) k_panic(l, msg); return neg ? -(kdec)m : (kdec)m; }
/* |a|*|b|/ESCALA truncado, sin desbordar intermedios: |a| = ai*E + af */
static kdec kd_mul(kdec a, kdec b, int l) {
    const char *msg = "desbordamiento en * (Dec)";
    kud ua = kd_abs(a), ub = kd_abs(b), E = (kud)KD_SCALE, ai = ua / E, af = ua % E, bi = ub / E, bf = ub % E, x, y, r;
    if (__builtin_mul_overflow(ai, ub, &x)) k_panic(l, msg);
    y = af * bi;                     /* af < 10^12 y bi < 2^128/10^12: cabe */
    if (bi && y / bi != af) k_panic(l, msg);
    kud z = (af * bf) / E;           /* < 10^24 */
    if (__builtin_add_overflow(x, y, &r) || __builtin_add_overflow(r, z, &r)) k_panic(l, msg);
    return kd_signed(r, (a < 0) != (b < 0), l, msg);
}
/* |a|/|b| con 12 decimales truncados; los dígitos se obtienen con sumas (nunca multiplica el resto) */
static kdec kd_div(kdec a, kdec b, int l) {
    const char *msg = "desbordamiento en / (Dec)";
    if (b == 0) k_panic(l, "división por cero");
    kud ua = kd_abs(a), ub = kd_abs(b), q = ua / ub, rem = ua % ub, x, f = 0;
    if (__builtin_mul_overflow(q, (kud)KD_SCALE, &x)) k_panic(l, msg);
    for (int i = 0; i < 12; i++) {
        kud acc = 0; int d = 0;
        for (int k = 0; k < 10; k++) { acc += rem; if (acc >= ub) { acc -= ub; d++; } }  /* acc,rem < ub <= 2^127: no desborda */
        rem = acc; f = f * 10 + (kud)d;
    }
    kud r; if (__builtin_add_overflow(x, f, &r)) k_panic(l, msg);
    return kd_signed(r, (a < 0) != (b < 0), l, msg);
}
static int64_t kd_to_int(kdec a, int l) { kdec q = a / KD_SCALE; if (q > INT64_MAX || q < INT64_MIN) k_panic(l, "Dec demasiado grande para Int"); return (int64_t)q; }
/* redondeo bancario (mitad al par) a 'p' decimales */
static kdec kd_round(kdec a, int64_t p, int l) {
    if (p < 0 || p > 12) k_panic(l, "round(): los decimales deben estar entre 0 y 12");
    if (p == 12) return a;
    kud unit = 1; for (int64_t i = 0; i < 12 - p; i++) unit *= 10;
    kud m = kd_abs(a), q = m / unit, r = m % unit, half = unit / 2;
    if (r > half || (r == half && (q & 1))) q += 1;
    kud out; if (__builtin_mul_overflow(q, unit, &out)) k_panic(l, "desbordamiento en round()");
    return kd_signed(out, a < 0, l, "desbordamiento en round()");
}

/* ---------- formato ---------- */
static void k_fmt_Int(kbuf *b, int64_t v) { char s[32]; int n = snprintf(s, sizeof s, "%lld", (long long)v); kb_put(b, (unsigned char *)s, n); }
static void k_fmt_Bool(kbuf *b, bool v) { kb_lit(b, v ? "true" : "false"); }
static void k_fmt_Text(kbuf *b, ktext v) { kb_text(b, v); }
static void k_fmt_Dec(kbuf *b, kdec v) {
    char s[64]; int n = 0; kud u = kd_abs(v), ip = u / 1000000000000ULL, fp = u % 1000000000000ULL; char f[13];
    for (int i = 11; i >= 0; i--) { f[i] = (char)('0' + (int)(fp % 10)); fp /= 10; }
    f[12] = 0;
    int e = 11;
    while (e > 0 && f[e] == '0') { e--; }      /* recorta ceros finales */
    f[e + 1] = 0;
    if (e == 0) { f[1] = 0; f[0] = *f ? f[0] : '0'; } /* nunca vacío tras el punto */
    char ib[48]; int in = 0;
    do { ib[in++] = (char)('0' + (int)(ip % 10)); ip /= 10; } while (ip);
    if (v < 0) { s[n++] = '-'; }
    while (in) { s[n++] = ib[--in]; }
    s[n++] = '.';
    for (int i = 0; f[i]; i++) { s[n++] = f[i]; }
    kb_put(b, (unsigned char *)s, n);
}
static ktext k_text_Int(int64_t v) { char s[32]; int n = snprintf(s, sizeof s, "%lld", (long long)v); return k_copy((unsigned char *)s, n); }
static ktext k_text_Dec(kdec v) { unsigned char s[64]; kbuf b = { s, 0, sizeof s, 2 }; k_fmt_Dec(&b, v); return k_copy(s, b.n); }
static ktext k_text_Bool(bool v) { return v ? k_static((const unsigned char *)"true", 4) : k_static((const unsigned char *)"false", 5); }
/* text(xs) para List/Maybe/Result/struct: formatea con k_fmtv_T y copia a Text */
#define K_TENAXO_TEXTVAL(FMT, VAL) ({ kbuf _b = { NULL, 0, 0, 1 }; FMT(&_b, VAL); ktext _r = k_copy(_b.p, _b.n); kb_free(&_b); _r; })
"""


PRELUDE_TEST = r"""
/* (H8) fallo de un assert dentro de un `test fn`: una línea TENAXO-TEST en stderr (la lee `tenaxo test`) y el código 72 */
__attribute__((noreturn)) static void k_test_fail(int line, const char *what, const unsigned char *p, int64_t n) {
    if (k_flush_raw() != 0) { _exit(74); }
    char b[1024];
    int m = snprintf(b, sizeof b, "\001TENAXO-TEST\t%d\t%.600s\t", line, what);     /* what: ≤ 101 caracteres (≤ 404 bytes) + «assert_eq(…)» */
    if (m < 0) m = 0;
    if ((size_t)m > sizeof b - 330) m = (int)(sizeof b - 330);
    int64_t top = n < 300 ? n : 300;
    if (p && top < n) while (top > 0 && (p[top] & 0xC0) == 0x80) top--;     /* sin partir un carácter UTF-8 */
    for (int64_t i = 0; p && i < top; i++) { unsigned char c = p[i]; b[m++] = (c < 32 || c == 127) ? ' ' : (char)c; }
    b[m++] = '\n';
    k_write_all(2, b, (size_t)m);
    _exit(72);
}
"""

# (v0.6) Tests por propiedades: `tenaxo test` pasa los valores de cada caso en TENAXO_PROP_ARGS, campos separados por \t:
# Int y Dec en decimal, Bool 0/1, Text en hexadecimal, listas con los elementos separados por comas. Solo en binarios de tests.
PRELUDE_PROP = r"""
static const char *kp_s = "";
static void kp_init(void) { const char *e = getenv("TENAXO_PROP_ARGS"); kp_s = e ? e : ""; }
__attribute__((noreturn)) static void kp_bad(void) { k_panic(0, "tenaxo test: argumentos de propiedad mal formados"); }
static void kp_next_field(void) { if (*kp_s == '\t') kp_s++; }
static int64_t kp_int_at(const char **pp) {
    const char *p = *pp; int neg = 0; unsigned long long v = 0; int any = 0;
    if (*p == '-') { neg = 1; p++; }
    while (*p >= '0' && *p <= '9') { unsigned d = (unsigned)(*p - '0'); if (v > (0xFFFFFFFFFFFFFFFFULL - d) / 10) kp_bad(); v = v * 10 + d; p++; any = 1; }
    if (!any || v > (unsigned long long)INT64_MAX + (unsigned long long)neg) kp_bad();
    *pp = p;
    return neg ? (int64_t)(0 - v) : (int64_t)v;
}
static int64_t kp_int(void) { int64_t v = kp_int_at(&kp_s); kp_next_field(); return v; }
static bool kp_bool(void) { bool v = *kp_s == '1'; if (*kp_s != '0' && *kp_s != '1') kp_bad(); kp_s++; kp_next_field(); return v; }
static kdec kp_dec(void) {
    const char *p = kp_s; int neg = 0; kdec ip = 0, fp = 0; int nf = 0;
    if (*p == '-') { neg = 1; p++; }
    if (!(*p >= '0' && *p <= '9')) kp_bad();
    while (*p >= '0' && *p <= '9') { if (ip > KD_MAX / KD_SCALE / 10) kp_bad(); ip = ip * 10 + (*p - '0'); p++; }
    if (*p == '.') { p++; while (*p >= '0' && *p <= '9') { if (nf >= 12) kp_bad(); fp = fp * 10 + (*p - '0'); nf++; p++; } }
    while (nf < 12) { fp *= 10; nf++; }
    kp_s = p; kp_next_field();
    kdec v = ip * KD_SCALE + fp;
    return neg ? -v : v;
}
static int kp_hex(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1; }
static ktext kp_text_at(const char **pp) {
    const char *p = *pp; int64_t n = 0;
    while (kp_hex(p[n]) >= 0) n++;
    if (n % 2) kp_bad();
    unsigned char *b = malloc((size_t)(n / 2) + 1); if (!b) k_panic(0, "memoria agotada");
    for (int64_t i = 0; i < n / 2; i++) b[i] = (unsigned char)(kp_hex(p[2 * i]) * 16 + kp_hex(p[2 * i + 1]));
    if (!k_utf8_valid(b, n / 2)) kp_bad();
    ktext t = k_copy(b, n / 2); free(b);
    *pp = p + n;
    return t;
}
static ktext kp_text(void) { ktext t = kp_text_at(&kp_s); kp_next_field(); return t; }
static int64_t kp_count(void) { if (*kp_s == '\t' || *kp_s == 0) return 0; int64_t n = 1; for (const char *p = kp_s; *p && *p != '\t'; p++) n += *p == ','; return n; }
static void kp_comma(void) { if (*kp_s == ',') kp_s++; }
"""

# (H8 fix2 n1) Canal de diagnóstico de `tenaxo test`: SOLO los binarios de `tenaxo test` (test_mode == "run") llevan este PRELUDE
# modificado. `tenaxo test` abre una tubería, la hereda el test en el descriptor TENAXO_TEST_CHAN (>= 3) y todo lo que el runtime de Tenaxo
# escribe en stderr como diagnóstico (mensaje de error de ejecución, registro del assert, desbordamiento de pila, memoria agotada...)
# se escribe TAMBIÉN en ella. El texto que un test escribe con write_err va por write(2) directo, nunca por este canal; un programa
# Tenaxo no puede abrir ni escribir ese descriptor. `tenaxo test` diagnostica un test SOLO con lo que llega por el canal. El C de
# run/build no cambia (el PRELUDE normal es byte a byte el de antes) ni importa nada nuevo (getenv/atoi ya estaban).
_KWA_OLD = "static void k_write_all(int fd, const char *s, size_t n) { while (n) { ssize_t w = write(fd, s, n); if (w <= 0) return; s += w; n -= (size_t)w; } }\n"
_KWA_NEW = (
    "static int k_chan = -1;     /* (tenaxo test) descriptor del canal de diagnóstico, -1 si no hay */\n"
    "static void k_write_raw(int fd, const char *s, size_t n) { while (n) { ssize_t w = write(fd, s, n); if (w <= 0) return; s += w; n -= (size_t)w; } }\n"
    "static void k_write_all(int fd, const char *s, size_t n) { k_write_raw(fd, s, n); if (fd == 2 && k_chan > 2) k_write_raw(k_chan, s, n); }\n"
    "static void k_chan_init(void) { const char *c = getenv(\"TENAXO_TEST_CHAN\"); if (c && *c) { int v = atoi(c); if (v > 2) k_chan = v; } }\n")
assert PRELUDE.count(_KWA_OLD) == 1
PRELUDE_TESTRUN = PRELUDE.replace(_KWA_OLD, _KWA_NEW)

PRELUDE_CAPS = r"""
/* ---------- E/S con capacidades (H6): `use io` ----------
   El binario recibe las capacidades como banderas al arrancar: --allow read | write | stderr | args | clock | read:DIR |
   write:DIR (también --allow=X). read/write = entrada/salida estándar; stderr = salida de error; args = argumentos del
   programa; clock = reloj; read:DIR/write:DIR = archivos DENTRO de DIR. Lo que va después de `--` son los argumentos del
   programa (solo los ve con --allow args). Cualquier otra cosa es un error de uso (código 2). Sin banderas, las
   funciones io devuelven Err (valor). */
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#ifdef __wasi__
/* (v0.6) WebAssembly (WASI): no hay O_PATH ni /proc; el aislamiento lo da la propia máquina WASI (cada directorio capa es un
   «preopen» y ninguna ruta sale de él). tools/run-wasm.mjs abre como preopen cada --allow read:DIR / write:DIR. */
#include <unistd.h>
#define O_PATH O_RDONLY       /* en WASI O_RDONLY no es 0: abrir sin modo de acceso es EINVAL */
#ifndef O_NOCTTY
#define O_NOCTTY 0
#endif
#else
#include <sys/vfs.h>
#include <sys/random.h>
#ifndef O_PATH
#define O_PATH 010000000          /* Linux: descriptor «solo ruta» (no exige permiso de lectura de la carpeta) */
#endif
#endif
#define K_CAP_READ 1
#define K_CAP_WRITE 2
#define K_CAP_RDIR 4
#define K_CAP_WDIR 8
#define K_CAP_ARGS 16
#define K_CAP_STDERR 32
#define K_CAP_CLOCK 64
#define K_CAP_NET 128
#define K_MAX_NET_HOSTS 16
static int k_fd_r = -1, k_fd_w = -1;
/* v0.4: --allow net:HOST (hasta 16, comparación exacta sin mayúsculas/minúsculas) o --allow net (cualquier host) */
static const char *k_net_hosts[K_MAX_NET_HOSTS];
static int k_net_nhosts = 0;
static bool k_net_any = false;
#ifdef K_USES_SERVE
#define K_CAP_SERVE 256
static int64_t k_srv_port = -1;    /* (v0.10) --allow serve:PUERTO (127.0.0.1) o serve:0.0.0.0:PUERTO (todas las interfaces) */
static bool k_srv_all = false;
#endif
static char **k_prog_argv = NULL;      /* argumentos del programa (los que van después de `--`) */
static int k_prog_argc = 0;
/* Texto ajeno (un argumento, una ruta) dentro de un mensaje: sin caracteres de control, igual que vis() en tenaxo.py (C0, DEL, C1,
   controles bidireccionales, U+2028/2029, BOM y bytes que no son UTF-8 se escriben \\x1b, \\u202e...), como mucho 200 bytes. */
static void k_write_vis(const char *a) {
    const unsigned char *p = (const unsigned char *)a;
    int64_t n = (int64_t)strlen(a), i = 0;
    while (i < n && i < 200) {
        int l = k_u8_len(p + k_sz(i), n - i);
        unsigned c = p[k_sz(i)];
        if (l == 2) c = (c & 0x1Fu) << 6 | (p[k_sz(i + 1)] & 0x3Fu);
        else if (l == 3) c = (c & 0x0Fu) << 12 | (p[k_sz(i + 1)] & 0x3Fu) << 6 | (p[k_sz(i + 2)] & 0x3Fu);
        else if (l == 4) c = 0x10000u;       /* ninguno de los filtrados pasa de U+FFFF */
        char b[16];
        int m = 0;
        if (c == '\t' || c == '\n') m = snprintf(b, sizeof b, "\\%c", c == '\t' ? 't' : 'n');
        else if (l == 0 || c < 0x20 || (c >= 0x7F && c <= 0x9F)) m = snprintf(b, sizeof b, "\\x%02x", c);
        else if (c == 0x61C || c == 0x200E || c == 0x200F || (c >= 0x2028 && c <= 0x202E) || (c >= 0x2066 && c <= 0x2069) || c == 0xFEFF)
            m = snprintf(b, sizeof b, "\\u%04x", c);
        if (m > 0) k_write_all(2, b, (size_t)m); else k_write_all(2, a + k_sz(i), (size_t)l);
        i += l ? l : 1;
    }
}
__attribute__((noreturn)) static void k_usage(const char *m, const char *a) {
    k_write_all(2, "tenaxo: ", 8); k_write_all(2, m, strlen(m));
    if (a) { k_write_all(2, " '", 2); k_write_vis(a); k_write_all(2, "'", 1); }
    static const char h[] = "\nuso: programa [--allow read|write|stderr|args|clock|net|net:HOST|read:DIR|write:DIR|serve:PUERTO]... [-- argumentos...]\n";
    k_write_all(2, h, sizeof h - 1);
    _exit(2);
}
static int64_t k_parse_args(int argc, char **argv) {
    int64_t caps = 0;
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v;
        if (strcmp(a, "--") == 0) { k_prog_argv = argv + i + 1; k_prog_argc = argc - i - 1; break; }
        if (strcmp(a, "--allow") == 0) { if (i + 1 >= argc) k_usage("falta el valor de", a); v = argv[++i]; }
        else if (strncmp(a, "--allow=", 8) == 0) v = a + 8;
        else k_usage("argumento no reconocido", a);
        if (strcmp(v, "read") == 0) caps |= K_CAP_READ;
        else if (strcmp(v, "write") == 0) caps |= K_CAP_WRITE;
        else if (strcmp(v, "stderr") == 0) caps |= K_CAP_STDERR;
        else if (strcmp(v, "args") == 0) caps |= K_CAP_ARGS;
        else if (strcmp(v, "clock") == 0) caps |= K_CAP_CLOCK;
        else if (strcmp(v, "net") == 0) { k_net_any = true; caps |= K_CAP_NET; }
#ifdef K_USES_SERVE
        else if (strncmp(v, "serve:", 6) == 0) {
            const char *pp = v + 6;
            bool all = strncmp(pp, "0.0.0.0:", 8) == 0;
            if (all) pp += 8;
            long long x = 0; size_t l = strlen(pp);
            if (l == 0 || l > 5) k_usage("puerto no válido (1..65535) en", v);
            for (size_t j = 0; j < l; j++) { if (pp[j] < '0' || pp[j] > '9') k_usage("puerto no válido (1..65535) en", v); x = x * 10 + (pp[j] - '0'); }
            if (x < 1 || x > 65535) k_usage("puerto no válido (1..65535) en", v);
            if (k_srv_port >= 0) k_usage("solo se admite un --allow serve:PUERTO:", v);
            k_srv_port = x; k_srv_all = all; caps |= K_CAP_SERVE;
        }
#endif
        else if (strncmp(v, "net:", 4) == 0) {
            const char *h = v + 4;
            size_t hl = strlen(h);
            if (hl == 0 || hl > 253) k_usage("host no válido en", v);
            for (size_t j = 0; j < hl; j++) {
                unsigned char c = (unsigned char)h[j];
                if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' || c == '-'))
                    k_usage("host no válido (solo letras, cifras, '.' y '-') en", v);
            }
            if (k_net_nhosts == K_MAX_NET_HOSTS) k_usage("demasiados --allow net:HOST (máx. 16):", v);
            k_net_hosts[k_net_nhosts++] = h;
            caps |= K_CAP_NET;
        }
        else if (strncmp(v, "read:", 5) == 0 || strncmp(v, "write:", 6) == 0) {
            bool r = v[0] == 'r';
            const char *d = v + (r ? 5 : 6);
            if (!*d) k_usage("falta el directorio en", v);
            if ((r ? k_fd_r : k_fd_w) >= 0) k_usage("solo se admite un directorio capa por tipo de acceso:", v);
#if K_FILES
            int fd = open(d, O_PATH | O_DIRECTORY | O_CLOEXEC | (O_PATH ? 0 : O_RDONLY));
            /* o2-r6: si el invocador cerró stdin/stdout/stderr (`2>&-`), open() devolvería 0, 1 o 2 y el directorio capa
               ocuparía ese número (los errores de salida K088/K095 irían a un descriptor que no es el suyo). Se reabre hasta
               obtener uno >= 3 y se sueltan los bajos: un descriptor 0–2 cerrado sigue cerrado (error 74 / K095, como antes);
               no se redirige a /dev/null ni se importa nada nuevo. */
            int hold[3], nh = 0;
            while (fd >= 0 && fd < 3) { hold[nh++] = fd; fd = open(d, O_PATH | O_DIRECTORY | O_CLOEXEC | (O_PATH ? 0 : O_RDONLY)); }
            for (int j = 0; j < nh; j++) close(hold[j]);
            if (fd < 0) k_usage("no se puede abrir el directorio capa", d);
            if (r) { k_fd_r = fd; caps |= K_CAP_RDIR; } else { k_fd_w = fd; caps |= K_CAP_WDIR; }
#else
            /* el programa no usa archivos: la capacidad no se abre (el binario no importa open) */
            if (r) { k_fd_r = 0; } else { k_fd_w = 0; }
#endif
        }
        else k_usage("capacidad no válida", v);
    }
    return caps;
}
#define K_ERR_TEXT(s) k_static((const unsigned char *)(s), (int64_t)(sizeof(s) - 1))
"""

PRELUDE_FILES = r"""
#define K_MAX_FILE ((int64_t)64 << 20)
/* mensaje para un errno de archivo (Err como valor) */
static ktext k_errmsg(int e) {
    switch (e) {
    case ENOENT: return K_ERR_TEXT("K092: el archivo o una carpeta de la ruta no existe");
    case EACCES: case EPERM: return K_ERR_TEXT("K092: permiso denegado");
    case ELOOP: return K_ERR_TEXT("K092: enlace simbólico no permitido en la ruta");
    case ENOTDIR: return K_ERR_TEXT("K092: un componente de la ruta no es una carpeta (o es un enlace simbólico)");
    case EISDIR: return K_ERR_TEXT("K092: es una carpeta, no un archivo");
    case ENXIO: case ENODEV: return K_ERR_TEXT("K092: no es un archivo regular");
    case ENOSYS: return K_ERR_TEXT("K092: no se puede abrir el archivo con seguridad: falta /proc (o no es procfs)");
    case EMLINK: return K_ERR_TEXT("K092: el archivo tiene varios enlaces duros: no se escribe");
    case EEXIST: return K_ERR_TEXT("K092: no se pudo crear el archivo temporal de escritura (32 nombres ocupados)");
    case ENOSPC: return K_ERR_TEXT("K092: disco lleno");
    case EROFS: return K_ERR_TEXT("K092: sistema de archivos de solo lectura");
    case EFBIG: return K_ERR_TEXT("K092: archivo demasiado grande");
    case ENAMETOOLONG: return K_ERR_TEXT("K092: nombre demasiado largo");
    case EMFILE: case ENFILE: return K_ERR_TEXT("K092: demasiados archivos abiertos");
    default: { char b[64]; int n = snprintf(b, sizeof b, "K092: error de E/S (código %d)", e); return k_copy((unsigned char *)b, n > 0 ? n : 0); }
    }
}
/* Abre el MISMO inodo que `pf` (un fd O_PATH ya comprobado como archivo regular) con `fl`, vía /proc/self/fd/<pf>: no se
   vuelve a resolver el nombre, así que no hay ventana entre comprobar y abrir (un inodo regular no puede pasar a ser una
   FIFO). Sin /proc montado no hay forma segura de hacerlo: ENOSYS («K092: falta /proc»). Cierra `pf`. */
#ifndef PROC_SUPER_MAGIC
#define PROC_SUPER_MAGIC 0x9fa0
#endif
#ifdef __wasi__
/* WASI: algunas máquinas (Node/uvwasi) SIGUEN los enlaces simbólicos aunque se pida O_NOFOLLOW, también hacia fuera del
   directorio capa. Antes de abrir cada componente se mira con fstatat(AT_SYMLINK_NOFOLLOW) y un enlace se rechaza. (Queda una
   carrera si OTRO proceso del sistema anfitrión cambia la carpeta entre mirar y abrir: ver SPEC §5e.) */
static int k_wasi_nolink(int dfd, const char *name, bool dir) {
    struct stat st;
    if (fstatat(dfd, name, &st, AT_SYMLINK_NOFOLLOW) != 0) return -1;
    if (S_ISLNK(st.st_mode)) { errno = dir ? ENOTDIR : ELOOP; return -1; }
    if (dir && !S_ISDIR(st.st_mode)) { errno = ENOTDIR; return -1; }
    return 0;
}
#endif
#ifndef __wasi__
static int k_reopen(int pf, const struct stat *a, int fl) {
    /* m3-r5: /proc se abre UNA vez como descriptor (O_PATH|O_DIRECTORY|O_NOFOLLOW), se comprueba con fstatfs que ESE
       descriptor es procfs, y «self/fd/N» se resuelve con openat() desde él: no hay un segundo recorrido de «/proc» por
       nombre. Un /proc que sea un tmpfs (con self/ como enlace a otro procfs, o con enlaces a un archivo de fuera) da
       f_type != PROC_SUPER_MAGIC y se rechaza ANTES de abrir nada con él. */
    int procfd = open("/proc", O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    struct statfs sf;
    if (procfd < 0 || fstatfs(procfd, &sf) != 0 || (unsigned long)sf.f_type != (unsigned long)PROC_SUPER_MAGIC) {
        if (procfd >= 0) close(procfd);
        close(pf); errno = ENOSYS; return -1;
    }
    char pp[48];
    snprintf(pp, sizeof pp, "self/fd/%d", pf);
    int fd = openat(procfd, pp, (fl & ~O_NOFOLLOW) | O_CLOEXEC, 0);     /* modo 0: no entra el envoltorio __open_2 */
    int er = errno;
    close(procfd);
    close(pf);
    if (fd < 0) { errno = er == ENOENT ? ENOSYS : er; return -1; }
    struct stat b;
    if (fstat(fd, &b) != 0 || b.st_dev != a->st_dev || b.st_ino != a->st_ino) { close(fd); errno = ENXIO; return -1; }
    return fd;
}
#endif
/* Lectura del archivo final: primero se mira qué es el destino con O_PATH|O_NOFOLLOW (sin abrirlo: abrir una FIFO para
   leer ya desbloquea a su escritor y este recibe EPIPE; O_NONBLOCK no lo evita) y solo si es regular se abre. Un enlace
   simbólico es ELOOP y cualquier otra cosa que no sea un archivo regular (carpeta, FIFO, dispositivo, socket) es ENXIO
   («no es un archivo regular»), sin abrirla; no existe → ENOENT. La apertura NO vuelve a resolver el nombre: se abre el fd
   O_PATH ya comprobado vía /proc/self/fd/N (k_reopen), así que no hay ventana entre comprobar y abrir; sin /proc: K092.
   (La ESCRITURA no abre nunca un archivo existente: ver k_write_in.) */
static int k_open_leaf(int dfd, const char *name, int oflags, mode_t mode) {
    (void)mode;
#ifdef __wasi__
    /* WASI (no hay O_PATH): se MIRA el destino sin abrirlo (fstatat sin seguir enlaces) y solo un archivo regular se abre:
       abrir una FIFO para leer bloquearía para siempre (r1 del árbitro v0.7). La apertura lleva O_NONBLOCK por si otro
       proceso del anfitrión cambia el archivo por una FIFO entre mirar y abrir, y fstat sobre el MISMO descriptor comprueba
       que es el mismo inodo regular */
    struct stat a;
    if (fstatat(dfd, name, &a, AT_SYMLINK_NOFOLLOW) != 0) return -1;
    if (S_ISLNK(a.st_mode)) { errno = ELOOP; return -1; }
    if (!S_ISREG(a.st_mode)) { errno = ENXIO; return -1; }
    int wf = openat(dfd, name, oflags | O_NOFOLLOW | O_NONBLOCK);
    if (wf < 0) return -1;
    struct stat wa;
    if (fstat(wf, &wa) != 0) { int er = errno; close(wf); errno = er; return -1; }
    if (!S_ISREG(wa.st_mode) || wa.st_dev != a.st_dev || wa.st_ino != a.st_ino) { close(wf); errno = ENXIO; return -1; }
    return wf;
#else
    const int base = O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK | O_NOCTTY;
    int pf = openat(dfd, name, O_PATH | O_NOFOLLOW | O_CLOEXEC);
    if (pf < 0) return -1;
    struct stat a;
    if (fstat(pf, &a) != 0) { int er = errno; close(pf); errno = er; return -1; }
    if (S_ISLNK(a.st_mode)) { close(pf); errno = ELOOP; return -1; }
    if (!S_ISREG(a.st_mode)) { close(pf); errno = ENXIO; return -1; }
    return k_reopen(pf, &a, oflags | base);
#endif
}
/* Resuelve `p` DENTRO del directorio capa `base` (relativo, sin '..', sin '/' inicial ni final, sin NUL). Cada carpeta
   intermedia se abre con openat(O_PATH|O_NOFOLLOW|O_DIRECTORY) (basta el permiso de paso `x`) desde la anterior: un enlace
   simbólico en cualquier punto de la ruta la rechaza, y no hay carrera entre comprobar y abrir. Devuelve 0 con el fd de la
   carpeta que contiene el archivo (*dfd; hay que cerrarlo si *own) y el nombre final (*leaf, dentro de `buf`); o -1 con
   *why (ruta rechazada) o errno. */
static int k_walk(int base, ktext p, char *buf, char **leaf, int *dfd_out, bool *own_out, const char **why) {
    *why = NULL;
    if (p.n <= 0) { *why = "K091: ruta no permitida: vacía"; return -1; }
    if (p.n > 4096) { *why = "K091: ruta no permitida: demasiado larga (máx. 4096 bytes)"; return -1; }
    if (memchr(p.p, 0, k_sz(p.n))) { *why = "K091: ruta no permitida: contiene un byte nulo"; return -1; }
    if (p.p[0] == '/') { *why = "K091: ruta no permitida: es absoluta"; return -1; }
    if (p.p[k_sz(p.n) - 1] == '/') { *why = "K091: ruta no permitida: no nombra un archivo (termina en '/')"; return -1; }
    memcpy(buf, p.p, k_sz(p.n)); buf[k_sz(p.n)] = 0;
    char *comps[2049]; int nc = 0;
    for (char *q = buf; *q; ) {
        char *e = strchr(q, '/');
        size_t l = e ? (size_t)(e - q) : strlen(q);
        char *next = e ? e + 1 : q + l;
        if (e) *e = 0;
        if (l == 2 && q[0] == '.' && q[1] == '.') { *why = "K091: ruta no permitida: contiene '..'"; return -1; }
        if (l > 0 && !(l == 1 && q[0] == '.')) comps[nc++] = q;
        q = next;
    }
    if (nc == 0) { *why = "K091: ruta no permitida: no nombra un archivo"; return -1; }
    int dfd = base; bool own = false;
    for (int i = 0; i < nc - 1; i++) {
#ifdef __wasi__
        if (k_wasi_nolink(dfd, comps[i], true) != 0) { int er0 = errno; if (own) close(dfd); errno = er0; return -1; }
#endif
        int nfd = openat(dfd, comps[i], O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC | (O_PATH ? 0 : O_RDONLY));
        int er = errno;
        if (own) close(dfd);
        if (nfd < 0) { errno = er; return -1; }
        dfd = nfd; own = true;
    }
    *leaf = comps[nc - 1]; *dfd_out = dfd; *own_out = own;
    return 0;
}
/* Abre para LEER `p` dentro de la capa `base`. Devuelve el fd, o -1 con *why o errno. El llamador exige que sea regular. */
static int k_open_in(int base, ktext p, int oflags, mode_t mode, const char **why) {
    char buf[4097]; char *leaf; int dfd; bool own;
    if (k_walk(base, p, buf, &leaf, &dfd, &own, why) != 0) return -1;
    int fd = k_open_leaf(dfd, leaf, oflags, mode);
    int er = errno;
    if (own) close(dfd);
    errno = er;
    return fd;
}
/* ESCRITURA: nunca se abre un archivo que ya existe. Se mira el destino con O_PATH|O_NOFOLLOW (enlace simbólico, carpeta,
   FIFO o dispositivo se rechazan sin tocarlos; un archivo con varios enlaces duros o sin permiso de escritura, también), se
   escribe todo en un archivo NUEVO de la misma carpeta (O_CREAT|O_EXCL|O_NOFOLLOW, un inodo creado por nosotros) y se
   coloca con renameat() encima del nombre. Lo que haya en ese nombre en ese instante (aunque sea un enlace duro a un archivo
   de fuera de la capa, que un atacante crea y borra en bucle) se reemplaza como entrada de carpeta: su inodo no se abre ni
   se escribe. Devuelve los bytes escritos, o -1 con *why o errno. */
static int64_t k_write_in(int base, ktext p, ktext data, const char **why) {
    char buf[4097]; char *leaf; int dfd; bool own;
    if (k_walk(base, p, buf, &leaf, &dfd, &own, why) != 0) return -1;
    int64_t res = -1; int er = 0;
    mode_t mode = 0600; bool exists = false; gid_t gid_old = 0;
#ifdef __wasi__
    /* WASI (no hay O_PATH): se mira sin abrir; abrir una FIFO para mirarla bloquearía para siempre (r1 del árbitro v0.7) */
    struct stat a;
    if (fstatat(dfd, leaf, &a, AT_SYMLINK_NOFOLLOW) == 0) {
#else
    int pf = openat(dfd, leaf, O_PATH | O_NOFOLLOW | O_CLOEXEC);
    if (pf >= 0) {
        struct stat a;
        int fe = fstat(pf, &a) != 0 ? errno : 0;
        close(pf);
        if (fe) { er = fe; goto out; }
#endif
        if (S_ISLNK(a.st_mode)) { er = ELOOP; goto out; }
        if (S_ISDIR(a.st_mode)) { er = EISDIR; goto out; }
        if (!S_ISREG(a.st_mode)) { er = ENXIO; goto out; }
        if (a.st_nlink > 1) { er = EMLINK; goto out; }
        if (faccessat(dfd, leaf, W_OK, 0) != 0) { er = errno; goto out; }      /* como antes: un 0444 no se pisa por tener la carpeta abierta */
        mode = a.st_mode & 0777; gid_old = a.st_gid; exists = true;
    } else if (errno != ENOENT) { er = errno; goto out; }
    {
        /* m4-r5: nombre temporal ".tenaxo-w.<64 bits del kernel>" (getrandom): ninguna dirección de memoria (no filtra el ASLR)
           ni un contador predecible; O_EXCL decide, y se reintenta con un nombre nuevo si ya existe (hasta 32 veces). Si
           getrandom no está disponible (seccomp, kernel viejo) se usa un contador de proceso mezclado: el nombre sigue siendo
           único por O_EXCL, solo que predecible (un atacante con escritura en la capa ya puede ocupar nombres: EEXIST). */
        static uint64_t ctr = 0;
        char tmp[48]; int fd = -1;
        for (int i = 0; i < 32 && fd < 0; i++) {
            uint64_t rnd = 0;
#ifdef __wasi__
            if (getentropy(&rnd, sizeof rnd) != 0) rnd = k_mix64(++ctr ^ k_seed0);
#else
            ssize_t g = getrandom(&rnd, sizeof rnd, GRND_NONBLOCK);
            if (g != (ssize_t)sizeof rnd) rnd = k_mix64(++ctr ^ k_seed0);
#endif
            snprintf(tmp, sizeof tmp, ".tenaxo-w.%016llx", (unsigned long long)rnd);
            fd = openat(dfd, tmp, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC | O_NOCTTY, 0600);
            if (fd < 0 && errno != EEXIST) { er = errno; goto out; }
        }
        if (fd < 0) { er = EEXIST; goto out; }
        if (exists) {
            /* m1-r5: el archivo nuevo tiene el grupo del proceso (o el de la carpeta si es setgid). Se intenta devolverle el
               grupo del archivo sustituido (fchown, solo posible si el proceso es miembro del grupo o es root); si no se
               puede, se QUITAN los bits de grupo (mode & ~070): así los permisos de grupo nunca pasan a otro grupo. */
            struct stat nb;
            if (fstat(fd, &nb) != 0) { er = errno; close(fd); unlinkat(dfd, tmp, 0); goto out; }
#ifndef __wasi__
            if (nb.st_gid != gid_old && fchown(fd, (uid_t)-1, gid_old) != 0) mode &= ~(mode_t)070;
            if (fchmod(fd, mode) != 0) { er = errno; close(fd); unlinkat(dfd, tmp, 0); goto out; }
#else
            (void)gid_old; (void)nb;      /* WASI no tiene dueños ni fchmod: los permisos los pone la máquina (Node: 0666 & ~umask; SPEC §5e) */
#endif
        }
        int64_t n = 0;
        while (n < data.n) {
            ssize_t w = write(fd, data.p + k_sz(n), k_sz(data.n - n));
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) { er = w < 0 ? errno : EIO; close(fd); unlinkat(dfd, tmp, 0); goto out; }
            n += w;
        }
        if (close(fd) != 0) { er = errno; unlinkat(dfd, tmp, 0); goto out; }
        if (renameat(dfd, tmp, dfd, leaf) != 0) { er = errno; unlinkat(dfd, tmp, 0); goto out; }
        res = n;
    }
out:
    if (own) close(dfd);
    errno = er;
    return res;
}
"""

IO_C = {
"read_line": r"""
static @RML@ k_io_read_line(int64_t caps, int line) {
    if (!(caps & K_CAP_READ)) return (@RML@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow read") };
    int64_t n = 0;
    int st = k_read_line_raw(&n, line);
    if (st == 1) return (@RML@){ .ok = true, .v = (@MT@){ .has = false } };
    if (st == 2) return (@RML@){ .ok = false, .err = K_ERR_TEXT("K094: línea de entrada demasiado larga (máx. 16 MiB); se descartó") };
    if (st == 3) return (@RML@){ .ok = false, .err = K_ERR_TEXT("K094: error al leer la entrada") };
    if (!k_utf8_valid(k_line_buf, n)) return (@RML@){ .ok = false, .err = K_ERR_TEXT("K093: la línea no es UTF-8 válido; se descartó") };
    return (@RML@){ .ok = true, .v = (@MT@){ .has = true, .v = k_copy(k_line_buf, n) } };
}
""",
"write": r"""
static @RI@ k_io_write(int64_t caps, ktext t, bool nl) {
    if (!(caps & K_CAP_WRITE)) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow write") };
    k_write_out(t.p, t.n);
    if (nl) k_write_out((const unsigned char *)"\n", 1);
    return (@RI@){ .ok = true, .v = t.n + (nl ? 1 : 0) };
}
""",
"write_err": r"""
/* stderr es una capacidad (--allow stderr) como stdout: con `use io` el programa no tiene ninguna salida por defecto. Escribe los
   bytes tal cual (sin salto de línea), directamente en el descriptor 2 (sin búfer propio) tras vaciar lo pendiente de
   stdout, para que el orden entre las dos salidas sea el del programa. Un fallo (descriptor cerrado, tubería rota, disco
   lleno) es un Err, no un aborto: quien no puede avisar por stderr no debe morir por ello. */
static @RI@ k_io_write_err(int64_t caps, ktext t) {
    if (!(caps & K_CAP_STDERR)) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow stderr") };
    (void)k_flush_raw();        /* si stdout está roto, el aborto 74 llega en su propio vaciado */
    int64_t n = 0;
    while (n < t.n) {
        ssize_t w = write(2, t.p + k_sz(n), k_sz(t.n - n));
        if (w < 0 && errno == EINTR) continue;
        if (K_AGAIN_FD(w, 2)) continue;
        if (w <= 0) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K095: no se pudo escribir en la salida de error") };
        n += w;
    }
    return (@RI@){ .ok = true, .v = n };
}
""",
"http_get": "", "http_post": "",
"args": r"""
/* args(ctx): los argumentos que el invocador puso después de `--`, como Text UTF-8 válido; un argumento que no lo sea
   hace Err K093 (todo el resultado), igual que la entrada de read_line. No incluye el nombre del programa. */
static @RLT@ k_io_args(int64_t caps) {
    if (!(caps & K_CAP_ARGS)) return (@RLT@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow args") };
    for (int i = 0; i < k_prog_argc; i++)
        if (!k_utf8_valid((const unsigned char *)k_prog_argv[i], (int64_t)strlen(k_prog_argv[i])))
            return (@RLT@){ .ok = false, .err = K_ERR_TEXT("K093: un argumento no es UTF-8 válido") };
    @LT@ xs = (@LT@){0};
    if (k_prog_argc > 0) {
        xs = @LT@_grow(xs, k_prog_argc);
        for (int i = 0; i < k_prog_argc; i++) xs.b->data[i] = k_copy((const unsigned char *)k_prog_argv[i], (int64_t)strlen(k_prog_argv[i]));
        xs.b->used = k_prog_argc; xs.len = k_prog_argc;
    }
    return (@RLT@){ .ok = true, .v = xs };
}
""",
"now_ms": r"""
/* now_ms(ctx): milisegundos desde el 1-1-1970 UTC (CLOCK_REALTIME, el reloj de pared: puede saltar si alguien lo cambia). */
#include <time.h>
static @RI@ k_io_now_ms(int64_t caps) {
    if (!(caps & K_CAP_CLOCK)) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow clock") };
#ifdef K_TESTRUN
    { const char *fc = getenv("TENAXO_TEST_CLOCK"); if (fc && *fc) return (@RI@){ .ok = true, .v = (int64_t)strtoll(fc, NULL, 10) }; }   /* tenaxo test --sandbox: reloj fijo */
#endif
    struct timespec ts;
    if (clock_gettime(CLOCK_REALTIME, &ts) != 0) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K096: no se pudo leer el reloj") };
    return (@RI@){ .ok = true, .v = (int64_t)ts.tv_sec * 1000 + (int64_t)(ts.tv_nsec / 1000000) };
}
""",
"random_token": r"""
/* (v0.10) random_token(ctx): 32 cifras hexadecimales (128 bits) del generador del sistema (getrandom / getentropy): para
   identificadores de sesión, tokens CSRF... No necesita capacidad. Err K096 si el sistema no da aleatoriedad. */
#ifdef __wasi__
#include <unistd.h>
#else
#include <sys/random.h>
#endif
static @RT@ k_io_random_token(int64_t caps) {
    (void)caps;
    unsigned char r[16];
#ifdef __wasi__
    if (getentropy(r, sizeof r) != 0) return (@RT@){ .ok = false, .err = K_ERR_TEXT("K096: el sistema no da números aleatorios") };
#else
    size_t got = 0;
    while (got < sizeof r) {
        ssize_t g = getrandom(r + got, sizeof r - got, 0);
        if (g < 0 && errno == EINTR) continue;
        if (g <= 0) return (@RT@){ .ok = false, .err = K_ERR_TEXT("K096: el sistema no da números aleatorios") };
        got += (size_t)g;
    }
#endif
    static const char hx[] = "0123456789abcdef";
    unsigned char o[32];
    for (int i = 0; i < 16; i++) { o[2 * i] = (unsigned char)hx[r[i] >> 4]; o[2 * i + 1] = (unsigned char)hx[r[i] & 15]; }
    return (@RT@){ .ok = true, .v = k_copy(o, 32) };
}
""",
"read_file": r"""
static @RT@ k_io_read_file(int64_t caps, ktext path) {
    if (!(caps & K_CAP_RDIR)) return (@RT@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow read:DIR") };
    const char *why; int fd = k_open_in(k_fd_r, path, O_RDONLY, 0, &why);
    if (fd < 0) return (@RT@){ .ok = false, .err = why ? k_copy((const unsigned char *)why, (int64_t)strlen(why)) : k_errmsg(errno) };
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) { close(fd); return (@RT@){ .ok = false, .err = K_ERR_TEXT("K092: no es un archivo regular") }; }
    if (st.st_size > K_MAX_FILE) { close(fd); return (@RT@){ .ok = false, .err = K_ERR_TEXT("K092: archivo demasiado grande (máx. 64 MiB)") }; }
    int64_t size = (int64_t)st.st_size;
    if (size == 0) { close(fd); return (@RT@){ .ok = true, .v = K_EMPTY }; }
    if ((size_t)size + sizeof(ktbuf) + K_OVERHEAD > TENAXO_MEM_LIMIT - K_MEM_USED) { close(fd); return (@RT@){ .ok = false, .err = K_ERR_TEXT("K092: no cabe en la memoria del programa") }; }
    ktbuf *b = k_new_tbuf(size);
    int64_t n = 0;
    while (n < size) {
        ssize_t r = read(fd, b->data + k_sz(n), k_sz(size - n));
        if (r < 0 && errno == EINTR) continue;
        if (r < 0) { int e = errno; close(fd); k_dec(&b->h); return (@RT@){ .ok = false, .err = k_errmsg(e) }; }
        if (r == 0) break;
        n += r;
    }
    close(fd);
    if (n == 0) { k_dec(&b->h); return (@RT@){ .ok = true, .v = K_EMPTY }; }
    if (!k_utf8_valid(b->data, n)) { k_dec(&b->h); return (@RT@){ .ok = false, .err = K_ERR_TEXT("K093: el archivo no es UTF-8 válido") }; }
    b->used = n;
    return (@RT@){ .ok = true, .v = (ktext){ b->data, n, b } };
}
""",
"write_file": r"""
static @RI@ k_io_write_file(int64_t caps, ktext path, ktext data) {
    if (!(caps & K_CAP_WDIR)) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow write:DIR") };
    const char *why; int64_t n = k_write_in(k_fd_w, path, data, &why);
    if (n < 0) return (@RI@){ .ok = false, .err = why ? k_copy((const unsigned char *)why, (int64_t)strlen(why)) : k_errmsg(errno) };
    return (@RI@){ .ok = true, .v = n };
}
""",
}

PRELUDE_SERVE = r"""
/* ---------- (v0.10) serve(ctx, puerto, manejador): servidor HTTP/1.1 ----------
   Un solo hilo con poll(): hasta 256 conexiones a la vez, cada una con 10 s para enviar la petición y recibir la respuesta
   (una conexión lenta no bloquea a las demás). Una petición por conexión (Connection: close). Límites: 16 KiB de línea de
   petición + cabeceras, 64 cabeceras, 1 MiB de cuerpo (Content-Length; Transfer-Encoding se rechaza con 501). La ruta y las
   cabeceras son ASCII imprimible / UTF-8 válido; el cuerpo, UTF-8 válido (si no, 400). El manejador se llama con cada
   petición completa; su respuesta se valida (estado 200..599, sin CR/LF/NUL en las cabeceras ni en el tipo; las cabeceras que
   pone Tenaxo no se pueden poner a mano): una respuesta no válida se sustituye por un 500. (v0.11) La primera señal
   (SIGINT/SIGTERM) cierra el socket de escucha y drena 5 s (K_SRV_DRAIN_MS): las respuestas a medio enviar terminan, una
   petición a medias puede acabarse y se responde con Connection: close, y las conexiones abiertas sin bytes se cierran ya.
   El plazo cuenta desde la señal (no desde que vuelve un manejador que estaba en curso). El manejador es síncrono y no se
   interrumpe: si hay uno en curso al vencer el plazo o al llegar la segunda señal, se sale en cuanto vuelve; si no hay
   ninguno, la segunda señal sale al instante.
   Al terminar, serve devuelve Ok(peticiones atendidas). */
#include <sys/socket.h>
#include <fcntl.h>
#include <strings.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <poll.h>
#include <time.h>
#define K_SRV_MAXC 256
#define K_SRV_HDR (16 << 10)
#define K_SRV_BODY ((size_t)1 << 20)
#define K_SRV_MAXH 64
#define K_SRV_TMO 10000
#define K_SRV_DRAIN_MS 5000
typedef struct { unsigned char *p; size_t n, cap; bool bad; } k_sb;
typedef struct { int fd; int st; k_sb in; k_sb out; size_t off; int64_t dl; bool cont; } k_sconn;
/* contador de señales: la primera empieza el drenaje, la segunda lo corta */
static volatile sig_atomic_t k_srv_sigs = 0;
static bool k_srv_head = false;
static volatile int64_t k_srv_sig_ms = 0;     /* (árbitro v11-A M1) instante de la primera señal: el plazo cuenta desde ahí (un manejador en curso no se corta) */
static void k_srv_sig(int s) {
    (void)s;
    if (k_srv_sigs == 0) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);    /* async-signal-safe (POSIX) */
        k_srv_sig_ms = (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000; }
    k_srv_sigs++;
}
static int64_t k_srv_now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000; }
static void k_sb_put(k_sb *b, const void *d, size_t n) {
    if (n == 0) return;
    if (b->n + n > b->cap) {
        size_t c = b->cap ? b->cap : 1024;
        while (c < b->n + n) c *= 2;
        unsigned char *q = realloc(b->p, c);
        if (!q) k_panic(0, "memoria agotada");
        b->p = q; b->cap = c;
    }
    memcpy(b->p + b->n, d, n); b->n += n;
}
static void k_sb_str(k_sb *b, const char *s) { k_sb_put(b, s, strlen(s)); }
static void k_sb_free(k_sb *b) { free(b->p); b->p = NULL; b->n = b->cap = 0; b->bad = false; }
static const char *k_srv_reason(int64_t s) {
    switch (s) {
    case 200: return "OK"; case 201: return "Created"; case 202: return "Accepted"; case 204: return "No Content";
    case 301: return "Moved Permanently"; case 302: return "Found"; case 303: return "See Other"; case 304: return "Not Modified";
    case 307: return "Temporary Redirect"; case 308: return "Permanent Redirect";
    case 400: return "Bad Request"; case 401: return "Unauthorized"; case 403: return "Forbidden"; case 404: return "Not Found";
    case 405: return "Method Not Allowed"; case 408: return "Request Timeout"; case 409: return "Conflict"; case 411: return "Length Required";
    case 413: return "Content Too Large"; case 415: return "Unsupported Media Type"; case 422: return "Unprocessable Content";
    case 429: return "Too Many Requests"; case 431: return "Request Header Fields Too Large";
    case 500: return "Internal Server Error"; case 501: return "Not Implemented"; case 503: return "Service Unavailable";
    case 505: return "HTTP Version Not Supported";
    default: return "";
    }
}
static bool k_srv_tchar(unsigned char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || (c && strchr("!#$%&'*+-.^_`|~", c));
}
/* la respuesta se escribe en el búfer de salida: estado, cabeceras del manejador, y al final las de Tenaxo y el cuerpo */
static void k_srv_simple(k_sb *o, int64_t st, const char *msg) {
    char h[256];
    size_t ml = strlen(msg);
    int n = snprintf(h, sizeof h, "HTTP/1.1 %d %s\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: %zu\r\n"
                     "Connection: close\r\nX-Content-Type-Options: nosniff\r\n\r\n", (int)st, k_srv_reason(st), ml);
    o->n = 0; o->bad = false;
    k_sb_put(o, h, (size_t)n);
    if (!k_srv_head) k_sb_put(o, msg, ml);
}
static void k_srv_begin(k_sb *o, int64_t st) {
    o->n = 0; o->bad = st < 200 || st > 599;
    if (o->bad) return;
    char h[64];
    int n = snprintf(h, sizeof h, "HTTP/1.1 %d %s\r\n", (int)st, k_srv_reason(st));
    k_sb_put(o, h, (size_t)n);
}
static bool k_srv_val_ok(ktext v) {
    for (int64_t i = 0; i < v.n; i++) { unsigned char c = v.p[k_sz(i)]; if (c == '\r' || c == '\n' || c == 0 || c == 0x7f || (c < 0x20 && c != '\t')) return false; }
    return true;
}
static void k_srv_header(k_sb *o, ktext k, ktext v) {
    if (o->bad) return;
    static const char *own[] = { "content-length", "content-type", "connection", "transfer-encoding", NULL };
    if (k.n <= 0 || k.n > 256 || v.n > 8192 || !k_srv_val_ok(v)) { o->bad = true; return; }
    for (int64_t i = 0; i < k.n; i++) if (!k_srv_tchar(k.p[k_sz(i)])) { o->bad = true; return; }
    for (int j = 0; own[j]; j++)
        if ((size_t)k.n == strlen(own[j]) && strncasecmp((const char *)k.p, own[j], (size_t)k.n) == 0) { o->bad = true; return; }
    k_sb_put(o, k.p, k_sz(k.n)); k_sb_put(o, ": ", 2); k_sb_put(o, v.p, k_sz(v.n)); k_sb_put(o, "\r\n", 2);
}
static void k_srv_end(k_sb *o, ktext ctype, ktext body) {
    if (!o->bad && (ctype.n > 256 || !k_srv_val_ok(ctype))) o->bad = true;
    if (o->bad) { k_srv_simple(o, 500, "500 internal server error: invalid response\n"); return; }
    char h[128];
    if (ctype.n > 0) { k_sb_str(o, "Content-Type: "); k_sb_put(o, ctype.p, k_sz(ctype.n)); k_sb_str(o, "\r\n"); }
    int n = snprintf(h, sizeof h, "Content-Length: %lld\r\nConnection: close\r\nX-Content-Type-Options: nosniff\r\n\r\n", (long long)body.n);
    k_sb_put(o, h, (size_t)n);
    if (!k_srv_head) k_sb_put(o, body.p, k_sz(body.n));
}
typedef void (*k_srv_cb)(void *env, ktext method, ktext path, ktext query, ktext body, int64_t nh, ktext *hn, ktext *hv, k_sb *o);
/* analiza la petición de c->in: 0 = faltan bytes; 1 = completa (se llama al manejador); otro = código de error HTTP */
static int k_srv_parse(k_sconn *c, k_srv_cb cb, void *env, int64_t *served) {
    unsigned char *p = c->in.p;
    size_t n = c->in.n, he = 0;
    for (size_t i = 0; i + 3 < n; i++) if (p[i] == '\r' && p[i + 1] == '\n' && p[i + 2] == '\r' && p[i + 3] == '\n') { he = i + 4; break; }
    if (!he) {
        for (size_t i = 0; i + 1 < n; i++) if (p[i] == '\n' && (i == 0 || p[i - 1] != '\r')) return 400;   /* LF sin CR: no es HTTP */
        return n > K_SRV_HDR ? 431 : 0;
    }
    if (he > K_SRV_HDR) return 431;
    /* línea de petición: MÉTODO SP DESTINO SP HTTP/1.x CRLF */
    size_t i = 0, m0 = 0;
    while (i < he && p[i] >= 'A' && p[i] <= 'Z') i++;
    size_t ml = i - m0;
    if (ml == 0 || ml > 16 || p[i] != ' ') return 400;
    size_t t0 = ++i;
    while (i < he && p[i] > 0x20 && p[i] < 0x7f) i++;
    size_t tl = i - t0;
    if (tl == 0 || tl > 8192 || p[t0] != '/' || p[i] != ' ') return 400;
    i++;
    if (he - i < 10 || memcmp(p + i, "HTTP/1.", 7) != 0 || (p[i + 7] != '0' && p[i + 7] != '1') || p[i + 8] != '\r' || p[i + 9] != '\n')
        return memcmp(p + i, "HTTP/", 5) == 0 ? 505 : 400;
    i += 10;
    /* cabeceras */
    size_t hn0[K_SRV_MAXH], hnl[K_SRV_MAXH], hv0[K_SRV_MAXH], hvl[K_SRV_MAXH];
    int nh = 0;
    long long clen = -1;
    bool te = false, expect = false;
    while (i < he - 2) {
        size_t a = i;
        while (i < he && k_srv_tchar(p[i])) i++;
        if (i == a || p[i] != ':') return 400;          /* también una línea que empieza por espacio (obs-fold) */
        size_t al = i - a;
        i++;
        while (p[i] == ' ' || p[i] == '\t') i++;
        size_t v = i;
        while (!(p[i] == '\r' && p[i + 1] == '\n')) {
            unsigned char ch = p[i];
            if (ch == '\n' || ch == '\r' || ch == 0 || ch == 0x7f || (ch < 0x20 && ch != '\t')) return 400;
            i++;
        }
        size_t vl = i - v;
        while (vl && (p[v + vl - 1] == ' ' || p[v + vl - 1] == '\t')) vl--;
        i += 2;
        if (!k_utf8_valid(p + v, (int64_t)vl)) return 400;
        if (nh == K_SRV_MAXH) return 431;
        for (size_t q = 0; q < al; q++) if (p[a + q] >= 'A' && p[a + q] <= 'Z') p[a + q] = (unsigned char)(p[a + q] + 32);
        if (al == 14 && memcmp(p + a, "content-length", 14) == 0) {
            if (vl == 0 || vl > 9) return vl > 9 ? 413 : 400;
            long long x = 0;
            for (size_t q = 0; q < vl; q++) { if (p[v + q] < '0' || p[v + q] > '9') return 400; x = x * 10 + (p[v + q] - '0'); }
            if (clen >= 0 && clen != x) return 400;
            clen = x;
        }
        if (al == 17 && memcmp(p + a, "transfer-encoding", 17) == 0) te = true;
        if (al == 6 && memcmp(p + a, "expect", 6) == 0 && vl == 12 && strncasecmp((const char *)p + v, "100-continue", 12) == 0) expect = true;
        hn0[nh] = a; hnl[nh] = al; hv0[nh] = v; hvl[nh] = vl; nh++;
    }
    if (te) return 501;
    if (clen > (long long)K_SRV_BODY) return 413;
    size_t bl = clen > 0 ? (size_t)clen : 0;
    if (n < he + bl) {
        if (expect && !c->cont) { c->cont = true; (void)send(c->fd, "HTTP/1.1 100 Continue\r\n\r\n", 25, MSG_NOSIGNAL); }
        return 0;
    }
    if (n > he + bl) return 400;          /* bytes de más: no se admite una segunda petición en la conexión */
    if (!k_utf8_valid(p + he, (int64_t)bl)) return 400;
    /* valores de Tenaxo (+1 cada uno: el manejador recibe la petición) */
    ktext hn[K_SRV_MAXH], hv[K_SRV_MAXH];
    int64_t k = 0;
    for (int j = 0; j < nh; j++) {
        int64_t d = -1;
        for (int64_t q = 0; q < k; q++)
            if ((size_t)hn[q].n == hnl[j] && memcmp(hn[q].p, p + hn0[j], hnl[j]) == 0) { d = q; break; }
        if (d < 0) { hn[k] = k_copy(p + hn0[j], (int64_t)hnl[j]); hv[k] = k_copy(p + hv0[j], (int64_t)hvl[j]); k++; continue; }
        /* repetida: los valores se unen con ", " (RFC 9110 §5.3) */
        size_t ol = (size_t)hv[d].n, tl2 = ol + 2 + hvl[j];
        unsigned char *tmp = malloc(tl2);
        if (!tmp) k_panic(0, "memoria agotada");
        memcpy(tmp, hv[d].p, ol); memcpy(tmp + ol, ", ", 2); memcpy(tmp + ol + 2, p + hv0[j], hvl[j]);
        ktext nv = k_copy(tmp, (int64_t)tl2);
        free(tmp);
        k_rel_Text(hv[d]); hv[d] = nv;
    }
    size_t qm = 0;
    while (qm < tl && p[t0 + qm] != '?') qm++;
    k_srv_head = ml == 4 && memcmp(p, "HEAD", 4) == 0;
    ktext method = k_copy(p, (int64_t)ml), path = k_copy(p + t0, (int64_t)qm);
    ktext query = qm < tl ? k_copy(p + t0 + qm + 1, (int64_t)(tl - qm - 1)) : K_EMPTY;
    ktext body = k_copy(p + he, (int64_t)bl);
    (*served)++;
    cb(env, method, path, query, body, k, hn, hv, &c->out);
    return 1;
}
static void k_srv_close(k_sconn *c) { close(c->fd); k_sb_free(&c->in); k_sb_free(&c->out); memset(c, 0, sizeof *c); }
static @RI@ k_io_serve(int64_t caps, int64_t port, k_srv_cb cb, void *env) {
    if (!(caps & K_CAP_SERVE)) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow serve:PUERTO") };
    if (port != k_srv_port) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el puerto no es el de --allow serve:PUERTO") };
    int lfd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (lfd < 0) return (@RI@){ .ok = false, .err = K_ERR_TEXT("K096: no se pudo crear el socket") };
    int one = 1;
    setsockopt(lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in sa; memset(&sa, 0, sizeof sa);
    sa.sin_family = AF_INET; sa.sin_port = htons((uint16_t)port);
    sa.sin_addr.s_addr = htonl(k_srv_all ? INADDR_ANY : INADDR_LOOPBACK);
    if (bind(lfd, (struct sockaddr *)&sa, sizeof sa) != 0 || listen(lfd, 128) != 0) {
        close(lfd);
        return (@RI@){ .ok = false, .err = errno == EADDRINUSE ? K_ERR_TEXT("K096: el puerto ya está en uso")
                                                               : K_ERR_TEXT("K096: no se pudo abrir el puerto") };
    }
    struct sigaction sa_new, sa_int, sa_term;
    memset(&sa_new, 0, sizeof sa_new); sa_new.sa_handler = k_srv_sig; sigemptyset(&sa_new.sa_mask);
    sigaction(SIGINT, &sa_new, &sa_int); sigaction(SIGTERM, &sa_new, &sa_term);
    k_srv_sigs = 0; k_srv_sig_ms = 0;
    static k_sconn cs[K_SRV_MAXC];
    memset(cs, 0, sizeof cs);
    int64_t served = 0;
    bool drain = false;            /* drenaje: no se aceptan conexiones nuevas */
    int64_t drain_end = 0;         /* plazo del drenaje (ms, reloj monótonico) */
    sig_atomic_t seen = 0;         /* señales ya consumidas */
    while (true) {
        if (k_srv_sigs > seen) {
            /* primera señal: se cierra el socket de escucha y se drenan las conexiones;
               una segunda (o dos de golpe): se sale ya, como antes */
            if (drain || k_srv_sigs - seen > 1) break;
            drain = true;
            seen = k_srv_sigs;
            drain_end = (k_srv_sig_ms ? k_srv_sig_ms : k_srv_now()) + K_SRV_DRAIN_MS;   /* desde la señal, no desde aquí */
            close(lfd); lfd = -1;
        }
        if (drain) {
            /* en el drenaje se cierra lo que no puede terminar: conexiones abiertas sin bytes recibidos */
            int alive = 0;
            for (int j = 0; j < K_SRV_MAXC; j++) if (cs[j].st) {
                if (cs[j].st == 1 && cs[j].in.n == 0) { k_srv_close(&cs[j]); continue; }
                alive++;
            }
            if (alive == 0) break;
            if (k_srv_now() >= drain_end) break;
        }
        struct pollfd pf[K_SRV_MAXC + 1]; int ix[K_SRV_MAXC + 1], np = 0, used = 0;
        int64_t now = k_srv_now(), tmo = 500;
        if (drain) { int64_t left = drain_end - now; if (left < tmo) tmo = left < 0 ? 0 : left; }
        for (int j = 0; j < K_SRV_MAXC; j++) if (cs[j].st) {
            used++;
            pf[np] = (struct pollfd){ cs[j].fd, (short)(cs[j].st == 1 ? POLLIN : POLLOUT), 0 }; ix[np++] = j;
            int64_t left = cs[j].dl - now;
            if (left < tmo) tmo = left < 0 ? 0 : left;
        }
        if (!drain && used == K_SRV_MAXC) {
            /* todas las ranuras ocupadas: si hay conexiones esperando, se cierra la que lleva más tiempo sin terminar de enviar
               su petición (slowloris: las conexiones lentas no pueden dejar fuera a las nuevas durante 10 s) */
            struct pollfd lp = { lfd, POLLIN, 0 };
            if (poll(&lp, 1, 0) > 0 && (lp.revents & POLLIN)) {
                int old = -1;
                for (int j = 0; j < K_SRV_MAXC; j++) if (cs[j].st == 1 && (old < 0 || cs[j].dl < cs[old].dl)) old = j;
                if (old >= 0) { k_srv_close(&cs[old]); used--; for (int q = 0; q < np; q++) if (ix[q] == old) { pf[q].fd = -1; } }
            }
        }
        if (!drain && used < K_SRV_MAXC) { pf[np] = (struct pollfd){ lfd, POLLIN, 0 }; ix[np++] = -1; }
        int r = poll(pf, (nfds_t)np, (int)tmo);
        if (r < 0) { if (errno == EINTR) continue; break; }
        now = k_srv_now();
        for (int q = 0; q < np; q++) {
            if (ix[q] == -1) {
                if (!(pf[q].revents & POLLIN)) continue;
                for (int j = 0; j < K_SRV_MAXC; j++) if (!cs[j].st) {
                    int fd = accept(lfd, NULL, NULL);
                    if (fd < 0) break;
                    fcntl(fd, F_SETFD, FD_CLOEXEC); fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
                    cs[j].fd = fd; cs[j].st = 1; cs[j].dl = now + K_SRV_TMO;
                }
                continue;
            }
            k_sconn *c = &cs[ix[q]];
            if (c->st == 1 && (pf[q].revents & (POLLIN | POLLHUP | POLLERR))) {
                unsigned char tmp[16384];
                ssize_t g = recv(c->fd, tmp, sizeof tmp, 0);
                if (g < 0 && (errno == EAGAIN || errno == EINTR)) continue;
                if (g <= 0) { k_srv_close(c); continue; }
                if (c->in.n + (size_t)g > K_SRV_HDR + K_SRV_BODY + 1) { k_srv_head = false; k_srv_simple(&c->out, 413, "413 content too large\n"); c->st = 2; continue; }
                k_sb_put(&c->in, tmp, (size_t)g);
                int e = k_srv_parse(c, cb, env, &served);
                if (e == 0) continue;
                if (e != 1) { char m[64]; k_srv_head = false; snprintf(m, sizeof m, "%d %s\n", e, k_srv_reason(e)); k_srv_simple(&c->out, e, m); }
                c->st = 2; c->off = 0;
            } else if (c->st == 2 && (pf[q].revents & (POLLOUT | POLLHUP | POLLERR))) {
                ssize_t w = send(c->fd, c->out.p + c->off, c->out.n - c->off, MSG_NOSIGNAL);
                if (w < 0 && (errno == EAGAIN || errno == EINTR)) continue;
                if (w <= 0) { k_srv_close(c); continue; }
                c->off += (size_t)w;
                if (c->off >= c->out.n) k_srv_close(c);
            }
        }
        for (int j = 0; j < K_SRV_MAXC; j++) if (cs[j].st && now >= cs[j].dl) {
            if (cs[j].st == 1 && cs[j].in.n > 0) { k_srv_head = false; k_srv_simple(&cs[j].out, 408, "408 request timeout\n");
                (void)send(cs[j].fd, cs[j].out.p, cs[j].out.n, MSG_NOSIGNAL); }
            k_srv_close(&cs[j]);
        }
    }
    for (int j = 0; j < K_SRV_MAXC; j++) if (cs[j].st) k_srv_close(&cs[j]);
    if (lfd >= 0) close(lfd);
    sigaction(SIGINT, &sa_int, NULL); sigaction(SIGTERM, &sa_term, NULL);
    return (@RI@){ .ok = true, .v = served };
}
"""

PRELUDE_HTTP = r"""
/* ---------- v0.4: http_get(ctx, url) y http_post(ctx, url, cuerpo, tipo) con libcurl ----------
   Solo http:// y https:// (sin redirecciones: un 3xx es Err con su código). El host de la URL debe estar en --allow net:HOST
   (o --allow net): la URL se analiza UNA vez con curl_url y curl usa ese mismo análisis (CURLOPT_CURLU), así que el host que se
   comprueba es el host al que se conecta. Límites: 16 MiB de respuesta, 10 s para conectar, 30 s en total. Ok(cuerpo) solo con
   2xx; el cuerpo debe ser UTF-8 válido (K093). Errores de red y códigos que no son 2xx: Err K097 con el motivo. */
#define K_USES_HTTP 1
#include <curl/curl.h>
#include <strings.h>
#define K_HTTP_MAX ((size_t)16 << 20)
typedef struct { unsigned char *p; size_t n, cap; bool big; } k_http_buf;
static size_t k_http_wr(char *d, size_t sz, size_t nm, void *u) {
    k_http_buf *b = (k_http_buf *)u;
    size_t n = sz * nm;
    if (b->n + n > K_HTTP_MAX) { b->big = true; return 0; }
    if (b->n + n > b->cap) {
        size_t c = b->cap ? b->cap : 4096;
        while (c < b->n + n) c *= 2;
        unsigned char *q = realloc(b->p, c);
        if (!q) { b->big = true; return 0; }
        b->p = q; b->cap = c;
    }
    memcpy(b->p + b->n, d, n);
    b->n += n;
    return n;
}
static bool k_http_inited = false;
static void k_http_fini(void) { curl_global_cleanup(); }
static bool k_net_host_ok(const char *h) {
    if (k_net_any) return true;
    for (int i = 0; i < k_net_nhosts; i++) if (strcasecmp(k_net_hosts[i], h) == 0) return true;
    return false;
}
static ktext k_http_err(const char *pre, const char *why) {
    char m[512];
    int n = snprintf(m, sizeof m, "K097: %s%s", pre, why ? why : "");
    if (n < 0) n = 0;
    if ((size_t)n >= sizeof m) n = (int)sizeof m - 1;
    return k_copy((const unsigned char *)m, n);
}
static @RT@ k_io_http(int64_t caps, ktext url, bool post, ktext body, ktext ctype) {
    if (!(caps & K_CAP_NET)) return (@RT@){ .ok = false, .err = K_ERR_TEXT("K090: capacidad denegada: el programa no recibió --allow net:HOST") };
    if (url.n <= 0 || url.n > 8192 || memchr(url.p, 0, k_sz(url.n))
        || (post && ctype.n > 0 && (ctype.n > 200 || memchr(ctype.p, 0, k_sz(ctype.n)) || memchr(ctype.p, '\n', k_sz(ctype.n))
                                   || memchr(ctype.p, '\r', k_sz(ctype.n)))))
        return (@RT@){ .ok = false, .err = K_ERR_TEXT("K097: URL o tipo de contenido no válidos") };
    if (!k_http_inited) {
        if (curl_global_init(CURL_GLOBAL_DEFAULT) != 0) return (@RT@){ .ok = false, .err = K_ERR_TEXT("K097: no se pudo iniciar libcurl") };
        k_http_inited = true; atexit(k_http_fini);
    }
    char *u = malloc(k_sz(url.n) + 1);
    if (!u) k_panic(0, "memoria agotada");
    memcpy(u, url.p, k_sz(url.n)); u[url.n] = 0;
    CURLU *h = curl_url();
    char *scheme = NULL, *host = NULL;
    @RT@ res;
    if (!h || curl_url_set(h, CURLUPART_URL, u, 0) != CURLUE_OK || curl_url_get(h, CURLUPART_SCHEME, &scheme, 0) != CURLUE_OK
        || curl_url_get(h, CURLUPART_HOST, &host, 0) != CURLUE_OK) {
        res = (@RT@){ .ok = false, .err = K_ERR_TEXT("K097: URL no válida") };
        goto out;
    }
    if (strcmp(scheme, "http") != 0 && strcmp(scheme, "https") != 0) {
        res = (@RT@){ .ok = false, .err = K_ERR_TEXT("K097: solo se admiten URLs http:// y https://") };
        goto out;
    }
    if (!k_net_host_ok(host)) {
        res = (@RT@){ .ok = false, .err = k_http_err("capacidad denegada para el host ", host) };
        goto out;
    }
    CURL *c = curl_easy_init();
    if (!c) { res = (@RT@){ .ok = false, .err = K_ERR_TEXT("K097: no se pudo iniciar libcurl") }; goto out; }
    k_http_buf b = {0};
    struct curl_slist *hd = NULL;
    char eb[CURL_ERROR_SIZE]; eb[0] = 0;
    curl_easy_setopt(c, CURLOPT_CURLU, h);
#if LIBCURL_VERSION_NUM >= 0x075500
    curl_easy_setopt(c, CURLOPT_PROTOCOLS_STR, "http,https");
#else
    curl_easy_setopt(c, CURLOPT_PROTOCOLS, (long)(CURLPROTO_HTTP | CURLPROTO_HTTPS));
#endif
    curl_easy_setopt(c, CURLOPT_FOLLOWLOCATION, 0L);
    curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 10L);
    curl_easy_setopt(c, CURLOPT_TIMEOUT, 30L);
    curl_easy_setopt(c, CURLOPT_NOPROXY, "*");
    curl_easy_setopt(c, CURLOPT_USERAGENT, "tenaxo");
    curl_easy_setopt(c, CURLOPT_ERRORBUFFER, eb);
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, k_http_wr);
    curl_easy_setopt(c, CURLOPT_WRITEDATA, &b);
    if (post) {
        char th[256];
        snprintf(th, sizeof th, "Content-Type: %.*s", (int)ctype.n, (const char *)ctype.p);
        hd = curl_slist_append(hd, th);
        curl_easy_setopt(c, CURLOPT_HTTPHEADER, hd);
        curl_easy_setopt(c, CURLOPT_POSTFIELDS, (const char *)body.p);
        curl_easy_setopt(c, CURLOPT_POSTFIELDSIZE_LARGE, (curl_off_t)body.n);
    }
    k_flush_out();
    CURLcode rc = curl_easy_perform(c);
    long code = 0;
    curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &code);
    if (b.big) res = (@RT@){ .ok = false, .err = K_ERR_TEXT("K097: respuesta demasiado grande (máx. 16 MiB)") };
    else if (rc != CURLE_OK) res = (@RT@){ .ok = false, .err = k_http_err("", eb[0] ? eb : curl_easy_strerror(rc)) };
    else if (code < 200 || code > 299) { char m[64]; snprintf(m, sizeof m, "HTTP %ld", code); res = (@RT@){ .ok = false, .err = k_http_err(m, NULL) }; }
    else if (!k_utf8_valid(b.p, (int64_t)b.n)) res = (@RT@){ .ok = false, .err = K_ERR_TEXT("K093: la respuesta no es UTF-8 válido") };
    else res = (@RT@){ .ok = true, .v = b.n ? k_copy(b.p, (int64_t)b.n) : K_EMPTY };
    free(b.p);
    curl_slist_free_all(hd);
    curl_easy_cleanup(c);
out:
    curl_free(scheme); curl_free(host);
    if (h) curl_url_cleanup(h);
    free(u);
    return res;
}
"""

PRELUDE_IO = r"""
#define K_MAX_LINE ((int64_t)16 << 20)
#ifdef __wasi__
static int k_wasi_getc(void) {      /* fgetc que espera si la tubería no bloqueante aún no tiene datos (ver k_again) */
    for (;;) {
        int c = fgetc(stdin);
        if (c != EOF || !ferror(stdin) || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) return c;
        clearerr(stdin);
        (void)k_again_fd(0, POLLIN);
    }
}
#define K_GETC() k_wasi_getc()
#else
#define K_GETC() fgetc(stdin)
#endif
static unsigned char *k_line_buf = NULL;
static int64_t k_line_cap = 0;
static void k_line_free(void) { free(k_line_buf); k_line_buf = NULL; }
/* lee una línea en un búfer reutilizable (fuera de la arena). Devuelve 0 = línea en k_line_buf[0..*np), 1 = fin de la
   entrada, 2 = línea de más de 16 MiB (el resto de la línea se descarta), 3 = error de lectura. */
static int k_read_line_raw(int64_t *np, int line) {
    k_flush_out();      /* el prompt escrito antes de leer llega a su destino */
    if (!k_line_buf) { k_line_cap = 4096; k_line_buf = malloc((size_t)k_line_cap); if (!k_line_buf) k_panic(line, "memoria agotada"); atexit(k_line_free); }
    int64_t n = 0; int c; bool big = false;
    while ((c = K_GETC()) != EOF && c != '\n') {
        if (big) continue;
        if (n > K_MAX_LINE) { big = true; continue; }       /* se admite 1 byte extra: un \r final */
        if (n == k_line_cap) {
            unsigned char *q = realloc(k_line_buf, (size_t)k_line_cap * 2);
            if (!q) k_panic(line, "memoria agotada");
            k_line_buf = q; k_line_cap *= 2;
        }
        k_line_buf[n++] = (unsigned char)c;
    }
    if (c == EOF && ferror(stdin)) return 3;       /* el error de stdin es permanente: cada lectura posterior vuelve a dar 3 */
    if (c == EOF && n == 0 && !big) return 1;
    if (big) return 2;
    if (n > 0 && k_line_buf[n - 1] == '\r') n--;
    if (n > K_MAX_LINE) return 2;
    *np = n;
    return 0;
}
/* read_line() de v0.2 (programas sin `use io`): sin comprobar UTF-8; una línea de más de 16 MiB o un error de
   lectura abortan (código 70). */
static M_Text_E k_read_line(int line) {
    int64_t n = 0;
    int st = k_read_line_raw(&n, line);
    if (st == 1) return (M_Text_E){ .has = false };
    if (st == 2) k_panic(line, "línea de entrada demasiado larga (máx. 16 MiB)");
    if (st == 3) k_panic(line, "error al leer la entrada");
    return (M_Text_E){ .has = true, .v = k_copy(k_line_buf, n) };
}
"""

PRELUDE_FNV = r"""
/* v0.11: fnv1a64(t) -> Text: la suma FNV-1a de 64 bits de los bytes de t, en 16 cifras hexadecimales en minúsculas
   (offset 0xcbf29ce484222325, primo 0x100000001b3; aritmética sin signo módulo 2^64). Pura y total. */
static ktext k_fnv1a64(ktext t) {
    uint64_t h = UINT64_C(0xcbf29ce484222325);
    for (int64_t i = 0; i < t.n; i++) { h ^= (uint64_t)(unsigned char)t.p[k_sz(i)]; h *= UINT64_C(0x100000001b3); }
    static const char hx[] = "0123456789abcdef";
    unsigned char b[16];
    for (int i = 15; i >= 0; i--) { b[i] = (unsigned char)hx[h & 15]; h >>= 4; }
    return k_copy(b, 16);
}
"""

PRELUDE_FROM_CODE = r"""
/* v0.4: from_code(cp) -> Maybe[Text]: el carácter UTF-8 del punto de código cp; None si cp no es un valor escalar Unicode
   (negativo, sustituto U+D800..U+DFFF o mayor que U+10FFFF). Pura y total. */
static M_Text_E k_from_code(int64_t cp) {
    unsigned char b[4]; int64_t n;
    if (cp < 0 || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return (M_Text_E){ .has = false };
    if (cp < 0x80) { b[0] = (unsigned char)cp; n = 1; }
    else if (cp < 0x800) { b[0] = (unsigned char)(0xC0 | (cp >> 6)); b[1] = (unsigned char)(0x80 | (cp & 0x3F)); n = 2; }
    else if (cp < 0x10000) { b[0] = (unsigned char)(0xE0 | (cp >> 12)); b[1] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F));
                             b[2] = (unsigned char)(0x80 | (cp & 0x3F)); n = 3; }
    else { b[0] = (unsigned char)(0xF0 | (cp >> 18)); b[1] = (unsigned char)(0x80 | ((cp >> 12) & 0x3F));
           b[2] = (unsigned char)(0x80 | ((cp >> 6) & 0x3F)); b[3] = (unsigned char)(0x80 | (cp & 0x3F)); n = 4; }
    return (M_Text_E){ .has = true, .v = k_copy(b, n) };
}
"""

# (v0.5) par_map: reparto de una lista entre hilos (solo en programas que lo usan; con --wasm, en un solo hilo). Cada hilo
# tiene su pila (la del límite del proceso, como el principal), su pila de señales para informar de un desbordamiento y una
# parte del límite de memoria que queda: entre todos nunca pasan del límite de Tenaxo.
PRELUDE_THREADS = r"""
#ifndef __wasi__
#include <pthread.h>
#endif
typedef struct { void (*run)(void *ctx, int64_t i); void *ctx; int64_t n; int64_t next; size_t stack; } kpar;
static void k_par_chunk(kpar *p) {
    for (;;) {
        int64_t i = __atomic_fetch_add(&p->next, 64, __ATOMIC_RELAXED);
        if (i >= p->n) return;
        int64_t e = p->n - i < 64 ? p->n : i + 64;
        for (; i < e; i++) p->run(p->ctx, i);
    }
}
#ifndef __wasi__
static void *k_par_worker(void *arg) {
    kpar *p = (kpar *)arg;
    char here; k_stack_top = &here;
    k_stack_size = p->stack;
#ifndef TENAXO_NO_SIGNALS
    stack_t ss = { .ss_sp = malloc(1 << 16), .ss_size = 1 << 16, .ss_flags = 0 };
    if (ss.ss_sp) sigaltstack(&ss, NULL);
#endif
    k_par_chunk(p);
    kb_free(&k_out);
#ifndef TENAXO_NO_SIGNALS
    if (ss.ss_sp) { stack_t off = { .ss_flags = SS_DISABLE }; sigaltstack(&off, NULL); free(ss.ss_sp); }
#endif
    return NULL;
}
#endif
static void k_par_run(void (*run)(void *, int64_t), void *ctx, int64_t n) {
    kpar p = { run, ctx, n, 0, 0 };
    int64_t nt = 1;
#ifndef __wasi__
    long cpus = sysconf(_SC_NPROCESSORS_ONLN);
    nt = cpus < 1 ? 1 : cpus > 64 ? 64 : cpus;
    if (nt > (n + 63) / 64) nt = (n + 63) / 64;
#endif
    if (nt <= 1) { k_par_chunk(&p); return; }
#ifndef __wasi__
    pthread_t th[64]; pthread_attr_t at; int64_t made = 0;
    pthread_attr_init(&at);
    p.stack = k_stack_size > ((size_t)8 << 20) ? k_stack_size : ((size_t)8 << 20);
    pthread_attr_setstacksize(&at, p.stack);
    for (int64_t t = 0; t < nt - 1; t++) { if (pthread_create(&th[made], &at, k_par_worker, &p) == 0) made++; }
    pthread_attr_destroy(&at);
    k_par_chunk(&p);                              /* el hilo principal trabaja también */
    for (int64_t t = 0; t < made; t++) pthread_join(th[t], NULL);
#endif
}
"""
# (v0.5) extern fn: conversiones entre los valores de Tenaxo y los de C (solo en programas con extern fn)
PRELUDE_FFI = r"""
#define K_FFI 1
static char *k_ffi_cstr(ktext t) {
    if (t.n > 0 && memchr(t.p, 0, (size_t)t.n)) k_panic(0, "extern fn: el texto contiene un byte nulo (C no lo puede recibir)");
    char *s = malloc((size_t)t.n + 1);
    if (!s) k_panic(0, "memoria agotada");
    if (t.n) memcpy(s, t.p, (size_t)t.n);
    s[t.n] = 0;
    return s;
}
static ktext k_ffi_text(const char *r, const char *fn) {
    char m[160];
    if (!r) { snprintf(m, sizeof m, "extern fn %s: devolvió NULL", fn); k_panic(0, m); }
    size_t n = strnlen(r, (size_t)1 << 30);
    if (n >= ((size_t)1 << 30) || !k_utf8_valid((const unsigned char *)r, (int64_t)n)) {
        snprintf(m, sizeof m, "extern fn %s: devolvió un texto que no es UTF-8 válido", fn); k_panic(0, m);
    }
    return k_copy((const unsigned char *)r, (int64_t)n);
}
static kdec k_ffi_dec(double r, const char *fn) {
    char m[160];
    if (!(r == r) || r > 1.7e26 || r < -1.7e26) { snprintf(m, sizeof m, "extern fn %s: devolvió un número que no cabe en Dec", fn); k_panic(0, m); }
    double x = r * 1e12;
    return (kdec)(x < 0 ? x - 0.5 : x + 0.5);
}
"""
PRELUDE_PARSE = r"""
static M_Int_E k_byte_at(ktext t, int64_t i) {
    if (i < 0 || i >= t.n) return (M_Int_E){ .has = false };
    return (M_Int_E){ .has = true, .v = (int64_t)t.p[k_sz(i)] };
}
static M_Int_E k_char_len(ktext t, int64_t i) {
    if (i < 0 || i >= t.n) return (M_Int_E){ .has = false };
    int l = k_u8_len(t.p + k_sz(i), t.n - i);
    return l ? (M_Int_E){ .has = true, .v = l } : (M_Int_E){ .has = false };
}
static M_Int_E k_parse_int(ktext t) {
    int64_t i = 0, v = 0; bool neg = false;
    if (t.n <= 0) return (M_Int_E){ .has = false };
    if (t.p[0] == '-') { neg = true; i = 1; if (t.n == 1) return (M_Int_E){ .has = false }; }
    for (; i < t.n; i++) {
        unsigned char c = t.p[k_sz(i)]; if (c < '0' || c > '9') return (M_Int_E){ .has = false };
        if (__builtin_mul_overflow(v, (int64_t)10, &v) || __builtin_sub_overflow(v, (int64_t)(c - '0'), &v)) return (M_Int_E){ .has = false };
    }
    if (!neg) {
        // "9223372036854775808" acumulado = INT64_MIN; sin '-' delante no es representable
        if (v == INT64_MIN) { return (M_Int_E){ .has = false }; }
        v = -v;
    }
    return (M_Int_E){ .has = true, .v = v };
}
static M_Dec_E k_parse_dec(ktext t) {
    int64_t i = 0, fd = 0; bool neg = false, dot = false, any = false; kud v = 0;
    if (t.n <= 0) return (M_Dec_E){ .has = false };
    if (t.p[0] == '-') { neg = true; i = 1; }
    for (; i < t.n; i++) {
        unsigned char c = t.p[k_sz(i)];
        if (c == '.') { if (dot || !any) return (M_Dec_E){ .has = false }; dot = true; any = false; continue; }
        if (c < '0' || c > '9') return (M_Dec_E){ .has = false };
        if (dot && ++fd > 12) return (M_Dec_E){ .has = false };
        if (__builtin_mul_overflow(v, (kud)10, &v) || __builtin_add_overflow(v, (kud)(c - '0'), &v)) return (M_Dec_E){ .has = false };
        any = true;
    }
    if (!any) return (M_Dec_E){ .has = false };
    for (; fd < 12; fd++) if (__builtin_mul_overflow(v, (kud)10, &v)) return (M_Dec_E){ .has = false };
    if (v > (kud)KD_MAX) return (M_Dec_E){ .has = false };
    return (M_Dec_E){ .has = true, .v = neg ? -(kdec)v : (kdec)v };
}
"""


