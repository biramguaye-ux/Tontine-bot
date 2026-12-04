import json, os, tempfile

ETAT_VIDE = {"tontines": {}, "preuves": [], "hashes": []}


def dossier_donnees():
    """DATA_DIR, sinon le volume Railway (RAILWAY_VOLUME_MOUNT_PATH), sinon ./data (non persistant sur Railway sans volume)."""
    return os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def chemin_fichier():
    d = dossier_donnees()
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "tontina.json")


def charger(chemin):
    etat = {k: type(v)() for k, v in ETAT_VIDE.items()}
    try:
        with open(chemin, encoding="utf-8") as f:
            etat.update(json.load(f))
    except FileNotFoundError:
        pass
    return etat


def sauver(chemin, etat):
    """Écriture atomique : fichier temporaire puis remplacement."""
    d = os.path.dirname(chemin)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(etat, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, chemin)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
