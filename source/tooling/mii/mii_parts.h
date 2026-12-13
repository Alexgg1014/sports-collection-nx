// Turns the Mii face and hair parts every Switch has (system archive 0100000000000802) into the file the Wii games
// read them from, RFL_Res.dat. It runs on the player's own console, so nobody needs that file from anywhere else.
// No libnx in here: test_mii_parts.c runs the same code on a PC.
#pragma once
#include <stddef.h>
#include <stdint.h>

enum { kMiiBc4 = 3, kMiiBc5 = 4, kMiiAstc4x4 = 6 };

// shape = ShapeMid.dat, texture = NXTextureMidSRGB.dat. Returns a new block of *bytes bytes, or NULL.
uint8_t* mii_parts_make(const uint8_t* shape, size_t shapeBytes, const uint8_t* texture, size_t textureBytes, size_t* bytes);
uint8_t* mii_texture_read(const uint8_t* data, size_t bytes, int w, int h, int format);
