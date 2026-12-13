// PC test input. A wsports_script.txt next to the executable plays a scripted Wii Remote: each line is
// "seconds x y buttons", pointer in KPAD units, buttons in hex, held until the next line. Without that
// file the first gamepad, a DualSense for instance, is a Wii Remote and Nunchuk:
//   gyro or right stick: pointer | R3: recentre | Cross: A | Circle or R2: B | Square: 1 | Triangle: 2
//   Options: + | Create: - | PS: Home | D-pad: D-pad | left stick: Nunchuk stick | L1: C
//   L2: Nunchuk Z | controller motion: remote motion | R1, Touchpad: punch or swing with either hand
// Nothing here reaches the Switch build.
#include <SDL3/SDL.h>

#include <algorithm>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <vector>

#include "hle_stubs.h"
#include "memory.h"
#include "ppc_runtime.h"

namespace {
constexpr uint32_t kStatusSize = 0xF0;
constexpr float kGravity = 9.80665f;
enum : uint32_t {
  kBtnLeft = 0x0001, kBtnRight = 0x0002, kBtnDown = 0x0004, kBtnUp = 0x0008, kBtnPlus = 0x0010,
  kBtn2 = 0x0100, kBtn1 = 0x0200, kBtnB = 0x0400, kBtnA = 0x0800, kBtnMinus = 0x1000, kBtnZ = 0x2000,
  kBtnC = 0x4000, kBtnHome = 0x8000,
};
using Clock = std::chrono::steady_clock;

struct Step { float time, x, y; uint32_t buttons; };
std::vector<Step> g_steps;
bool g_loaded = false;
uint32_t g_previous = 0;
Clock::time_point g_start;

struct Pad {
  SDL_Gamepad* gamepad = nullptr;
  Clock::time_point nextSearch{}, lastRead{};
  float x = 0, y = 0;
  float punch = 0;
} g_pad;

void Load() {
  if (g_loaded) return;
  g_loaded = true;
  g_start = Clock::now();
  std::FILE* f = std::fopen("wsports_script.txt", "r");
  if (!f) {
    if (!SDL_InitSubSystem(SDL_INIT_GAMEPAD)) std::fprintf(stderr, "[input] no gamepad support: %s\n", SDL_GetError());
    return;
  }
  Step s{};
  while (std::fscanf(f, "%f %f %f %x", &s.time, &s.x, &s.y, &s.buttons) == 4) g_steps.push_back(s);
  std::fclose(f);
}

void FindGamepad() {
  const auto now = Clock::now();
  if (g_pad.gamepad || now < g_pad.nextSearch) return;
  g_pad.nextSearch = now + std::chrono::seconds(1);
  int count = 0;
  SDL_JoystickID* ids = SDL_GetGamepads(&count);
  if (ids && count > 0) {
    g_pad.gamepad = SDL_OpenGamepad(ids[0]);
    if (g_pad.gamepad) {
      SDL_SetGamepadSensorEnabled(g_pad.gamepad, SDL_SENSOR_GYRO, true);
      SDL_SetGamepadSensorEnabled(g_pad.gamepad, SDL_SENSOR_ACCEL, true);
      std::fprintf(stderr, "[input] %s is the Wii Remote\n", SDL_GetGamepadName(g_pad.gamepad));
    }
  }
  SDL_free(ids);
}

float Stick(SDL_GamepadAxis axis) {
  const float value = SDL_GetGamepadAxis(g_pad.gamepad, axis) / 32767.0f;
  return std::fabs(value) < 0.15f ? 0.0f : value;
}

void WriteFloat(uint32_t a, float v) { Memory::Write32(a, std::bit_cast<uint32_t>(v)); }
void WriteVec(uint32_t a, float x, float y, float z) {
  WriteFloat(a, x);
  WriteFloat(a + 4, y);
  WriteFloat(a + 8, z);
}

void Clear(uint32_t buf) {
  for (uint32_t o = 0; o < kStatusSize; o += 4) Memory::Write32(buf + o, 0);
}

void WriteCommon(uint32_t buf, uint32_t hold, float x, float y) {
  Memory::Write32(buf + 0x00, hold);
  Memory::Write32(buf + 0x04, hold & ~g_previous);
  Memory::Write32(buf + 0x08, g_previous & ~hold);
  g_previous = hold;
  WriteFloat(buf + 0x20, x);
  WriteFloat(buf + 0x24, y);
  WriteFloat(buf + 0x34, 1.0f);
  WriteFloat(buf + 0x48, 2.0f);
  Memory::Write8(buf + 0x5E, 2);
}

void ReadScript(uint32_t buf) {
  const float now = std::chrono::duration<float>(Clock::now() - g_start).count();
  Step current = g_steps.front();
  for (const Step& s : g_steps) {
    if (s.time > now) break;
    current = s;
  }
  // Bit 16 of a step is a punch: a forward thrust on both hands for as long as it lasts.
  const bool punch = (current.buttons & 0x10000) != 0;
  const float phase = punch ? std::fmod(now - current.time, 0.3f) / 0.3f : 0.0f;
  const float thrust = punch ? 3.0f * std::sin(phase * 6.2832f) : 0.0f;
  WriteCommon(buf, current.buttons & 0xFFFF, current.x, current.y);
  WriteVec(buf + 0x0C, 0.0f, -1.0f, thrust);
  WriteFloat(buf + 0x18, std::sqrt(1.0f + thrust * thrust));
  Memory::Write8(buf + 0x5C, 1);  // Boxing refuses to start without a Nunchuk
  Memory::Write8(buf + 0x5F, 5);
  WriteVec(buf + 0x68, 0.0f, -1.0f, -thrust);
  WriteFloat(buf + 0x74, std::sqrt(1.0f + thrust * thrust));
}

void ReadPad(uint32_t buf) {
  SDL_Gamepad* p = g_pad.gamepad;
  const auto now = Clock::now();
  const float dt = std::min(std::chrono::duration<float>(now - g_pad.lastRead).count(), 0.1f);
  g_pad.lastRead = now;

  float gyro[3]{}, acc[3]{0.0f, kGravity, 0.0f};
  SDL_GetGamepadSensorData(p, SDL_SENSOR_GYRO, gyro, 3);
  SDL_GetGamepadSensorData(p, SDL_SENSOR_ACCEL, acc, 3);
  const auto rate = [](float v) { return std::fabs(v) < 0.03f ? 0.0f : v; };
  g_pad.x += (-rate(gyro[1]) / 0.6f + Stick(SDL_GAMEPAD_AXIS_RIGHTX) * 1.4f) * dt;
  g_pad.y += (-rate(gyro[0]) / 0.45f + Stick(SDL_GAMEPAD_AXIS_RIGHTY) * 1.4f) * dt;
  g_pad.x = std::clamp(g_pad.x, -1.2f, 1.2f);
  g_pad.y = std::clamp(g_pad.y, -1.2f, 1.2f);

  const auto button = [p](SDL_GamepadButton b) { return SDL_GetGamepadButton(p, b); };
  if (button(SDL_GAMEPAD_BUTTON_RIGHT_STICK)) g_pad.x = g_pad.y = 0;
  uint32_t hold = 0;
  if (button(SDL_GAMEPAD_BUTTON_SOUTH)) hold |= kBtnA;
  if (button(SDL_GAMEPAD_BUTTON_EAST) || SDL_GetGamepadAxis(p, SDL_GAMEPAD_AXIS_RIGHT_TRIGGER) > 10000) hold |= kBtnB;
  if (button(SDL_GAMEPAD_BUTTON_WEST)) hold |= kBtn1;
  if (button(SDL_GAMEPAD_BUTTON_NORTH)) hold |= kBtn2;
  if (button(SDL_GAMEPAD_BUTTON_START)) hold |= kBtnPlus;
  if (button(SDL_GAMEPAD_BUTTON_BACK)) hold |= kBtnMinus;
  if (button(SDL_GAMEPAD_BUTTON_GUIDE)) hold |= kBtnHome;
  if (button(SDL_GAMEPAD_BUTTON_DPAD_UP)) hold |= kBtnUp;
  if (button(SDL_GAMEPAD_BUTTON_DPAD_DOWN)) hold |= kBtnDown;
  if (button(SDL_GAMEPAD_BUTTON_DPAD_LEFT)) hold |= kBtnLeft;
  if (button(SDL_GAMEPAD_BUTTON_DPAD_RIGHT)) hold |= kBtnRight;
  if (button(SDL_GAMEPAD_BUTTON_LEFT_SHOULDER)) hold |= kBtnC;
  if (SDL_GetGamepadAxis(p, SDL_GAMEPAD_AXIS_LEFT_TRIGGER) > 10000) hold |= kBtnZ;

  // A punch: a short forward thrust, from a button, for players without room to swing the pad.
  const bool punching = button(SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER) || button(SDL_GAMEPAD_BUTTON_TOUCHPAD);
  g_pad.punch = punching ? std::min(g_pad.punch + dt * 8.0f, 1.0f) : 0.0f;
  const float thrust = punching ? 3.0f * std::sin(g_pad.punch * 6.2832f) : 0.0f;

  WriteCommon(buf, hold, g_pad.x, g_pad.y);
  const float ax = acc[0] / kGravity, ay = -acc[1] / kGravity, az = acc[2] / kGravity + thrust;
  WriteVec(buf + 0x0C, ax, ay, az);
  WriteFloat(buf + 0x18, std::sqrt(ax * ax + ay * ay + az * az));
  Memory::Write8(buf + 0x5C, 1);  // a Nunchuk is attached
  Memory::Write8(buf + 0x5F, 5);
  WriteFloat(buf + 0x60, Stick(SDL_GAMEPAD_AXIS_LEFTX));
  WriteFloat(buf + 0x64, -Stick(SDL_GAMEPAD_AXIS_LEFTY));
  WriteVec(buf + 0x68, 0.0f, -1.0f, thrust);
  WriteFloat(buf + 0x74, std::sqrt(1.0f + thrust * thrust));
}
}  // namespace

extern "C" bool WsportsProbe(uint32_t chan, uint32_t* type) {
  Load();
  if (chan != 0) return false;
  if (!g_steps.empty()) {
    if (type) *type = 1;
    return true;
  }
  FindGamepad();
  if (!g_pad.gamepad) return false;
  if (type) *type = 1;  // WPAD_DEV_FREESTYLE
  return true;
}

extern "C" int32_t KPADReadEx_HLE(uint32_t chan, uint32_t buf, uint32_t len, uint32_t errPtr, uint32_t) {
  uint32_t type = 0;
  if (buf == 0 || len == 0 || !WsportsProbe(chan, &type)) {
    if (buf != 0 && len != 0) {
      Clear(buf);
      Memory::Write8(buf + 0x5C, 0xFD);
      Memory::Write8(buf + 0x5D, 0xFF);
    }
    if (errPtr) Memory::Write32(errPtr, static_cast<uint32_t>(-2));
    return 0;
  }
  Clear(buf);
  if (g_steps.empty()) ReadPad(buf);
  else ReadScript(buf);
  if (errPtr) Memory::Write32(errPtr, 0);
  return 1;
}
PPC_NATIVE_OVERRIDE(800DB150, KPADReadEx_HLE, int32_t,
                    (uint32_t chan, uint32_t buf, uint32_t len, uint32_t errPtr, uint32_t keepLast),
                    (chan, buf, len, errPtr, keepLast));

extern "C" uint32_t WPADIsDpdEnabled_HLE(uint32_t chan) {
  uint32_t type = 0;
  return WsportsProbe(chan, &type) ? 1u : 0u;
}
PPC_NATIVE_OVERRIDE(800E5A80, WPADIsDpdEnabled_HLE, uint32_t, (uint32_t chan), (chan));
