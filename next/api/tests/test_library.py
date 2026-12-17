import unittest
from unittest.mock import MagicMock, patch

from app import main


class LibraryPagingTests(unittest.TestCase):
    def test_library_page_uses_24_items_and_reports_total(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        summary_cursor = MagicMock()
        summary_cursor.fetchone.return_value = {"total_count": 55, "category_count": 3}
        count_cursor = MagicMock()
        count_cursor.fetchone.return_value = {"count": 55}
        rows_cursor = MagicMock()
        rows_cursor.fetchall.return_value = [
            {"id": f"asset-{index}", "goal_id": None, "review_status": "suggested"}
            for index in range(24)
        ]
        connection.execute.side_effect = [summary_cursor, count_cursor, rows_cursor]
        with patch.object(main, "connect", return_value=connection):
            result = main.list_asset_page(page=2)
        self.assertEqual(len(result["items"]), 24)
        self.assertEqual(result["total_count"], 55)
        self.assertEqual(result["page_count"], 3)
        self.assertEqual(connection.execute.call_args_list[2].args[1], (24, 24))

    def test_search_page_filters_and_slices_ranked_results(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        summary_cursor = MagicMock()
        summary_cursor.fetchone.return_value = {"total_count": 40, "category_count": 2}
        connection.execute.return_value = summary_cursor
        rows = [
            {"id": f"asset-{index}", "original_name": f"{index}.png", "category": "Food & Recipes",
             "match_type": "exact", "match_score": 1.0, "goal_id": None}
            for index in range(30)
        ]
        with patch.object(main, "connect", return_value=connection):
            with patch.object(main, "hybrid_search", return_value=rows) as search:
                result = main.list_asset_page("food", page=2, category="Food & Recipes", sort_by="relevance")
        search.assert_called_once_with("food", limit=40)
        self.assertEqual(len(result["items"]), 6)
        self.assertEqual(result["total_count"], 30)
        self.assertEqual(result["items"][0]["id"], "asset-24")


if __name__ == "__main__":
    unittest.main()
