import os, tempfile, unittest
from datetime import date
import storage
from montant import extraire_dates


class TestStorage(unittest.TestCase):
    def test_persistance(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.json")
            etat = storage.charger(p)
            self.assertEqual(etat["tontines"], {})
            etat["tontines"]["test2"] = {"membres": ["Aa"], "montant": 5000}
            etat["hashes"].append("abc")
            storage.sauver(p, etat)
            etat2 = storage.charger(p)
            self.assertEqual(etat2["tontines"]["test2"]["membres"], ["Aa"])
            self.assertEqual(etat2["hashes"], ["abc"])


class TestDates(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(extraire_dates("31 juillet 2026 à 13:42"), [date(2026, 7, 31)])
        self.assertEqual(extraire_dates("04/12/2026 10:00"), [date(2026, 12, 4)])
        self.assertEqual(extraire_dates("2026-12-04"), [date(2026, 12, 4)])
        self.assertEqual(extraire_dates("4 déc. 2026"), [date(2026, 12, 4)])
        self.assertEqual(extraire_dates("12 Aug 2026"), [date(2026, 8, 12)])

    def test_pas_de_date(self):
        self.assertEqual(extraire_dates("07 48 84 48 10 158.415F"), [])


if __name__ == "__main__":
    unittest.main()
