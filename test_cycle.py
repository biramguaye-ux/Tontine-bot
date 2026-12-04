import unittest
import cycle


def tontine(noms=("Elhadj", "Awa", "Moussa"), montant=1000):
    t = cycle.normaliser({"membres": [], "montant": montant})
    for n in noms:
        cycle.ajouter_membre(t, n)
    return t


def payer(t, *noms):
    for n in noms:
        t["paiements_tour"][n] = t["montant"]


class TestCycle(unittest.TestCase):
    def test_ordre_et_doublon(self):
        t = tontine()
        self.assertEqual(t["membres"], ["Elhadj", "Awa", "Moussa"])
        self.assertEqual(cycle.ajouter_membre(t, "awa"), (False, 2))

    def test_impayes_bloquent_le_tirage(self):
        t = tontine()
        payer(t, "Elhadj")
        r = cycle.tirage(t)
        self.assertEqual(r, {"statut": "impayes", "impayes": ["Awa", "Moussa"]})
        self.assertEqual(t["tour"], 1)

    def test_tirage_suit_l_ordre_et_passe_au_tour_suivant(self):
        t = tontine()
        payer(t, "Elhadj", "Awa", "Moussa")
        r = cycle.tirage(t)
        self.assertEqual((r["tour"], r["beneficiaire"], r["montant"]), (1, "Elhadj", 3000))
        self.assertEqual(t["tour"], 2)
        self.assertEqual(t["paiements_tour"], {})
        payer(t, "Elhadj", "Awa", "Moussa")
        self.assertEqual(cycle.tirage(t)["beneficiaire"], "Awa")

    def test_personne_ne_recoit_deux_fois_dans_un_cycle(self):
        t = tontine()
        gagnants = []
        for _ in range(3):
            payer(t, *t["membres"])
            gagnants.append(cycle.tirage(t)["beneficiaire"])
        self.assertEqual(sorted(gagnants), sorted(t["membres"]))
        self.assertEqual(cycle.tirage(t)["statut"], "nouveau_cycle")
        payer(t, *t["membres"])
        self.assertEqual(cycle.tirage(t)["beneficiaire"], "Elhadj")

    def test_mode_test_tire_avec_impayes_et_les_signale(self):
        t = tontine()
        payer(t, "Elhadj")
        r = cycle.tirage(t, mode_test=True)
        self.assertEqual(r["statut"], "ok")
        self.assertEqual(r["impayes"], ["Awa", "Moussa"])
        self.assertEqual(r["montant"], 3000)


if __name__ == "__main__":
    unittest.main()
