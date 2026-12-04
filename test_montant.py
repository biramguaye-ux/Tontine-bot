import unittest
from montant import extraire_montant


class TestMontant(unittest.TestCase):
    def test_wave_point(self):
        self.assertEqual(extraire_montant("158.415F"), 158415)

    def test_virgule(self):
        self.assertEqual(extraire_montant("158,415F"), 158415)

    def test_espace_fcfa(self):
        self.assertEqual(extraire_montant("10 000 FCFA"), 10000)

    def test_telephone_devant_montant(self):
        self.assertEqual(extraire_montant("De Gneba R 07 48 84 48 10 158.415F"), 158415)

    def test_capture_wave_complete(self):
        texte = "01:38 LTE\nTransfert\n158.415F\nDe Gneba R 07 48 84 48 10 158.415F\n31 juillet 2026 a 13:42\nAjouter un commentaire."
        self.assertEqual(extraire_montant(texte), 158415)

    def test_plus_grand_montant(self):
        self.assertEqual(extraire_montant("Frais 15F\nTotal 158.415F"), 158415)

    def test_sans_devise(self):
        self.assertIsNone(extraire_montant("07 48 84 48 10\n31 juillet 2026 a 13:42\nID 1234567890"))

    def test_telephone_seul(self):
        self.assertIsNone(extraire_montant("0748844810 F"))

    def test_message_du_bot_ignore(self):
        texte = "Preuve recue de X : Montant détecté\n10158415 FCFA. Tape /valider [nom_tontine]"
        self.assertIsNone(extraire_montant(texte))


if __name__ == "__main__":
    unittest.main()
