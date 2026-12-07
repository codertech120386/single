import unittest

from params import clamp_int, clamp_seconds, parse_query


class ParseQuery(unittest.TestCase):
    def test_pairs(self):
        self.assertEqual(parse_query("mb=64&cores=2"), {"mb": "64", "cores": "2"})

    def test_ignores_bare_words_and_empty(self):
        self.assertEqual(parse_query("flag&ms=5"), {"ms": "5"})
        self.assertEqual(parse_query(""), {})

    def test_value_may_hold_equals(self):
        self.assertEqual(parse_query("q=a=b"), {"q": "a=b"})


class Clamp(unittest.TestCase):
    def test_default_when_absent(self):
        self.assertEqual(clamp_int({}, "mb", 64, 0, 4096), 64)

    def test_bounds(self):
        self.assertEqual(clamp_int({"mb": "99999"}, "mb", 64, 0, 4096), 4096)
        self.assertEqual(clamp_int({"cores": "0"}, "cores", 1, 1, 8), 1)
        self.assertEqual(clamp_int({"ms": "-5"}, "ms", 1, 0, 10), 0)

    def test_not_a_number(self):
        with self.assertRaises(ValueError):
            clamp_int({"mb": "lots"}, "mb", 64, 0, 4096)

    def test_seconds(self):
        self.assertEqual(clamp_seconds({"ms": "1500"}, "ms", 1000, 30.0), 1.5)
        self.assertEqual(clamp_seconds({}, "ms", 1000, 30.0), 1.0)
        self.assertEqual(clamp_seconds({"ms": "999999"}, "ms", 1000, 30.0), 30.0)


if __name__ == "__main__":
    unittest.main()
