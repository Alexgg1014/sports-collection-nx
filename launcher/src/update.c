// Is a newer version out? The games are built from each player's own disc, so nothing can be downloaded here:
// the launcher only says so, and the installer's page makes the new folder. The installer writes the version
// it built into version.json next to launcher.cfg; the page publishes the current one at kVersionUrl.
#include "update.h"

#include <curl/curl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <switch.h>

#define HOME "sdmc:/switch/wiisports-launcher"
static const char kVersionUrl[] = "https://youlax.github.io/sports-collection-nx/install/version.json";
static const char kInstaller[] = "youlax.github.io/sports-collection-nx/install";

static Thread s_thread;
static bool s_started, s_socket;
static volatile bool s_stop, s_done;
static char s_notice[128];

// The string value of "key" in a small flat JSON object, enough for version.json.
static int json_string(const char* json, const char* key, char* out, size_t size) {
  char quoted[40];
  snprintf(quoted, sizeof(quoted), "\"%s\"", key);
  const char* p = strstr(json, quoted);
  if (!p) return 0;
  p = strchr(p + strlen(quoted), ':');
  if (!p) return 0;
  p = strchr(p, '"');
  if (!p) return 0;
  ++p;
  size_t n = 0;
  while (*p && *p != '"' && n + 1 < size) {
    const char c = *p++;
    out[n++] = (c >= 32 && c < 127) ? c : ' ';  // the font has ASCII only
  }
  out[n] = 0;
  return *p == '"';
}

// 1 when a is newer than b, both "major.minor.patch".
static int newer(const char* a, const char* b) {
  unsigned x[3] = {0}, y[3] = {0};
  sscanf(a, "%u.%u.%u", &x[0], &x[1], &x[2]);
  sscanf(b, "%u.%u.%u", &y[0], &y[1], &y[2]);
  for (int i = 0; i < 3; i++)
    if (x[i] != y[i]) return x[i] > y[i];
  return 0;
}

typedef struct {
  char data[4096];
  size_t size;
} Buffer;

static size_t sink(char* p, size_t size, size_t count, void* user) {
  Buffer* b = user;
  const size_t n = size * count;
  if (b->size + n >= sizeof(b->data)) return 0;  // far larger than version.json: stop
  memcpy(b->data + b->size, p, n);
  b->size += n;
  b->data[b->size] = 0;
  return n;
}

static int progress(void* user, curl_off_t a, curl_off_t b, curl_off_t c, curl_off_t d) {
  (void)user, (void)a, (void)b, (void)c, (void)d;
  return s_stop;  // leaving for a game: give up at once
}

static void check(void* arg) {
  (void)arg;
  char local[32] = "", latest[32] = "";
  FILE* f = fopen(HOME "/version.json", "r");
  if (f) {
    char text[512] = "";
    const size_t n = fread(text, 1, sizeof(text) - 1, f);
    text[n] = 0;
    fclose(f);
    json_string(text, "version", local, sizeof(local));
  }
  if (!local[0]) {  // a folder from before the launcher knew its version: nothing to compare
    s_done = true;
    return;
  }
  static Buffer body;
  body.size = 0;
  body.data[0] = 0;
  long status = 0;
  CURL* curl = curl_easy_init();
  if (curl) {
    curl_easy_setopt(curl, CURLOPT_URL, kVersionUrl);
    curl_easy_setopt(curl, CURLOPT_FOLLOWLOCATION, 1L);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 8L);
    curl_easy_setopt(curl, CURLOPT_CONNECTTIMEOUT, 5L);
    curl_easy_setopt(curl, CURLOPT_USERAGENT, "sports-collection-launcher");
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, sink);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &body);
    curl_easy_setopt(curl, CURLOPT_NOPROGRESS, 0L);
    curl_easy_setopt(curl, CURLOPT_XFERINFOFUNCTION, progress);
    if (curl_easy_perform(curl) == CURLE_OK) curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &status);
    curl_easy_cleanup(curl);
  }
  if (status == 200 && json_string(body.data, "version", latest, sizeof(latest)) && newer(latest, local)) {
    // One line under the cards; what changed is on the page.
    snprintf(s_notice, sizeof(s_notice), "Version %s is out. Build it again at %s", latest, kInstaller);
  }
  s_done = true;
}

void update_start(void) {
  s_socket = R_SUCCEEDED(socketInitializeDefault());
  if (!s_socket || curl_global_init(CURL_GLOBAL_DEFAULT) != CURLE_OK) return;
  s_started = R_SUCCEEDED(threadCreate(&s_thread, check, NULL, NULL, 0x20000, 0x2C, -2)) && R_SUCCEEDED(threadStart(&s_thread));
}

const char* update_notice(void) { return s_done && s_notice[0] ? s_notice : NULL; }

void update_stop(void) {
  s_stop = true;
  if (s_started) {
    threadWaitForExit(&s_thread);
    threadClose(&s_thread);
    s_started = false;
  }
  if (s_socket) {
    curl_global_cleanup();
    socketExit();
    s_socket = false;
  }
}
