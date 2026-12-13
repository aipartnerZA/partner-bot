"""Bundled GTK3 demo app for ``partner-bot-computer-use demo``.

Kept separate from the acceptance fixture so the installed package can run the
demo without depending on the test tree.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402


def main() -> None:
    window = Gtk.Window(title="Partner Bot Computer Use Demo")
    window.set_default_size(420, 180)
    window.set_border_width(12)

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    entry = Gtk.Entry()
    entry.set_name("demo-entry")
    entry.set_placeholder_text("Type here")
    button = Gtk.Button(label="Save")
    button.set_name("demo-save")
    label = Gtk.Label(label="idle")
    label.set_name("demo-status")

    def on_save(_button):
        label.set_text("saved:" + entry.get_text())

    button.connect("clicked", on_save)
    box.pack_start(entry, False, False, 0)
    box.pack_start(button, False, False, 0)
    box.pack_start(label, False, False, 0)
    window.add(box)
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
