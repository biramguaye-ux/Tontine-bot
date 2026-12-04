"""Logique du cycle d'une tontine : ordre des membres, paiements du tour, bénéficiaire, tirage."""


def normaliser(t):
    t.setdefault("membres", [])
    t.setdefault("tour", 1)
    t.setdefault("recus", [])            # membres qui ont déjà reçu dans le cycle en cours
    t.setdefault("paiements_tour", {})   # membre -> montant validé pour le tour en cours
    t.setdefault("attente", {})          # membre -> {"user_id", "nom_telegram"} : cotisation déclarée, pas encore validée
    t.setdefault("historique", [])
    return t


def trouver_membre(t, nom):
    for m in t["membres"]:
        if m.lower() == nom.lower():
            return m
    return None


def ajouter_membre(t, nom):
    """Ajoute à la fin de l'ordre. Renvoie (ajouté, position)."""
    existant = trouver_membre(t, nom)
    if existant:
        return False, t["membres"].index(existant) + 1
    t["membres"].append(nom)
    return True, len(t["membres"])


def ont_paye(t):
    return [m for m in t["membres"] if m in t["paiements_tour"]]


def impayes(t):
    return [m for m in t["membres"] if m not in t["paiements_tour"]]


def en_attente(t):
    return [m for m in impayes(t) if m in t["attente"]]


def collecte(t):
    return sum(t["paiements_tour"].values())


def cagnotte(t):
    """Ce que reçoit le bénéficiaire : cotisation x nombre de membres."""
    if t.get("montant"):
        return t["montant"] * len(t["membres"])
    return collecte(t)


def beneficiaire(t):
    """Premier membre, dans l'ordre, qui n'a pas encore reçu dans ce cycle. None si tout le monde a reçu."""
    for m in t["membres"]:
        if m not in t["recus"]:
            return m
    return None


def beneficiaire_du_tour(t):
    return beneficiaire(t) or (t["membres"][0] if t["membres"] else None)


def tirage(t, mode_test=False):
    normaliser(t)
    if not t["membres"]:
        return {"statut": "vide"}
    if beneficiaire(t) is None:
        t["recus"] = []
        return {"statut": "nouveau_cycle"}
    manquants = impayes(t)
    if manquants and not mode_test:
        return {"statut": "impayes", "impayes": manquants}
    benef = beneficiaire(t)
    montant = cagnotte(t)
    tour = t["tour"]
    t["recus"].append(benef)
    t["historique"].append({"tour": tour, "beneficiaire": benef, "montant": montant})
    t["tour"] = tour + 1
    t["paiements_tour"] = {}
    t["attente"] = {}
    return {"statut": "ok", "tour": tour, "beneficiaire": benef, "montant": montant, "impayes": manquants}
