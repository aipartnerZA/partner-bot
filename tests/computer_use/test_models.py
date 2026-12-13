from __future__ import annotations

from partner_bot.computer_use.models import Element, Frame, Window


def test_frame_parses_dict_and_list():
    assert Frame.parse({"x": 1, "y": 2, "width": 3, "height": 4}).as_list() == [1, 2, 3, 4]
    assert Frame.parse({"x": 1, "y": 2, "w": 3, "h": 4}).as_list() == [1, 2, 3, 4]
    assert Frame.parse([1, 2, 3, 4]).as_list() == [1, 2, 3, 4]
    assert Frame.parse("bad") is None


def test_window_parses_driver_keys():
    window = Window.from_driver(
        {
            "pid": "42",
            "window_id": 7,
            "window_title": "Editor",
            "app_name": "gedit",
            "bounds": {"x": 0, "y": 0, "width": 100, "height": 50},
            "active": True,
        }
    )
    assert window.pid == 42
    assert window.window_id == 7
    assert window.title == "Editor"
    assert window.app_name == "gedit"
    assert window.bounds.width == 100
    assert window.active


def test_element_parses_driver_keys():
    element = Element.from_driver(
        {
            "element_index": 3,
            "element_token": "s1:3",
            "role": "button",
            "label": "Save",
            "enabled": False,
            "actions": ["click"],
            "frame": {"x": 1, "y": 2, "w": 30, "h": 40},
        }
    )
    assert element.index == 3
    assert element.token == "s1:3"
    assert element.name == "Save"
    assert element.enabled is False
    assert element.actions == ("click",)
    assert element.frame.width == 30
    assert "disabled" in element.prompt_line()
