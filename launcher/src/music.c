// "Harbour Morning", an original tune written for this launcher (same licence as the code): 16 bars in D, 4/4, 92 bpm.
#include "music.h"

enum { kBars = 16, kSlots = kBars * 8, kSlotFrames = kRate * 60 / 92 / 2 };

// One number per eighth note, MIDI pitch; 0 = rest.
static const uint8_t kMelody[kSlots] = {
    78, 0,  0,  76, 0,  74, 0,  69,  71, 0, 0,  0, 74, 0, 0,  0,   //
    71, 0,  74, 0,  78, 0,  79, 0,   76, 0, 0,  0, 0,  0, 73, 0,   //
    81, 0,  0,  78, 0,  73, 0,  69,  74, 0, 0,  0, 78, 0, 0,  0,   //
    79, 0,  76, 0,  71, 0,  67, 0,   74, 0, 0,  0, 73, 0, 0,  0,   //
    83, 0,  0,  81, 0,  78, 0,  74,  82, 0, 0,  79, 0, 76, 0, 74,  //
    81, 0,  78, 0,  73, 0,  76, 0,   75, 0, 0,  0, 78, 0, 81, 0,   //
    79, 0,  0,  76, 0,  71, 0,  74,  73, 0, 76, 0, 79, 0, 78, 0,   //
    74, 0,  0,  0,  0,  0,  0,  0,   69, 0, 0,  0, 71, 0, 73, 0,
};

// Bass note, then four notes for the soft chords.
static const uint8_t kChords[kBars][5] = {
    {38, 57, 61, 64, 66}, {35, 57, 59, 62, 66}, {43, 59, 62, 66, 69}, {45, 57, 61, 64, 66},
    {42, 57, 61, 64, 69}, {35, 57, 62, 66, 69}, {40, 55, 59, 62, 66}, {45, 55, 59, 62, 64},
    {43, 59, 62, 66, 69}, {43, 58, 62, 64, 67}, {42, 57, 61, 64, 66}, {47, 57, 59, 63, 66},
    {40, 55, 59, 62, 64}, {45, 55, 59, 61, 64}, {38, 57, 59, 62, 66}, {45, 55, 59, 62, 64},
};

static float pitch(int midi) {
  float f = 440.0f;
  for (; midi < 69; midi++) f *= 0.943874312681694f;
  for (; midi > 69; midi--) f *= 1.0594630943592953f;
  return f;
}

// half: seconds until the note is half as loud. bright: how much of the fourth harmonic (a wooden bar's ring).
static void play(Music* m, int midi, float level, float half, float bright, float pan) {
  Voice* v = &m->voice[m->nextVoice];
  m->nextVoice = (m->nextVoice + 1) % kVoices;
  v->phase = 0;
  v->step = pitch(midi) / kRate;
  v->level = level;
  v->decay = 1.0f - 0.6931472f / (half * kRate);
  v->bright = bright;
  v->left = 1.0f - pan;
  v->right = pan;
}

static float wave(const Music* m, float phase) {
  const float at = (phase - (float)(int)phase) * 1024.0f;
  const int i = (int)at;
  return m->sine[i] + (m->sine[i + 1] - m->sine[i]) * (at - (float)i);
}

static void next_slot(Music* m) {
  const int bar = m->slot / 8, beat = m->slot % 8;
  const uint8_t* chord = kChords[bar];
  if (kMelody[m->slot]) play(m, kMelody[m->slot], 0.20f, 0.22f, 0.35f, 0.56f);
  if (beat == 0 || beat == 5) play(m, chord[0], beat ? 0.15f : 0.22f, 0.30f, 0.05f, 0.5f);
  if (beat == 3) play(m, chord[0] + 7 - (chord[0] + 7 > 50 ? 12 : 0), 0.12f, 0.25f, 0.05f, 0.5f);
  if (beat == 2 || beat == 5 || (beat == 7 && (bar & 1)))
    for (int i = 1; i < 5; i++) play(m, chord[i], 0.042f, 0.34f, 0.12f, 0.26f + 0.12f * (float)i);
  m->noise = beat & 1 ? 0.022f : beat == 2 || beat == 6 ? 0.030f : 0.012f;  // a brush on a drum
  m->slot = (m->slot + 1) % kSlots;
}

void music_start(Music* m) {
  for (uint32_t i = 0; i < sizeof(*m) / 4; i++) ((volatile uint32_t*)(void*)m)[i] = 0;
  // A rotation, step by step: no maths library needed.
  double s = 0, c = 1;
  const double ds = 0.006135884649154475, dc = 0.9999811752826011;  // sin and cos of 2 pi / 1024
  for (int i = 0; i <= 1024; i++) {
    m->sine[i] = (float)s;
    const double t = s * dc + c * ds;
    c = c * dc - s * ds;
    s = t;
  }
  m->random = 0x1234567;
}

void music_render(Music* m, int16_t* out, int frames) {
  for (int n = 0; n < frames; n++) {
    if (m->untilNext-- <= 0) {
      // A light swing: the first eighth of each pair is a little longer.
      m->untilNext = kSlotFrames + (m->slot & 1 ? -kSlotFrames / 8 : kSlotFrames / 8) - 1;
      next_slot(m);
    }
    float l = 0, r = 0;
    for (int i = 0; i < kVoices; i++) {
      Voice* v = &m->voice[i];
      if (v->level < 0.0002f) continue;
      const float attack = v->phase < 2.0f ? v->phase * 0.5f : 1.0f;  // no click at the start
      const float x = (wave(m, v->phase) + v->bright * v->level * 3.0f * wave(m, v->phase * 4.0f)) * v->level * attack;
      l += x * v->left;
      r += x * v->right;
      v->phase += v->step;
      if (v->phase > 4096.0f) v->phase -= 4094.0f;  // keeps its precision; stays above the attack
      v->level *= v->decay;
    }
    m->random = m->random * 1664525u + 1013904223u;
    const float hiss = ((float)(m->random >> 16) / 32768.0f - 1.0f) * m->noise;
    m->noise *= 0.9992f;
    l += hiss * 0.6f;
    r += hiss * 0.4f;
    const float el = m->echoL[m->echoAt], er = m->echoR[m->echoAt];
    m->echoL[m->echoAt] = l * 0.5f + er * 0.32f;  // from side to side
    m->echoR[m->echoAt] = r * 0.5f + el * 0.32f;
    m->echoAt = (m->echoAt + 1) % kEcho;
    l = (l + el * 0.42f) * 1.5f;
    r = (r + er * 0.42f) * 1.5f;
    l = l > 1 ? 1 : l < -1 ? -1 : l;
    r = r > 1 ? 1 : r < -1 ? -1 : r;
    out[n * 2] = (int16_t)(l * 32000.0f);
    out[n * 2 + 1] = (int16_t)(r * 32000.0f);
  }
}
