"""Set looks: functions that restyle the loaded set (lights, materials, fog, render settings)."""
import importlib


def load(name):
    return importlib.import_module("." + name, __name__).run
