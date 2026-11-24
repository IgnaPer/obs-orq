"""Punto de entrada de orqobs.exe (consola: --tui, --once)."""
import sys

from orqobs.__main__ import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
