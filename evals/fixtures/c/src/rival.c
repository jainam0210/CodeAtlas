static int shared(void) { return 2; }

int read_rival(void) { return shared(); }
