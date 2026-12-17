import unittest
from unittest.mock import Mock

from app.fact_verifier import verify_fact_choices


def choice(quote, answer, context="", title="Screenshot", choice_id=1):
    return {"id": choice_id, "quote": quote, "answer": answer, "context": context, "source_title": title}


class FactVerifierTests(unittest.TestCase):
    def setUp(self):
        self.soup = choice("For the soup, simmer the leaves for 12 minutes before blending.", "12 minutes",
                           "Moringa Leaf Soup: Blend tender leaves. For the soup, simmer the leaves for 12 minutes before blending.",
                           title="Moringa Dal and more recipes")
        self.headings = ["Moringa Dal  Simmer lentils and leaves.", "Moringa Leaf Soup: Blend tender leaves."]
        self.value = Mock(return_value="Fact: The soup simmers for 12 minutes.\nANSWER=12 minutes")

    def test_lowercase_subject_links_to_same_dish_only(self):
        self.assertEqual(verify_fact_choices("how many minutes should i simmer moringa dal?", [self.soup],
                                             self.value, self.headings), [])
        self.value.assert_not_called()
        self.assertEqual(verify_fact_choices("how many minutes should i simmer moringa leaf soup?", [self.soup],
                                             self.value, self.headings), [1])

    def test_a_heading_after_an_unrelated_fact_cannot_bind_it_to_that_subject(self):
        description = "Simmer the leaves for 12 minutes."
        previous = choice(description, "12 minutes", f"An earlier recipe. {description} Moringa Dal: Simmer lentils.",
                          title="Moringa Dal and more recipes")
        self.assertEqual(verify_fact_choices("How many minutes for Moringa Dal?", [previous], self.value), [])
        self.value.assert_not_called()

    def test_value_in_the_wrong_unit_cannot_answer_how_many(self):
        self.assertEqual(verify_fact_choices("How many calories per serving does Moringa Leaf Soup contain?",
                                             [self.soup], self.value), [])
        self.value.assert_not_called()

    def test_event_start_and_end_are_distinct(self):
        reg = choice("Team registration opens at eight in the morning.", "eight in the morning")
        reply = Mock(return_value="Source fact: Registration opens at eight in the morning.\nANSWER=eight in the morning")
        self.assertEqual(verify_fact_choices("When does registration close?", [reg], reply), [])
        self.assertEqual(verify_fact_choices("When does registration start?", [reg], reply), [1])
        self.assertEqual(reply.call_count, 1)

    def test_a_template_suggesting_an_owner_does_not_establish_a_person(self):
        template = choice("Use a meeting recap to record decisions, owners and deadlines.", "owners and deadlines",
                          title="team-emails.png")
        self.assertEqual(verify_fact_choices("Who owns the meeting recap and what deadline did they give?", [template],
                                             lambda *_: "Fact: The team handles it.\nANSWER=team"), [])

    def test_absent_invalid_or_changed_values_are_rejected(self):
        for reply in ["ANSWER=ABSENT", "Probably 12 minutes", "ANSWER=13 minutes", None]:
            with self.subTest(reply=reply):
                self.assertEqual(verify_fact_choices("How many minutes for Moringa Leaf Soup?", [self.soup],
                                                     lambda *_: reply), [])

    def test_decimal_cannot_be_matched_as_a_whole_number(self):
        value = choice("Use 12.5 grams.", "12.5 grams")
        self.assertEqual(verify_fact_choices("How many grams?", [value], lambda *_: "ANSWER=12"), [])

    def test_list_questions_continue_to_the_list_checker(self):
        self.assertIsNone(verify_fact_choices("Which dishes did I save?", [self.soup], self.value))
        self.value.assert_not_called()
