"""v0.4.1: the channel name as a tag next to the facecam that pops in and leaves, instead of a fixed pill."""
import pytest

from streamcut import style_v04 as V

PROF = {"handle": "somebody"}


def modes(first_z: float | None, n: int) -> list:
    if first_z is None:
        return ["S"] * n
    k = int(round(first_z * 60))
    return ["S"] * k + ["Z"] * (n - k)


def test_tag_enters_on_the_first_cut_to_the_face():
    n = 60 * 40
    spans = V.handle_spans(modes(5.0, n), n, [], PROF)
    assert spans[0] == pytest.approx((5.0, 5.0 + 3.5 + V.TAG_OUT))
    assert spans[-1] == pytest.approx((38.0, 40.0))                 # outro: the last 2 s


def test_tag_when_the_clip_opens_on_the_face_or_has_no_face_shot():
    n = 60 * 30
    assert V.handle_spans(modes(0.0, n), n, [], PROF)[0][0] == pytest.approx(0.3)
    assert V.handle_spans(modes(None, n), n, [], PROF)[0][0] == pytest.approx(0.3)
    assert V.handle_spans(modes(9.0, n), n, [], PROF)[0][0] == pytest.approx(0.3)   # first face shot after 8 s


def test_tag_yields_to_a_chat_card_over_its_entry():
    n = 60 * 30
    spans = V.handle_spans(modes(5.0, n), n, [("hola", 4.0, 7.0)], PROF)
    assert spans[0] == pytest.approx((7.0, 7.0 + 3.5 + V.TAG_OUT))


def test_short_clip_has_no_outro_and_settings():
    n = 60 * 6
    spans = V.handle_spans(modes(1.0, n), n, [], PROF)
    assert spans == [pytest.approx((1.0, 1.0 + 3.5 + V.TAG_OUT))]
    n = 60 * 30
    assert len(V.handle_spans(modes(1.0, n), n, [], {**PROF, "handle_outro": False})) == 1
    assert V.handle_spans(modes(1.0, n), n, [], {**PROF, "handle_seconds": 2})[0][1] == pytest.approx(1 + 2 + V.TAG_OUT)
    assert V.handle_spans(modes(1.0, n), n, [], {**PROF, "handle_mode": "off"}) == []
    assert V.handle_spans(modes(1.0, n), n, [], PROF, {"handle": False}) == []
    assert V.handle_spans(modes(1.0, n), n, [], {}) == []                         # no handle in the profile


def test_fixed_mode_is_the_v04_pill_all_through_the_clip():
    n = 60 * 30
    assert V.handle_spans(modes(5.0, n), n, [("x", 1, 2)], {**PROF, "handle_mode": "fixed"}) == [(0.0, 30.0)]
    assert V.PILL_Y == 1560


def test_tag_position_and_look():
    assert V.TAG_Y == {"S": 710, "Z": 1180}                       # card's bottom edge / the face-game split
    s, a = V.tag_look(5.0, (5.0, 9.0), 30.0)
    assert s == pytest.approx(0.55) and a == 1.0                   # pops in
    s, a = V.tag_look(9.0 - V.TAG_OUT / 2, (5.0, 9.0), 30.0)
    assert s == pytest.approx(0.95) and a == pytest.approx(0.5)    # shrinks to 0.9 and fades out
    assert V.tag_look(29.99, (28.0, 30.0), 30.0)[1] == 1.0         # the outro stays until the end
