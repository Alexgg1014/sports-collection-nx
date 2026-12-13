// PC build of the Switch runtime, to reproduce boot problems without the console. Same natives as
// platform/switch/wsports_wiimote.cpp (so the same translation fits), with no controller at all:
// every channel reports "no controller". The Switch Mii sync is a no-op here.
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "abi_bridge.h"
#include "guest_interrupt_context.h"
#include "hle_stubs.h"
#include "memory.h"
#include "ppc_runtime.h"

namespace {
constexpr uint32_t kStatusSize = 0xF0, kRawSize = 0x42;
constexpr uint32_t kDevType = 0x5C, kWpadErr = 0x5D, kRawDev = 0x28, kRawErr = 0x29;

void Zero(uint32_t a, uint32_t size) {
  for (uint32_t o = 0; o < size; ++o) Memory::Write8(a + o, 0);
}
}  // namespace

// Channel 0 is a bare Wii Remote lying still that presses A for 0.1 s every 2 s (RESORT_PC_PRESS_A=0
// turns it off), so the boot screens advance without anyone at the PC. Other channels: no controller.
namespace {
bool PcRemote(uint32_t chan) {
  static const bool on = [] {
    const char* v = std::getenv("RESORT_PC_PRESS_A");
    return v == nullptr || v[0] != '0';
  }();
  return on && chan == 0;
}

uint32_t PcHold() {
  const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                      std::chrono::steady_clock::now().time_since_epoch()).count();
  return (ms % 2000) < 100 ? 0x0800u : 0u;  // WPAD_BUTTON_A
}

void WriteFloat(uint32_t a, float v) {
  uint32_t bits;
  std::memcpy(&bits, &v, 4);
  Memory::Write32(a, bits);
}
}  // namespace

extern "C" bool WsportsProbe(uint32_t chan, uint32_t* type) {
  if (!PcRemote(chan)) return false;
  if (type) *type = 0;  // WPAD_DEV_CORE
  return true;
}
extern "C" bool WsportsOnGuestThread() { return true; }
extern "C" int WsportsToastLines(char (*)[64], int) { return 0; }
extern "C" void WsportsSyncMiis() {}

extern "C" int32_t KPADReadEx_HLE(uint32_t chan, uint32_t buf, uint32_t len, uint32_t errPtr, uint32_t) {
  if (buf == 0 || len == 0) return 0;
  Zero(buf, kStatusSize);
  if (!PcRemote(chan)) {
    Memory::Write8(buf + kDevType, 0xFD);
    Memory::Write8(buf + kWpadErr, 0xFF);
    if (errPtr) Memory::Write32(errPtr, static_cast<uint32_t>(-2));
    return 0;
  }
  static uint32_t prev = 0;
  const uint32_t hold = PcHold();
  Memory::Write32(buf + 0x00, hold);
  Memory::Write32(buf + 0x04, hold & ~prev);
  Memory::Write32(buf + 0x08, prev & ~hold);
  prev = hold;
  WriteFloat(buf + 0x0C, 0.0f);   // acc: lying face up
  WriteFloat(buf + 0x10, -1.0f);
  WriteFloat(buf + 0x14, 0.0f);
  WriteFloat(buf + 0x18, 1.0f);   // acc value
  WriteFloat(buf + 0x34, 1.0f);   // horizon
  WriteFloat(buf + 0x48, 2.0f);   // dist
  Memory::Write8(buf + kDevType, 0);
  Memory::Write8(buf + kWpadErr, 0);
  Memory::Write8(buf + 0x5E, 2);  // pointer valid, at the centre
  Memory::Write8(buf + 0x5F, 2);  // WPAD_FMT_CORE_ACC_DPD
  if (errPtr) Memory::Write32(errPtr, 0);
  return 1;
}
PPC_NATIVE_OVERRIDE(800CBEA0, KPADReadEx_HLE, int32_t,
                    (uint32_t chan, uint32_t buf, uint32_t len, uint32_t errPtr, uint32_t keepLast),
                    (chan, buf, len, errPtr, keepLast));

extern "C" void KPADGetUnifiedWpadStatus_HLE(uint32_t, uint32_t dst, uint32_t count) {
  if (dst == 0) return;
  for (uint32_t i = 0; i < count && i < 16; ++i) {
    Zero(dst + i * kRawSize, kRawSize);
    Memory::Write8(dst + i * kRawSize + kRawDev, 0xFD);
    Memory::Write8(dst + i * kRawSize + kRawErr, 0xFF);
  }
}
PPC_NATIVE_OVERRIDE_VOID(800CDC40, KPADGetUnifiedWpadStatus_HLE, (uint32_t chan, uint32_t dst, uint32_t count),
                         (chan, dst, count));

extern "C" uint32_t WPADGetMplsStatus_HLE(uint32_t) { return 0; }
PPC_NATIVE_OVERRIDE(80024390, WPADGetMplsStatus_HLE, uint32_t, (uint32_t chan), (chan));

extern "C" int32_t WPADControlMpls_HLE(uint32_t chan, uint32_t, uint32_t callback) {
  if (callback != 0 && TranslatedFunctionRegistry::FindByAddressPtr(callback)) {
    GuestInterruptCallbackContext call;
    call.get()->gpr[3] = chan;
    call.get()->gpr[4] = static_cast<uint32_t>(-1);
    InvokeIndirectCpu(callback, call.get());
  }
  return -1;
}
PPC_NATIVE_OVERRIDE(80025570, WPADControlMpls_HLE, int32_t, (uint32_t chan, uint32_t mode, uint32_t callback),
                    (chan, mode, callback));

extern "C" void WPADGetMplsCalibration_HLE(uint32_t, uint32_t, uint32_t) {}
PPC_NATIVE_OVERRIDE_VOID(800258E0, WPADGetMplsCalibration_HLE, (uint32_t chan, uint32_t fast, uint32_t slow),
                         (chan, fast, slow));

extern "C" uint32_t WPADIsDpdEnabled_HLE(uint32_t chan) { return PcRemote(chan) ? 1u : 0u; }
PPC_NATIVE_OVERRIDE(80023040, WPADIsDpdEnabled_HLE, uint32_t, (uint32_t chan), (chan));
