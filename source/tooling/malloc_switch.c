// Host heap: small blocks from fixed-size pools, everything else from newlib as before.
//
// newlib has one heap lock and keeps its free chunks in sorted bins that malloc and free walk. Over a
// session the bins fill up (17,000 free chunks after a few minutes, 60,000 after 35): the frame worker went
// from 4% to 50% of its time in _malloc_r/_free_r (round 8, basketball at 40 fps), and the GX worker and the
// game queued on the lock behind it. Here a block of up to 16 KiB comes from its size class: a free list and
// a lock of its own, the same few instructions however long the game has been running.
//
// A class takes 64 KiB slabs; s_slabClass[(address - heap start) >> 16] names the class a slab belongs to, so
// free() knows a pool block by its address alone. Slabs are never given back to newlib.
// malloc itself also no longer goes through devkitA64's memalign(32) (see GraphicsLink.cmake).
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/reent.h>
#ifndef POOL_TEST
#include <switch.h>
#endif

void* __real__malloc_r(struct _reent*, size_t);
void __real__free_r(struct _reent*, void*);
void* __real__realloc_r(struct _reent*, void*, size_t);
void* __real__calloc_r(struct _reent*, size_t, size_t);
void* __real__memalign_r(struct _reent*, size_t, size_t);

extern char* fake_heap_start;  // main_switch.cpp, __libnx_initheap

enum {
  kSlab = 64 * 1024,
  kRefill = 32,         // slabs taken from newlib at a time (2 MiB)
  kMaxPooled = 16384,
  kClasses = 8 + 7 * 4,  // 16..128 by 16, then four sizes per doubling up to 16 KiB
  kSlabs = 1 << 17,     // 8 GiB of addresses
};

typedef struct {
  Mutex lock;
  uint32_t size;
  void* free;
  char* bump;
  char* bumpEnd;
  uint32_t live;
  uint32_t slabs;
} __attribute__((aligned(64))) Pool;

static Pool s_pools[kClasses];
static uint8_t s_classOf[kMaxPooled / 16 + 1];  // by (bytes + 15) / 16
static uint8_t s_slabClass[kSlabs];             // class + 1, 0 = newlib's
static uint32_t s_ready;
static Mutex s_refillLock;
static char* s_refill;
static char* s_refillEnd;
// Handed to newlib's own functions below: the _malloc_r and _free_r calls inside them must not come back
// to the pools, because they work on newlib's chunk headers.
static struct _reent s_newlib;

static void init_tables(void) {
  mutexLock(&s_refillLock);
  if (!s_ready) {
    unsigned c = 0;
    for (uint32_t size = 16; size <= 128; size += 16) s_pools[c++].size = size;
    for (uint32_t base = 128; base < kMaxPooled; base *= 2)
      for (uint32_t k = 5; k <= 8; k++) s_pools[c++].size = base / 4 * k;
    c = 0;
    for (uint32_t i = 0; i <= kMaxPooled / 16; i++) {
      if (i * 16 > s_pools[c].size) c++;
      s_classOf[i] = (uint8_t)c;
    }
    __atomic_store_n(&s_ready, 1, __ATOMIC_RELEASE);
  }
  mutexUnlock(&s_refillLock);
}

static inline uintptr_t heap_base(void) { return (uintptr_t)fake_heap_start & ~(uintptr_t)(kSlab - 1); }

static inline Pool* pool_of(const void* p) {
  const uintptr_t slab = ((uintptr_t)p - heap_base()) >> 16;
  if (slab >= kSlabs) return NULL;
  const unsigned c = __atomic_load_n(&s_slabClass[slab], __ATOMIC_RELAXED);
  return c ? &s_pools[c - 1] : NULL;
}

// Under the pool's lock.
static int add_slab(Pool* pool) {
  mutexLock(&s_refillLock);
  if (s_refill == s_refillEnd) {
    char* block = (char*)__real__memalign_r(&s_newlib, kSlab, (size_t)kSlab * kRefill);
    if (block == NULL || (((uintptr_t)block - heap_base()) >> 16) + kRefill > kSlabs) {
      if (block != NULL) __real__free_r(&s_newlib, block);
      mutexUnlock(&s_refillLock);
      return 0;
    }
    s_refill = block;
    s_refillEnd = block + (size_t)kSlab * kRefill;
  }
  char* slab = s_refill;
  s_refill += kSlab;
  mutexUnlock(&s_refillLock);
  __atomic_store_n(&s_slabClass[((uintptr_t)slab - heap_base()) >> 16], (uint8_t)(pool - s_pools + 1),
                   __ATOMIC_RELEASE);
  pool->bump = slab;
  pool->bumpEnd = slab + kSlab / pool->size * pool->size;
  pool->slabs++;
  return 1;
}

#ifndef POOL_TEST
// Who keeps blocks of 257-1024 bytes? (Round 9: two to four a frame were never freed.) One allocation in 61 is
// followed; the ones still alive after two minutes are named in the log with the code addresses found on the
// stack, as offsets from kartpad_heap_report.
enum { kTraced = 24, kFrames = 12 };
typedef struct {
  void* p;
  uint64_t since;
  uint32_t size;
  uint32_t n;
  uintptr_t pc[kFrames];
} Traced;
static Traced s_traced[kTraced];
static uint32_t s_traceTick;
static Mutex s_traceLock;
void kartpad_heap_report(char* out, size_t bytes);

static __attribute__((noinline)) void trace_take(void* p, uint32_t size) {
  static uintptr_t codeFrom, codeTo;
  MemoryInfo info;
  u32 page;
  const uintptr_t sp = (uintptr_t)__builtin_frame_address(0);
  if (!mutexTryLock(&s_traceLock)) return;
  const uint64_t now = armGetSystemTick();
  if (codeTo == 0 && R_SUCCEEDED(svcQueryMemory(&info, &page, (u64)(uintptr_t)&kartpad_heap_report))) {
    codeFrom = info.addr;
    codeTo = info.addr + info.size;
  }
  for (int i = 0; i < kTraced; i++) {
    Traced* t = &s_traced[i];
    if (__atomic_load_n(&t->p, __ATOMIC_RELAXED) != NULL) {
      if (armTicksToNs(now - t->since) < 600ull * 1000000000ull) continue;  // an old one makes room
    }
    if (R_FAILED(svcQueryMemory(&info, &page, sp))) break;
    const uintptr_t end = sp + 1600 < info.addr + info.size ? sp + 1600 : info.addr + info.size;
    t->n = 0;
    for (uintptr_t a = (sp + 7) & ~(uintptr_t)7; a + 8 <= end && t->n < kFrames; a += 8) {
      const uintptr_t v = *(const uintptr_t*)a;
      if (v >= codeFrom && v < codeTo && (v & 3) == 0) t->pc[t->n++] = v;
    }
    t->size = size;
    t->since = now;
    __atomic_store_n(&t->p, p, __ATOMIC_RELEASE);
    break;
  }
  mutexUnlock(&s_traceLock);
}

static void trace_give(void* p) {
  for (int i = 0; i < kTraced; i++)
    if (__atomic_load_n(&s_traced[i].p, __ATOMIC_RELAXED) == p) __atomic_store_n(&s_traced[i].p, NULL, __ATOMIC_RELAXED);
}

// The next survivor, one per call; 0 when there is none.
int kartpad_heap_survivor(char* out, size_t bytes) {
  static int next;
  const uint64_t now = armGetSystemTick();
  for (int k = 0; k < kTraced; k++) {
    const Traced* t = &s_traced[next++ % kTraced];
    if (__atomic_load_n(&t->p, __ATOMIC_ACQUIRE) == NULL) continue;
    const uint64_t age = armTicksToNs(now - t->since) / 1000000000ull;
    if (age < 120) continue;
    int at = snprintf(out, bytes, "kept %llu s, %u bytes, from", (unsigned long long)age, t->size);
    for (uint32_t i = 0; i < t->n && at > 0 && (size_t)at < bytes; i++)
      at += snprintf(out + at, bytes - at, " %lld", (long long)t->pc[i] - (long long)(uintptr_t)&kartpad_heap_report);
    return 1;
  }
  return 0;
}
#endif

static void* pool_take(Pool* pool) {
  mutexLock(&pool->lock);
  void* p = pool->free;
  if (p != NULL) {
    pool->free = *(void**)p;
  } else {
    if (pool->bump == pool->bumpEnd && !add_slab(pool)) {
      mutexUnlock(&pool->lock);
      return NULL;
    }
    p = pool->bump;
    pool->bump += pool->size;
  }
  pool->live++;
  mutexUnlock(&pool->lock);
#ifndef POOL_TEST
  if (pool->size > 256 && pool->size <= 1024 && __atomic_add_fetch(&s_traceTick, 1, __ATOMIC_RELAXED) % 61 == 0)
    trace_take(p, pool->size);
#endif
  return p;
}

static void pool_give(Pool* pool, void* p) {
#ifndef POOL_TEST
  if (pool->size > 256 && pool->size <= 1024) trace_give(p);
#endif
  mutexLock(&pool->lock);
  *(void**)p = pool->free;
  pool->free = p;
  pool->live--;
  mutexUnlock(&pool->lock);
}

static inline void* take(size_t n) {
  if (!__atomic_load_n(&s_ready, __ATOMIC_ACQUIRE)) init_tables();
  return pool_take(&s_pools[s_classOf[(n + 15) >> 4]]);
}

void* __wrap__malloc_r(struct _reent* r, size_t n) {
  if (r != &s_newlib && n <= kMaxPooled) {
    void* p = take(n);
    if (p != NULL) return p;
  }
  return __real__malloc_r(r, n);
}

void __wrap__free_r(struct _reent* r, void* p) {
  if (p == NULL) return;
  if (r != &s_newlib) {
    Pool* pool = pool_of(p);
    if (pool != NULL) {
      pool_give(pool, p);
      return;
    }
  }
  __real__free_r(r, p);
}

void* __wrap__calloc_r(struct _reent* r, size_t count, size_t size) {
  size_t n;
  if (r != &s_newlib && !__builtin_mul_overflow(count, size, &n) && n <= kMaxPooled) {
    void* p = take(n);
    if (p != NULL) return memset(p, 0, n);
  }
  void* p = __real__calloc_r(&s_newlib, count, size);
  if (p == NULL) r->_errno = ENOMEM;
  return p;
}

void* __wrap__memalign_r(struct _reent* r, size_t align, size_t n) {
  // Page-aligned blocks (thread stacks, memory given to the GPU) stay newlib's.
  if (r != &s_newlib && align < 4096 && (align & (align - 1)) == 0 && n <= kMaxPooled) {
    if (align <= 16) return __wrap__malloc_r(r, n);
    if (!__atomic_load_n(&s_ready, __ATOMIC_ACQUIRE)) init_tables();
    const size_t least = n > align ? n : align;
    for (unsigned c = s_classOf[(least + 15) >> 4]; c < kClasses; c++) {
      if ((s_pools[c].size & (align - 1)) != 0) continue;
      void* p = pool_take(&s_pools[c]);
      if (p != NULL) return p;
      break;
    }
  }
  void* p = __real__memalign_r(&s_newlib, align, n);
  if (p == NULL) r->_errno = ENOMEM;
  return p;
}

void* __wrap__realloc_r(struct _reent* r, void* p, size_t n) {
  if (r != &s_newlib) {
    if (p == NULL) return __wrap__malloc_r(r, n);
    Pool* pool = pool_of(p);
    if (pool != NULL) {
      if (n == 0) {
        pool_give(pool, p);
        return NULL;
      }
      if (n <= pool->size && (n > pool->size / 2 || pool->size <= 64)) return p;
      void* q = __wrap__malloc_r(r, n);
      if (q == NULL) return NULL;
      memcpy(q, p, n < pool->size ? n : pool->size);
      pool_give(pool, p);
      return q;
    }
  }
  void* q = __real__realloc_r(&s_newlib, p, n);
  if (q == NULL && n != 0) r->_errno = ENOMEM;
  return q;
}

#ifndef POOL_TEST
void* __wrap_malloc(size_t n) {
  if (n <= kMaxPooled) {
    void* p = take(n);
    if (p != NULL) return p;
  }
  return __real__malloc_r(_REENT, n);
}
#endif

// For the [dk] log: what is live in the pools, and the five classes that hold the most.
void kartpad_heap_report(char* out, size_t bytes) {
  uint32_t live[kClasses];
  uint64_t liveBytes = 0, slabs = 0;
  for (unsigned c = 0; c < kClasses; c++) {
    live[c] = __atomic_load_n(&s_pools[c].live, __ATOMIC_RELAXED);
    liveBytes += (uint64_t)live[c] * s_pools[c].size;
    slabs += __atomic_load_n(&s_pools[c].slabs, __ATOMIC_RELAXED);
  }
  int at = snprintf(out, bytes, "pools %llu of %llu MiB used; most:", (unsigned long long)(liveBytes >> 20),
                    (unsigned long long)(slabs * kSlab >> 20));
  for (int n = 0; n < 5 && at > 0 && (size_t)at < bytes; n++) {
    unsigned best = 0;
    for (unsigned c = 1; c < kClasses; c++)
      if ((uint64_t)live[c] * s_pools[c].size > (uint64_t)live[best] * s_pools[best].size) best = c;
    at += snprintf(out + at, bytes - at, " %ux%u", live[best], s_pools[best].size);
    live[best] = 0;
  }
}
