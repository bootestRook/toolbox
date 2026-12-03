import ctypes as c
from ctypes import wintypes as W
import os
def set_topmost(enabled):
    handle=int(os.environ["TRAVELER_WINDOW"])
    place=c.windll.user32.SetWindowPos
    place.argtypes=[W.HWND,W.HWND,c.c_int,c.c_int,c.c_int,c.c_int,c.c_uint]
    place(handle,W.HWND(-1 if enabled else -2),0,0,0,0,0x13)

