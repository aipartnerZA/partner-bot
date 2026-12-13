#!/usr/bin/env python3
"""Small GTK3 fixture app for the Linux computer-use acceptance suite.

Normal mode exposes an entry and a Save button. Canvas mode exposes a
Gtk.DrawingArea with no actionable AT-SPI child, which is the case where the
driver must fall back to a window-local pixel click.
"""

from __future__ import annotations

import argparse

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", default="PartnerBot Acceptance App")
    parser.add_argument("--initial", default="")
    parser.add_argument("--canvas", action="store_true")
    args = parser.parse_args()

    window = Gtk.Window(title=args.title)
    window.set_default_size(420, 180)
    window.set_border_width(12)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    window.add(box)

    label = Gtk.Label(label="idle")
    label.set_name("status-label")

    if args.canvas:
        area = Gtk.DrawingArea()
        area.set_size_request(320, 120)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

        def on_press(_widget, _event):
            label.set_text("canvas-clicked")
            return True

        area.connect("button-press-event", on_press)
        box.pack_start(area, False, False, 0)
    else:
        entry = Gtk.Entry()
        entry.set_name("name-entry")
        entry.set_text(args.initial)
        entry.set_placeholder_text("Type here")

        button = Gtk.Button(label="Save")
        button.set_name("save-button")

        def on_save(_button):
            label.set_text("saved:" + entry.get_text())

        button.connect("clicked", on_save)
        box.pack_start(entry, False, False, 0)
        box.pack_start(button, False, False, 0)

    box.pack_start(label, False, False, 0)
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
