// The Updates tab of the players menu: the version installed and the newest one on the installer's page.
//
// Same check as the launcher's (launcher/src/update.c): the installer writes the version it built into
// switch/wiisports-launcher/version.json, the page publishes the current one. The games are built from each
// player's own disc, so nothing is downloaded: the menu only says what is out. The game uses no network, so
// the sockets are opened for the check and closed after it, on a thread of its own.
#include <atomic>
#include <cstdio>
#include <cstring>

#include <curl/curl.h>
#include <switch.h>

#include "wsports_menu.h"

namespace {

constexpr const char* kInstalledPath = "sdmc:/switch/wiisports-launcher/version.json";
constexpr const char* kVersionUrl = "https://youlax.github.io/sports-collection-nx/install/version.json";

std::atomic<int> g_state{kWsportsUpdateIdle};
Mutex g_lock;
char g_installed[32] = "", g_newest[32] = "", g_notes[160] = "";
bool g_installedRead = false;
Thread g_thread;
bool g_threadCreated = false;

// The string value of "key" in a small flat JSON object, enough for version.json. ASCII only: the menu's font has no more.
bool JsonString(const char* json, const char* key, char* out, size_t size) {
  char quoted[40];
  std::snprintf(quoted, sizeof(quoted), "\"%s\"", key);
  const char* p = std::strstr(json, quoted);
  if (!p) return false;
  p = std::strchr(p + std::strlen(quoted), ':');
  if (!p) return false;
  p = std::strchr(p, '"');
  if (!p) return false;
  ++p;
  size_t n = 0;
  while (*p && *p != '"' && n + 1 < size) {
    const char c = *p++;
    out[n++] = (c >= 32 && c < 127) ? c : ' ';
  }
  out[n] = 0;
  return *p == '"';
}

void ReadInstalled() {
  if (g_installedRead) return;
  g_installedRead = true;
  std::FILE* f = std::fopen(kInstalledPath, "r");
  if (!f) return;
  char text[512] = "";
  const size_t n = std::fread(text, 1, sizeof(text) - 1, f);
  text[n] = 0;
  std::fclose(f);
  JsonString(text, "version", g_installed, sizeof(g_installed));
}

struct Buffer {
  char data[4096];
  size_t size;
};

size_t Sink(char* p, size_t size, size_t count, void* user) {
  Buffer* b = static_cast<Buffer*>(user);
  const size_t n = size * count;
  if (b->size + n >= sizeof(b->data)) return 0;  // far larger than version.json: stop
  std::memcpy(b->data + b->size, p, n);
  b->size += n;
  b->data[b->size] = 0;
  return n;
}

void CheckMain(void*) {
  static Buffer body;
  body.size = 0;
  body.data[0] = 0;
  long status = 0;
  const bool sockets = R_SUCCEEDED(socketInitializeDefault());
  if (sockets && curl_global_init(CURL_GLOBAL_DEFAULT) == CURLE_OK) {
    if (CURL* curl = curl_easy_init()) {
      curl_easy_setopt(curl, CURLOPT_URL, kVersionUrl);
      curl_easy_setopt(curl, CURLOPT_FOLLOWLOCATION, 1L);
      curl_easy_setopt(curl, CURLOPT_TIMEOUT, 10L);
      curl_easy_setopt(curl, CURLOPT_CONNECTTIMEOUT, 6L);
      curl_easy_setopt(curl, CURLOPT_USERAGENT, "sports-collection-game");
      curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, Sink);
      curl_easy_setopt(curl, CURLOPT_WRITEDATA, &body);
      const CURLcode rc = curl_easy_perform(curl);
      if (rc == CURLE_OK) curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &status);
      else std::fprintf(stderr, "[update] check failed: %s\n", curl_easy_strerror(rc));
      curl_easy_cleanup(curl);
    }
    curl_global_cleanup();
  }
  if (sockets) socketExit();
  char newest[32] = "", notes[160] = "";
  const bool ok = status == 200 && JsonString(body.data, "version", newest, sizeof(newest));
  if (ok) JsonString(body.data, "notes", notes, sizeof(notes));
  mutexLock(&g_lock);
  if (ok) {
    std::snprintf(g_newest, sizeof(g_newest), "%s", newest);
    std::snprintf(g_notes, sizeof(g_notes), "%s", notes);
  }
  mutexUnlock(&g_lock);
  std::fprintf(stderr, "[update] status %ld, newest %s\n", status, ok ? newest : "?");
  g_state = ok ? kWsportsUpdateDone : kWsportsUpdateFailed;
}

}  // namespace

extern "C" void WsportsUpdateCheck() {
  if (g_state == kWsportsUpdateChecking) return;
  if (g_threadCreated) {
    threadWaitForExit(&g_thread);
    threadClose(&g_thread);
    g_threadCreated = false;
  }
  g_state = kWsportsUpdateChecking;
  if (R_FAILED(threadCreate(&g_thread, CheckMain, nullptr, nullptr, 0x40000, 0x3B, -2))) {
    g_state = kWsportsUpdateFailed;
    return;
  }
  g_threadCreated = true;
  if (R_FAILED(threadStart(&g_thread))) g_state = kWsportsUpdateFailed;
}

extern "C" int WsportsUpdateInfo(char* installed, char* newest, char* notes, int notesSize) {
  mutexLock(&g_lock);
  ReadInstalled();
  std::snprintf(installed, 32, "%s", g_installed);
  std::snprintf(newest, 32, "%s", g_newest);
  std::snprintf(notes, notesSize, "%s", g_notes);
  mutexUnlock(&g_lock);
  return g_state.load();
}
