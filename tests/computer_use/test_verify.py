from __future__ import annotations

from partner_bot.computer_use.models import ActionStatus, Element, Snapshot
from partner_bot.computer_use.verify import (
    Postcondition,
    absent,
    present,
    text_present,
    title_contains,
    value_is,
)


def snap(*elements: Element, title: str = "Fake", truncated: bool = False) -> Snapshot:
    return Snapshot(pid=1, window_id=2, generation=1, title=title, elements=elements, truncated=truncated)


def test_value_exact_and_contains():
    s = snap(Element(index=0, token="s1:0", role="text", label="Name", value="hello"))
    assert value_is(token="s1:0", expected="hello").check(s).status is ActionStatus.VERIFIED
    assert value_is(token="s1:0", expected="hell", contains=True).check(s).status is ActionStatus.VERIFIED
    assert value_is(token="s1:0", expected="nope").check(s).status is ActionStatus.FAILED


def test_value_token_falls_back_to_stable_index():
    s = snap(Element(index=0, token="s2:0", role="text", label="Name", value="hello"))
    result = value_is(token="s1:0", expected="hello").check(s)
    assert result.status is ActionStatus.VERIFIED


def test_presence_and_absence():
    s = snap(Element(index=0, token="s1:0", role="button", label="Save"))
    assert present(role="button", name="Save").check(s).status is ActionStatus.VERIFIED
    assert absent(role="button", name="Cancel").check(s).status is ActionStatus.VERIFIED
    assert present(role="button", name="Cancel").check(s).status is ActionStatus.FAILED


def test_absence_unverified_when_truncated():
    s = snap(truncated=True)
    assert absent(role="button", name="Cancel").check(s).status is ActionStatus.UNVERIFIED


def test_title_and_text():
    s = snap(Element(index=0, token="s1:0", role="label", label="saved:hello"), title="Editor")
    assert title_contains("edit").check(s).status is ActionStatus.VERIFIED
    assert text_present("saved").check(s).status is ActionStatus.VERIFIED
    assert text_present("nope").check(s).status is ActionStatus.FAILED


def test_custom_description():
    post = Postcondition("element_present", role="button", description="save button exists")
    assert post.describe() == "save button exists"
