import unittest

from kodi_agent_toolkit.walkthrough_pacing import check_holds
from kodi_agent_toolkit.walkthrough_quality import FRAME_BYTES, WIDTH, assess, changes


class PresentationQualityTests(unittest.TestCase):
    def test_sustained_focus_difference_matters_but_clock_and_one_frame_do_not(self):
        black = bytes(FRAME_BYTES)
        clock = bytearray(black)
        for y in range(4):
            clock[y * WIDTH + 172:y * WIDTH + 180] = bytes([255]) * 8
        focus = bytearray(black)
        focus[40 * WIDTH:40 * WIDTH + 32] = bytes([255]) * 32
        frames = [(0, black), (200, bytes(clock)), (400, bytes(clock)),
                  (600, bytes(focus)), (800, black), (1000, bytes(focus)), (1200, bytes(focus))]
        self.assertEqual(changes(frames), [1000])

    def test_visible_text_change_is_distinct_from_a_blinking_caret(self):
        black = bytes(FRAME_BYTES)
        caret = bytearray(black)
        text = bytearray(black)
        for y in range(20, 24):
            caret[y * WIDTH + 90] = 255
            text[y * WIDTH + 90:y * WIDTH + 94] = bytes([255]) * 4
        self.assertEqual(changes([(0, black), (200, bytes(caret)), (400, bytes(caret)),
                                  (600, bytes(text)), (800, bytes(text))]), [600])

    def test_before_slot_admission_long_explicit_waits_require_reason(self):
        step = {"id": "hold", "hold_ms": 49_000}
        with self.assertRaisesRegex(ValueError, "long instructional hold at hold"):
            check_holds({"steps": [step]})
        check_holds({"steps": [{**step, "hold_reason": "Show the complete native refresh."}]})
        with self.assertRaisesRegex(ValueError, "hold_reason"):
            check_holds({"steps": [{"id": "slow", "pause": "selection"}], "pacing": {"selection_ms": 8000}})

    def test_unexplained_gap_fails_independently_of_caption_alignment(self):
        first = {"id": "first", "ms": 300, "caption": "Find Movies", "actions": []}
        second = {"id": "second", "ms": 12_200, "actions": ["down"]}
        events = {"events": [{"inputs": []}, {"inputs": [{"ms": 12_000, "action": "down"}]}]}
        visual = [1600, 12_200]
        srt = "1\n00:00:00,300 --> 00:00:04,300\nFind Movies\n"
        report = assess({"steps": [first, second]}, [first, second], events, 15_000, visual, {}, srt)
        self.assertEqual(report["first_visible_action_ms"], 12_200)
        self.assertEqual(report["unexplained_idle_ms"], 12_200)
        self.assertEqual(report["status"], "failed")
        self.assertTrue(report["captions"]["passed"])

        explained = {**first, "hold_ms": 10_000, "hold_reason": "Wait for library import to finish."}
        report = assess({"steps": [explained, second]}, [explained, second], events, 15_000, visual, {}, srt)
        self.assertEqual(report["longest_unexplained_inactivity_ms"], 2800)
        self.assertEqual(report["status"], "passed")

    def test_documented_hold_separates_independent_idle_intervals(self):
        hold = {"id": "wait", "ms": 6000, "caption": "Watch the guide load",
                "hold_ms": 13_000, "hold_reason": "The guide is loading."}
        next_step = {"id": "loaded", "ms": 25_000, "actions": ["down"]}
        rows = [hold, next_step]
        events = {"events": [{"inputs": []}, {"inputs": [{"ms": 24_900, "action": "down"}]}]}
        srt = "1\n00:00:06,000 --> 00:00:10,000\nWatch the guide load\n"
        report = assess({"steps": rows}, rows, events, 27_000, [25_000], {}, srt)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["longest_unexplained_inactivity_ms"], 6000)
        self.assertEqual(report["unexplained_idle_ms"], 12_000)
        self.assertEqual([(gap["start_ms"], gap["end_ms"]) for gap in report["flagged_intervals"]],
                         [(0, 6000), (19_000, 25_000)])
        self.assertEqual(report["documented_holds"],
                         [{"start_ms": 6000, "end_ms": 19_000, "reason": hold["hold_reason"]}])

    def test_caption_matches_checked_wording_and_valid_nonoverlapping_cue_times(self):
        first = {"id": "one", "ms": 300, "caption": "Open the library"}
        next_step = {"id": "two", "ms": 2300, "caption": "Show movies"}
        rows = [first, next_step]
        events = {"events": [{"inputs": [{"ms": 250}]}, {"inputs": [{"ms": 2250}]}]}
        srt = ("1\n00:00:00,300 --> 00:00:02,300\nOpen the\nlibrary\n\n"
               "2\n00:00:02,300 --> 00:00:04,000\nShow movies\n")

        def grade(subtitles):
            return assess({"steps": rows}, rows, events, 4000, [300, 2300], {}, subtitles)

        self.assertTrue(grade(srt)["captions"]["passed"])
        for old, new in (("Show movies", ""), ("Show movies", "Play music"),
                         ("04,000", "01,900"), ("04,000", "04,001"),
                         ("00,300 --> 00:00:02,300", "00,300 --> 00:00:02,301")):
            with self.subTest(old=old, new=new):
                report = grade(srt.replace(old, new))
                self.assertFalse(report["captions"]["passed"])
                self.assertEqual(report["status"], "failed")
