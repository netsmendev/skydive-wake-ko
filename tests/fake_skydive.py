"""자동 시험용 가짜 Skydive. 받은 키와 닫기 요청을 파일에 적는다."""
import sys
import tkinter as tk

log = open(sys.argv[1], "a", buffering=1)
root = tk.Tk()
root.title("Skydive")
root.geometry("500x80+200+100")
root.bind("<Key>", lambda e: log.write(f"key {e.keysym} {e.state & 4}\n"))
root.bind("<FocusIn>", lambda e: log.write("focus\n"))


def bye():
    log.write("closed\n")
    root.destroy()


root.protocol("WM_DELETE_WINDOW", bye)
root.after(60000, root.destroy)
root.mainloop()
