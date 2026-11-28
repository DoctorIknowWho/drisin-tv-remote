"""Replace pynput with a recorder so tests run anywhere (CI has no display)."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

EVENTS = []


class _Key:
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return f"<{name}>"


class _Keyboard:
    def press(self, k): EVENTS.append(("press", k))
    def release(self, k): EVENTS.append(("release", k))
    def type(self, t): EVENTS.append(("type", t))


class _Button:
    left, right = "left", "right"


class _Mouse:
    def move(self, dx, dy): EVENTS.append(("move", dx, dy))
    def click(self, b, n): EVENTS.append(("click", b, n))
    def scroll(self, dx, dy): EVENTS.append(("scroll", dy))


pkg = types.ModuleType("pynput")
kb = types.ModuleType("pynput.keyboard")
kb.Controller, kb.Key = _Keyboard, _Key()
ms = types.ModuleType("pynput.mouse")
ms.Controller, ms.Button = _Mouse, _Button
sys.modules.update({"pynput": pkg, "pynput.keyboard": kb, "pynput.mouse": ms})


@pytest.fixture
def events():
    EVENTS.clear()
    return EVENTS
