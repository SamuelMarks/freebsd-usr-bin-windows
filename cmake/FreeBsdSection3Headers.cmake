#[=======================================================================[.rst:
FreeBsdSection3Headers
----------------------

Pure-CMake build-time C89 Section 3 header generators for curses/terminfo,
editline/readline, mp, sys (PAM/YP/NV/BSM), libarchive Windows shims, and
dialog(3).

Emits headers out-of-tree into ``${CMAKE_BINARY_DIR}/freebsd_generated/codegen``
without any ``.c`` / ``.h`` files in the repository working tree and without
any CMake text-replacement calls.

Can be loaded via ``include()`` or invoked directly in script mode:
  ``cmake -DFREEBSD_OUT_DIR=<dir> [-DFREEBSD_SECTION3_GROUP=<all|curses|libedit|libmp|libsys|libarchive|libdialog>] -P cmake/FreeBsdSection3Headers.cmake``
#]=======================================================================]

if(NOT COMMAND _fbsd_s3_write_if_different)
    function(_fbsd_s3_write_if_different _out_path _content_var)
        if(EXISTS "${_out_path}")
            file(READ "${_out_path}" _existing)
            if("${_existing}" STREQUAL "${${_content_var}}")
                return()
            endif()
        endif()
        get_filename_component(_out_dir "${_out_path}" DIRECTORY)
        if(_out_dir)
            file(MAKE_DIRECTORY "${_out_dir}")
        endif()
        file(WRITE "${_out_path}" "${${_content_var}}")
    endfunction()
endif()

# -----------------------------------------------------------------------------
# freebsd_emit_curses_section3_headers(<out_dir>)
#
# Emit portable C89 curses / terminfo / termcap headers into <out_dir>:
# unctrl.h, term.h, termcap.h, curses.h, ncurses.h.
# -----------------------------------------------------------------------------
function(freebsd_emit_curses_section3_headers _out_dir)
    file(MAKE_DIRECTORY "${_out_dir}")

    set(_unctrl_h [=[#ifndef FBSD_UNCTRL_H_
#define FBSD_UNCTRL_H_
#ifdef __cplusplus
extern "C" {
#endif
const char *unctrl(unsigned int ch);
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_term_h [=[#ifndef FBSD_TERM_H_
#define FBSD_TERM_H_
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__)
#if defined(fbsd_libtinfow_EXPORTS) || defined(fbsd_libcurses_EXPORTS)
#define _FBSD_CURSES_DATA extern __declspec(dllexport)
#elif !defined(FBSD_CURSES_STATIC)
#define _FBSD_CURSES_DATA extern __declspec(dllimport)
#else
#define _FBSD_CURSES_DATA extern
#endif
#else
#define _FBSD_CURSES_DATA extern
#endif
#ifdef __cplusplus
extern "C" {
#endif
typedef struct term { const char *term_names; } TERMINAL;
_FBSD_CURSES_DATA TERMINAL *cur_term;
_FBSD_CURSES_DATA char PC;
_FBSD_CURSES_DATA char *UP;
_FBSD_CURSES_DATA char *BC;
_FBSD_CURSES_DATA short ospeed;
int setupterm(const char *term, int filedes, int *errret);
TERMINAL *set_curterm(TERMINAL *nterm);
int del_curterm(TERMINAL *oterm);
int restartterm(const char *term, int filedes, int *errret);
int tigetnum(const char *capname);
int tigetflag(const char *capname);
char *tigetstr(const char *capname);
char *tparm(const char *str, ...);
char *tiparm(const char *str, ...);
int tputs(const char *str, int affcnt, int (*putc_fn)(int));
int putp(const char *str);
int tgetent(char *bp, const char *name);
int tgetflag(const char *id);
int tgetnum(const char *id);
char *tgetstr(const char *id, char **area);
char *tgoto(const char *cap, int col, int row);
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_curses_h [=[#ifndef FBSD_CURSES_H_
#define FBSD_CURSES_H_
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <wchar.h>
#if defined(_WIN32) || defined(__DOS__) || defined(__MSDOS__)
#include <conio.h>
#endif
#include "unctrl.h"
#ifndef _FBSD_CURSES_DATA
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__)
#if defined(fbsd_libtinfow_EXPORTS) || defined(fbsd_libcurses_EXPORTS)
#define _FBSD_CURSES_DATA extern __declspec(dllexport)
#elif !defined(FBSD_CURSES_STATIC)
#define _FBSD_CURSES_DATA extern __declspec(dllimport)
#else
#define _FBSD_CURSES_DATA extern
#endif
#else
#define _FBSD_CURSES_DATA extern
#endif
#endif
#ifdef __cplusplus
extern "C" {
#endif
#ifndef ERR
#define ERR (-1)
#endif
#ifndef OK
#define OK (0)
#endif
#ifndef TRUE
#define TRUE 1
#endif
#ifndef FALSE
#define FALSE 0
#endif
typedef unsigned int chtype;
typedef unsigned int attr_t;
typedef unsigned int wint_t_curses;
#define CCHARW_MAX 5
typedef struct { attr_t attr; wchar_t chars[CCHARW_MAX]; int ext_color; } cchar_t;
typedef struct screen SCREEN;
typedef struct _win_st {
    int _cury, _curx;
    int _maxy, _maxx;
    int _begy, _begx;
    attr_t _attrs;
    chtype _bkgd;
    int _keypad, _nodelay, _timeout, _scroll, _leaveok, _clearok, _idlok;
    chtype *_cells;
} WINDOW;
_FBSD_CURSES_DATA WINDOW *stdscr;
_FBSD_CURSES_DATA WINDOW *curscr;
_FBSD_CURSES_DATA WINDOW *newscr;
_FBSD_CURSES_DATA int LINES;
_FBSD_CURSES_DATA int COLS;
_FBSD_CURSES_DATA int COLORS;
_FBSD_CURSES_DATA int COLOR_PAIRS;
_FBSD_CURSES_DATA int TABSIZE;
_FBSD_CURSES_DATA int ESCDELAY;
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__) && !defined(fbsd_libtinfow_EXPORTS) && !defined(fbsd_libcurses_EXPORTS) && !defined(FBSD_CURSES_STATIC)
#ifndef ttytype
#define ttytype fbsd_telnet_ttytype
#endif
extern char ttytype[];
#else
_FBSD_CURSES_DATA char ttytype[];
#endif
_FBSD_CURSES_DATA chtype acs_map[128];
#define COLOR_BLACK   0
#define COLOR_RED     1
#define COLOR_GREEN   2
#define COLOR_YELLOW  3
#define COLOR_BLUE    4
#define COLOR_MAGENTA 5
#define COLOR_CYAN    6
#define COLOR_WHITE   7
#define COLOR_PAIR(n) (((unsigned int)(n) << 8) & 0xFF00U)
#define PAIR_NUMBER(a) (((unsigned int)(a) >> 8) & 0xFFU)
#define A_NORMAL     0x00000000U
#define A_ATTRIBUTES 0xFFFFFF00U
#define A_CHARTEXT   0x000000FFU
#define A_COLOR      0x0000FF00U
#define A_STANDOUT   0x00010000U
#define A_UNDERLINE  0x00020000U
#define A_REVERSE    0x00040000U
#define A_BLINK      0x00080000U
#define A_DIM        0x00100000U
#define A_BOLD       0x00200000U
#define A_ALTCHARSET 0x00400000U
#define A_INVIS      0x00800000U
#define A_PROTECT    0x01000000U
#define WA_NORMAL    A_NORMAL
#define WA_STANDOUT  A_STANDOUT
#define WA_UNDERLINE A_UNDERLINE
#define WA_REVERSE   A_REVERSE
#define WA_BLINK     A_BLINK
#define WA_DIM       A_DIM
#define WA_BOLD      A_BOLD
#define NCURSES_ACS(c) (acs_map[(unsigned char)(c)])
#define ACS_ULCORNER NCURSES_ACS('l')
#define ACS_LLCORNER NCURSES_ACS('m')
#define ACS_URCORNER NCURSES_ACS('k')
#define ACS_LRCORNER NCURSES_ACS('j')
#define ACS_LTEE     NCURSES_ACS('t')
#define ACS_RTEE     NCURSES_ACS('u')
#define ACS_BTEE     NCURSES_ACS('v')
#define ACS_TTEE     NCURSES_ACS('w')
#define ACS_HLINE    NCURSES_ACS('q')
#define ACS_VLINE    NCURSES_ACS('x')
#define ACS_PLUS     NCURSES_ACS('n')
#define ACS_S1       NCURSES_ACS('o')
#define ACS_S9       NCURSES_ACS('s')
#define ACS_DIAMOND  NCURSES_ACS('`')
#define ACS_CKBOARD  NCURSES_ACS('a')
#define ACS_DEGREE   NCURSES_ACS('f')
#define ACS_PLMINUS  NCURSES_ACS('g')
#define ACS_BULLET   NCURSES_ACS('~')
#define ACS_LARROW   NCURSES_ACS(',')
#define ACS_RARROW   NCURSES_ACS('+')
#define ACS_DARROW   NCURSES_ACS('.')
#define ACS_UARROW   NCURSES_ACS('-')
#define ACS_BOARD    NCURSES_ACS('h')
#define ACS_LANTERN  NCURSES_ACS('i')
#define ACS_BLOCK    NCURSES_ACS('0')
#define KEY_CODE_YES  0400
#define KEY_MIN       0401
#define KEY_BREAK     0401
#define KEY_DOWN      0402
#define KEY_UP        0403
#define KEY_LEFT      0404
#define KEY_RIGHT     0405
#define KEY_HOME      0406
#define KEY_BACKSPACE 0407
#define KEY_F0        0410
#define KEY_F(n)      (KEY_F0 + (n))
#define KEY_DL        0510
#define KEY_IL        0511
#define KEY_DC        0512
#define KEY_IC        0513
#define KEY_EIC       0514
#define KEY_CLEAR     0515
#define KEY_EOS       0516
#define KEY_EOL       0517
#define KEY_SF        0520
#define KEY_SR        0521
#define KEY_NPAGE     0522
#define KEY_PPAGE     0523
#define KEY_STAB      0524
#define KEY_CTAB      0525
#define KEY_CATAB     0526
#define KEY_ENTER     0527
#define KEY_PRINT     0532
#define KEY_LL        0533
#define KEY_A1        0534
#define KEY_A3        0535
#define KEY_B2        0536
#define KEY_C1        0537
#define KEY_C3        0540
#define KEY_BTAB      0541
#define KEY_BEG       0542
#define KEY_CANCEL    0543
#define KEY_CLOSE     0544
#define KEY_COMMAND   0545
#define KEY_COPY      0546
#define KEY_CREATE    0547
#define KEY_END       0550
#define KEY_EXIT      0551
#define KEY_FIND      0552
#define KEY_HELP      0553
#define KEY_MARK      0554
#define KEY_MESSAGE   0555
#define KEY_MOVE      0556
#define KEY_NEXT      0557
#define KEY_OPEN      0560
#define KEY_OPTIONS   0561
#define KEY_PREVIOUS  0562
#define KEY_REDO      0563
#define KEY_REFERENCE 0564
#define KEY_REFRESH   0565
#define KEY_REPLACE   0566
#define KEY_RESTART   0567
#define KEY_RESUME    0570
#define KEY_SAVE      0571
#define KEY_SBEG      0572
#define KEY_SCANCEL   0573
#define KEY_SCOMMAND  0574
#define KEY_SCOPY     0575
#define KEY_SCREATE   0576
#define KEY_SDC       0577
#define KEY_SDL       0600
#define KEY_SELECT    0601
#define KEY_SEND      0602
#define KEY_SEOL      0603
#define KEY_SEXIT     0604
#define KEY_SFIND     0605
#define KEY_SHELP     0606
#define KEY_SHOME     0607
#define KEY_SIC       0610
#define KEY_SLEFT     0611
#define KEY_SMESSAGE  0612
#define KEY_SMOVE     0613
#define KEY_SNEXT     0614
#define KEY_SOPTIONS  0615
#define KEY_SPREVIOUS 0616
#define KEY_SPRINT    0617
#define KEY_SREDO     0620
#define KEY_SREPLACE  0621
#define KEY_SRIGHT    0622
#define KEY_SRSUME    0623
#define KEY_SSAVE     0624
#define KEY_SSUSPEND  0625
#define KEY_SUNDO     0626
#define KEY_SUSPEND   0627
#define KEY_UNDO      0630
#define KEY_MOUSE     0631
#define KEY_RESIZE    0632
#define KEY_MAX       0777
#define getyx(win, y, x)     do { (y) = (win) ? (win)->_cury : 0; (x) = (win) ? (win)->_curx : 0; } while (0)
#define getbegyx(win, y, x)  do { (y) = (win) ? (win)->_begy : 0; (x) = (win) ? (win)->_begx : 0; } while (0)
#define getmaxyx(win, y, x)  do { (y) = (win) ? (win)->_maxy : 0; (x) = (win) ? (win)->_maxx : 0; } while (0)
#define getparyx(win, y, x)  do { (y) = -1; (x) = -1; (void)(win); } while (0)
#define getcury(win) ((win) ? (win)->_cury : ERR)
#define getcurx(win) ((win) ? (win)->_curx : ERR)
#define getbegy(win) ((win) ? (win)->_begy : ERR)
#define getbegx(win) ((win) ? (win)->_begx : ERR)
#define getmaxy(win) ((win) ? (win)->_maxy : ERR)
#define getmaxx(win) ((win) ? (win)->_maxx : ERR)
#define getpary(win) (-1)
#define getparx(win) (-1)
_FBSD_CURSES_DATA cchar_t _nc_wacs[128];
#define NCURSES_WACS(c) (&_nc_wacs[(unsigned char)(c)])
#define WACS_ULCORNER NCURSES_WACS('l')
#define WACS_LLCORNER NCURSES_WACS('m')
#define WACS_URCORNER NCURSES_WACS('k')
#define WACS_LRCORNER NCURSES_WACS('j')
#define WACS_LTEE     NCURSES_WACS('t')
#define WACS_RTEE     NCURSES_WACS('u')
#define WACS_BTEE     NCURSES_WACS('v')
#define WACS_TTEE     NCURSES_WACS('w')
#define WACS_HLINE    NCURSES_WACS('q')
#define WACS_VLINE    NCURSES_WACS('x')
#define WACS_PLUS     NCURSES_WACS('n')
#define WACS_LARROW   NCURSES_WACS(',')
#define WACS_RARROW   NCURSES_WACS('+')
#define WACS_DARROW   NCURSES_WACS('.')
#define WACS_UARROW   NCURSES_WACS('-')
int whline_set(WINDOW *win, const cchar_t *wch, int n);
int wvline_set(WINDOW *win, const cchar_t *wch, int n);
int hline_set(const cchar_t *wch, int n);
int vline_set(const cchar_t *wch, int n);
int mvhline_set(int y, int x, const cchar_t *wch, int n);
int mvvline_set(int y, int x, const cchar_t *wch, int n);
int mvwhline_set(WINDOW *win, int y, int x, const cchar_t *wch, int n);
int mvwvline_set(WINDOW *win, int y, int x, const cchar_t *wch, int n);
int set_tabsize(int cols);
int set_escdelay(int size);
int box_set(WINDOW *win, const cchar_t *verch, const cchar_t *horch);
int wborder_set(WINDOW *win, const cchar_t *ls, const cchar_t *rs, const cchar_t *ts, const cchar_t *bs, const cchar_t *tl, const cchar_t *tr, const cchar_t *bl, const cchar_t *br);
WINDOW *initscr(void);
SCREEN *newterm(const char *type, FILE *outfd, FILE *infd);
SCREEN *set_term(SCREEN *new_scr);
void delscreen(SCREEN *sp);
int endwin(void);
bool isendwin(void);
WINDOW *newwin(int nlines, int ncols, int begin_y, int begin_x);
int delwin(WINDOW *win);
WINDOW *subwin(WINDOW *orig, int nlines, int ncols, int begin_y, int begin_x);
WINDOW *derwin(WINDOW *orig, int nlines, int ncols, int begin_y, int begin_x);
int mvwin(WINDOW *win, int y, int x);
int mvderwin(WINDOW *win, int par_y, int par_x);
WINDOW *dupwin(WINDOW *win);
int wresize(WINDOW *win, int lines, int columns);
WINDOW *newpad(int nlines, int ncols);
WINDOW *subpad(WINDOW *orig, int nlines, int ncols, int begin_y, int begin_x);
int prefresh(WINDOW *pad, int pminrow, int pmincol, int sminrow, int smincol, int smaxrow, int smaxcol);
int pnoutrefresh(WINDOW *pad, int pminrow, int pmincol, int sminrow, int smincol, int smaxrow, int smaxcol);
int refresh(void);
int wrefresh(WINDOW *win);
int wnoutrefresh(WINDOW *win);
int doupdate(void);
int redrawwin(WINDOW *win);
int wredrawln(WINDOW *win, int beg_line, int num_lines);
int touchwin(WINDOW *win);
int touchline(WINDOW *win, int start, int count);
int wtouchln(WINDOW *win, int y, int n, int changed);
int copywin(const WINDOW *srcwin, WINDOW *dstwin, int sminrow, int smincol, int dminrow, int dmincol, int dmaxrow, int dmaxcol, int overlay_flag);
int overlay(const WINDOW *srcwin, WINDOW *dstwin);
int overwrite(const WINDOW *srcwin, WINDOW *dstwin);
int move(int y, int x);
int wmove(WINDOW *win, int y, int x);
int clear(void);
int wclear(WINDOW *win);
int erase(void);
int werase(WINDOW *win);
int clrtobot(void);
int wclrtobot(WINDOW *win);
int clrtoeol(void);
int wclrtoeol(WINDOW *win);
int clearok(WINDOW *win, bool bf);
int idlok(WINDOW *win, bool bf);
void idcok(WINDOW *win, bool bf);
void immedok(WINDOW *win, bool bf);
int leaveok(WINDOW *win, bool bf);
int scrollok(WINDOW *win, bool bf);
int nl(void);
int nonl(void);
int scroll(WINDOW *win);
int scrl(int n);
int wscrl(WINDOW *win, int n);
int setscrreg(int top, int bot);
int wsetscrreg(WINDOW *win, int top, int bot);
int box(WINDOW *win, chtype verch, chtype horch);
int wborder(WINDOW *win, chtype ls, chtype rs, chtype ts, chtype bs, chtype tl, chtype tr, chtype bl, chtype br);
int border(chtype ls, chtype rs, chtype ts, chtype bs, chtype tl, chtype tr, chtype bl, chtype br);
int whline(WINDOW *win, chtype ch, int n);
int wvline(WINDOW *win, chtype ch, int n);
int hline(chtype ch, int n);
int vline(chtype ch, int n);
int mvhline(int y, int x, chtype ch, int n);
int mvvline(int y, int x, chtype ch, int n);
int mvwhline(WINDOW *win, int y, int x, chtype ch, int n);
int mvwvline(WINDOW *win, int y, int x, chtype ch, int n);
int addch(chtype ch);
int waddch(WINDOW *win, chtype ch);
int mvaddch(int y, int x, chtype ch);
int mvwaddch(WINDOW *win, int y, int x, chtype ch);
int echochar(chtype ch);
int wechochar(WINDOW *win, chtype ch);
int addstr(const char *str);
int addnstr(const char *str, int n);
int waddstr(WINDOW *win, const char *str);
int waddnstr(WINDOW *win, const char *str, int n);
int mvaddstr(int y, int x, const char *str);
int mvaddnstr(int y, int x, const char *str, int n);
int mvwaddstr(WINDOW *win, int y, int x, const char *str);
int mvwaddnstr(WINDOW *win, int y, int x, const char *str, int n);
int addwstr(const wchar_t *wstr);
int waddwstr(WINDOW *win, const wchar_t *wstr);
int waddnwstr(WINDOW *win, const wchar_t *wstr, int n);
int mvaddwstr(int y, int x, const wchar_t *wstr);
int mvwaddwstr(WINDOW *win, int y, int x, const wchar_t *wstr);
int mvwaddnwstr(WINDOW *win, int y, int x, const wchar_t *wstr, int n);
int wadd_wch(WINDOW *win, const cchar_t *wch);
int mvwadd_wch(WINDOW *win, int y, int x, const cchar_t *wch);
int setcchar(cchar_t *wcval, const wchar_t *wch, attr_t attrs, short color_pair, const void *opts);
int getcchar(const cchar_t *wcval, wchar_t *wch, attr_t *attrs, short *color_pair, void *opts);
chtype winch(WINDOW *win);
chtype inch(void);
chtype mvinch(int y, int x);
chtype mvwinch(WINDOW *win, int y, int x);
int insch(chtype ch);
int winsch(WINDOW *win, chtype ch);
int mvinsch(int y, int x, chtype ch);
int mvwinsch(WINDOW *win, int y, int x, chtype ch);
int delch(void);
int wdelch(WINDOW *win);
int mvdelch(int y, int x);
int mvwdelch(WINDOW *win, int y, int x);
int insertln(void);
int winsertln(WINDOW *win);
int deleteln(void);
int wdeleteln(WINDOW *win);
int insdelln(int n);
int winsdelln(WINDOW *win, int n);
int printw(const char *fmt, ...);
int wprintw(WINDOW *win, const char *fmt, ...);
int mvprintw(int y, int x, const char *fmt, ...);
int mvwprintw(WINDOW *win, int y, int x, const char *fmt, ...);
int vw_printw(WINDOW *win, const char *fmt, va_list varglist);
int vwprintw(WINDOW *win, const char *fmt, va_list varglist);
int fbsd_curses_getch(void);
int fbsd_curses_ungetch(int ch);
#if defined(_WIN32) || defined(__DOS__) || defined(__MSDOS__)
#undef getch
#undef ungetch
#define getch fbsd_curses_getch
#define ungetch fbsd_curses_ungetch
#else
int getch(void);
int ungetch(int ch);
#endif
int wgetch(WINDOW *win);
int mvgetch(int y, int x);
int mvwgetch(WINDOW *win, int y, int x);
int wget_wch(WINDOW *win, wint_t *wch);
int get_wch(wint_t *wch);
int unget_wch(wchar_t wch);
int getnstr(char *str, int n);
int getstr(char *str);
int wgetnstr(WINDOW *win, char *str, int n);
int wgetstr(WINDOW *win, char *str);
int mvgetnstr(int y, int x, char *str, int n);
int mvwgetnstr(WINDOW *win, int y, int x, char *str, int n);
int flushinp(void);
int cbreak(void);
int nocbreak(void);
int echo(void);
int noecho(void);
int raw(void);
int noraw(void);
int halfdelay(int tenths);
int intrflush(WINDOW *win, bool bf);
int keypad(WINDOW *win, bool bf);
int meta(WINDOW *win, bool bf);
int nodelay(WINDOW *win, bool bf);
int notimeout(WINDOW *win, bool bf);
void timeout(int delay);
void wtimeout(WINDOW *win, int delay);
int typeahead(int fd);
int attron(int attrs);
int attroff(int attrs);
int attrset(int attrs);
int wattron(WINDOW *win, int attrs);
int wattroff(WINDOW *win, int attrs);
int wattrset(WINDOW *win, int attrs);
int wattr_on(WINDOW *win, attr_t attrs, void *opts);
int wattr_off(WINDOW *win, attr_t attrs, void *opts);
int wattr_set(WINDOW *win, attr_t attrs, short pair, void *opts);
int wattr_get(WINDOW *win, attr_t *attrs, short *pair, void *opts);
int standout(void);
int standend(void);
int wstandout(WINDOW *win);
int wstandend(WINDOW *win);
int bkgd(chtype ch);
void bkgdset(chtype ch);
int wbkgd(WINDOW *win, chtype ch);
void wbkgdset(WINDOW *win, chtype ch);
chtype getbkgd(WINDOW *win);
int wchgat(WINDOW *win, int n, attr_t attr, short color, const void *opts);
int mvwchgat(WINDOW *win, int y, int x, int n, attr_t attr, short color, const void *opts);
int chgat(int n, attr_t attr, short color, const void *opts);
int mvchgat(int y, int x, int n, attr_t attr, short color, const void *opts);
int start_color(void);
bool has_colors(void);
bool can_change_color(void);
int init_pair(short pair, short f, short b);
int init_color(short color, short r, short g, short b);
int pair_content(short pair, short *f, short *b);
int color_content(short color, short *r, short *g, short *b);
int use_default_colors(void);
int assume_default_colors(int fg, int bg);
int curs_set(int visibility);
int napms(int ms);
int beep(void);
int flash(void);
int baudrate(void);
char erasechar(void);
char killchar(void);
char *longname(void);
char *termname(void);
chtype termattrs(void);
const char *keyname(int c);
int def_prog_mode(void);
int def_shell_mode(void);
int reset_prog_mode(void);
int reset_shell_mode(void);
int savetty(void);
int resetty(void);
#define fixterm() reset_prog_mode()
#define resetterm() reset_shell_mode()
#define saveterm() def_prog_mode()
#define crmode() cbreak()
#define nocrmode() nocbreak()
bool has_ic(void);
bool has_il(void);
int resizeterm(int lines, int columns);
bool is_term_resized(int lines, int columns);
int resize_term(int lines, int columns);
void use_env(bool f);
void filter(void);
chtype getattrs(const WINDOW *w);
const char *curses_version(void);
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_ncurses_h [=[#include "curses.h"
]=])
    set(_termcap_h [=[#include "term.h"
]=])

    _fbsd_s3_write_if_different("${_out_dir}/unctrl.h" _unctrl_h)
    _fbsd_s3_write_if_different("${_out_dir}/term.h" _term_h)
    _fbsd_s3_write_if_different("${_out_dir}/termcap.h" _termcap_h)
    _fbsd_s3_write_if_different("${_out_dir}/curses.h" _curses_h)
    _fbsd_s3_write_if_different("${_out_dir}/ncurses.h" _ncurses_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_libedit_section3_headers(<out_dir>)
#
# Emit portable C89 editline(3) / readline headers into <out_dir>:
# histedit.h, editline/readline.h, readline/readline.h, readline/history.h.
# -----------------------------------------------------------------------------
function(freebsd_emit_libedit_section3_headers _out_dir)
    file(MAKE_DIRECTORY "${_out_dir}/editline")
    file(MAKE_DIRECTORY "${_out_dir}/readline")

    set(_histedit_h [=[#ifndef FBSD_HISTEDIT_H_
#define FBSD_HISTEDIT_H_
#include <stdio.h>
#include <wchar.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct editline EditLine;
typedef struct history History;
typedef struct tokenizer Tokenizer;
typedef struct { char *buffer; char *cursor; char *lastchar; const char *limit; } LineInfo;
typedef struct { int num; const char *str; } HistEvent;
#define CC_NORM       0
#define CC_NEWLINE    1
#define CC_EOF        2
#define CC_ARGHACK    3
#define CC_REFRESH    4
#define CC_CURSOR     5
#define CC_ERROR      6
#define CC_FATAL      7
#define CC_REDISPLAY  8
#define CC_REFRESH_BEEP 9
#define EL_PROMPT     0
#define EL_TERMINAL   1
#define EL_EDITOR     2
#define EL_SIGNAL     3
#define EL_BIND       4
#define EL_TELLTC     5
#define EL_SETTC      6
#define EL_ECHOTC     7
#define EL_SETTY      8
#define EL_ADDFN      9
#define EL_HIST       10
#define EL_EDITMODE   11
#define EL_RPROMPT    12
#define EL_GETCFN     13
#define EL_CLIENTDATA 14
#define EL_UNBUFFERED 15
#define EL_PREP_TERM  16
#define EL_GETTC      17
#define EL_GETFP      18
#define EL_SETFP      19
#define EL_REFRESH    20
#define EL_PROMPT_ESC 21
#define H_FUNC        0
#define H_SETSIZE     1
#define H_GETSIZE     2
#define H_FIRST       3
#define H_LAST        4
#define H_PREV        5
#define H_NEXT        6
#define H_CURR        7
#define H_SET         8
#define H_ADD         9
#define H_ENTER       10
#define H_APPEND      11
#define H_END         12
#define H_NEXT_STR    13
#define H_PREV_STR    14
#define H_NEXT_EVENT  15
#define H_PREV_EVENT  16
#define H_LOAD        17
#define H_SAVE        18
#define H_CLEAR       19
#define H_SETUNIQUE   20
EditLine *el_init(const char *prog, FILE *fin, FILE *fout, FILE *ferr);
EditLine *el_init_fd(const char *prog, FILE *fin, FILE *fout, FILE *ferr, int fdin, int fdout, int fderr);
void el_end(EditLine *el);
void el_reset(EditLine *el);
const char *el_gets(EditLine *el, int *count);
int el_getc(EditLine *el, char *ch);
void el_push(EditLine *el, const char *str);
void el_beep(EditLine *el);
int el_parse(EditLine *el, int argc, const char **argv);
int el_set(EditLine *el, int op, ...);
int el_get(EditLine *el, int op, ...);
int el_source(EditLine *el, const char *file);
void el_resize(EditLine *el);
const LineInfo *el_line(EditLine *el);
int el_insertstr(EditLine *el, const char *str);
void el_deletestr(EditLine *el, int count);
History *history_init(void);
void history_end(History *h);
int history(History *h, HistEvent *ev, int op, ...);
Tokenizer *tok_init(const char *ifs);
void tok_end(Tokenizer *tok);
void tok_reset(Tokenizer *tok);
int tok_line(Tokenizer *tok, const LineInfo *li, int *argc, const char ***argv, int *cursorc, int *cursoro);
int tok_str(Tokenizer *tok, const char *line, int *argc, const char ***argv);
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_readline_h [=[#ifndef FBSD_EDITLINE_READLINE_H_
#define FBSD_EDITLINE_READLINE_H_
#include <stdio.h>
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__)
#if defined(fbsd_libedit_EXPORTS)
#define _FBSD_EDIT_DATA extern __declspec(dllexport)
#elif !defined(FBSD_EDIT_STATIC)
#define _FBSD_EDIT_DATA extern __declspec(dllimport)
#else
#define _FBSD_EDIT_DATA extern
#endif
#else
#define _FBSD_EDIT_DATA extern
#endif
#ifdef __cplusplus
extern "C" {
#endif
typedef char *rl_compentry_func_t(const char *, int);
typedef char **rl_completion_func_t(const char *, int, int);
_FBSD_EDIT_DATA const char *rl_readline_name;
_FBSD_EDIT_DATA char *rl_line_buffer;
_FBSD_EDIT_DATA int rl_point;
_FBSD_EDIT_DATA int rl_end;
_FBSD_EDIT_DATA int rl_attempted_completion_over;
_FBSD_EDIT_DATA rl_completion_func_t *rl_attempted_completion_function;
_FBSD_EDIT_DATA rl_compentry_func_t *rl_completion_entry_function;
char *readline(const char *prompt);
int add_history(const char *line);
void using_history(void);
int read_history(const char *filename);
int write_history(const char *filename);
char **rl_completion_matches(const char *text, rl_compentry_func_t *entry_func);
char **completion_matches(const char *text, rl_compentry_func_t *entry_func);
char *filename_completion_function(const char *text, int state);
#ifdef __cplusplus
}
#endif
#endif
]=])

    _fbsd_s3_write_if_different("${_out_dir}/histedit.h" _histedit_h)
    _fbsd_s3_write_if_different("${_out_dir}/editline/readline.h" _readline_h)
    _fbsd_s3_write_if_different("${_out_dir}/readline/readline.h" _readline_h)
    _fbsd_s3_write_if_different("${_out_dir}/readline/history.h" _readline_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_libmp_section3_headers(<out_dir>)
#
# Emit portable C89 mp(3) big-integer MINT header mp.h into <out_dir>.
# -----------------------------------------------------------------------------
function(freebsd_emit_libmp_section3_headers _out_dir)
    file(MAKE_DIRECTORY "${_out_dir}")

    set(_mp_h [=[#ifndef FBSD_MP_H_
#define FBSD_MP_H_
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct mint { int sign; uint64_t mag; } MINT;
MINT *mp_itom(short n);
MINT *mp_xtom(const char *key);
char *mp_mtox(const MINT *mp);
void mp_mfree(MINT *mp);
void mp_move(const MINT *a, MINT *b);
void mp_madd(const MINT *a, const MINT *b, MINT *c);
void mp_msub(const MINT *a, const MINT *b, MINT *c);
void mp_mult(const MINT *a, const MINT *b, MINT *c);
void mp_mdiv(const MINT *n, const MINT *d, MINT *q, MINT *r);
void mp_sdiv(const MINT *n, short d, MINT *q, short *r);
void mp_msqrt(const MINT *a, MINT *b, MINT *r);
void mp_pow(const MINT *a, const MINT *b, const MINT *m, MINT *c);
void mp_rpow(const MINT *a, short n, MINT *c);
void mp_gcd(const MINT *a, const MINT *b, MINT *c);
int mp_mcmp(const MINT *a, const MINT *b);
void mp_min(MINT *a);
void mp_mout(const MINT *a);
#ifdef __cplusplus
}
#endif
#endif
]=])

    _fbsd_s3_write_if_different("${_out_dir}/mp.h" _mp_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_libsys_section3_headers(<out_dir>)
#
# Emit Section 3 FreeBSD PAM/YP/NV/BSM headers for fbsd_libsys into <out_dir>.
# -----------------------------------------------------------------------------
function(freebsd_emit_libsys_section3_headers _out_dir)
    foreach(_sub IN ITEMS security rpcsvc sys bsm)
        file(MAKE_DIRECTORY "${_out_dir}/${_sub}")
    endforeach()

    set(_pam_h [=[#ifndef FBSD_SECURITY_PAM_APPL_H_
#define FBSD_SECURITY_PAM_APPL_H_
#include <stddef.h>
#ifndef _FBSD_SYS_DATA
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__)
#if defined(fbsd_libsys_EXPORTS)
#define _FBSD_SYS_DATA extern __declspec(dllexport)
#elif !defined(FBSD_SYS_STATIC)
#define _FBSD_SYS_DATA extern __declspec(dllimport)
#else
#define _FBSD_SYS_DATA extern
#endif
#else
#define _FBSD_SYS_DATA extern
#endif
#endif
#ifdef __cplusplus
extern "C" {
#endif
#define PAM_SUCCESS 0
#define PAM_OPEN_ERR 1
#define PAM_SYMBOL_ERR 2
#define PAM_SERVICE_ERR 3
#define PAM_SYSTEM_ERR 4
#define PAM_BUF_ERR 5
#define PAM_CONV_ERR 6
#define PAM_PERM_DENIED 7
#define PAM_MAXTRIES 8
#define PAM_AUTH_ERR 9
#define PAM_NEW_AUTHTOK_REQD 10
#define PAM_CRED_INSUFFICIENT 11
#define PAM_AUTHINFO_UNAVAIL 12
#define PAM_USER_UNKNOWN 13
#define PAM_CRED_UNAVAIL 14
#define PAM_CRED_EXPIRED 15
#define PAM_CRED_ERR 16
#define PAM_ACCT_EXPIRED 17
#define PAM_AUTHTOK_EXPIRED 18
#define PAM_SESSION_ERR 19
#define PAM_AUTHTOK_ERR 20
#define PAM_AUTHTOK_RECOVERY_ERR 21
#define PAM_AUTHTOK_LOCK_BUSY 22
#define PAM_AUTHTOK_DISABLE_AGING 23
#define PAM_NO_MODULE_DATA 24
#define PAM_IGNORE 25
#define PAM_ABORT 26
#define PAM_TRY_AGAIN 27
#define PAM_MODULE_UNKNOWN 28
#define PAM_DOMAIN_UNKNOWN 29
#define PAM_NUM_ERRORS 30
#define PAM_SILENT 0x80000000
#define PAM_DISALLOW_NULL_AUTHTOK 0x0001
#define PAM_ESTABLISH_CRED 0x0001
#define PAM_DELETE_CRED 0x0002
#define PAM_REINITIALIZE_CRED 0x0004
#define PAM_REFRESH_CRED 0x0008
#define PAM_CHANGE_EXPIRED_AUTHTOK 0x0004
#define PAM_PRELIM_CHECK 0x0001
#define PAM_UPDATE_AUTHTOK 0x0002
#define PAM_PROMPT_ECHO_OFF 1
#define PAM_PROMPT_ECHO_ON 2
#define PAM_ERROR_MSG 3
#define PAM_TEXT_INFO 4
#define PAM_SERVICE 1
#define PAM_USER 2
#define PAM_TTY 3
#define PAM_RHOST 4
#define PAM_CONV 5
#define PAM_AUTHTOK 6
#define PAM_OLDAUTHTOK 7
#define PAM_RUSER 8
#define PAM_USER_PROMPT 9
#define PAM_REPOSITORY 10
#define PAM_AUTHTOK_PROMPT 11
#define PAM_OLDAUTHTOK_PROMPT 12
#define PAM_HOST 13
#define PAM_NUM_ITEMS 14
#ifndef OPENPAM_FORMAT
#define OPENPAM_FORMAT(params)
#endif
#ifndef OPENPAM_NONNULL
#define OPENPAM_NONNULL(params)
#endif
#define OPENPAM_RESTRICT_SERVICE_NAME 0
#define OPENPAM_VERIFY_POLICY_FILE 1
#define OPENPAM_RESTRICT_MODULE_NAME 2
#define OPENPAM_VERIFY_MODULE_FILE 3
#define OPENPAM_FALLBACK_TO_OTHER 4
#define OPENPAM_NUM_FEATURES 16
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__) && !defined(fbsd_libsys_EXPORTS) && !defined(FBSD_SYS_STATIC)
#define openpam_debug fbsd_compat_openpam_debug
extern int openpam_debug;
#else
_FBSD_SYS_DATA int openpam_debug;
#endif
_FBSD_SYS_DATA int openpam_ttyconv_timeout;
typedef struct pam_handle pam_handle_t;
struct pam_message { int msg_style; const char *msg; };
struct pam_response { char *resp; int resp_retcode; };
struct pam_conv {
    int (*conv)(int, const struct pam_message **, struct pam_response **, void *);
    void *appdata_ptr;
};
int pam_start(const char *service, const char *user, const struct pam_conv *conv, pam_handle_t **pamh);
int pam_end(pam_handle_t *pamh, int status);
int pam_authenticate(pam_handle_t *pamh, int flags);
int pam_acct_mgmt(pam_handle_t *pamh, int flags);
int pam_open_session(pam_handle_t *pamh, int flags);
int pam_close_session(pam_handle_t *pamh, int flags);
int pam_setcred(pam_handle_t *pamh, int flags);
int pam_chauthtok(pam_handle_t *pamh, int flags);
int pam_set_item(pam_handle_t *pamh, int item_type, const void *item);
int pam_get_item(const pam_handle_t *pamh, int item_type, const void **item);
int pam_set_data(pam_handle_t *pamh, const char *module_data_name, void *data, void (*cleanup)(pam_handle_t *, void *, int));
int pam_get_data(const pam_handle_t *pamh, const char *module_data_name, const void **data);
int pam_get_user(pam_handle_t *pamh, const char **user, const char *prompt);
int pam_putenv(pam_handle_t *pamh, const char *namevalue);
const char *pam_getenv(pam_handle_t *pamh, const char *name);
char **pam_getenvlist(pam_handle_t *pamh);
const char *pam_strerror(const pam_handle_t *pamh, int error_number);
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__) && !defined(fbsd_libsys_EXPORTS) && !defined(FBSD_SYS_STATIC)
#define pam_item_name fbsd_compat_pam_item_name
extern const char *pam_item_name[PAM_NUM_ITEMS];
#else
_FBSD_SYS_DATA const char *pam_item_name[PAM_NUM_ITEMS];
#endif
_FBSD_SYS_DATA const char *_pam_item_name[PAM_NUM_ITEMS];
int openpam_set_feature(int feature, int onoff);
int openpam_ttyconv(int n, const struct pam_message **msg, struct pam_response **resp, void *data);
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_openpam_h [=[#include "pam_appl.h"
]=])

    set(_ypclnt_h [=[#ifndef FBSD_RPCSVC_YPCLNT_H_
#define FBSD_RPCSVC_YPCLNT_H_
#ifndef _FBSD_SYS_DATA
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__)
#if defined(fbsd_libsys_EXPORTS)
#define _FBSD_SYS_DATA extern __declspec(dllexport)
#elif !defined(FBSD_SYS_STATIC)
#define _FBSD_SYS_DATA extern __declspec(dllimport)
#else
#define _FBSD_SYS_DATA extern
#endif
#else
#define _FBSD_SYS_DATA extern
#endif
#endif
#ifdef __cplusplus
extern "C" {
#endif
#define YPERR_BADARGS 1
#define YPERR_RPC     2
#define YPERR_DOMAIN  3
#define YPERR_MAP     4
#define YPERR_KEY     5
#define YPERR_YPERR   6
#define YPERR_RESRC   7
#define YPERR_NOMORE  8
#define YPERR_PMAP    9
#define YPERR_YPBIND  10
#define YPERR_YPSERV  11
#define YPERR_NODOM   12
struct ypall_callback { int (*foreach)(unsigned long, char *, int, char *, int, void *); char *data; };
int yp_get_default_domain(char **domp);
int yp_bind(const char *dom);
void yp_unbind(const char *dom);
int yp_match(const char *indomain, const char *inmap, const char *inkey, int inkeylen, char **outval, int *outvallen);
int yp_first(const char *indomain, const char *inmap, char **outkey, int *outkeylen, char **outval, int *outvallen);
int yp_next(const char *indomain, const char *inmap, const char *inkey, int inkeylen, char **outkey, int *outkeylen, char **outval, int *outvallen);
int yp_all(const char *indomain, const char *inmap, struct ypall_callback *incallback);
int yp_master(const char *indomain, const char *inmap, char **outname);
int yp_order(const char *indomain, const char *inmap, int *outorder);
struct ypmaplist;
int yp_maplist(const char *indomain, struct ypmaplist **outmaplist);
const char *yperr_string(int incode);
int ypprot_err(unsigned int incode);
#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__) && !defined(fbsd_libsys_EXPORTS) && !defined(FBSD_SYS_STATIC)
#define ypresp_allfn fbsd_compat_ypresp_allfn
#define ypresp_data fbsd_compat_ypresp_data
extern int (*ypresp_allfn)(unsigned long, char *, int, char *, int, void *);
extern void *ypresp_data;
#else
_FBSD_SYS_DATA int (*ypresp_allfn)(unsigned long, char *, int, char *, int, void *);
_FBSD_SYS_DATA void *ypresp_data;
#endif
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_yp_prot_h [=[#ifndef FBSD_RPCSVC_YP_PROT_H_
#define FBSD_RPCSVC_YP_PROT_H_
#include "ypclnt.h"
#if defined(_WIN32)
#include <winsock2.h>
#else
#include <netinet/in.h>
#endif
#ifdef __cplusplus
extern "C" {
#endif
#define YPMAXRECORD 1024
#define YPMAXDOMAIN 64
#define YPMAXMAP    64
#define YPMAXPEER   64
#define YP_FALSE    0
#define YP_TRUE     1
#define YP_NOMORE   2
#define YPPROG      100004UL
#define YPVERS      2UL
#define YPBINDPROG  100007UL
#define YPBINDVERS  2UL
#define YPBINDPROC_DOMAIN 2UL
#define YPBIND_SUCC_VAL 1
#define YPBIND_FAIL_VAL 2
#define YPPROC_MATCH 3UL
#define YPPROC_FIRST 4UL
#define YPPROC_NEXT 5UL
#define YPPROC_ALL 8UL
#define YPPROC_MASTER 9UL
#define YPPROC_ORDER 10UL
#define YPPROC_MAPLIST 11UL
struct ypmaplist { char *map; char ypml_name[YPMAXMAP + 1]; struct ypmaplist *next; struct ypmaplist *ypml_next; };
struct ypresp_maplist { unsigned int status; int stat; struct ypmaplist *list; struct ypmaplist *maps; };
struct ypbind_binding { struct in_addr ypbind_binding_addr; unsigned short ypbind_binding_port; };
struct ypbind_resp { int ypbind_status; union { int ypbind_error; struct ypbind_binding ypbind_bindinfo; } ypbind_resp_u; };
struct keydat_t { unsigned int keydat_len; char *keydat_val; };
struct valdat_t { unsigned int valdat_len; char *valdat_val; };
struct ypreq_key { char *domain; char *map; struct keydat_t key; struct keydat_t keydat; };
struct ypresp_val { int status; int stat; struct valdat_t val; struct valdat_t valdat; };
struct ypreq_nokey { char *domain; char *map; };
struct ypresp_key_val { int status; int stat; struct valdat_t val; struct keydat_t key; };
struct ypresp_master { int status; int stat; char *master; char *peer; };
struct ypresp_order { int status; int stat; unsigned int ordernum; };
struct ypresp_all { int more; union { struct ypresp_key_val val; } ypresp_all_u; };
int xdr_domainname(void *xdrs, void *objp);
int xdr_ypbind_resp(void *xdrs, void *objp);
int xdr_ypreq_key(void *xdrs, void *objp);
int xdr_ypreq_nokey(void *xdrs, void *objp);
int xdr_ypresp_val(void *xdrs, void *objp);
int xdr_ypresp_key_val(void *xdrs, void *objp);
int xdr_ypresp_master(void *xdrs, void *objp);
int xdr_ypresp_order(void *xdrs, void *objp);
int xdr_ypresp_maplist(void *xdrs, void *objp);
int xdr_ypresp_all(void *xdrs, void *objp);
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_yp_h [=[#ifndef FBSD_RPCSVC_YP_H_
#define FBSD_RPCSVC_YP_H_
#include "yp_prot.h"
#endif
]=])

    set(_nv_h [=[#ifndef FBSD_SYS_NV_H_
#define FBSD_SYS_NV_H_
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct nvlist nvlist_t;
nvlist_t *nvlist_create(int flags);
void nvlist_destroy(nvlist_t *nvl);
int nvlist_error(const nvlist_t *nvl);
bool nvlist_empty(const nvlist_t *nvl);
void nvlist_add_bool(nvlist_t *nvl, const char *name, bool value);
void nvlist_add_number(nvlist_t *nvl, const char *name, uint64_t value);
void nvlist_add_string(nvlist_t *nvl, const char *name, const char *value);
bool nvlist_exists(const nvlist_t *nvl, const char *name);
bool nvlist_get_bool(const nvlist_t *nvl, const char *name);
uint64_t nvlist_get_number(const nvlist_t *nvl, const char *name);
const char *nvlist_get_string(const nvlist_t *nvl, const char *name);
#ifdef __cplusplus
}
#endif
#endif
]=])

    set(_bsm_h [=[#ifndef FBSD_BSM_LIBBSM_H_
#define FBSD_BSM_LIBBSM_H_
#ifdef __cplusplus
extern "C" {
#endif
int au_open(void);
int au_close(int d, int keep, short event);
#ifdef __cplusplus
}
#endif
#endif
]=])

    _fbsd_s3_write_if_different("${_out_dir}/security/pam_appl.h" _pam_h)
    _fbsd_s3_write_if_different("${_out_dir}/security/openpam.h" _openpam_h)
    _fbsd_s3_write_if_different("${_out_dir}/rpcsvc/ypclnt.h" _ypclnt_h)
    _fbsd_s3_write_if_different("${_out_dir}/rpcsvc/yp_prot.h" _yp_prot_h)
    _fbsd_s3_write_if_different("${_out_dir}/rpcsvc/yp.h" _yp_h)
    _fbsd_s3_write_if_different("${_out_dir}/sys/nv.h" _nv_h)
    _fbsd_s3_write_if_different("${_out_dir}/bsm/libbsm.h" _bsm_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_libarchive_win32_headers(<out_dir>)
#
# Emit Windows support headers stripped from contrib/libarchive:
# archive_windows.h, bsdtar_windows.h, cpio_windows.h, bsdunzip_windows.h.
# -----------------------------------------------------------------------------
function(freebsd_emit_libarchive_win32_headers _out_dir)
    file(MAKE_DIRECTORY "${_out_dir}")

    set(_archive_win_h [=[#ifndef ARCHIVE_WINDOWS_H_INCLUDED
#define ARCHIVE_WINDOWS_H_INCLUDED
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <wchar.h>
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <direct.h>
#include <io.h>
#include <windows.h>
#if defined(__has_include)
#if __has_include(<pwd.h>)
#include <pwd.h>
#endif
#if __has_include(<grp.h>)
#include <grp.h>
#endif
#if __has_include(<sys/wait.h>)
#include <sys/wait.h>
#endif
#endif
#endif
struct archive;
struct archive_entry;
struct la_seek_stat;
#define la_stat(path, stref) stat(path, stref)
#if defined(_WIN32)
#define __la_lseek _lseeki64
#define __la_open _open
#define __la_read _read
#define __la_write _write
#define __la_close _close
pid_t __la_waitpid(HANDLE child, int *status, int option);
#undef waitpid
#define waitpid __la_waitpid
#endif
void la_dosmaperr(unsigned long e);
wchar_t *__la_win_permissive_name(const char *name);
wchar_t *__la_win_permissive_name_w(const wchar_t *wname);
struct archive_entry *__la_win_entry_in_posix_pathseparator(struct archive_entry *e);
int __la_seek_fstat(int fd, struct la_seek_stat *st);
int __la_seek_stat(const char *path, struct la_seek_stat *st);
#endif
]=])

    set(_cli_win_h [=[#ifndef LIBARCHIVE_CLI_WINDOWS_SHIM_H_
#define LIBARCHIVE_CLI_WINDOWS_SHIM_H_
#include "archive_windows.h"
#endif
]=])

    _fbsd_s3_write_if_different("${_out_dir}/archive_windows.h" _archive_win_h)
    _fbsd_s3_write_if_different("${_out_dir}/bsdtar_windows.h" _cli_win_h)
    _fbsd_s3_write_if_different("${_out_dir}/cpio_windows.h" _cli_win_h)
    _fbsd_s3_write_if_different("${_out_dir}/bsdunzip_windows.h" _cli_win_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_libdialog_section3_headers(<out_dir>)
#
# Emit portable C89 dialog(3) headers into <out_dir>:
# dlg_config.h, dlg_colors.h, dlg_keys.h, dialog.h.
# -----------------------------------------------------------------------------
function(freebsd_emit_libdialog_section3_headers _out_dir)
    file(MAKE_DIRECTORY "${_out_dir}")

    set(_dlg_config_h [=[#ifndef DLG_CONFIG_H_included
#define DLG_CONFIG_H_included 1
#define DIALOG_VERSION "1.3"
#define DIALOG_PATCHDATE 20210117
#define HAVE_COLOR 1
#define HAVE_DLG_GAUGE 1
#define HAVE_RC_FILE 1
#define HAVE_RC_FILE2 1
#endif
]=])

    set(_dlg_colors_h [=[#ifndef DLG_COLORS_H_included
#define DLG_COLORS_H_included 1
#define DLG_COLOR_COUNT 36
#endif
]=])

    set(_dlg_keys_h [=[#ifndef DLG_KEYS_H_included
#define DLG_KEYS_H_included 1
#endif
]=])

    set(_dialog_h [=[#ifndef DIALOG_H_included
#define DIALOG_H_included 1
#include <curses.h>
#include <stdio.h>
#include "dlg_config.h"
#include "dlg_colors.h"
#include "dlg_keys.h"

#if defined(_WIN32) && !defined(__DOS__) && !defined(__WATCOMC__)
#if defined(fbsd_libdialog_EXPORTS)
#define _FBSD_DLG_DATA extern __declspec(dllexport)
#elif !defined(FBSD_DIALOG_STATIC)
#define _FBSD_DLG_DATA extern __declspec(dllimport)
#else
#define _FBSD_DLG_DATA extern
#endif
#else
#define _FBSD_DLG_DATA extern
#endif

#ifndef TRUE
#define TRUE 1
#endif
#ifndef FALSE
#define FALSE 0
#endif
#define DLG_EXIT_OK 0
#define DLG_EXIT_CANCEL 1
#define DLG_EXIT_ERROR 255
#define SCREEN_ATTR 0
#define BUTTON_ACTIVE_ATTR 5
#define GAUGE_ATTR 33

typedef struct {
    FILE *input;
    FILE *output;
    FILE *pipe_input;
    int screen_initialized;
    int use_colors;
    int use_shadow;
    int screen_height;
    int screen_width;
} DIALOG_STATE;

typedef struct {
    char *backtitle;
    char *title;
    int colors;
    int dlg_clear_screen;
    int keep_tite;
} DIALOG_VARS;

typedef struct {
    chtype atr;
    int fg;
    int bg;
    int hilite;
    int ul;
    int rv;
    const char *name;
    const char *comment;
} DIALOG_COLORS;

_FBSD_DLG_DATA DIALOG_STATE dialog_state;
_FBSD_DLG_DATA DIALOG_VARS dialog_vars;
_FBSD_DLG_DATA DIALOG_COLORS dlg_color_table[DLG_COLOR_COUNT];

const char *dialog_version(void);
void init_dialog(FILE *input, FILE *output);
void end_dialog(void);
void dlg_clear(void);
void dlg_put_backtitle(void);
chtype dlg_color_pair(int foreground, int background);
void *dlg_reallocate_gauge(void *objptr, const char *title, const char *cprompt, int height, int width, int percent);
void dlg_update_gauge(void *objptr, int percent);
void dlg_free_gauge(void *objptr);
int dialog_gauge(const char *title, const char *cprompt, int height, int width, int percent);
#endif
]=])

    _fbsd_s3_write_if_different("${_out_dir}/dlg_config.h" _dlg_config_h)
    _fbsd_s3_write_if_different("${_out_dir}/dlg_colors.h" _dlg_colors_h)
    _fbsd_s3_write_if_different("${_out_dir}/dlg_keys.h" _dlg_keys_h)
    _fbsd_s3_write_if_different("${_out_dir}/dialog.h" _dialog_h)
endfunction()

# -----------------------------------------------------------------------------
# freebsd_emit_all_section3_headers(<codegen_root>)
#
# Emit all Section 3 shim header groups under <codegen_root>/<group>.
# -----------------------------------------------------------------------------
function(freebsd_emit_all_section3_headers _codegen_root)
    freebsd_emit_curses_section3_headers("${_codegen_root}/ncurses")
    freebsd_emit_libedit_section3_headers("${_codegen_root}/libedit")
    freebsd_emit_libmp_section3_headers("${_codegen_root}/libmp")
    freebsd_emit_libsys_section3_headers("${_codegen_root}/libsys")
    freebsd_emit_libarchive_win32_headers("${_codegen_root}/libarchive")
    freebsd_emit_libdialog_section3_headers("${_codegen_root}/libdialog")
endfunction()

if(CMAKE_SCRIPT_MODE_FILE STREQUAL CMAKE_CURRENT_LIST_FILE)
    if(NOT DEFINED FREEBSD_OUT_DIR OR "${FREEBSD_OUT_DIR}" STREQUAL "")
        message(FATAL_ERROR "FreeBsdSection3Headers.cmake script mode requires -DFREEBSD_OUT_DIR=<dir>")
    endif()
    set(_grp "all")
    if(DEFINED FREEBSD_SECTION3_GROUP AND NOT "${FREEBSD_SECTION3_GROUP}" STREQUAL "")
        set(_grp "${FREEBSD_SECTION3_GROUP}")
    endif()
    if("${_grp}" STREQUAL "all")
        freebsd_emit_all_section3_headers("${FREEBSD_OUT_DIR}")
    elseif("${_grp}" STREQUAL "curses")
        freebsd_emit_curses_section3_headers("${FREEBSD_OUT_DIR}")
    elseif("${_grp}" STREQUAL "libedit")
        freebsd_emit_libedit_section3_headers("${FREEBSD_OUT_DIR}")
    elseif("${_grp}" STREQUAL "libmp")
        freebsd_emit_libmp_section3_headers("${FREEBSD_OUT_DIR}")
    elseif("${_grp}" STREQUAL "libsys")
        freebsd_emit_libsys_section3_headers("${FREEBSD_OUT_DIR}")
    elseif("${_grp}" STREQUAL "libarchive")
        freebsd_emit_libarchive_win32_headers("${FREEBSD_OUT_DIR}")
    elseif("${_grp}" STREQUAL "libdialog")
        freebsd_emit_libdialog_section3_headers("${FREEBSD_OUT_DIR}")
    else()
        message(FATAL_ERROR "Unknown FREEBSD_SECTION3_GROUP: ${_grp}")
    endif()
endif()
