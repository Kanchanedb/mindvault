import unittest

from app.theme_intent import is_library_theme_question


class LibraryThemeIntentTests(unittest.TestCase):
    def test_general_collection_overviews(self):
        for question in (
            "What themes appear across my library?",
            "Themes across my library",
            "What recurring themes do you notice?",
            "What topics keep coming up across my saved screenshots?",
            "What is the common thread in my library?",
            "Can you identify any themes across my saved items?",
            "What are the main topics across all of my saved screenshots?",
            "What are the most common themes across the screenshots I've saved?",
            "Which patterns emerge from what I’ve saved?",
            "What do my screenshots have in common?",
            "Which themes do my screenshots share?",
            "Across my library, what themes stand out?",
            "Summarize the topics in my library.",
            "Could you please summarize my entire library?",
            "What topics do I keep saving?",
            "Give me an overview of everything I saved.",
        ):
            with self.subTest(question=question):
                self.assertTrue(is_library_theme_question(question))

    def test_specific_questions_keep_their_own_retrieval(self):
        for question in (
            "What theme does this screenshot use?",
            "What topics are covered by my presentation?",
            "What color themes did I save?",
            "How many topics are in my library?",
            "What are the themes in my library about Moringa?",
            "What do my screenshots say about design patterns?",
            "Summarize my notes on leadership.",
            "What do my two project screenshots have in common?",
            "What recipes did I save across my library?",
            "Show me the main theme in the email screenshot.",
            "When did I last save a screenshot?",
            "",
        ):
            with self.subTest(question=question):
                self.assertFalse(is_library_theme_question(question))
