// The launcher's own tune, played by a small synthesizer. Plain C, so tools/preview.py can write it as a .wav.
#pragma once
#include <stdint.h>

enum { kRate = 48000, kVoices = 32, kEcho = 16200 };

typedef struct {
  float phase, step, level, decay, bright, left, right;
} Voice;

typedef struct {
  Voice voice[kVoices];
  float echoL[kEcho], echoR[kEcho];
  float sine[1025], noise;
  uint32_t random;
  int echoAt, slot, untilNext, nextVoice;
} Music;

void music_start(Music* m);
void music_render(Music* m, int16_t* out, int frames);  // 48 kHz stereo; loops for ever
