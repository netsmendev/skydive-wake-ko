"""자동 시험용 가짜 Skydive. 받은 키와 닫기 요청을 파일에 적는다."""
import sys
import tkinter as tk

log = open(sys.argv[1], "a", buffering=1)
root = tk.Tk()
root.title(sys.argv[2] if len(sys.argv) > 2 else "Skydive")
root.geometry("500x80+200+100")
root.bind("<Key>", lambda e: log.write(f"key {e.keysym} {e.state & 4}\n"))
root.bind("<Button>", lambda e: log.write(f"click {e.num}\n"))
root.bind("<Double-Button-1>", lambda e: log.write("double\n"))
root.bind("<MouseWheel>", lambda e: log.write(f"wheel {e.delta}\n"))
root.bind("<FocusIn>", lambda e: log.write("focus\n"))


def bye():
    log.write("closed\n")
    root.destroy()


root.protocol("WM_DELETE_WINDOW", bye)
root.after(300, root.focus_force)
root.after(60000, root.destroy)
root.mainloop()
