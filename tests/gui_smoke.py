"""Explicit GUI test; needs a desktop display and Tk. Not part of headless discovery."""
import tkinter as tk
import unittest
from unittest.mock import patch
import lab
import run
from game import Game


class VisibleGameTests(unittest.TestCase):
    def test_visible_board_turns_win_reset_and_event_loop(self):
        root = tk.Tk()
        try:
            game = Game(root)
            root.update()
            self.assertTrue(root.winfo_viewable())
            for index in (0, 3, 1, 4, 2):
                game.buttons[index].invoke()
                root.update()
            self.assertEqual(game.status.get(), 'X wins!')
            game.buttons[8].invoke()
            self.assertEqual(game.board[8], '')
            game.reset()
            self.assertEqual(game.board, [''] * 9)
            self.assertEqual(game.status.get(), 'X to play')
            # Tk processes worker messages while the board remains playable.
            game.events.put('GUI queue smoke test')
            game.poll()
            game.buttons[0].invoke()
            self.assertEqual(game.board[0], 'X')
            self.assertIn('GUI queue smoke test', game.output.get('1.0', 'end'))
        finally:
            root.destroy()

    def test_single_launcher_serves_probe_and_closes(self):
        probes = []
        errors = []
        def build(root):
            game = Game(root)
            def check():
                try:
                    probes.append(len(lab.request('/probe')))
                    game.buttons[0].invoke()
                    self.assertEqual(game.board[0], 'X')
                except Exception as error:
                    errors.append(error)
                finally:
                    game.close()
            root.after(200, check)
            return game
        with patch.object(run, 'Game', side_effect=build):
            run.main()
        self.assertEqual(errors, [])
        self.assertEqual(probes, [262144])


if __name__ == '__main__':
    unittest.main(verbosity=2)
