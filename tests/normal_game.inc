/* For the source probes: src/include/bigcivs.h in a normal game of eight
   civilizations (src/game/bigcivs.cpp, whose other tables are not used). */
int big_game;
int civ_count = CIV_BASE;
unsigned &civ_mask_high(const void *) { static unsigned none; return none = 0; }
void civ_mask_list(const void *) {}
int civ_row_owner(const void *) { return CIV_MAX; }
int city_row_owner(const void *) { return 0; }
int graph_row_of(const void *) { return 0; }
