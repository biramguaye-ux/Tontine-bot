import os, re, io, threading, random, asyncio
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
import pytesseract
from PIL import Image
tontines = {}

TOKEN = os.getenv("TELEGRAM_TOKEN")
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
        nom, montant, nb = context.args
        nom = nom.lower()
        total = int(montant) * int(nb)
        tontines[nom] = {"membres": []}
        await update.message.reply_text(f"✅ Tontine *{nom}* créée !\nPar personne : {montant} FCFA\nTu reçois par tour : {total} FCFA", parse_mode="Markdown")
    except:
        await update.message.reply_text("Utilise : /creer Famille 5000 5")

DEVISE = r"\s?(?:FCFA|F\s?CFA|CFA|XOF|F)\b"
MOTIFS_MONTANT = (
    # 158.415F, 1.000.000 F, 12.500,00F : groupes de 3 chiffres séparés par . ou ,
    r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+(?:,\d{1,2})?)" + DEVISE,
    # 10 000 FCFA : groupes séparés par un espace, jamais collés à un chiffre qui précède
    r"(?<!\d)(?<!\d[ \u202f\u00a0])(\d{1,3}(?:[ \u202f\u00a0]\d{3})+)" + DEVISE,
    # 5000 F : nombre simple
    r"(?<![\d.,])(\d+)" + DEVISE,
)

def extraire_montant(text):
    """Seulement les nombres suivis de F / FCFA / CFA / XOF. Prend le plus grand, None s'il n'y en a aucun."""
    montants = []
    for motif in MOTIFS_MONTANT:
        for m in re.finditer(motif, text, re.IGNORECASE):
            brut = m.group(1)
            if re.fullmatch(r"(?:0[0-9]|7[05-8])\d{7,}", brut):
                continue  # numéro de téléphone
            brut = re.sub(r",\d{1,2}$", "", brut) if re.search(r"\.\d{3},\d{1,2}$", brut) else brut
            val = int(re.sub(r"\D", "", brut))
            if val > 0:
                montants.append(val)
    return max(montants) if montants else None

def lire_montant(image_bytes):
    img = Image.open(io.BytesIO(image_bytes)).convert("L")
    if img.width < 1000:
        img = img.resize((img.width * 2, img.height * 2))
    text = pytesseract.image_to_string(img, lang="eng", timeout=5)
    print("TEXTE LU:", text)
    return extraire_montant(text)

preuves = []  # {"membre", "montant", "valide", "tontine"}

def derniere_preuve(membre, seulement_en_attente=True):
    for p in reversed(preuves):
        if p["membre"].lower() == membre.lower() and not p["valide"]:
            return p
    return None

MSG_PAS_DE_MONTANT = ("❌ Je ne vois pas de montant sur cette capture. Il n'y a pas le montant demandé. "
                      "Renvoie une capture Wave / Orange Money claire où on voit le montant.")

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

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user.first_name or "membre"
    montant = None
    try:
        photo = await update.message.photo[-1].get_file()
        data = await asyncio.wait_for(photo.download_as_bytearray(), timeout=10)
        montant = await asyncio.wait_for(asyncio.to_thread(lire_montant, bytes(data)), timeout=8)
    except Exception as e:
        print("Lecture de la preuve impossible:", repr(e))
    if not montant:
        await update.message.reply_text(MSG_PAS_DE_MONTANT)
        return
    preuves.append({"membre": user, "montant": montant, "valide": False, "tontine": None})
    await update.message.reply_text(
        f"🧾 Preuve reçue de {user} : Montant détecté {montant} FCFA. "
        f"Tape /valider [nom_tontine] [nom_membre] {montant} pour confirmer.")

@toujours_repondre
async def valider(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.message.reply_text("Utilise : /valider NomTontine NomMembre Montant")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    membre = context.args[1]
    membres = {m.lower(): m for m in tontines[nom]["membres"]}
    if membre.lower() not in membres:
        await update.message.reply_text(f"{membre} n'est pas membre de {nom}.")
        return
    membre = membres[membre.lower()]
    preuve = derniere_preuve(membre)
    if not preuve:
        await update.message.reply_text(f"Aucune preuve en attente pour {membre}. Il doit d'abord envoyer sa capture en photo.")
        return
    if len(context.args) < 3:
        await update.message.reply_text(f"Précise le montant détecté : /valider {nom} {membre} {preuve['montant']}")
        return
    try:
        montant = int(context.args[2])
    except ValueError:
        await update.message.reply_text("Le montant doit être un nombre. Ex : /valider famille Aminata 5000")
        return
    if montant != preuve["montant"]:
        await update.message.reply_text(f"❌ Montant différent de celui détecté sur la capture ({preuve['montant']} FCFA). Validation refusée.")
        return
    preuve["valide"] = True
    preuve["tontine"] = nom
    cot = tontines[nom].setdefault("cotisations", {})
    cot[membre] = cot.get(membre, 0) + montant
    await update.message.reply_text(f"✅ Paiement de {membre} validé : {montant} FCFA pour {nom}")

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
    attente = [p for p in preuves if not p["valide"]]
    texte = f"Preuves de {nom} :\n\n✅ Validées :\n"
    texte += "\n".join(f"- {p['membre']}" for p in valides) if valides else "- aucune"
    texte += "\n\n🧾 En attente de validation :\n"
    texte += "\n".join(f"- {p['membre']}" for p in attente) if attente else "- aucune"
    await update.message.reply_text(texte)

async def rejoindre(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Utilise : /rejoindre NomTontine")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    user = update.effective_user.first_name or "membre"
    if user not in tontines[nom]["membres"]:
        tontines[nom]["membres"].append(user)
    await update.message.reply_text(f"✅ {user} a rejoint {nom} !")

async def liste(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Utilise : /liste NomTontine")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    membres = tontines[nom]["membres"]
    if not membres:
        await update.message.reply_text(f"Tontine {nom} : aucun membre pour le moment.")
        return
    texte = f"Tontine {nom} :\n" + "\n".join([f"- {m}" for m in membres])
    await update.message.reply_text(texte)

async def cotiser(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.message.reply_text("Utilise : /cotiser NomTontine Montant")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    user = update.effective_user.first_name or "membre"
    if user not in tontines[nom]["membres"]:
        await update.message.reply_text("Tu n'es pas membre de cette tontine. Fais d'abord /rejoindre")
        return
    preuve = derniere_preuve(user)
    if not preuve:
        await update.message.reply_text("Envoie ta capture Wave / Orange Money en photo pour valider ton paiement.")
        return
    try:
        montant = int(context.args[1])
    except:
        await update.message.reply_text("Le montant doit être un nombre. Ex : /cotiser Aminata 5000")
        return
    if montant != preuve["montant"]:
        await update.message.reply_text(f"❌ Montant différent de celui détecté sur la capture ({preuve['montant']} FCFA).")
        return
    if "cotisations" not in tontines[nom]:
        tontines[nom]["cotisations"] = {}
    total = tontines[nom]["cotisations"].get(user, 0) + montant
    tontines[nom]["cotisations"][user] = total
    preuve["valide"] = True
    preuve["tontine"] = nom
    await update.message.reply_text(f"✅ {user} a cotisé {montant} dans {nom}. Total : {total}")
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
async def tirage(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Utilise : /tirage NomTontine")
        return
    nom = context.args[0].lower()
    if nom not in tontines:
        await update.message.reply_text("Tontine introuvable.")
        return
    tontine = tontines[nom]
    cotisations = tontine.get("cotisations", {})
    cotisants = [m for m in tontine["membres"] if cotisations.get(m, 0) > 0]
    if not cotisants:
        await update.message.reply_text(f"Personne n'a encore cotisé dans {nom}.")
        return
    gagnants = tontine.setdefault("gagnants", [])
    eligibles = [m for m in cotisants if m not in gagnants]
    if not eligibles:
        tontine["gagnants"] = []
        await update.message.reply_text("Tour terminé, on recommence un nouveau cycle")
        return
    gagnant = random.choice(eligibles)
    gagnants.append(gagnant)
    total = sum(cotisations.get(m, 0) for m in cotisants)
    await update.message.reply_text(f"🎉 Gagnant du tour {nom} : {gagnant} ! Il reçoit {total} FCFA")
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
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, guide))
    async def erreur(update, context):
        print("Erreur non gérée:", repr(context.error))
        if isinstance(update, Update) and update.effective_message:
            try:
                await update.effective_message.reply_text("⚠️ Une erreur est survenue, réessaie.")
            except Exception:
                pass
    app.add_error_handler(erreur)
    app.run_polling()
