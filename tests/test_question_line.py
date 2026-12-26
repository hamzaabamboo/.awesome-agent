import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared/hooks"))
from question_line import question_faults, question_in, unclear


class QuestionIn(unittest.TestCase):
    def check(self, text, question):
        self.assertEqual(question_in(text), question)

    def test_plain_bold_and_list_lines(self):
        self.check("All done.\n\nNeeds user: pick the red or the blue logo.", "pick the red or the blue logo.")
        self.check("**Needs user:** say go.", "say go.")
        self.check("**Needs user**: say go.", "say go.")
        self.check("**Needs user: say go.**", "say go.")
        self.check("- External blocker: the bank must answer.\n- Tests pass.", "the bank must answer.")
        self.check("2. needs user: say go.\n   It takes a minute.\n3. Pushed.", "say go.\n   It takes a minute.")

    def test_a_list_or_code_after_a_colon_belongs_to_it(self):
        self.check("**Needs user**, same two questions as before:\n\n1. Red?\n\n2. Big?\n\nThe rest is done.", "same two questions as before:\n1. Red?\n2. Big?")
        self.check("Needs user: paste this:\n```\na\n\nb\n```\nThen I go on.", "paste this:\n```\na\n\nb\n```")

    def test_several_lines_become_one_question(self):
        self.check("Needs user: red or blue?\nExternal blocker: the key is missing.", "red or blue?\n\nthe key is missing.")

    def test_no_question(self):
        for text in ("Done.", "The form needs user names.", "Needs user accounts first.", "```\nNeeds user: example\n```", "The line `Needs user:` is missing."):
            self.check(text, None)

    def test_a_session_can_take_its_question_back(self):
        for text in ("Needs user: none.", "Needs user: nothing right now", "**Needs user:** nothing, answered elsewhere",
                     "Needs user: nothing yet. The steps for bringing the progress over come when it is live."):
            self.check(text, "")
        self.check("Needs user: nothing else, just plug in the drive with the old photos.", "nothing else, just plug in the drive with the old photos.")


class Unclear(unittest.TestCase):
    def test_what_points_elsewhere(self):
        for question in ("bring your progress over once in each browser, with the steps from my last report.",
                         "install the file on the phone yourself with the steps above.",
                         "bring your progress over in each browser you used, with the steps I sent earlier.",
                         "reply `all yes` to put everything live, or just the ones you want.",
                         'reply "install on the phone" to get exactly what the table shows.',
                         "may I use the colours from the chart for the new shop page?",
                         "reply `publish` for these three, and `ship it` for the new camera page."):
            self.assertIn("elsewhere", unclear(question) or "", question)

    def test_a_question_that_another_session_asks(self):
        for question in ("say yes to the Receptionist to publish the fix of the averages.",
                         "answer Shop guy by Monday: does he print the banner, yes or no?",
                         "tell [Shop guy](t3-thread://v2/a/b) whether you have already cut the paper."):
            self.assertIn("another session", unclear(question) or "", question)

    def test_codes_and_bare_choices(self):
        for question in ('"21 yes" to push the offline mode of the site, which puts it live.',
                         "which look should the little winter hat get, 1, 2 or 3?",
                         "tell me A, B or C, and whether the voice should be lower.",
                         "do steps 1 to 5 in the browser where you use the timer most."):
            self.assertIn("numbers or letters", unclear(question) or "", question)

    def test_too_short_to_mean_anything(self):
        for question in ('write "go live".', "which one?", 'the words "yes, go live".'):
            self.assertIn("what it is about", unclear(question) or "", question)

    def test_questions_that_stand_alone(self):
        for question in ("keep the login with a password for the web server, or remove it? I recommend removing it, because it is attacked all day.",
                         "two answers for the site:\n1. Put the new sign-in page live? It stops new sign-ins for 4 minutes.\n2. Take the old job off the About page?",
                         "which layout for the project list? A puts the filters above it, B puts it beside the desk. I recommend B.",
                         "which table should the shop page show first, the prices or the opening hours? I recommend the prices.",
                         "measure the hat: A (around the edge) and B (over the top), both in mm, as on the first sheet.",
                         "open Settings > Hooks in Codex on this Mac and trust the new hooks; without that the check does not run there.",
                         "plug a drive with at least 75 GB free into this Mac, so that the old photos can move to it.",
                         "put version 0.5.0 live at https://example.com/camera/? It makes the pictures sharper."):
            self.assertIsNone(unclear(question), question)


class Faults(unittest.TestCase):
    CLEAR = "Built.\n\n![The new shop page](/work/shop.png)\n\nNeeds user: put the new shop page live? I recommend yes; every check passes."

    def test_only_a_message_with_an_unclear_question_is_sent_back(self):
        self.assertIn("Rewrite the line", question_faults({}, "Built.\n\nNeeds user: which one, 1, 2 or 3?")[0])
        for message in (None, "", "See the steps above.", "All live.\n\nNeeds user: nothing", self.CLEAR):
            self.assertEqual(question_faults({}, message), [], message)

    def test_a_reply_that_drops_an_open_question_is_sent_back(self):
        state = {}
        question_faults(state, self.CLEAR)
        self.assertEqual(question_faults(state, "\u2014"), [])
        self.assertIn("put the new shop page live?", question_faults(state, "Fixed the footer too.")[0])
        self.assertEqual(question_faults(state, "Fixed the footer.\n\nNeeds user: nothing"), [])
        self.assertEqual(question_faults(state, "Fixed the header."), [])


class EmptyRequests(unittest.TestCase):
    def empty(self, message):
        return any("does not show" in fault for fault in question_faults({}, message))

    def test_a_table_to_answer_by_number_with_links_shows_nothing(self):
        table = "| | Ready | Details |\n|---|---|---|\n| 1 | Shop: publish the fix | [report](/work/shop.md) |\n| 2 | Blog: publish the fix | [report](https://x.jp/blog) |"
        self.assertTrue(self.empty(f"{table}\n\nNeeds user: say yes by number to the two finished fixes for the shop and the blog."))

    def test_names_and_a_hint_to_the_chat_show_nothing(self):
        self.assertTrue(self.empty("Both letters are ready.\n\nNeeds user: may I send your letters to North Bank and South Bank? You can read the texts in the chat. I recommend yes."))
        self.assertTrue(self.empty("Needs user: reply `ship it` to put version 0.5.0 of the camera page live at https://x.jp/camera."))
        self.assertTrue(self.empty("Run this:\n```\nnpm publish\n```\n\nNeeds user: may I publish the new version of the package today?"))

    def test_the_exact_text_a_picture_or_today_and_after_show_it(self):
        ask = "\n\nNeeds user: may I send both bids to the two shops tonight? I recommend yes, because it costs nothing."
        text = "Hello, I build small shop pages and can start on Monday for 4,000."
        for shown in (f"Bid 1:\n```\n{text}\n```\nBid 2:\n```\n{text}\n```", f"Bid 1:\n> {text}", "![Both bids](/work/bids.png)",
                      "- **Shop:** today it shows no price. After: it shows the price.",
                      "| | Today | After your yes |\n|---|---|---|\n| Shop | no price | with the price |"):
            self.assertFalse(self.empty(shown + ask), shown)

    def test_questions_that_let_nothing_out(self):
        for question in ("what is your current address, with the postal code? Seven more letters need it before they can be sent.",
                         "which layout for the project list? A puts the filters above it, B puts it beside the desk. I recommend B.",
                         "plug a drive with at least 75 GB free into this Mac, so that the old photos can move to it.",
                         "nothing"):
            self.assertFalse(self.empty(f"Done.\n\nNeeds user: {question}"), question)

    def test_a_repeated_question_needs_no_second_picture(self):
        state = {}
        self.assertEqual(question_faults(state, Faults.CLEAR), [])
        self.assertEqual(question_faults(state, Faults.CLEAR.replace("![The new shop page](/work/shop.png)", "The footer is fixed too.")), [])


if __name__ == "__main__":
    unittest.main()
