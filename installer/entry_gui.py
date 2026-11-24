"""Punto de entrada de Obs.Orq.exe (ventana, sin consola)."""
import sys

from orqobs.__main__ import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
