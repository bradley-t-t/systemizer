"""What counts as a system working differently, and what only corrects its chart."""
import copy
import unittest

from systemizer.services.registers.SystemChangeService import works_differently

NOW = {"nodes": [["in", "In", 0, 0], ["stock", "Stock", 1, 0, "stock"], ["out", "Out", 2, 0], ["loop", "Loop", 1, 1, "check"]],
       "edges": [["in", "stock", "Adds"], ["stock", "out", "Leaves"], ["loop", "stock", "Undoes", "info"]]}


class WorksDifferently(unittest.TestCase):
    def after(self, *edges):
        old = {"now": NOW}
        new = copy.deepcopy(old)
        new["now"]["edges"] = [list(e) for e in edges]
        return works_differently(old, new)

    def test_feedback_corrected_to_a_flow_is_not_a_change(self):
        self.assertFalse(self.after(*NOW["edges"][:2], ["loop", "stock", "Puts back"]))
        self.assertFalse(self.after(*NOW["edges"][:2], ["stock", "loop", "Is undone"]))

    def test_a_flow_between_other_boxes_is_a_change(self):
        self.assertTrue(self.after(*NOW["edges"], ["loop", "out", "Removes"]))

    def test_a_flow_taken_away_is_a_change(self):
        self.assertTrue(self.after(*NOW["edges"][:1], NOW["edges"][2]))


if __name__ == "__main__":
    unittest.main()
