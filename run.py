"""Launch the visible game and its local receiver: python run.py."""
import threading
import tkinter as tk
from tkinter import messagebox
from http.server import ThreadingHTTPServer
from game import Game
from server import Handler


def main():
    root = tk.Tk()
    receiver = None
    receiver_thread = None
    try:
        try:
            receiver = ThreadingHTTPServer(('127.0.0.1', 8765), Handler)
        except OSError as error:
            messagebox.showerror('Cannot start local receiver',
                                 'Port 8765 is unavailable. Close any other lab server or game, then retry.\n' + str(error), parent=root)
            return
        receiver_thread = threading.Thread(target=receiver.serve_forever, daemon=True)
        receiver_thread.start()
        Game(root)
        root.mainloop()
    finally:
        if receiver_thread:
            receiver.shutdown()
            receiver_thread.join(timeout=4)
        if receiver:
            receiver.server_close()
        try:
            root.destroy()
        except tk.TclError:
            pass


if __name__ == '__main__':
    main()
