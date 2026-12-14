import tempfile
import unittest
from pathlib import Path

from spinelock.cli import main


class TestSpineLock(unittest.TestCase):
    def test_init_open_close_invariants(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertEqual(main(["init", "--dir", str(root)]), 0)
            prog = str(root / "tasks" / "current.progress.json")

            self.assertEqual(main(["open", prog, "root", "V1", "Ship MVP"]), 0)
            self.assertEqual(main(["open", prog, "V1", "V1.1", "Write tests"]), 0)

            # Reject closing parent while child is open
            self.assertEqual(main(["close", prog, "V1", "--status", "pass", "--evidence", "ok"]), 1)

            # Reject closing child without --serves
            self.assertEqual(main(["close", prog, "V1.1", "--status", "pass", "--evidence", "pytest 10/10"]), 1)

            # Accept valid child close, then parent close
            self.assertEqual(
                main(["close", prog, "V1.1", "--status", "pass", "--evidence", "pytest 10/10", "--serves", "Verifies core invariants"]),
                0,
            )
            self.assertEqual(main(["close", prog, "V1", "--status", "pass", "--evidence", "All checks green"]), 0)
            self.assertEqual(main(["path", prog]), 0)


if __name__ == "__main__":
    unittest.main()
