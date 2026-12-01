"""Backward-compatible entrypoint.

Delegates directly to main.py while allowing interactive or module execution.
"""

from main import run_agent_loop, parse_args
import pyautogui

if __name__ == "__main__":
    pyautogui.FAILSAFE = True
    goal = """crea un file di testo sul desktop e scrivi 'ciao', poi salva il file, infine chiudilo cliccando sulla 'x'. 
    Non usare scorciatoie da tastiera."""
    run_agent_loop(goal)
