import json
import unittest

from app.grounding import checked_choice_ids, selected_answers, statements


def select(offered, *choices):
    return selected_answers(json.dumps({"items": list(choices)}), offered)


class StatementTests(unittest.TestCase):
    def test_retains_ocr_heading_and_single_wrapped_lines(self):
        self.assertEqual(statements("## Question\n\nMoringa Dal:\nPressure cook the dal\nfor 8 minutes. Serve warm."), [
            "## Question", "Moringa Dal:\nPressure cook the dal\nfor 8 minutes.", "Serve warm.",
        ])

    def test_numbers_and_repeated_sentences_do_not_create_extra_choices(self):
        self.assertEqual(statements("1. Check the soil. Check the soil.\n\n[3]\n\n2. Water if dry."), [
            "Check the soil.", "Water if dry.",
        ])


class SelectionTests(unittest.TestCase):
    def test_list_items_keep_original_source_and_case(self):
        result = select({12: "Moringa Dal, Coconut\nStir-Fry, and Soup."}, "moringa dal", "coconut stir-fry", "Moringa Dal", "Soup")
        self.assertEqual(result, [(12, "Moringa Dal"), (12, "Coconut Stir-Fry"), (12, "Soup")])

    def test_invented_answers_and_reference_markers_do_not_create_sources(self):
        offered = {1: "Stir in cream.", 2: "[12], [3]."}
        self.assertEqual(select(offered, "add salt", "[12]", 3), [])
        self.assertEqual(select(offered), [])
        for content in ("null", "{}", "invalid"):
            with self.subTest(content=content), self.assertRaises(ValueError):
                selected_answers(content, offered)

    def test_omitted_condition_keeps_it_in_the_answer(self):
        statement = "Do not water the seedlings unless the soil feels dry."
        self.assertEqual(select({2: statement}, "water the seedlings"), [(2, statement)])

    def test_a_factual_value_can_be_checked_against_each_possible_subject(self):
        offered = {1: "Water the garden for 12 minutes.", 2: "Simmer the soup for 12 minutes."}
        result = selected_answers('{"items":["12 minutes"]}', offered, check_all_matches=True)
        self.assertEqual(result, [(1, "12 minutes"), (2, "12 minutes")])

    def test_qualifier_in_instructions_keeps_recipe_heading_concise(self):
        self.assertEqual(select({1: "Coconut Stir-Fry: Cook until tender."}, "Coconut Stir-Fry"), [(1, "Coconut Stir-Fry")])

    def test_cannot_invent_numbers_or_quote_a_part_of_a_decimal_or_range(self):
        offered = {1: "Use 12.5 grams.", 2: "Cook for 7–9 minutes.", 3: "Outside it was −4 degrees."}
        self.assertEqual(select(offered, "12", "2", "9", "4 degrees"), [])


class AnswerCheckTests(unittest.TestCase):
    def test_accepts_only_independently_selected_excerpts(self):
        self.assertEqual(checked_choice_ids('{"supported_ids":[4,1,4]}', {1, 3, 4}), [4, 1])
        self.assertEqual(checked_choice_ids('{"supported_ids":[]}', {1, 3}), [])

    def test_invalid_check_cannot_approve_an_answer(self):
        for raw in ('', '[]', 'null', '{"claims":[]}', '{"supported_ids":"1"}',
                    '{"supported_ids":[1,true]}', '{"supported_ids":[1,4]}',
                    '{"supported_ids":[1],"unsupported_ids":[1]}'):
            with self.subTest(raw=raw):
                self.assertEqual(checked_choice_ids(raw, {1}), [])
