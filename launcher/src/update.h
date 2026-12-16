// Tells the player when the installer's page has a newer version (update.c).
#pragma once

void update_start(void);          // checks in the background; needs no answer to go on
const char* update_notice(void);  // a line for the screen once a newer version is known, else NULL
void update_stop(void);           // before leaving: stops a check that is still running
