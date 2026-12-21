#include "epd_2in9.h"
#include <string.h>

// 5 columns, low bit at top. Uppercase for legibility on a small panel.
static const unsigned char glyphs[][5] = {
 {62,65,65,65,62},{0,66,127,64,0},{98,81,73,73,70},{34,65,73,73,54},
 {24,20,18,127,16},{39,69,69,69,57},{62,73,73,73,48},{1,113,9,5,3},
 {54,73,73,73,54},{6,73,73,73,62},
 {126,9,9,9,126},{127,73,73,73,54},{62,65,65,65,34},{127,65,65,65,62},
 {127,73,73,73,65},{127,9,9,9,1},{62,65,73,73,122},{127,8,8,8,127},
 {0,65,127,65,0},{32,64,64,64,63},{127,8,20,34,65},{127,64,64,64,64},
 {127,2,12,2,127},{127,4,8,16,127},{62,65,65,65,62},{127,9,9,9,6},
 {62,65,81,33,94},{127,9,25,41,70},{38,73,73,73,50},{1,1,127,1,1},
 {63,64,64,64,63},{31,32,64,32,31},{127,32,24,32,127},{99,20,8,20,99},
 {3,4,120,4,3},{97,81,73,69,67},
 {0},{0,96,96,0,0},{0,64,48,0,0},{8,8,8,8,8},{0,54,54,0,0},{0,0,3,0,0},
 {2,1,81,9,6},{0,0,95,0,0},{35,19,8,100,98},{36,42,127,42,18},{64,32,8,4,2},
 {8,8,62,8,8},{0,3,0,3,0},{54,73,86,32,80}
};
static void pixel(uint8_t *fb,int x,int y) {
    if ((unsigned)x>=EPD_WIDTH || (unsigned)y>=EPD_HEIGHT) return;
    int i=x*EPD_HEIGHT+(EPD_HEIGHT-1-y);
    fb[i/8]&=(uint8_t)~(128u>>(i%8));
}
void epd_clear(uint8_t *fb){memset(fb,255,EPD_BUF_LEN);}
void epd_draw_hline(uint8_t *fb,int x,int y,int w){
    for(int i=0;i<w;i++)pixel(fb,x+i,y);
}
void epd_draw_text(uint8_t *fb,int x,int y,const char *text,int scale){
    const char *alphabet="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ .,-:'?!%$/+\"&";
    const int left=x, bottom=y>=108?EPD_HEIGHT:106;
    if(scale<1||scale>3)return;
    while(*text) {
        unsigned char ch=(unsigned char)*text++;
        if((ch&192)==128)continue;
        if(ch>='a'&&ch<='z')ch-=32;
        if(x+5*scale>EPD_WIDTH-6){x=left;y+=10*scale;}
        if(y+7*scale>bottom)break;
        const char *g=strchr(alphabet,ch);
        const unsigned char *cols=glyphs[g?g-alphabet:42];
        for(int i=0;i<5*scale;i++)
            for(int j=0;j<7*scale;j++)
                if(cols[i/scale]&(1u<<(j/scale)))pixel(fb,x+i,y+j);
        x+=6*scale;
    }
}
