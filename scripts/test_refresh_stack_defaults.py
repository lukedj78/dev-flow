"""Which movements of a package are work, and which an install already takes."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from refresh_stack_defaults import admits  # noqa: E402


class Admits(unittest.TestCase):
    def test_inside_the_range(self):
        for curr, new in (("^58.1.4", "58.1.5"), ("^5.108.8", "5.109.0"), ("~58.1.1", "58.1.2"), ("^0.4.1", "0.4.9"), ("~0.4.1", "0.4.9")):
            self.assertTrue(admits(curr, new), (curr, new))

    def test_outside_it(self):
        for curr, new in (("^58.1.4", "59.0.0"), ("~58.1.1", "58.2.0"), ("0.88.2", "0.88.3"), ("^0.4.1", "0.5.0"), ("^0.0.3", "0.0.4"),
                          ("^58.1.4", "58.1.3"), ("^58.1.4", "58.2.0-beta.1"), ("^3.4", "3.5.0")):
            self.assertFalse(admits(curr, new), (curr, new))


if __name__ == "__main__":
    unittest.main()
