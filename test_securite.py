import asyncio, os, tempfile, types, unittest

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["PORT"] = "0"
os.environ["ADMIN_ID"] = "111"
import main  # noqa: E402


class Msg:
    def __init__(self, sortie):
        self.sortie = sortie
        self.photo = []

    async def reply_text(self, t, **k):
        self.sortie.append(t)


class Upd:
    def __init__(self, uid, sortie):
        self.message = Msg(sortie)
        self.effective_user = types.SimpleNamespace(id=uid, first_name="Admin" if uid == 111 else "Autre")


class Ctx:
    def __init__(self, line):
        self.args = line.split()


def run(cmd, uid, line=""):
    sortie = []
    asyncio.run(getattr(main, cmd)(Upd(uid, sortie), Ctx(line)))
    return "\n".join(sortie)


ADMIN, AUTRE = 111, 222


class TestSecurite(unittest.TestCase):
    def setUp(self):
        main.tontines.clear()
        main.preuves.clear()
        main.ETAT["mode_test"] = False
        run("creer", ADMIN, "t 1000")
        for n in ("Elhadj", "Awa"):
            run("rejoindre", ADMIN, f"t {n}")

    def test_mode_test_reserve_a_l_admin(self):
        self.assertIn("Seul l'admin", run("mode_test", AUTRE, "on"))
        self.assertFalse(main.ETAT["mode_test"])
        run("mode_test", ADMIN, "on")
        self.assertTrue(main.ETAT["mode_test"])
        self.assertIn("Seul l'admin", run("mode_test", AUTRE, "off"))
        self.assertTrue(main.ETAT["mode_test"])

    def test_status_ouvert_a_tous(self):
        self.assertIn("RÉEL", run("mode_test", AUTRE, "status"))
        run("mode_test", ADMIN, "on")
        self.assertIn("TEST", run("mode_test", AUTRE, "status"))

    def test_sans_admin_id_personne_n_est_admin(self):
        os.environ.pop("ADMIN_ID")
        try:
            self.assertIn("Seul l'admin", run("mode_test", ADMIN, "on"))
            self.assertIn("Seul l'admin", run("tirage", ADMIN, "t"))
        finally:
            os.environ["ADMIN_ID"] = "111"

    def test_tirage_et_valider_manuel_reserves(self):
        self.assertIn("Seul l'admin", run("tirage", AUTRE, "t"))
        self.assertIn("Seul l'admin", run("valider_manuel", AUTRE, "t Elhadj 1000"))
        self.assertEqual(main.tontines["t"]["paiements_tour"], {})

    def test_valider_sans_capture_refuse_aux_autres_meme_en_mode_test(self):
        run("mode_test", ADMIN, "on")
        self.assertIn("Aucune preuve", run("valider", AUTRE, "t Elhadj 1000"))
        self.assertEqual(main.tontines["t"]["paiements_tour"], {})

    def test_avertissement_a_chaque_validation_en_mode_test(self):
        run("mode_test", ADMIN, "on")
        out = run("valider", ADMIN, "t Elhadj 1000")
        self.assertIn("⚠️ MODE TEST ACTIF - Preuve non vérifiée - Activé par Admin", out)
        out = run("valider_manuel", ADMIN, "t Awa 1000")
        self.assertIn("MODE TEST ACTIF", out)

    def test_valider_manuel_en_mode_reel_sans_bandeau(self):
        out = run("valider_manuel", ADMIN, "t Elhadj 1000")
        self.assertIn("validé", out)
        self.assertNotIn("MODE TEST", out)

    def test_off_marque_et_retire_les_preuves_de_test(self):
        run("mode_test", ADMIN, "on")
        run("valider", ADMIN, "t Elhadj 1000")
        self.assertIn("TEST - ne compte pas pour vrai", run("liste_preuves", ADMIN, "t"))
        out = run("mode_test", ADMIN, "off")
        self.assertIn("1 paiement(s) de test retiré(s)", out)
        self.assertFalse(main.ETAT["mode_test"])
        self.assertEqual(main.tontines["t"]["paiements_tour"], {})
        self.assertIn("TEST - ne compte pas pour vrai", run("liste_preuves", ADMIN, "t"))
        self.assertIn("Tirage impossible", run("tirage", ADMIN, "t"))


if __name__ == "__main__":
    unittest.main()
