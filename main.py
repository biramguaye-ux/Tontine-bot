import os, re, io, threading, random, asyncio, hashlib
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
import pytesseract
from montant import extraire_montant, extraire_dates
import storage
import cycle
from PIL import Image
CHEMIN = storage.chemin_fichier()
ETAT = storage.charger(CHEMIN)
ETAT.setdefault("mode_test", False)
tontines = ETAT["tontines"]
for _t in tontines.values():
    cycle.normaliser(_t)
print("Données :", CHEMIN, "-", len(tontines), "tontine(s) chargée(s)")

def _admin_id():
    return str(os.getenv("ADMIN_ID") or "").strip()

print("ADMIN_ID lu : brut=%r -> %r" % (os.getenv("ADMIN_ID"), _admin_id()))

def est_admin(update):
    """Seul l'ID Telegram donné dans la variable ADMIN_ID est admin. Sans ADMIN_ID : personne (fermé par défaut)."""
    user = update.effective_user
    admin = _admin_id()
    return bool(admin) and user is not None and str(user.id).strip() == admin

async def myid(update, context):
    user = update.effective_user
    uid = user.id if user else None
    await update.message.reply_text("Ton ID est : %s, ADMIN_ID configuré : %s, Admin ? %s" % (uid, _admin_id() or "(vide)", "Oui" if est_admin(update) else "Non"))

MSG_MODE_TEST_ACTIF = "⚠️ MODE TEST ACTIF - Preuve non vérifiée - Activé par Admin"

def bandeau_test():
    return "\n" + MSG_MODE_TEST_ACTIF if ETAT["mode_test"] else ""

def save():
    storage.sauver(CHEMIN, ETAT)

def noms_tontines():
    return ", ".join(sorted(tontines)) if tontines else "aucune"

TOKEN = (os.getenv("TELEGRAM_TOKEN") or "").strip()
def keep_alive():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot is alive")
        def log_message(self, *args):
            pass
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()

threading.Thread(target=keep_alive, daemon=True).start()
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Salam, bienvenue sur *Tontina* 👋\n\n"
        "Je suis ton guide de tontine.\n\n"
        "👉 Tape *1* pour voir comment ça marche\n"
        "👉 Tape *2* pour créer ta tontine\n"
        "👉 Tape *3* pour rejoindre une tontine\n"
        "👉 Envoie-moi une *capture d'écran* Wave / Orange Money pour cotiser",
        parse_mode="Markdown")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Commandes de la tontine :\n"
        "/start - accueil\n"
        "/help - cette liste\n"
        "/creer - créer une tontine\n"
        "/rejoindre - rejoindre une tontine\n"
        "/liste - voir les tontines\n"
        "/cotiser - cotiser\n"
        "/solde - voir le solde\n"
        "/tour - tour en cours\n"
        "/tirage - tirage (admin)\n"
        "/valider - valider une preuve\n"
        "/preuves - liste des preuves\n"
        "/valider_manuel - validation manuelle (admin)\n"
        "/mode_test on|off - mode test (admin) ; sans argument : mode actuel (RÉEL / TEST)\n"
        "/myid - voir ton ID et si tu es admin")

async def guide(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if text == "1":
        await update.message.reply_text(
            "📖 *COMMENT ÇA MARCHE*\n\n"
            "1. Vous êtes 5 personnes, chacun met 5000 FCFA\n"
            "2. Chaque mois, une personne reçoit 25000 FCFA\n"
            "3. Tu paies, tu envoies ta capture ici, je valide\n\n"
            "Tape *2* pour créer ta tontine",
            parse_mode="Markdown")
    elif text == "2":
        await update.message.reply_text("Pour créer : `/creer Famille 5000 5`", parse_mode="Markdown")
    elif text == "3":
        await update.message.reply_text("Envoie-moi le code d'invitation de ton ami.")
    elif text.upper() == "OUI" and 'preuve' in context.user_data:
        montant, nom, numero = context.user_data['preuve']
        await update.message.reply_text(f"✅ *Validé !* {nom} - {montant} FCFA - {numero}", parse_mode="Markdown")
        del context.user_data['preuve']
    elif text.upper() == "NON":
        await update.message.reply_text("Ok, renvoie-moi le bon montant comme ça : `5000 Biram 771234567`")

async def creer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if len(context.args) not in (2, 3):
            raise ValueError
        nom = context.args[0].lower()
        montant = int(context.args[1])
        nb = int(context.args[2]) if len(context.args) == 3 else None
        if montant <= 0:
            raise ValueError
        if nom in tontines:
            await update.message.reply_text(f"La tontine {nom} existe déjà.")
            return
        tontines[nom] = cycle.normaliser({"membres": [], "montant": montant})
        texte = f"✅ Tontine *{nom}* créée !\nPar personne : {montant} FCFA"
        if nb:
            texte += f"\nTu reçois par tour : {montant * nb} FCFA"
        save()
        await update.message.reply_text(texte, parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("Utilise : /creer Famille 5000 5")

def lire_texte(image_bytes):
    img = Image.open(io.BytesIO(image_bytes)).convert("L")
    if img.width < 1000:
        img = img.resize((img.width * 2, img.height * 2))
    text = pytesseract.image_to_string(img, lang="eng", timeout=5)
    print("TEXTE LU:", text)
    return text

def aujourdhui():
    return datetime.now(timezone.utc).date()  # Dakar = UTC

preuves = ETAT["preuves"]  # {"membre", "montant", "valide", "tontine"}

def derniere_preuve(membre, user_id=None):
    """Dernière preuve non validée envoyée par ce membre (par son nom Telegram) ou par le compte qui a déclaré sa cotisation."""
    for p in reversed(preuves):
        if p["valide"]:
            continue
        if (user_id is not None and p.get("user_id") == user_id) or p["membre"].lower() == membre.lower():
            return p
    return None

MSG_PAS_DE_MONTANT = "❌ Je ne vois pas de montant sur cette capture. Il n'y a pas le montant demandé."

def toujours_repondre(f):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        try:
            await f(update, context)
        except Exception as e:
            print("Erreur dans", f.__name__, ":", repr(e))
            try:
                await update.message.reply_text("⚠️ Une erreur est survenue, réessaie.")
            except Exception:
                pass
    return wrapper

MSG_DEJA_UTILISEE = "❌ Cette preuve a déjà été utilisée."
MSG_TROP_ANCIENNE = "❌ Capture trop ancienne."
MSG_PAS_DE_DATE = "❌ Je ne vois pas la date sur cette capture. Renvoie une capture complète du paiement du jour."

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user.first_name or "membre"
    text = ""
    try:
        photo = await update.message.photo[-1].get_file()
        data = bytes(await asyncio.wait_for(photo.download_as_bytearray(), timeout=10))
        empreintes = [hashlib.sha256(data).hexdigest(), "tg:" + (photo.file_unique_id or "")]
        if any(h in ETAT["hashes"] for h in empreintes):
            await update.message.reply_text(MSG_DEJA_UTILISEE)
            return
        text = await asyncio.wait_for(asyncio.to_thread(lire_texte, data), timeout=8)
    except Exception as e:
        print("Lecture de la preuve impossible:", repr(e))
    montant = extraire_montant(text)
    if not montant:
        await update.message.reply_text(MSG_PAS_DE_MONTANT)
        return
    dates = extraire_dates(text)
    if not dates:
        await update.message.reply_text(MSG_PAS_DE_DATE)
        return
    if aujourdhui() not in dates:
        await update.message.reply_text(MSG_TROP_ANCIENNE)
        return
    ETAT["hashes"].extend(empreintes)
    preuves.append({"membre": user, "user_id": update.effective_user.id, "montant": montant, "valide": False, "tontine": None})
    save()
    await update.message.reply_text(
        f"🧾 Preuve reçue de {user} : Montant détecté {montant} FCFA. "
        f"Tape /valider [nom_tontine] [nom_membre] {montant} pour confirmer.")

def avertissement_montant(nom, montant):
    attendu = tontines[nom].get("montant")
    if attendu and montant != attendu:
        return f"\n⚠️ Attention : la cotisation de {nom} est de {attendu} FCFA, ce montant est différent."
    return ""

async def enregistrer_paiement(update, nom, t, membre, montant, preuve, manuel=False):
    """Marque le membre payé pour le tour. preuve=None : validation sans capture (admin, mode test ou manuelle)."""
    test = ETAT["mode_test"]
    if preuve:
        preuve["valide"] = True
        preuve["tontine"] = nom
        preuve["membre"] = membre
        if test:
            preuve["test"] = True
    else:
        preuves.append({"membre": membre, "user_id": None, "montant": montant, "valide": True,
                        "tontine": nom, "manuel": manuel, "test": test})
    t["paiements_tour"][membre] = montant
    t["attente"].pop(membre, None)
    cot = t.setdefault("cotisations", {})
    cot[membre] = cot.get(membre, 0) + montant
    save()
    suffixe = ""
    if not preuve:
        suffixe = "\n🔧 Validation manuelle par l'admin, sans capture." if manuel else "\n🧪 Validé sans capture."
    await update.message.reply_text(f"✅ Paiement de {membre} validé : {montant} FCFA pour {nom}" + avertissement_montant(nom, montant) + suffixe + bandeau_test())

def lire_validation(update, context, manuel):
    """Renvoie (nom, tontine, membre, montant) ou (None, message d'erreur)."""
    if len(context.args) < 2 or (manuel and len(context.args) < 3):
        return None, ("Utilise : /valider_manuel NomTontine NomMembre Montant" if manuel else "Utilise : /valider NomTontine NomMembre Montant")
    nom = context.args[0].lower()
    if nom not in tontines:
        return None, f"Tontine introuvable. Tontines existantes : {noms_tontines()}. Crée-la avec /creer [nom] [montant]"
    t = cycle.normaliser(tontines[nom])
    membre = cycle.trouver_membre(t, context.args[1])
    if not membre:
        return None, f"{context.args[1]} n'est pas membre de {nom}. Ordre : {', '.join(t['membres']) or 'aucun membre'}"
    if membre in t["paiements_tour"]:
        return None, f"{membre} a déjà payé pour le tour {t['tour']}."
    return (nom, t, membre), None

@toujours_repondre
async def valider(update: Update, context: ContextTypes.DEFAULT_TYPE):
    res, erreur = lire_validation(update, context, False)
    if erreur:
        await update.message.reply_text(erreur)
        return
    nom, t, membre = res
    # sans capture : seulement l'admin, et seulement en mode test
    sans_capture = ETAT["mode_test"] and est_admin(update)
    preuve = derniere_preuve(membre, t["attente"].get(membre, {}).get("user_id"))
    if not preuve and not sans_capture:
        await update.message.reply_text(f"Aucune preuve en attente pour {membre}. Il doit d'abord envoyer sa capture en photo.")
        return
    if len(context.args) < 3:
        indice = preuve["montant"] if preuve else t.get("montant", "")
        await update.message.reply_text(f"Précise le montant détecté : /valider {nom} {membre} {indice}")
        return
    try:
        montant = int(context.args[2])
    except ValueError:
        await update.message.reply_text("Le montant doit être un nombre. Ex : /valider famille Aminata 5000")
        return
    if preuve and montant != preuve["montant"]:
        await update.message.reply_text(f"❌ Montant différent de celui détecté sur la capture ({preuve['montant']} FCFA). Validation refusée.")
        return
    await enregistrer_paiement(update, nom, t, membre, montant, preuve)

@toujours_repondre
async def valider_manuel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not est_admin(update):
        await update.message.reply_text("❌ Seul l'admin peut valider manuellement.")
        return
    res, erreur = lire_validation(update, context, True)
    if erreur:
        await update.message.reply_text(erreur)
        return
    nom, t, membre = res
    try:
        montant = int(context.args[2])
    except ValueError:
        await update.message.reply_text("Le montant doit être un nombre. Ex : /valider_manuel famille Aminata 5000")
        return
    if montant <= 0:
        await update.message.reply_text("Le montant doit être positif.")
        return
    await enregistrer_paiement(update, nom, t, membre, montant, None, manuel=True)

@toujours_repondre
async def liste_preuves(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Utilise : /preuves NomTontine")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    valides = [p for p in preuves if p["valide"] and p["tontine"] == nom]
    texte = f"Preuves validées de {nom} :\n"
    if not valides:
        texte += "- aucune"
    for p in valides:
        marque = " - TEST - ne compte pas pour vrai" if p.get("test") else (" (manuel, admin)" if p.get("manuel") else "")
        texte += f"- {p['membre']} : {p['montant']} FCFA{marque}\n"
    await update.message.reply_text(texte.rstrip())

def annuler_paiements_test():
    """À la sortie du mode test : retire du tour en cours les paiements validés en mode test. Renvoie leur nombre."""
    n = 0
    for p in preuves:
        if not (p.get("test") and p["valide"] and p["tontine"] in tontines) or p.get("annule"):
            continue
        t = cycle.normaliser(tontines[p["tontine"]])
        if t["paiements_tour"].get(p["membre"]) == p["montant"]:
            del t["paiements_tour"][p["membre"]]
            if t.get("cotisations", {}).get(p["membre"], 0) >= p["montant"]:
                t["cotisations"][p["membre"]] -= p["montant"]
            n += 1
        p["annule"] = True
    return n

@toujours_repondre
async def mode_test(update: Update, context: ContextTypes.DEFAULT_TYPE):
    choix = context.args[0].lower() if context.args else "status"
    if choix == "status":
        if ETAT["mode_test"]:
            await update.message.reply_text("🧪 Mode TEST actif : les validations sans capture de l'admin ne comptent pas pour vrai.\n" + MSG_MODE_TEST_ACTIF)
        else:
            await update.message.reply_text("✅ Mode RÉEL : capture obligatoire pour valider, tirage seulement quand tout le monde a payé.")
        return
    if choix not in ("on", "off"):
        await update.message.reply_text("Utilise : /mode_test on, /mode_test off ou /mode_test status")
        return
    print("mode_test %s demandé par user_id=%s, is_admin=%s, ADMIN_ID vu par le bot = %r" % (choix, update.effective_user.id if update.effective_user else None, est_admin(update), _admin_id()))
    if not est_admin(update):
        await update.message.reply_text("❌ Seul l'admin peut activer le mode test.")
        return
    if choix == "on":
        ETAT["mode_test"] = True
        save()
        await update.message.reply_text("🧪 Mode test activé pour tout le monde : l'admin peut valider sans capture et /tirage avance même si des membres n'ont pas payé. Ces preuves sont marquées TEST. /mode_test off pour revenir au mode réel.\n" + MSG_MODE_TEST_ACTIF)
    else:
        ETAT["mode_test"] = False
        retires = annuler_paiements_test()
        save()
        await update.message.reply_text(f"✅ Mode réel remis pour tout le monde. Les preuves de test sont marquées « TEST - ne compte pas pour vrai » ; {retires} paiement(s) de test retiré(s) du tour en cours.")

@toujours_repondre
async def rejoindre(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Utilise : /rejoindre NomTontine [NomMembre]")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    membre = " ".join(context.args[1:]).strip() or update.effective_user.first_name or "membre"
    t = cycle.normaliser(tontines[nom])
    ajoute, position = cycle.ajouter_membre(t, membre)
    if not ajoute:
        await update.message.reply_text(f"{t['membres'][position - 1]} est déjà dans {nom} (position {position}).")
        return
    save()
    await update.message.reply_text(f"✅ {membre} a rejoint {nom} ! (position {position})")

@toujours_repondre
async def liste(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        if not tontines:
            await update.message.reply_text("Aucune tontine pour le moment. Crée-la avec /creer [nom] [montant]")
            return
        lignes = [f"- {n} ({len(t['membres'])} membre(s))" for n, t in sorted(tontines.items())]
        await update.message.reply_text("Tontines :\n" + "\n".join(lignes))
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text(f"Tontine introuvable. Tontines existantes : {noms_tontines()}.")
        return
    t = cycle.normaliser(tontines[nom])
    if not t["membres"]:
        await update.message.reply_text(f"Tontine {nom} : aucun membre pour le moment.")
        return
    def noms(l):
        return ", ".join(l) if l else "personne"
    texte = (f"Tontine {nom} - Tour {t['tour']}" + (f" - cotisation {t['montant']} FCFA" if t.get("montant") else "") + "\n"
             f"Ordre : " + " > ".join(f"{i}. {m}" for i, m in enumerate(t["membres"], 1)) + "\n\n"
             f"✅ Ont payé : {noms(cycle.ont_paye(t))}\n"
             f"⏳ Cotisation en attente de validation : {noms(cycle.en_attente(t))}\n"
             f"❌ N'ont pas payé : {noms([m for m in cycle.impayes(t) if m not in t['attente']])}\n\n"
             f"💰 Collecté : {cycle.collecte(t)} FCFA" + (f" sur {cycle.cagnotte(t)}" if t.get("montant") else "") + "\n"
             f"🎁 Reçoit ce tour : {cycle.beneficiaire_du_tour(t)}")
    await update.message.reply_text(texte)

@toujours_repondre
async def cotiser(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Utilise : /cotiser NomTontine [NomMembre]")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    t = cycle.normaliser(tontines[nom])
    qui = " ".join(context.args[1:]).strip()
    if not qui or qui.isdigit():  # un montant n'est plus utile : la cotisation est fixée par la tontine
        qui = update.effective_user.first_name or "membre"
    membre = cycle.trouver_membre(t, qui)
    if not membre:
        await update.message.reply_text(f"{qui} n'est pas membre de {nom}. Fais d'abord /rejoindre {nom} {qui}")
        return
    if membre in t["paiements_tour"]:
        await update.message.reply_text(f"{membre} a déjà payé pour le tour {t['tour']}.")
        return
    uid = update.effective_user.id
    t["attente"][membre] = {"user_id": uid, "nom_telegram": update.effective_user.first_name or ""}
    save()
    montant = f" de {t['montant']} FCFA" if t.get("montant") else ""
    if derniere_preuve(membre, uid):
        suite = f"Preuve déjà reçue. Tape /valider {nom} {membre} {t.get('montant', '')} pour valider."
    else:
        suite = "Envoie ta capture Wave / Orange Money en photo pour valider ton paiement."
    await update.message.reply_text(f"⏳ Cotisation{montant} de {membre} enregistrée en attente pour le tour {t['tour']}.\n{suite}")

async def solde(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Utilise : /solde NomTontine")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    tontine = tontines[nom]
    texte = f"Solde de {nom} :\n\n"
    for membre in tontine["membres"]:
        montant = tontine.get("cotisations", {}).get(membre, 0)
        texte += f"- {membre} : {montant}\n"
    await update.message.reply_text(texte)
async def tour(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Test tour OK")
@toujours_repondre
async def tirage(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not est_admin(update):
        await update.message.reply_text("❌ Seul l'admin peut lancer le tirage.")
        return
    if not context.args:
        await update.message.reply_text("Utilise : /tirage NomTontine")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    t = cycle.normaliser(tontines[nom])
    r = cycle.tirage(t, ETAT["mode_test"])
    if r["statut"] == "vide":
        await update.message.reply_text(f"Aucun membre dans {nom}. Utilise /rejoindre {nom} NomMembre")
    elif r["statut"] == "nouveau_cycle":
        save()
        await update.message.reply_text("Tour terminé, on recommence un nouveau cycle")
    elif r["statut"] == "impayes":
        await update.message.reply_text(f"⚠️ Tirage impossible pour le tour {t['tour']} : n'ont pas payé : {', '.join(r['impayes'])}.")
    else:
        if ETAT["mode_test"]:
            t["historique"][-1]["test"] = True
        save()
        texte = f"Tour {r['tour']} : C'est {r['beneficiaire']} qui reçoit {r['montant']} FCFA"
        if r["impayes"]:
            texte += f"\n⚠️ 🧪 Mode test : n'avaient pas payé : {', '.join(r['impayes'])}."
        texte += bandeau_test()
        await update.message.reply_text(texte)
if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("creer", creer))
    app.add_handler(CommandHandler("rejoindre", rejoindre))
    app.add_handler(CommandHandler("liste", liste))
    app.add_handler(CommandHandler("cotiser", cotiser))
    app.add_handler(CommandHandler("solde", solde))
    app.add_handler(CommandHandler("tour", tour))
    app.add_handler(CommandHandler("tirage", tirage))
    app.add_handler(CommandHandler("valider", valider))
    app.add_handler(CommandHandler("preuves", liste_preuves))
    app.add_handler(CommandHandler("mode_test", mode_test))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("valider_manuel", valider_manuel))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, guide))
    print("Handlers : start, help, mode_test, myid enregistrés")
    async def erreur(update, context):
        print("Erreur non gérée:", repr(context.error))
        if isinstance(update, Update) and update.effective_message:
            try:
                await update.effective_message.reply_text("⚠️ Une erreur est survenue, réessaie.")
            except Exception:
                pass
    app.add_error_handler(erreur)
    app.run_polling()
