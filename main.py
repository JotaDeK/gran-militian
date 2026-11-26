"""Punto de entrada: python main.py

Autor: Johan Stiven Gonzalez H.
"""
import os
import sys

from paths import user_data_path
from game import Game


def main():
    os.chdir(os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False)
             else os.path.dirname(os.path.abspath(__file__)))
    os.makedirs(os.path.dirname(user_data_path("assets/maps/map1.json")), exist_ok=True)
    Game().run()


if __name__ == "__main__":
    main()
