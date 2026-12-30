#include <stdint.h>
typedef struct { uint64_t bytes, limit; int (*stop)(void*); } S;
void blk(void*uc,uint64_t a,uint32_t size,S*s){ s->bytes+=size; if(s->bytes>=s->limit) s->stop(uc); }
