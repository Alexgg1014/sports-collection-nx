// See mii_parts.h. The console's shapes have more detail than the Wii's fixed buffers hold, so the larger ones are
// thinned out (edge collapses in order of least visible change) until they fit; the rest only changes format.
// The layout of the Wii file was learned from a real one and from the SMGCommunity/Petari documentation of the library.
#include "mii_parts.h"

#include <math.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

enum { kHairFile = 2400 };  // per hairstyle, so that all of them fit the file
enum { kShapes = 857, kShapeTable = 0x6C, kTextures = 327, kTextureTable = 100, kMaxVertex = 400, kMaxTriangle = 600, kMaxFile = 686372 };  // no larger than the original

// ---- output, big-endian
typedef struct {
  uint8_t* p;
  size_t size, room;
  bool full;
} Out;

static void put(Out* o, const void* data, size_t n) {
  if (o->size + n > o->room) {
    o->full = true;
    return;
  }
  if (data) memcpy(o->p + o->size, data, n);
  else memset(o->p + o->size, 0, n);
  o->size += n;
}
static void put8(Out* o, unsigned v) { put(o, (uint8_t[]){(uint8_t)v}, 1); }
static void put16(Out* o, unsigned v) { put(o, (uint8_t[]){(uint8_t)(v >> 8), (uint8_t)v}, 2); }
static void set32(uint8_t* p, uint32_t v) {
  p[0] = (uint8_t)(v >> 24);
  p[1] = (uint8_t)(v >> 16);
  p[2] = (uint8_t)(v >> 8);
  p[3] = (uint8_t)v;
}
static uint32_t get32(const uint8_t* p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint16_t get16(const uint8_t* p) { return (uint16_t)(p[0] | p[1] << 8); }

// ---- input: both archives are a table of gzip streams
typedef struct {
  const uint8_t *shape, *texture;
  size_t shapeBytes, textureBytes;
} Source;

static uint8_t* unpack(const uint8_t* file, size_t bytes, const uint8_t* entry, uint32_t* size) {
  const uint32_t at = get32(entry), full = get32(entry + 4), packed = get32(entry + 8);
  if (!full || full > 1u << 22 || at > bytes || packed > bytes - at) return NULL;
  uint8_t* out = malloc(full);
  z_stream z = {.next_in = (Bytef*)(file + at), .avail_in = packed, .next_out = out, .avail_out = full};
  if (!out || inflateInit2(&z, 47) != Z_OK) {
    free(out);
    return NULL;
  }
  const int rc = inflate(&z, Z_FINISH);
  inflateEnd(&z);
  if (rc != Z_STREAM_END || z.total_out != full) {
    free(out);
    return NULL;
  }
  *size = full;
  return out;
}

// ---- meshes
typedef struct {
  int16_t v[3];
} Vec;
typedef struct {
  uint16_t p[3], n[3], t[3];
} Triangle;
typedef struct {
  Vec p[kMaxVertex], n[kMaxVertex], t[kMaxVertex];  // t uses two
  int points, normals, coords, triangles;
  Triangle tri[kMaxTriangle];
  bool uv;
  double q[kMaxVertex][10];
  int mirror[kMaxVertex];  // the same point on the other side, or -1
  bool even;               // every point has one
  double cost[kMaxVertex];  // the cheapest way to remove each point, and where it goes
  int to[kMaxVertex];
  bool known[kMaxVertex];
} Mesh;

static float half(uint16_t h) {
  const int e = h >> 10 & 31, m = h & 1023;
  const float v = e ? ldexpf((float)(1024 + m), e - 25) : ldexpf((float)m, -24);
  return h & 0x8000 ? -v : v;
}

static int16_t fixed(float v, float scale) {
  v *= scale;
  return (int16_t)lrintf(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
}

static int weld(Vec* list, int* count, Vec v) {
  for (int i = 0; i < *count; i++)
    if (!memcmp(&list[i], &v, sizeof v)) return i;
  list[*count] = v;
  return (*count)++;
}

// Returns false on a damaged file. A shape the console does not have gives an empty mesh.
static bool mesh_read(const Source* s, int index, bool uv, Mesh* m) {
  memset(m, 0, sizeof *m);
  m->uv = uv;
  const uint8_t* e = s->shape + kShapeTable + index * 88;
  if (!get32(e + 4)) return true;
  uint32_t size = 0;
  uint8_t* d = unpack(s->shape, s->shapeBytes, e, &size);
  if (!d) return false;
  uint32_t at[12];  // positions, normals, coordinates, 2 unused; their sizes; triangle list and its size
  for (int i = 0; i < 12; i++) at[i] = get32(e + 16 + i * 4);
  const uint32_t n = at[5] / 8, corners = at[11] / 2;
  bool good = n && n <= kMaxVertex && corners % 3 == 0 && corners / 3 <= kMaxTriangle && at[0] <= size && at[5] <= size - at[0] && at[1] <= size &&
              n * 4 <= size - at[1] && at[10] <= size && at[11] <= size - at[10] && (!uv || (at[2] <= size && n * 4 <= size - at[2]));
  uint16_t p[kMaxVertex], k[kMaxVertex], t[kMaxVertex];
  for (uint32_t i = 0; good && i < n; i++) {
    Vec v = {{0}};
    for (int c = 0; c < 3; c++) v.v[c] = fixed(half(get16(d + at[0] + i * 8 + (uint32_t)c * 2)), 256);
    p[i] = (uint16_t)weld(m->p, &m->points, v);
    const uint32_t packed = get32(d + at[1] + i * 4);
    float f[3], length = 0;
    for (int c = 0; c < 3; c++) {
      const int q = (int)(packed >> (c * 10) & 1023);
      f[c] = (float)(q & 512 ? q - 1024 : q);
      length += f[c] * f[c];
    }
    length = sqrtf(length);
    for (int c = 0; c < 3; c++) v.v[c] = length > 0 ? fixed(f[c] / length, 16384) : 0;
    k[i] = (uint16_t)weld(m->n, &m->normals, v);
    if (uv) {
      v = (Vec){{fixed(half(get16(d + at[2] + i * 4)), 8192), fixed(half(get16(d + at[2] + i * 4 + 2)), 8192), 0}};
      t[i] = (uint16_t)weld(m->t, &m->coords, v);
    }
  }
  for (uint32_t i = 0; good && i < corners; i += 3) {
    Triangle r = {{0}, {0}, {0}};
    for (int c = 0; c < 3; c++) {  // the Wii's front side is the other one
      const uint16_t v = get16(d + at[10] + (i + 2 - (uint32_t)c) * 2);
      if (v >= n) {
        good = false;
        break;
      }
      r.p[c] = p[v];
      r.n[c] = k[v];
      r.t[c] = uv ? t[v] : 0;
    }
    if (r.p[0] != r.p[1] && r.p[1] != r.p[2] && r.p[0] != r.p[2]) m->tri[m->triangles++] = r;
  }
  free(d);
  return good;
}

typedef struct {
  int points, normals, coords;
} Count;

static Count mesh_count(const Mesh* m) {
  bool p[kMaxVertex] = {0}, n[kMaxVertex] = {0}, t[kMaxVertex] = {0};
  Count c = {0, 0, 0};
  for (int i = 0; i < m->triangles; i++)
    for (int k = 0; k < 3; k++) {
      const Triangle* r = &m->tri[i];
      if (!p[r->p[k]]) { p[r->p[k]] = true; c.points++; }
      if (!n[r->n[k]]) { n[r->n[k]] = true; c.normals++; }
      if (m->uv && !t[r->t[k]]) { t[r->t[k]] = true; c.coords++; }
    }
  return c;
}

static void cross(const Mesh* m, const uint16_t p[3], double out[3]) {
  double a[3], b[3];
  for (int c = 0; c < 3; c++) {
    a[c] = (m->p[p[1]].v[c] - m->p[p[0]].v[c]) / 256.0;
    b[c] = (m->p[p[2]].v[c] - m->p[p[0]].v[c]) / 256.0;
  }
  out[0] = a[1] * b[2] - a[2] * b[1];
  out[1] = a[2] * b[0] - a[0] * b[2];
  out[2] = a[0] * b[1] - a[1] * b[0];
}

static int corner(const Triangle* r, int p) { return r->p[0] == p ? 0 : r->p[1] == p ? 1 : r->p[2] == p ? 2 : -1; }

static void plane(double q[10], const double n[3], const Vec* at, double weight) {
  const double v[4] = {n[0], n[1], n[2], -(n[0] * at->v[0] + n[1] * at->v[1] + n[2] * at->v[2]) / 256.0};
  for (int i = 0, k = 0; i < 4; i++)
    for (int j = i; j < 4; j++) q[k++] += v[i] * v[j] * weight;
}

static int edge_users(const Mesh* m, int a, int b) {
  int n = 0;
  for (int i = 0; i < m->triangles; i++) n += corner(&m->tri[i], a) >= 0 && corner(&m->tri[i], b) >= 0;
  return n;
}

static void mesh_prepare(Mesh* m) {
  memset(m->known, 0, sizeof m->known);
  memset(m->q, 0, sizeof m->q);
  for (int i = 0; i < m->triangles; i++) {
    const Triangle* r = &m->tri[i];
    double n[3];
    cross(m, r->p, n);
    const double length = sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
    if (length <= 0) continue;
    for (int c = 0; c < 3; c++) n[c] /= length;
    for (int k = 0; k < 3; k++) plane(m->q[r->p[k]], n, &m->p[r->p[0]], length / 6);
    for (int k = 0; k < 3; k++) {  // an open border keeps its line
      const int a = r->p[k], b = r->p[(k + 1) % 3];
      if (edge_users(m, a, b) != 1) continue;
      double e[3], w[3];
      for (int c = 0; c < 3; c++) e[c] = (m->p[b].v[c] - m->p[a].v[c]) / 256.0;
      w[0] = e[1] * n[2] - e[2] * n[1];
      w[1] = e[2] * n[0] - e[0] * n[2];
      w[2] = e[0] * n[1] - e[1] * n[0];
      const double l = sqrt(w[0] * w[0] + w[1] * w[1] + w[2] * w[2]);
      if (l <= 0) continue;
      for (int c = 0; c < 3; c++) w[c] /= l;
      plane(m->q[a], w, &m->p[a], l * l);
      plane(m->q[b], w, &m->p[a], l * l);
    }
  }
  m->even = true;
  for (int i = 0; i < m->points; i++) {
    m->mirror[i] = -1;
    for (int j = 0; j < m->points && m->mirror[i] < 0; j++)
      if (abs(m->p[i].v[0] + m->p[j].v[0]) < 8 && abs(m->p[i].v[1] - m->p[j].v[1]) < 8 && abs(m->p[i].v[2] - m->p[j].v[2]) < 8) m->mirror[i] = j;
    if (m->mirror[i] < 0) m->even = false;
  }
}

// How far the face may come out at a point of the mask (the layer with eyes and mouth, drawn just above it).
static bool under_mask(const Mesh* m, const uint16_t p[3], const Mesh* mask) {
  const Vec *a = &m->p[p[0]], *b = &m->p[p[1]], *c = &m->p[p[2]];
  const double area = (double)(b->v[0] - a->v[0]) * (c->v[1] - a->v[1]) - (double)(c->v[0] - a->v[0]) * (b->v[1] - a->v[1]);
  if (fabs(area) < 1) return true;
  for (int i = 0; i < mask->points; i++) {
    const Vec* v = &mask->p[i];
    const double u = ((double)(v->v[0] - a->v[0]) * (c->v[1] - a->v[1]) - (double)(c->v[0] - a->v[0]) * (v->v[1] - a->v[1])) / area;
    const double w = ((double)(b->v[0] - a->v[0]) * (v->v[1] - a->v[1]) - (double)(v->v[0] - a->v[0]) * (b->v[1] - a->v[1])) / area;
    if (u < 0 || w < 0 || u + w > 1) continue;
    const double z = a->v[2] + u * (b->v[2] - a->v[2]) + w * (c->v[2] - a->v[2]);
    if (z > 0 && z > v->v[2] - 16) return false;  // 1/16 of a unit
  }
  return true;
}

// The cost of moving point u onto its neighbour v, or a negative number when that would damage the shape.
static double collapse_cost(const Mesh* m, int u, int v, const Mesh* mask) {
  const double x[4] = {m->p[v].v[0] / 256.0, m->p[v].v[1] / 256.0, m->p[v].v[2] / 256.0, 1};
  double cost = 0, length = 0;
  for (int i = 0, k = 0; i < 4; i++)
    for (int j = i; j < 4; j++, k++) cost += (m->q[u][k] + m->q[v][k]) * x[i] * x[j] * (i == j ? 1 : 2);
  for (int c = 0; c < 3; c++) {
    const double d = (m->p[u].v[c] - m->p[v].v[c]) / 256.0;
    length += d * d;
  }
  bool nearU[kMaxVertex] = {0}, nearV[kMaxVertex] = {0};
  int shared = 0, common = 0, borderU = 0;
  for (int i = 0; i < m->triangles; i++) {
    const Triangle* r = &m->tri[i];
    const int cu = corner(r, u), cv = corner(r, v);
    if (cu >= 0)
      for (int k = 0; k < 3; k++) nearU[r->p[k]] = true;
    if (cv >= 0)
      for (int k = 0; k < 3; k++) nearV[r->p[k]] = true;
    if (cu >= 0 && cv >= 0) shared++;
    if (cu < 0 || cv >= 0) continue;
    uint16_t p[3] = {r->p[0], r->p[1], r->p[2]};
    double before[3], after[3];
    cross(m, p, before);
    p[cu] = (uint16_t)v;
    cross(m, p, after);
    const double lb = sqrt(before[0] * before[0] + before[1] * before[1] + before[2] * before[2]);
    const double la = sqrt(after[0] * after[0] + after[1] * after[1] + after[2] * after[2]);
    if (la < 1e-3 || (lb > 1e-3 && before[0] * after[0] + before[1] * after[1] + before[2] * after[2] < 0.3 * la * lb)) return -1;
    if (mask && !under_mask(m, p, mask)) return -1;
  }
  for (int i = 0; i < m->points; i++) common += i != u && i != v && nearU[i] && nearV[i];
  if (!shared || common > shared) return -1;
  for (int i = 0; i < m->points; i++)
    if (i != u && nearU[i] && edge_users(m, u, i) == 1) borderU++;
  if (borderU && shared != 1) return -1;  // a border point only moves along its border
  return cost + 1e-4 * length;
}

static int closest(const Mesh* m, int v, const Vec* list, uint16_t (*get)(const Triangle*, int), int old, int other) {
  int best = -1;
  double least = 1e30;
  for (int pass = 0; pass < 2 && best < 0; pass++)  // first the triangles on the moved edge: they keep seams together
    for (int i = 0; i < m->triangles; i++) {
      const Triangle* r = &m->tri[i];
      const int c = corner(r, v), cu = corner(r, other);
      if (c < 0 || (!pass && (cu < 0 || get(r, cu) != old))) continue;
      const int id = get(r, c);
      double d = 0;
      for (int k = 0; k < 3; k++) d += (double)(list[id].v[k] - list[old].v[k]) * (list[id].v[k] - list[old].v[k]);
      if (d < least) {
        least = d;
        best = id;
      }
    }
  return best < 0 ? old : best;
}
static uint16_t normal_of(const Triangle* r, int c) { return r->n[c]; }
static uint16_t coord_of(const Triangle* r, int c) { return r->t[c]; }

static void collapse(Mesh* m, int u, int v) {
  uint16_t normals[kMaxVertex], coords[kMaxVertex];
  for (int i = 0; i < m->triangles; i++) {
    const int c = corner(&m->tri[i], u);
    if (c < 0) continue;
    normals[m->tri[i].n[c]] = (uint16_t)closest(m, v, m->n, normal_of, m->tri[i].n[c], u);
    if (m->uv) coords[m->tri[i].t[c]] = (uint16_t)closest(m, v, m->t, coord_of, m->tri[i].t[c], u);
  }
  int kept = 0;
  for (int i = 0; i < m->triangles; i++) {
    Triangle r = m->tri[i];
    const int c = corner(&r, u);
    if (c >= 0) {
      if (corner(&r, v) >= 0) continue;
      r.p[c] = (uint16_t)v;
      r.n[c] = normals[r.n[c]];
      if (m->uv) r.t[c] = coords[r.t[c]];
    }
    m->tri[kept++] = r;
  }
  m->triangles = kept;
  for (int k = 0; k < 10; k++) m->q[v][k] += m->q[u][k];
  bool near[kMaxVertex] = {0};  // costs change for the neighbours and their neighbours
  for (int i = 0; i < m->triangles; i++)
    if (corner(&m->tri[i], v) >= 0)
      for (int k = 0; k < 3; k++) near[m->tri[i].p[k]] = true;
  for (int i = 0; i < m->triangles; i++)
    if (near[m->tri[i].p[0]] || near[m->tri[i].p[1]] || near[m->tri[i].p[2]])
      for (int k = 0; k < 3; k++) m->known[m->tri[i].p[k]] = false;
  m->known[u] = m->known[v] = false;
}

static double cheapest(Mesh* m, const Mesh* mask, int* u, int* v) {
  double best = -1;
  for (int a = 0; a < m->points; a++) {
    if (!m->known[a]) {
      m->known[a] = true;
      m->cost[a] = -1;
      bool near[kMaxVertex] = {0};
      for (int i = 0; i < m->triangles; i++)
        if (corner(&m->tri[i], a) >= 0)
          for (int k = 0; k < 3; k++) near[m->tri[i].p[k]] = true;
      for (int b = 0; b < m->points; b++) {
        if (b == a || !near[b]) continue;
        const double cost = collapse_cost(m, a, b, mask);
        if (cost >= 0 && (m->cost[a] < 0 || cost < m->cost[a])) {
          m->cost[a] = cost;
          m->to[a] = b;
        }
      }
    }
    if (m->cost[a] >= 0 && (best < 0 || m->cost[a] < best)) {
      best = m->cost[a];
      *u = a;
      *v = m->to[a];
    }
  }
  return best;
}

// Makes the two most similar normals (or texture coordinates) one. Returns how different they were.
static double merge_closest(Mesh* m, bool coords, bool apply) {
  bool used[kMaxVertex] = {0};
  Vec* list = coords ? m->t : m->n;
  const int count = coords ? m->coords : m->normals;
  for (int i = 0; i < m->triangles; i++)
    for (int k = 0; k < 3; k++) used[coords ? m->tri[i].t[k] : m->tri[i].n[k]] = true;
  double least = 1e30;
  int a = -1, b = -1;
  for (int i = 0; i < count; i++)
    for (int j = i + 1; used[i] && j < count; j++) {
      if (!used[j]) continue;
      double d = 0;
      for (int k = 0; k < 3; k++) d += (double)(list[i].v[k] - list[j].v[k]) * (list[i].v[k] - list[j].v[k]);
      if (d < least) {
        least = d;
        a = i;
        b = j;
      }
    }
  if (a < 0) return 1e30;
  for (int i = 0; apply && i < m->triangles; i++)
    for (int k = 0; k < 3; k++) {
      uint16_t* id = coords ? &m->tri[i].t[k] : &m->tri[i].n[k];
      if (*id == b) *id = (uint16_t)a;
    }
  return sqrt(least) / (coords ? 8192 : 16384);
}

// ---- triangle strips
typedef struct {
  uint8_t kind[255], length[255];
  int count, corners;
  struct {
    uint16_t p, n, t;
  } c[kMaxTriangle * 3];
} Strips;

static bool same(const Triangle* r, int i, const Triangle* s, int j) { return r->p[i] == s->p[j] && r->n[i] == s->n[j] && r->t[i] == s->t[j]; }

static bool strips_make(const Mesh* m, Strips* out) {
  static int8_t link[kMaxTriangle][3];      // which corner of the neighbour across edge k starts the shared edge
  static int16_t neighbour[kMaxTriangle][3];
  static uint8_t used[kMaxTriangle];        // 1 = in a strip, 2 = in the strip being tried, 3 = for the list at the end
  static uint16_t path[256], best[256];
  memset(used, 0, sizeof used);
  out->count = out->corners = 0;
  for (int i = 0; i < m->triangles; i++)
    for (int k = 0; k < 3; k++) {
      neighbour[i][k] = -1;
      for (int j = 0; j < m->triangles && neighbour[i][k] < 0; j++)
        for (int l = 0; j != i && l < 3; l++)
          if (same(&m->tri[i], k, &m->tri[j], (l + 1) % 3) && same(&m->tri[i], (k + 1) % 3, &m->tri[j], l)) {
            neighbour[i][k] = (int16_t)j;
            link[i][k] = (int8_t)l;
            break;
          }
    }
  int left = m->triangles;
  while (left) {
    int start = -1, fewest = 9;
    for (int i = 0; i < m->triangles; i++) {
      if (used[i]) continue;
      int n = 0;
      for (int k = 0; k < 3; k++) n += neighbour[i][k] >= 0 && !used[neighbour[i][k]];
      if (n < fewest) {
        fewest = n;
        start = i;
      }
    }
    int longest = 0;
    for (int first = 0; first < 3; first++) {
      // path: triangle * 4 + the corner that is new in the strip (for the first one, the corner it starts with)
      int n = 0, t = start;
      path[n++] = (uint16_t)(start * 4 + first);
      used[start] = 2;
      int edge = (first + 1) % 3;  // the edge the next triangle shares
      for (bool odd = true; n < 253; odd = !odd) {
        const int next = neighbour[t][edge];
        if (next < 0 || used[next]) break;
        const int l = link[t][edge], fresh = (l + 2) % 3;
        path[n++] = (uint16_t)(next * 4 + fresh);
        used[next] = 2;
        t = next;
        // the next shared edge joins the newest corner and the newer of the two others
        edge = odd ? fresh : (fresh + 2) % 3;
      }
      for (int i = 0; i < n; i++) used[path[i] >> 2] = 0;
      if (n > longest) {
        longest = n;
        memcpy(best, path, sizeof(path[0]) * (size_t)n);
      }
    }
    if (longest < 2) {
      used[start] = 3;
      left--;
      continue;
    }
    if (out->count >= 250) return false;
    out->kind[out->count] = 0x98;
    out->length[out->count++] = (uint8_t)(longest + 2);
    for (int i = 0; i < longest; i++) {
      const Triangle* r = &m->tri[best[i] >> 2];
      const int c = best[i] & 3;
      used[best[i] >> 2] = 1;
      for (int k = 0; k < (i ? 1 : 3); k++) {
        const int q = (c + k) % 3;
        out->c[out->corners].p = r->p[q];
        out->c[out->corners].n = r->n[q];
        out->c[out->corners++].t = r->t[q];
      }
    }
    left -= longest;
  }
  for (int i = 0, inList = 0; i < m->triangles; i++) {
    if (used[i] != 3) continue;
    if (!inList || out->length[out->count - 1] > 249) {
      if (out->count >= 255) return false;
      out->kind[out->count] = 0x90;
      out->length[out->count++] = 0;
      inList = 1;
    }
    out->length[out->count - 1] = (uint8_t)(out->length[out->count - 1] + 3);
    for (int k = 0; k < 3; k++) {
      out->c[out->corners].p = m->tri[i].p[k];
      out->c[out->corners].n = m->tri[i].n[k];
      out->c[out->corners++].t = m->tri[i].t[k];
    }
  }
  return true;
}

// What the strips take in the game's draw buffer.
static int draw_bytes(const Mesh* m, Strips* s) {
  if (!m->triangles) return 0;
  if (!strips_make(m, s)) return 1 << 20;
  return (s->count * 3 + s->corners * (m->uv ? 3 : 2) + 31) & ~31;
}

// Thins the meshes out until together they fit the buffers the game has for them, and `file` bytes.
static bool fit(Mesh* const* m, int count, Count room, int draw, int file, const Mesh* mask, Strips* s) {
  for (int i = 0; i < count; i++) mesh_prepare(m[i]);
  for (int step = 0; step < 4000; step++) {
    Count sum = {0, 0, 0};
    for (int i = 0; i < count; i++) {
      const Count c = mesh_count(m[i]);
      sum.points += c.points;
      sum.normals += c.normals;
      sum.coords += c.coords;
    }
    const bool points = sum.points <= room.points, normals = sum.normals <= room.normals, coords = sum.coords <= room.coords;
    if (points && normals && coords) {
      int bytes = 0;
      for (int i = 0; i < count; i++) bytes += draw_bytes(m[i], s);
      if (bytes <= draw && bytes + sum.points * 6 + sum.normals * 6 + sum.coords * 4 <= file) return true;
    } else if (points) {  // similar normals and coordinates can be shared without changing the shape
      int which = -1;
      double least = coords ? 0.35 : 0.01;
      for (int i = 0; i < count; i++) {
        const double d = merge_closest(m[i], !coords, false);
        if (d < least) {
          least = d;
          which = i;
        }
      }
      if (which >= 0) {
        merge_closest(m[which], !coords, true);
        continue;
      }
    }
    int which = -1, u = 0, v = 0;
    double least = 0;
    for (int i = 0; i < count; i++) {
      int a = 0, b = 0;
      const double c = cheapest(m[i], mask, &a, &b);
      if (c >= 0 && (which < 0 || c < least)) {
        least = c;
        which = i;
        u = a;
        v = b;
      }
    }
    if (which < 0) return false;
    Mesh* x = m[which];
    const int mu = x->mirror[u], mv = x->mirror[v];
    collapse(x, u, v);
    if (x->even && mu != u && mu != v && mv != u && mu != mv && edge_users(x, mu, mv) && collapse_cost(x, mu, mv, mask) >= 0) collapse(x, mu, mv);
  }
  return false;
}

static void mesh_write(Out* o, const char magic[4], const float* head, const Mesh* m, Strips* s) {
  put(o, magic, 4);
  for (int i = 0; head && i < 9; i++) {
    uint32_t bits;
    uint8_t b[4];
    memcpy(&bits, &head[i], 4);
    set32(b, bits);
    put(o, b, 4);
  }
  if (!m->triangles || !strips_make(m, s)) {
    put(o, NULL, m->uv ? 7 : 5);
    return;
  }
  uint16_t map[3][kMaxVertex];
  const Vec* const lists[3] = {m->p, m->n, m->t};
  for (int l = 0; l < (m->uv ? 3 : 2); l++) {
    bool used[kMaxVertex] = {0};
    int n = 0;
    for (int i = 0; i < s->corners; i++) used[l == 0 ? s->c[i].p : l == 1 ? s->c[i].n : s->c[i].t] = true;
    for (int i = 0; i < kMaxVertex; i++)
      if (used[i]) map[l][i] = (uint16_t)n++;
    put16(o, (unsigned)n);
    for (int i = 0; i < kMaxVertex; i++)
      for (int k = 0; used[i] && k < (l == 2 ? 2 : 3); k++) put16(o, (uint16_t)lists[l][i].v[k]);
  }
  put8(o, (unsigned)s->count);
  for (int i = 0, c = 0; i < s->count; i++) {
    put8(o, s->length[i]);
    put8(o, s->kind[i]);
    for (int k = 0; k < s->length[i]; k++, c++) {
      put8(o, map[0][s->c[c].p]);
      put8(o, map[1][s->c[c].n]);
      if (m->uv) put8(o, map[2][s->c[c].t]);
    }
  }
}

// ---- pictures
enum { kI4 = 0, kIA4 = 2, kRGB5A3 = 5 };

typedef struct {
  int w, h;
  uint8_t* px;
} Picture;

static Picture picture_read(const Source* s, int index) {
  Picture p = {0, 0, NULL};
  const uint8_t* e = s->texture + kTextureTable + index * 28;
  uint32_t size = 0;
  uint8_t* d = unpack(s->texture, s->textureBytes, e, &size);
  if (!d) return p;
  p.w = get16(e + 20);
  p.h = get16(e + 22);
  if (p.w && p.h && p.w <= 1024 && p.h <= 1024 && e[24] >= kMiiBc4 && e[24] <= kMiiAstc4x4) p.px = mii_texture_read(d, size, p.w, p.h, e[24]);
  free(d);
  return p;
}

// The average of the pixels one smaller pixel covers.
static void sample(const Picture* p, int w, int h, int x, int y, int out[4]) {
  const int fx = p->w / w, fy = p->h / h;
  for (int c = 0; c < 4; c++) {
    int sum = 0;
    for (int j = 0; j < fy; j++)
      for (int i = 0; i < fx; i++) sum += p->px[((y * fy + j) * p->w + x * fx + i) * 4 + c];
    out[c] = (sum + fx * fy / 2) / (fx * fy);
  }
}

static void texture_head(Out* o, int format, int w, int h, int wrapS, int wrapT) {
  put8(o, (unsigned)format);
  put8(o, format == kI4 ? 0 : 2);
  put16(o, (unsigned)w);
  put16(o, (unsigned)h);
  put8(o, (unsigned)wrapS);
  put8(o, (unsigned)wrapT);
  put(o, NULL, 12);
  put8(o, 1);  // linear filters
  put8(o, 1);
  put(o, (uint8_t[]){0, 0, 1, 0, 0, 0}, 6);  // one size, no smaller copies
  put(o, (uint8_t[]){0, 0, 0, 32}, 4);
}

// GX keeps pictures in small tiles. get() gives the four channels a Wii picture expects.
typedef void (*Pixel)(const void* from, int w, int h, int x, int y, int out[4]);

static void texture_write(Out* o, int format, int w, int h, int wrapS, int wrapT, Pixel get, const void* from) {
  texture_head(o, format, w, h, wrapS, wrapT);
  const int tw = format == kRGB5A3 ? 4 : 8, th = format == kI4 ? 8 : 4;
  for (int ty = 0; ty < h; ty += th)
    for (int tx = 0; tx < w; tx += tw)
      for (int y = ty; y < ty + th; y++) {
        unsigned pair = 0;
        for (int x = tx; x < tx + tw; x++) {
          int c[4] = {0, 0, 0, 0};
          if (x < w && y < h) get(from, w, h, x, y, c);
          if (format == kRGB5A3) {
            if (c[3] >= 239) put16(o, 0x8000u | (unsigned)((c[0] * 31 + 127) / 255 << 10 | (c[1] * 31 + 127) / 255 << 5 | (c[2] * 31 + 127) / 255));
            else put16(o, (unsigned)((c[3] * 7 + 127) / 255 << 12 | (c[0] * 15 + 127) / 255 << 8 | (c[1] * 15 + 127) / 255 << 4 | (c[2] * 15 + 127) / 255));
          } else if (format == kIA4) {
            put8(o, (unsigned)((c[3] * 15 + 127) / 255 << 4 | (c[0] * 15 + 127) / 255));
          } else {
            pair = pair << 4 | (unsigned)((c[0] * 15 + 127) / 255);
            if (x & 1) put8(o, pair & 255);
          }
        }
      }
}

static void plain_pixel(const void* from, int w, int h, int x, int y, int out[4]) {
  const Picture* p = from;
  if (p->px) sample(p, w, h, x, y, out);
}
static void cap_pixel(const void* from, int w, int h, int x, int y, int out[4]) {
  out[0] = 255;
  plain_pixel(from, w, h, x, y, out);
}
static void glass_pixel(const void* from, int w, int h, int x, int y, int out[4]) {
  const Picture* p = from;
  out[0] = 255;
  if (!p->px) return;
  sample(p, w, h, x, y, out);
  out[3] = out[1];  // brightness in red, cover in green
}
// The face picture holds its cover in green and its green in alpha.
typedef struct {
  Picture colour, lines;
} Face;
static void face_pixel(const void* from, int w, int h, int x, int y, int out[4]) {
  const Face* f = from;
  int c[4];
  if (f->colour.px) {
    sample(&f->colour, w, h, x, y, c);
    out[0] = c[0];
    out[1] = c[3];
    out[2] = c[2];
    out[3] = c[1];
  } else if (f->lines.px) {
    sample(&f->lines, w, h, x, y, c);
    out[1] = c[0];
  }
}

static bool symmetric(const Picture* p) {
  int off = 0;
  for (int y = 0; y < p->h; y++)
    for (int x = 0; x < p->w / 2; x++) off += abs(p->px[(y * p->w + x) * 4] - p->px[(y * p->w + p->w - 1 - x) * 4]) > 64;
  return off < p->w * p->h / 200;
}

// ---- the file
enum { kBeard, kEye, kBrow, kFace, kFaceTexture, kForehead, kGlass, kGlassTexture, kHair, kMask, kMole, kMouth, kMustache, kNose, kNoseLine, kNoseLineTexture, kCap, kCapTexture, kSections };
static const uint8_t kItems[kSections] = {4, 50, 24, 8, 12, 72, 1, 10, 72, 8, 2, 25, 4, 12, 12, 12, 72, 72};
static const int kFirstShape[kSections] = {[kBeard] = 0, [kFace] = 4, [kForehead] = 292, [kGlass] = 820, [kHair] = 556, [kMask] = 16, [kNose] = 821, [kNoseLine] = 839, [kCap] = 28};
static const char kMagic[kSections][5] = {[kBeard] = "berd", [kFace] = "face", [kForehead] = "frhd", [kGlass] = "glas", [kHair] = "hair", [kMask] = "mask", [kNose] = "nose", [kNoseLine] = "nsln", [kCap] = "cap_"};

typedef struct {
  Source source;
  Mesh mesh, second, third;
  Strips strips;
  Out hair[72 * 3];  // cap, hair and forehead share their buffers, so they are made together
} Work;

static bool make_hair(Work* w, int style) {
  Mesh* const set[3] = {&w->mesh, &w->second, &w->third};
  const int section[3] = {kCap, kHair, kForehead};
  for (int i = 0; i < 3; i++)
    if (!mesh_read(&w->source, kFirstShape[section[i]] + style, i == 0, set[i])) return false;
  if (!fit(set, 3, (Count){173, 246, 95}, 0x540, kHairFile, NULL, &w->strips)) return false;
  for (int i = 0; i < 3; i++) {
    Out* o = &w->hair[style * 3 + i];
    *o = (Out){malloc(8192), 0, 8192, false};
    if (!o->p) return false;
    mesh_write(o, kMagic[section[i]], NULL, set[i], &w->strips);
    if (o->full) return false;
  }
  return true;
}

static bool write_texture(Work* w, Out* o, int section, int i) {
  static const uint8_t colour[12] = {0, 1, 6, 9, 0, 0, 0, 0, 0, 10, 0, 0}, lines[12] = {0, 0, 0, 0, 5, 2, 3, 7, 8, 0, 9, 11};
  const Source* s = &w->source;
  Picture p = {0, 0, NULL};
  int at = 0;
  bool empty = false;  // some slots are empty on both consoles
  switch (section) {
    case kEye: at = 132 + (i < 48 ? i : i + 12); break;  // the last two are for winking and surprised faces
    case kBrow: at = 194 + i; empty = i == 23; break;
    case kMouth: at = 266 + (i < 24 ? i : 36); break;
    case kMustache: at = 303 + i; empty = i == 0; break;
    case kMole: at = 264 + i; empty = i == 0; break;
    case kGlassTexture: at = 244 + (i < 9 ? i : 14); empty = i == 0; break;
    case kNoseLineTexture: at = 309 + i; break;
    case kCapTexture: at = i; empty = true; break;
    case kFaceTexture: {
      Face f = {{0, 0, NULL}, {0, 0, NULL}};
      if (colour[i]) f.colour = picture_read(s, 232 + colour[i]);
      if (lines[i]) f.lines = picture_read(s, 220 + lines[i]);
      const bool good = (!colour[i] || f.colour.px) && (!lines[i] || f.lines.px);
      if (good) texture_write(o, kRGB5A3, 64, 128, 2, 0, face_pixel, &f);
      free(f.colour.px);
      free(f.lines.px);
      return good;
    }
  }
  p = picture_read(s, at);
  if (!p.px && !empty) return false;
  switch (section) {
    case kEye: texture_write(o, kRGB5A3, 38, 32, 0, 0, plain_pixel, &p); break;
    case kMouth: texture_write(o, kRGB5A3, 44, 32, 0, 0, plain_pixel, &p); break;
    case kBrow: texture_write(o, kI4, 36, 32, 0, 0, plain_pixel, &p); break;
    case kMustache: texture_write(o, kI4, 32, 64, 2, 0, plain_pixel, &p); break;
    case kMole: texture_write(o, kI4, 16, 16, 0, 0, plain_pixel, &p); break;
    case kGlassTexture: texture_write(o, kIA4, 64, 64, 2, 0, glass_pixel, &p); break;
    case kNoseLineTexture: {
      const bool mirrored = symmetric(&p);
      if (mirrored) {  // one half is enough, at twice the detail
        for (int y = 0; y < p.h; y++) memmove(p.px + y * (p.w / 2) * 4, p.px + y * p.w * 4, (size_t)p.w / 2 * 4);
        p.w /= 2;
      }
      texture_write(o, kI4, 32, 64, mirrored ? 2 : 0, 0, plain_pixel, &p);
      break;
    }
    case kCapTexture: {
      const bool small = !p.px || p.w < 32, wide = p.px && p.w > p.h;
      texture_write(o, kI4, small ? 8 : wide ? 64 : 32, small ? 8 : wide ? 16 : 64, small ? 0 : 1, small ? 0 : 1, cap_pixel, &p);
      break;
    }
  }
  free(p.px);
  return true;
}

static bool write_shape(Work* w, Out* o, int section, int i) {
  // The game's buffers less the 32 bytes a draw list must leave free.
  static const struct {
    Count room;
    int draw;
  } limit[kSections] = {[kBeard] = {{40, 68, 0}, 0x140}, [kFace] = {{66, 66, 115}, 0x2C0}, [kMask] = {{88, 86, 176}, 0x360},
                        [kNose] = {{23, 23, 0}, 0xA0},   [kNoseLine] = {{6, 2, 7}, 0x40},  [kGlass] = {{4, 1, 4}, 0x20}};
  const bool uv = section == kFace || section == kMask || section == kNoseLine || section == kGlass;
  float head[9];
  if (!mesh_read(&w->source, kFirstShape[section] + i, uv, &w->mesh)) return false;
  Mesh* m = &w->mesh;
  if (section == kFace) {
    // Where hair, nose and beard sit; the Wii has nose, beard, hair.
    const uint8_t* e = w->source.shape + kShapeTable + kShapes * 88 + (2484 - 108) * 4 + i * 36;
    for (int k = 0; k < 9; k++) {
      const uint32_t bits = get32(e + (k + 3) % 9 * 4);
      memcpy(&head[k], &bits, 4);
    }
    if (!mesh_read(&w->source, kFirstShape[kMask] + i, true, &w->second)) return false;
  }
  if (section == kNoseLine || section == kGlass) {  // flat: one normal
    m->n[0] = (Vec){{0, 0, 16384}};
    m->normals = 1;
    for (int t = 0; t < m->triangles; t++) m->tri[t].n[0] = m->tri[t].n[1] = m->tri[t].n[2] = 0;
  }
  if (section == kNoseLine) {
    Picture p = picture_read(&w->source, 309 + i);
    if (!p.px) return false;
    if (symmetric(&p))
      for (int k = 0; k < m->coords; k++) m->t[k].v[0] = (int16_t)(m->t[k].v[0] * 2);
    free(p.px);
    // The one with nostrils is two rectangles. Starting the lower one where the upper one ends (nothing is drawn in
    // between) lets them share corners, as there is room for seven.
    if (mesh_count(m).coords > 7)
      for (int k = 0; k < 2; k++) {
        const int t0 = (int)(0.85f * 8192), t1 = (int)(0.75f * 8192);
        for (int c = 0; !k && c < m->points; c++)
          if (abs(m->p[c].v[1] + 880) < 20) m->p[c].v[1] = -615;
        for (int c = 0; c < m->coords; c++) {
          if (abs(m->t[c].v[1] - t0) < 20) m->t[c].v[1] = (int16_t)t1;
          m->t[c].v[0] = (int16_t)(lrintf((float)m->t[c].v[0] / 8192 * 20) * 8192 / 20);
        }
        for (int t = 0; t < m->triangles; t++)
          for (int c = 0; c < 3; c++)
            for (int q = 0; q < m->coords; q++)
              if (!memcmp(&m->t[q], &m->t[m->tri[t].t[c]], sizeof(Vec))) {
                m->tri[t].t[c] = (uint16_t)q;
                break;
              }
      }
  }
  if (!fit(&m, 1, limit[section].room, limit[section].draw, 1 << 20, section == kFace ? &w->second : NULL, &w->strips)) return false;
  mesh_write(o, kMagic[section], section == kFace ? head : NULL, m, &w->strips);
  return true;
}

uint8_t* mii_parts_make(const uint8_t* shape, size_t shapeBytes, const uint8_t* texture, size_t textureBytes, size_t* bytes) {
  // Only the two layouts this was written for.
  if (shapeBytes < kShapeTable + kShapes * 88 + 2484 * 4 || memcmp(shape, "NFSR\1\0\0\0", 8) || get32(shape + 8) != shapeBytes) return NULL;
  if (textureBytes < kTextureTable + kTextures * 28 || memcmp(texture, "NFTR\1\0\0\0", 8) || get32(texture + 8) != textureBytes) return NULL;
  if (get32(shape + kShapeTable + 88) != kShapeTable + kShapes * 88 + 2484 * 4) return NULL;
  Work* w = calloc(1, sizeof *w);
  Out o = {malloc(kMaxFile), 0, kMaxFile, false};
  bool good = w && o.p;
  if (good) {
    w->source = (Source){shape, texture, shapeBytes, textureBytes};
    put16(&o, kSections);
    put16(&o, 0x039D);
    put(&o, NULL, kSections * 4);
  }
  for (int i = 0; good && i < 72; i++) good = make_hair(w, i);
  for (int section = 0; good && section < kSections; section++) {
    const int count = kItems[section];
    const size_t start = o.size, table = start + 4, data = table + ((size_t)count + 1) * 4;
    size_t largest = 0;
    set32(o.p + 4 + section * 4, (uint32_t)start);
    put16(&o, (unsigned)count);
    put(&o, NULL, 2 + ((size_t)count + 1) * 4);
    for (int i = 0; good && i < count; i++) {
      const size_t before = o.size;
      const int group = section == kCap ? 0 : section == kHair ? 1 : section == kForehead ? 2 : -1;
      if (group >= 0) put(&o, w->hair[i * 3 + group].p, w->hair[i * 3 + group].size);
      else if (kMagic[section][0]) good = write_shape(w, &o, section, i);
      else good = write_texture(w, &o, section, i);
      if (o.full) good = false;
      if (!good) break;
      if (o.size - before > largest) largest = o.size - before;
      set32(o.p + table + ((size_t)i + 1) * 4, (uint32_t)(o.size - data));
    }
    o.p[start + 2] = (uint8_t)(largest >> 8);
    o.p[start + 3] = (uint8_t)largest;
  }
  put(&o, NULL, 64);  // the game reads whole blocks of 32 bytes
  if (o.full) good = false;
  if (w)
    for (int i = 0; i < 72 * 3; i++) free(w->hair[i].p);
  free(w);
  if (!good) {
    free(o.p);
    return NULL;
  }
  *bytes = o.size;
  return o.p;
}
