import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from store_forward import StoreForward


class StoreForwardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sf = StoreForward(os.path.join(self.tmp.name, "t.db"))

    def tearDown(self):
        self.sf.close()
        self.tmp.cleanup()

    def test_fifo_and_delete_after_success(self):
        for i in range(5):
            self.sf.enqueue(bytes([i]))
        got = []
        self.assertEqual(self.sf.flush(lambda p: got.append(p) or True), 5)
        self.assertEqual(got, [bytes([i]) for i in range(5)])
        self.assertEqual(self.sf.pending_count(), 0)

    def test_stop_on_failure_keeps_order(self):
        for i in range(5):
            self.sf.enqueue(bytes([i]))
        calls = {"n": 0}

        def flaky(p):
            calls["n"] += 1
            return calls["n"] <= 2
        self.assertEqual(self.sf.flush(flaky), 2)
        self.assertEqual(self.sf.pending_count(), 3)
        got = []
        self.sf.flush(lambda p: got.append(p) or True)
        self.assertEqual(got, [bytes([2]), bytes([3]), bytes([4])])

    def test_ring_buffer_limit(self):
        sf = StoreForward(os.path.join(self.tmp.name, "r.db"), max_rows=3)
        for i in range(10):
            sf.enqueue(bytes([i]))
        self.assertEqual(sf.pending_count(), 3)
        got = []
        sf.flush(lambda p: got.append(p) or True)
        self.assertEqual(got, [bytes([7]), bytes([8]), bytes([9])])
        sf.close()


if __name__ == "__main__":
    unittest.main()
