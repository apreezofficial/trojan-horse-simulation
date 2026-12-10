"""Two-player Tic-Tac-Toe with a visible, explicitly started lab worker."""
import queue
import threading
import tkinter as tk
from tkinter import messagebox, scrolledtext
from lab import PICTURES, SERVER, TransferWorker, outcome


class Game:
    def __init__(self, root):
        self.root = root
        root.title('X and O | Authorised cybersecurity lab')
        root.geometry('680x750')
        self.events = queue.Queue()
        self.worker = None
        self.thread = None
        self.board = [''] * 9
        self.turn = 'X'
        self.status = tk.StringVar(value='X to play')
        tk.Label(root, text='X and O', font=('Arial', 26, 'bold')).pack(pady=10)
        tk.Label(root, textvariable=self.status, font=('Arial', 14)).pack()
        grid = tk.Frame(root)
        grid.pack(pady=8)
        self.buttons = []
        for i in range(9):
            button = tk.Button(grid, text='', width=5, height=2, font=('Arial', 22), command=lambda i=i: self.move(i))
            button.grid(row=i // 3, column=i % 3, padx=2, pady=2)
            self.buttons.append(button)
        tk.Button(root, text='New game', command=self.reset).pack()
        tk.Label(root, text='Continuous lab monitor — generated dummy pictures only', font=('Arial', 12, 'bold')).pack(pady=(14, 4))
        tk.Label(root, text='Source: ' + str(PICTURES) + '\nReceiver: ' + SERVER, wraplength=650).pack()
        self.consent = tk.BooleanVar(value=False)
        tk.Checkbutton(root, text='I authorise this local dummy-picture demonstration on my own computer.', variable=self.consent).pack(pady=5)
        actions = tk.Frame(root)
        actions.pack()
        self.start_button = tk.Button(actions, text='Start authorised demo', command=self.start)
        self.start_button.pack(side='left', padx=5)
        tk.Button(actions, text='Stop demo', command=self.stop).pack(side='left')
        self.output = scrolledtext.ScrolledText(root, height=10, width=85, state='disabled', font=('Courier', 9))
        self.output.pack(fill='both', expand=True, padx=12, pady=10)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(150, self.poll)

    def move(self, i):
        if self.board[i] or outcome(self.board):
            return
        self.board[i] = self.turn
        self.buttons[i].config(text=self.turn)
        result = outcome(self.board)
        self.turn = 'O' if self.turn == 'X' else 'X'
        self.status.set('Draw!' if result == 'Draw' else result + ' wins!' if result else self.turn + ' to play')

    def reset(self):
        self.board = [''] * 9
        self.turn = 'X'
        self.status.set('X to play')
        for button in self.buttons:
            button.config(text='')

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        if not self.consent.get():
            messagebox.showinfo('Authorisation required', 'Read and select the authorisation checkbox first.')
            return
        self.worker = TransferWorker(self.events)
        self.thread = threading.Thread(target=self.worker.run, daemon=True)
        self.thread.start()
        self.start_button.config(state='disabled')

    def stop(self):
        if self.worker:
            self.worker.stop.set()

    def poll(self):
        while True:
            try:
                message = self.events.get_nowait()
            except queue.Empty:
                break
            self.output.config(state='normal')
            self.output.insert('end', message + '\n')
            self.output.see('end')
            self.output.config(state='disabled')
        if not self.thread or not self.thread.is_alive():
            self.start_button.config(state='normal')
        self.root.after(150, self.poll)

    def close(self):
        self.stop()
        if self.thread and self.thread.is_alive():
            self.root.after(100, self.close)
        else:
            self.root.destroy()


if __name__ == '__main__':
    window = tk.Tk()
    Game(window)
    window.mainloop()
