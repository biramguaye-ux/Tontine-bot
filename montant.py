import re

DEVISE = r"\s?(?:FCFA|F\s?CFA|CFA|XOF|F)\b"
MOTIFS_MONTANT = (
    # 158.415F, 158,415F, 1.000.000 F, 12.500,00F : groupes de 3 chiffres séparés par . ou ,
    r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+(?:,\d{1,2})?)" + DEVISE,
    # 10 000 FCFA : groupes séparés par un espace, jamais collés à un chiffre qui précède
    r"(?<!\d)(?<!\d[ \u202f\u00a0])(\d{1,3}(?:[ \u202f\u00a0]\d{3})+)" + DEVISE,
    # 5000 F : nombre simple (7 chiffres max : au-delà c'est un identifiant ou un téléphone)
    r"(?<![\d.,])(\d{1,7})" + DEVISE,
)
# lignes écrites par le bot lui-même (capture d'écran d'une conversation avec le bot)
LIGNE_DU_BOT = re.compile(r"/valider|détecté|detecte|Preuve re[cç]ue|Tape\b", re.IGNORECASE)


def _montants_ligne(ligne):
    trouves = []
    for motif in MOTIFS_MONTANT:
        for m in re.finditer(motif, ligne, re.IGNORECASE):
            brut = m.group(1)
            if re.search(r"\.\d{3},\d{1,2}$", brut):
                brut = re.sub(r",\d{1,2}$", "", brut)
            val = int(re.sub(r"\D", "", brut))
            if val > 0:
                trouves.append(val)
    return trouves


def extraire_montant(text):
    """Cherche ligne par ligne (jamais de chiffres collés d'une ligne à l'autre) les seuls nombres
    suivis de F / FCFA / CFA / XOF. Prend le plus grand ; None s'il n'y en a aucun."""
    montants = []
    for ligne in text.splitlines():
        if LIGNE_DU_BOT.search(ligne):
            continue
        montants += _montants_ligne(ligne)
    return max(montants) if montants else None


# ---------- dates ----------
import unicodedata
from datetime import date

_MOIS = {"jan": 1, "fev": 2, "feb": 2, "mar": 3, "avr": 4, "apr": 4, "mai": 5, "may": 5,
         "aou": 8, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def _num_mois(mot):
    mot = unicodedata.normalize("NFKD", mot.lower())
    mot = "".join(c for c in mot if not unicodedata.combining(c))
    if mot[:3] == "jui":
        return 6 if mot[3:4] == "n" else 7 if mot[3:4] == "l" else None
    if mot[:3] == "jun":
        return 6
    if mot[:3] == "jul":
        return 7
    return _MOIS.get(mot[:3])


def _date(j, m, a):
    try:
        return date(int(a), int(m), int(j))
    except (ValueError, TypeError):
        return None


def extraire_dates(text):
    """Toutes les dates complètes (avec année) lues dans le texte : '31 juillet 2026', '04/12/2026', '2026-12-04'."""
    trouvees = []
    for j, mot, a in re.findall(r"(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,9})\.?,?\s+(\d{4})", text):
        m = _num_mois(mot)
        d = _date(j, m, a) if m else None
        if d:
            trouvees.append(d)
    for j, m, a in re.findall(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?!\d)", text):
        d = _date(j, m, a)
        if d:
            trouvees.append(d)
    for a, m, j in re.findall(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)", text):
        d = _date(j, m, a)
        if d:
            trouvees.append(d)
    return trouvees
