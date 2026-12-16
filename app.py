import re
import time
import streamlit as st
import requests

# ==========================================================
# CONFIGURATION DE LA PAGE & CONSTANTES
# ==========================================================
st.set_page_config(
    page_title="Studio Voix Off Publicitaire IA",
    page_icon="🎙️",
    layout="centered",
)

# --- VOIX FAVORITES PERMANENTES (Optionnel) ---
# Tu peux coller ici tes voix favorites au format "Nom": "ID_FISH_AUDIO"
# pour qu'elles restent toujours là même après fermeture du navigateur.
VOIX_FAVORITES_PAR_DEFAUT = {
    # "Ma Voix Clonée": "colle_ton_id_ici",
}

MODELES_GEMINI_GRATUITS = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-4-hydrogen",
]

PROTO = "https" + "://"
GEMINI_HOST = ".".join(["generativelanguage", "googleapis", "com"])
FISH_HOST = ".".join(["api", "fish", "audio"])

FISH_TTS_URL = PROTO + FISH_HOST + "/v1/tts"
FISH_MODEL_URL = PROTO + FISH_HOST + "/model"
FISH_FREE_MODEL = "s3-pro-free"

ATTAQUES_OUVERTURE = {
    "⚡ Attaque vive & interpellante (accroche immédiate dès la 1re seconde)": (
        "DÉMARRAGE TRÈS VIF ET INTERPELLANT : la toute première phrase doit réveiller l'auditeur immédiatement "
        "avec vivacité, rythme rapide et énergie haute ([excited] ou [surprised] ou [curious] + ponctuation forte ! ou ?), "
        "suivie d'un micro-contraste [pause] pour installer la suite."
    ),
    "✨ Attaque magnétique & éloquente (charisme, chaleur & sensualité)": (
        "DÉMARRAGE MAGNÉTIQUE ET ÉLOQUENT : commence proche du micro avec une voix chaleureuse, posée et captivante "
        "([warm] ou [soft]), une articulation ciselée qui intrigue sans crier, suivie d'une micro-respiration [pause] "
        "qui oblige l'auditeur à tendre l'oreille pour la suite."
    ),
    "❓ Accroche curieuse qui arrête le scroll (question directe)": (
        "DÉMARRAGE INTRIGANT : commence sur une intonation curieuse et vivante ([curious]) qui interpelle directement "
        "avec une question ou un constat vif, puis enchaîne avec énergie."
    ),
    "😊 Entrée chaleureuse & souriante (proximité immédiate)": (
        "DÉMARRAGE CHALEUREUX ET SOURIANT : attaque lumineuse et accueillante ([happy] ou [warm]) avec de la vie dans la voix, "
        "jamais molle ni neutre."
    ),
    "💼 Ouverture posée & autoritaire (Institutionnel / Crédibilité)": (
        "DÉMARRAGE ASSURÉ ET MAÎTRISÉ : voix ferme, claire et posée ([confident]) qui impose le sérieux dès les premiers mots."
    ),
}

OBJECTIFS_VOCAUX = {
    "🔥 Vente directe dynamique & chaleureuse (Produit / WhatsApp)": (
        "Courbe vocale très vivante : attaque vive qui accroche, montée d'enthousiasme sur le bénéfice concret, "
        "rupture calme et très rassurante sur la preuve/confiance, puis rebond énergique et invitant sur l'appel à l'action.",
        1.08,
        0.90,
    ),
    "✨ Éloquence, sensualité & magnétisme (Entrepreneuriat / Marketing / Pub premium)": (
        "Courbe vocale magnétique et persuasive : diction très articulée, timbre chaud et proche du micro, "
        "rythme commercial maîtrisé qui alterne proximité veloutée ([warm] / [soft]), conviction posée ([confident]), "
        "emphase élégante sur les mots-clés de valeur ([emphasis]) et invitation irrésistible sur la fin ([delighted]).",
        0.98,
        0.88,
    ),
    "⚡ Pub choc / Reels / Promo (Rythme rapide & haut relief)": (
        "Rythme nerveux et captivant : phrases courtes qui claquent, forte variation entre surprise, enthousiasme "
        "et conviction, zéro longueur, appel à l'action percutant.",
        1.12,
        0.93,
    ),
    "🏢 Institutionnel, crédible & engagé (Entreprise / B2B)": (
        "Voix posée mais jamais plate : alternance entre autorité calme, fierté maîtrisée sur le savoir-faire "
        "et chaleur humaine sur l'invitation au contact.",
        1.00,
        0.82,
    ),
    "🤝 Storytelling complice & humain (Proximité / Témoignage)": (
        "Interprétation naturelle comme une vraie discussion : empathie sincère au départ, sourire franc sur la solution, "
        "nuances humaines et micro-pauses naturelles.",
        1.04,
        0.88,
    ),
    "📘 Pédagogique & vivant (Explication / Méthode)": (
        "Clair, structuré et dynamique : garde l'attention grâce à des accents d'emphase sur les mots-clés "
        "et des transitions fluides.",
        0.97,
        0.80,
    ),
    "🎯 Direct (Lire mon texte tel quel sans coaching Gemini)": (
        "Lecture directe sans modification par Gemini.",
        1.04,
        0.85,
    ),
}

NIVEAUX_ELOQUENCE = {
    "Standard (naturel)": "",
    "🎯 Éloquent — Articulation ciselée & rythme commercial": (
        "ÉLOQUENCE & ARTICULATION COMMERCIALE : soigne une diction irréprochable et fluide. "
        "Aère le texte avec des virgules respiratoires et des [pause] stratégiques juste avant les mots de valeur "
        "(chiffres, bénéfices, nom de marque, appel à l'action) pour que chaque syllabe claque proprement, "
        "avec un rythme marketing professionnel qui captive sans jamais précipiter les mots."
    ),
    "🏆 Maître Orateur — Cadence entrepreneuriale & pauses d'impact": (
        "HAUTE ÉLOQUENCE ENTREPRENEURIALE : phrasé d'orateur d'affaires charismatique. "
        "Alterne phrases courtes percutantes et développements fluides, place [pause] avant chaque bascule "
        "argumentative ou révélation clé, et utilise [emphasis] et [confident] pour donner du poids, de l'autorité "
        "et une prononciation parfaitement sculptée."
    ),
}

NIVEAUX_SENSUALITE = {
    "Désactivée (neutre)": "",
    "🎙️ Subtile — Proximité micro & timbre chaleureux": (
        "CHALEUR & PROXIMITÉ VOCALE : ajoute une touche de séduction professionnelle et de proximité micro "
        "(comme une confidence maîtrisée à un client privilégié). Utilise [warm] sur les passages de désirabilité "
        "et de bénéfices pour rendre la voix enveloppante, agréable et mémorable."
    ),
    "✨ Magnétique — Voix veloutée, sensuelle & captivante": (
        "SENSUALITÉ & MAGNÉTISME PUBLICITAIRE : voix veloutée, chaleureuse, fluide et profondément captivante "
        "(style voix off luxe / marketing haut de gamme, jamais caricaturale ni molle). "
        "Alterne [soft] et [warm] sur les phrases sensorielles ou émotionnelles avec de légers points de suspension (...) "
        "pour faire vibrer le phrasé, puis relance avec [confident] ou [delighted] pour garder l'énergie commerciale."
    ),
}

EMOJI_PATTERN = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U00002300-\U000023FF"
    "\U0000FE0E-\U0000FE0F"
    "\U0000200D"
    "\U000020E3"
    "]+",
    flags=re.UNICODE,
)


# ==========================================================
# INITIALISATION DU SESSION STATE
# ==========================================================
def init_session_state():
    premier_obj = list(OBJECTIFS_VOCAUX.keys())[0]
    _, vit_def, exp_def = OBJECTIFS_VOCAUX[premier_obj]
    defaults = {
        "voix_trouvees": [],
        "voix_favorites": dict(VOIX_FAVORITES_PAR_DEFAUT),
        "voix_active_id": "",
        "voix_active_nom": "",
        "dernier_objectif": premier_obj,
        "vitesse_voix": vit_def,
        "expressivite_voix": exp_def,
        "script_coache": "",
        "voix_bytes": None,
        "blocs_audio": {},
    }
    for cle, valeur in defaults.items():
        if cle not in st.session_state:
            st.session_state[cle] = valeur


init_session_state()


# ==========================================================
# UTILITAIRES DE NETTOYAGE, MÉTRIQUES & DÉCOUPAGE LIP-SYNC
# ==========================================================
def extraire_id_propre(brut):
    if not brut:
        return ""
    propre = str(brut).strip().split("?")[0].split("#")[0].rstrip("/")
    return propre.split("/")[-1].strip()


def nettoyer_script_audio(texte):
    """Nettoie émojis et Markdown tout en gardant les balises vocales [entre crochets] de Fish Audio S3 Pro."""
    if not texte:
        return ""

    propre = str(texte).replace("\r\n", "\n").replace("\r", "\n")
    propre = re.sub(r"```[a-zA-Z]*\n?", "", propre).replace("```", "")
    propre = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", propre)
    propre = re.sub(r"(?m)^\s*[-*•▪►]\s+", "", propre)
    propre = re.sub(r"\*\*(.*?)\*\*", r"\1", propre)
    propre = re.sub(r"__(.*?)__", r"\1", propre)
    propre = re.sub(r"`([^`]*)`", r"\1", propre)
    propre = propre.replace("*", "")
    propre = EMOJI_PATTERN.sub("", propre)

    def _nettoyer_balise(match):
        contenu = re.sub(r"\s+", " ", match.group(1)).strip().lower()
        if 1 <= len(contenu) <= 45 and re.fullmatch(r"[a-z ,'-]+", contenu):
            return f"[{contenu}]"
        return ""

    propre = re.sub(r"\[([^\[\]]+)\]", _nettoyer_balise, propre)

    lignes = [re.sub(r"[ \t]+", " ", ligne).strip() for ligne in propre.split("\n")]
    propre = "\n".join(ligne for ligne in lignes if ligne)
    propre = re.sub(r"\s+([,.;!?])", r"\1", propre)
    propre = re.sub(r"(\[[^\[\]]+\])([^\s])", r"\1 \2", propre)
    return propre.strip()


def estimer_metriques_orales(texte, vitesse=1.0):
    sans_balises = re.sub(r"\[[^\[\]]+\]", " ", texte or "")
    mots = re.findall(r"\b\w+(?:['’-]\w+)*\b", sans_balises, flags=re.UNICODE)
    nb_mots = len(mots)
    vitesse_sure = max(0.7, float(vitesse))
    duree_sec = round(nb_mots / (2.55 * vitesse_sure)) if nb_mots else 0
    return nb_mots, duree_sec


def decouper_script_pour_lipsync(texte, vitesse=1.0, duree_cible_sec=12):
    """Découpe proprement le script par phrases/lignes en blocs courts (~10-14 s) prêts pour la vidéo labiale."""
    if not texte or not texte.strip():
        return []

    vitesse_sure = max(0.7, float(vitesse))
    max_mots_bloc = max(14, int(round(duree_cible_sec * 2.55 * vitesse_sure)))

    morceaux = []
    for ligne in texte.strip().split("\n"):
        ligne = ligne.strip()
        if not ligne:
            continue
        phrases = re.split(r"(?<=[.!?…])\s+", ligne)
        for p in phrases:
            p = p.strip()
            if p:
                morceaux.append(p)

    blocs = []
    courant = []
    mots_courants = 0

    for phrase in morceaux:
        nb_mots_p, _ = estimer_metriques_orales(phrase, vitesse_sure)
        if courant and (mots_courants + nb_mots_p > max_mots_bloc):
            blocs.append(" ".join(courant))
            courant = [phrase]
            mots_courants = nb_mots_p
        else:
            courant.append(phrase)
            mots_courants += nb_mots_p

    if courant:
        blocs.append(" ".join(courant))

    return blocs


# ==========================================================
# APPELS API ROBUSTES (FISH AUDIO + GEMINI)
# ==========================================================
def charger_voix_fish(api_key, mode="self", recherche=""):
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    if mode == "self":
        params = {"self": "true", "page_size": 25}
    elif mode == "fr_pro":
        params = {"language": "fr", "sort_by": "task_count", "page_size": 30}
    else:
        params = {"title": recherche.strip(), "sort_by": "score", "page_size": 25}

    derniere_erreur = "Erreur inconnue Fish Audio."
    for tentative in range(1, 3):
        try:
            resp = requests.get(FISH_MODEL_URL, headers=headers, params=params, timeout=20)
        except requests.exceptions.RequestException as exc:
            derniere_erreur = f"Erreur réseau Fish Audio : {exc}"
            if tentative < 2:
                time.sleep(1.2)
                continue
            raise RuntimeError(derniere_erreur) from exc

        if resp.status_code in (401, 403):
            raise RuntimeError("Clé API Fish Audio invalide ou expirée (401/403).")

        if resp.ok:
            data = resp.json()
            items = data.get("items") or []
            resultats = []
            for v in items:
                if not isinstance(v, dict):
                    continue
                vid = v.get("_id") or v.get("id")
                if not vid:
                    continue
                titre = str(v.get("title") or "Voix sans nom").strip()
                raw_tags = v.get("tags") or []
                tags = ", ".join(str(t) for t in raw_tags[:3] if t) if isinstance(raw_tags, list) else ""
                resultats.append({"id": str(vid).strip(), "title": titre, "tags": tags})
            return resultats

        derniere_erreur = f"Code {resp.status_code} : {resp.text[:300]}"
        if resp.status_code in (408, 429, 500, 502, 503, 504) and tentative < 2:
            time.sleep(1.2)
            continue
        break

    raise RuntimeError(derniere_erreur)


def appeler_gemini(prompt, api_key):
    derniere_erreur = "Aucun modèle Gemini gratuit n'a répondu."

    for modele in MODELES_GEMINI_GRATUITS:
        url = PROTO + GEMINI_HOST + f"/v1beta/models/{modele}:generateContent"
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.75},
        }

        for tentative in range(1, 3):
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=50)
            except requests.exceptions.RequestException as exc:
                derniere_erreur = f"{modele} -> Erreur réseau/timeout : {exc}"
                if tentative < 2:
                    time.sleep(1.2)
                    continue
                break

            if resp.status_code in (401, 403):
                raise RuntimeError("Clé API Google Gemini invalide ou non autorisée (401/403).")

            if resp.ok:
                data = resp.json()
                candidates = data.get("candidates") or []
                if candidates and isinstance(candidates[0], dict):
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    sortie = "".join(
                        str(p.get("text", "")) for p in parts if isinstance(p, dict) and p.get("text")
                    ).strip()
                    if sortie:
                        return sortie
                derniere_erreur = f"{modele} -> Réponse vide."
                if tentative < 2:
                    time.sleep(1.0)
                    continue
                break

            derniere_erreur = f"{modele} -> Code {resp.status_code} : {resp.text[:300]}"
            if resp.status_code in (408, 429, 500, 502, 503, 504):
                if tentative < 2:
                    time.sleep(1.5)
                    continue
                break
            break

    raise RuntimeError(derniere_erreur)


def generer_audio_fish(texte, ref_id, speed, temperature, api_key, max_essais=3):
    texte_propre = nettoyer_script_audio(texte)
    if not texte_propre:
        raise RuntimeError("Le script audio est vide après nettoyage.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": FISH_FREE_MODEL,
    }
    payload = {
        "text": texte_propre,
        "reference_id": ref_id,
        "format": "mp3",
        "temperature": round(float(temperature), 2),
        "top_p": 0.88,
        "repetition_penalty": 1.15,
    }
    vitesse = round(float(speed), 2)
    if vitesse != 1.0:
        payload["prosody"] = {"speed": vitesse, "volume": 0}

    derniere_erreur = "Erreur inconnue Fish Audio."
    delais = [1.5, 3.0]

    for essai in range(1, max_essais + 1):
        try:
            resp = requests.post(FISH_TTS_URL, headers=headers, json=payload, timeout=90)
        except requests.exceptions.RequestException as exc:
            derniere_erreur = f"Timeout/réseau Fish Audio (essai {essai}/{max_essais}) : {exc}"
            if essai < max_essais:
                time.sleep(delais[min(essai - 1, len(delais) - 1)])
                continue
            raise RuntimeError(derniere_erreur) from exc

        if resp.status_code in (401, 403):
            raise RuntimeError("Clé API Fish Audio invalide ou expirée (401/403).")

        if resp.ok:
            content_type = (resp.headers.get("Content-Type") or "").lower()
            if "application/json" in content_type or len(resp.content) < 200:
                derniere_erreur = f"Audio vide/invalide renvoyé par Fish Audio (essai {essai}/{max_essais})."
                if essai < max_essais:
                    time.sleep(delais[min(essai - 1, len(delais) - 1)])
                    continue
                raise RuntimeError(derniere_erreur)
            return resp.content, texte_propre

        derniere_erreur = f"Code {resp.status_code} — Détail : {resp.text[:300]}"
        if resp.status_code in (408, 429, 500, 502, 503, 504) and essai < max_essais:
            time.sleep(delais[min(essai - 1, len(delais) - 1)])
            continue
        break

    raise RuntimeError(derniere_erreur)


def construire_prompt_coach_vocal(
    texte_brut,
    attaque_label,
    objectif_label,
    eloquence_label,
    sensualite_label,
    direction_perso,
    garder_mots,
):
    consigne_attaque = ATTAQUES_OUVERTURE[attaque_label]
    consigne_objectif = OBJECTIFS_VOCAUX[objectif_label][0]
    consigne_eloquence = NIVEAUX_ELOQUENCE.get(eloquence_label, "")
    consigne_sensualite = NIVEAUX_SENSUALITE.get(sensualite_label, "")

    blocs_style = []
    if consigne_eloquence:
        blocs_style.append(f"- {consigne_eloquence}")
    if consigne_sensualite:
        blocs_style.append(f"- {consigne_sensualite}")
    bloc_eloquence_sensualite = (
        "\n3. OPTIONS SUPPLÉMENTAIRES D'ÉLOQUENCE & SENSUALITÉ :\n" + "\n".join(blocs_style) + "\n"
        if blocs_style
        else ""
    )

    bloc_perso = (
        f"\nCONSIGNE VOCALE SPÉCIFIQUE DE L'AUTEUR (PRIORITAIRE) :\n{direction_perso.strip()}\n"
        if direction_perso.strip()
        else ""
    )

    if garder_mots:
        regle_mots = (
            "CONSERVE EXACTEMENT LES MOTS DE L'AUTEUR : ne remplace aucun mot, corrige uniquement les fautes "
            "d'orthographe évidentes, dynamise la ponctuation orale (!, ?, ..., virgules respiratoires, sauts de ligne) "
            "et place les balises vocales."
        )
    else:
        regle_mots = (
            "Garde le message exact, corrige les fautes et coupe les phrases trop longues pour créer du punch oral "
            "et une articulation fluide (phrases respirables et vivantes, zéro cliché IA), puis place la ponctuation orale et les balises vocales."
        )

    return f"""
Tu es un Directeur Artistique Voix Off Publicitaire francophone expert de Fish Audio S3 Pro.
Mission critique : ÉLIMINER totalement la lecture plate/monotone. La voix doit garder son timbre naturel, articuler chaque mot avec élégance et VARIER FRANCHEMENT d'intonation, de chaleur et de rythme d'un bout à l'autre du spot.

1. ATTAQUE D'OUVERTURE (LES 3 PREMIÈRES SECONDES) :
{consigne_attaque}

2. COURBE VOCALE GLOBALE ({objectif_label}) :
{consigne_objectif}
{bloc_eloquence_sensualite}{bloc_perso}
4. RÈGLE SUR LES MOTS :
{regle_mots}

RÈGLES TECHNIQUES OBLIGATOIRES POUR FISH AUDIO S3 PRO :
- INTERDIT de répéter la même balise sur deux phrases consécutives : crée de VRAIS CONTRASTES entre chaque temps fort.
  Exemple de courbe vivante & captivante :
- Phrase 1 (accroche) : [excited], [curious] ou [warm] + ! ou ? ou ...
- Phrase 2 (bénéfice / relance) : [confident], [happy] ou [emphasis]
- Phrase 3 (proximité / séduction / confiance) : rupture vers [warm], [soft] ou [calm] (le contraste capte l'oreille)
- Phrase finale (appel à l'action) : rebond clair et invitant avec [delighted], [confident] ou [excited] + !
- Balises autorisées en anglais entre crochets : [excited], [curious], [surprised], [confident], [happy], [delighted], [warm], [empathetic], [calm], [serious], [satisfied], [emphasis], [soft], [pause].
- Place toujours la balise d'émotion AU DÉBUT de la phrase (jamais au milieu d'un groupe nominal), max 1 balise d'émotion par phrase. Tu peux placer [pause] juste avant un mot-clé fort pour accentuer l'éloquence.
- Utilise des retours à la ligne entre les blocs d'énergie différents et de la ponctuation expressive (!, ?, ..., virgules) pour forcer des respirations, une articulation nette et de vraies montées/descentes de voix.
- Renvoie UNIQUEMENT le script prêt à être lu (aucun commentaire, aucun titre, aucun Markdown, aucun émoji).

Texte à mettre en scène :
{texte_brut}
"""


# ==========================================================
# BARRE LATÉRALE : CLÉS + FAVORIS + RECHERCHE DE VOIX
# ==========================================================
with st.sidebar:
    st.header("⚙️ Configuration")
    gemini_key = st.text_input("Clé API Google Gemini", type="password")
    fish_key = st.text_input("Clé API Fish Audio", type="password")

    st.divider()
    st.subheader("⭐ Mes Voix Favorites")

    if st.session_state.voix_favorites:
        noms_favs = list(st.session_state.voix_favorites.keys())
        choix_fav = st.radio(
            "Sélection rapide (1 clic) :",
            noms_favs,
            key="radio_favoris",
        )
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            if st.button("✅ Utiliser", use_container_width=True, key="btn_use_fav"):
                st.session_state.voix_active_nom = choix_fav
                st.session_state.voix_active_id = st.session_state.voix_favorites[choix_fav]
                st.rerun()
        with col_f2:
            if st.button("🗑️ Retirer", use_container_width=True, key="btn_del_fav"):
                del st.session_state.voix_favorites[choix_fav]
                st.rerun()

        with st.expander("💾 Sauvegarder mes favoris à vie dans app.py"):
            lignes_code = ["VOIX_FAVORITES_PAR_DEFAUT = {"]
            for nom_f, id_f in st.session_state.voix_favorites.items():
                nom_ech = nom_f.replace('"', "'")
                lignes_code.append(f'    "{nom_ech}": "{id_f}",')
            lignes_code.append("}")
            st.caption("Copiez ce bloc tout en haut de `app.py` sur GitHub pour ne plus jamais les retaper :")
            st.code("\n".join(lignes_code), language="python")
    else:
        st.caption("Aucune favorite encore. Chargez une voix ci-dessous puis cliquez sur ⭐ Ajouter aux favoris.")

    st.divider()
    st.subheader("🗣️ Charger / Chercher une voix")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("👤 Mes voix", use_container_width=True):
            if not fish_key.strip():
                st.warning("Collez votre clé Fish Audio.")
            else:
                with st.spinner("Chargement..."):
                    try:
                        st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="self")
                        if not st.session_state.voix_trouvees:
                            st.info("Aucune voix personnelle trouvée.")
                    except Exception as e:
                        st.error(f"Erreur : {e}")

    with col2:
        if st.button("🇫🇷 Voix FR Pro", use_container_width=True):
            if not fish_key.strip():
                st.warning("Collez votre clé Fish Audio.")
            else:
                with st.spinner("Chargement..."):
                    try:
                        st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="fr_pro")
                        if not st.session_state.voix_trouvees:
                            st.info("Aucune voix FR trouvée.")
                    except Exception as e:
                        st.error(f"Erreur : {e}")

    nom_recherche = st.text_input("Chercher (ex: french, pub, narration) :")
    if st.button("🔎 Rechercher", use_container_width=True):
        if not fish_key.strip() or not nom_recherche.strip():
            st.warning("Renseignez la clé Fish Audio et un mot-clé.")
        else:
            with st.spinner("Recherche..."):
                try:
                    st.session_state.voix_trouvees = charger_voix_fish(
                        fish_key.strip(), mode="search", recherche=nom_recherche
                    )
                    if not st.session_state.voix_trouvees:
                        st.info("Aucune voix trouvée.")
                except Exception as e:
                    st.error(f"Erreur : {e}")

    voix_selectionnee_biblio_id = ""
    voix_selectionnee_biblio_nom = ""
    if st.session_state.voix_trouvees:
        options = {}
        noms_bruts = {}
        for idx, v in enumerate(st.session_state.voix_trouvees, start=1):
            tag_txt = f" [{v['tags']}]" if v["tags"] else ""
            label = f"{idx}. {v['title']}{tag_txt} ({v['id'][:8]})"
            options[label] = v["id"]
            noms_bruts[label] = v["title"]

        choix_label = st.selectbox("Résultats trouvés :", list(options.keys()))
        voix_selectionnee_biblio_id = options[choix_label]
        voix_selectionnee_biblio_nom = noms_bruts[choix_label]

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            if st.button("🎙️ Choisir", use_container_width=True):
                st.session_state.voix_active_id = voix_selectionnee_biblio_id
                st.session_state.voix_active_nom = voix_selectionnee_biblio_nom
                st.rerun()
        with col_b2:
            if st.button("⭐ Favori", use_container_width=True):
                st.session_state.voix_favorites[voix_selectionnee_biblio_nom] = voix_selectionnee_biblio_id
                st.session_state.voix_active_id = voix_selectionnee_biblio_id
                st.session_state.voix_active_nom = voix_selectionnee_biblio_nom
                st.rerun()

    st.divider()
    st.caption("Ou ajoutez / utilisez un ID manuellement :")
    nom_fav_manuel = st.text_input("Nom court (ex: Ma Voix Pub) :")
    voice_id_manuel = st.text_input("ID ou lien Fish Audio :")
    if st.button("⭐ Enregistrer cet ID en favori", use_container_width=True):
        id_propre = extraire_id_propre(voice_id_manuel)
        if not id_propre:
            st.warning("Collez d'abord un ID ou lien Fish Audio.")
        else:
            nom_final = nom_fav_manuel.strip() or f"Voix {id_propre[:6]}"
            st.session_state.voix_favorites[nom_final] = id_propre
            st.session_state.voix_active_id = id_propre
            st.session_state.voix_active_nom = nom_final
            st.rerun()

    # Résumé clair de la voix active
    id_manuel_propre = extraire_id_propre(voice_id_manuel)
    id_actif_final = id_manuel_propre or st.session_state.voix_active_id or voix_selectionnee_biblio_id
    nom_actif_final = (
        (nom_fav_manuel.strip() or "ID manuel")
        if id_manuel_propre
        else (st.session_state.voix_active_nom or voix_selectionnee_biblio_nom or "Aucune")
    )

    if id_actif_final:
        st.success(f"🎙️ Voix active : **{nom_actif_final}** (`{id_actif_final[:10]}...`)")
    else:
        st.info("Sélectionnez une voix favorite ou chargez vos voix ci-dessus.")


# ==========================================================
# INTERFACE PRINCIPALE : STUDIO VOIX OFF PUBLICITAIRE
# ==========================================================
st.title("🎙️ Studio Voix Off Publicitaire IA")
st.write("Gardez votre timbre vocal, sculptez l'éloquence et la chaleur, et préparez vos audios pour la vidéo labiale.")

st.subheader("1. Direction d'intonation, Éloquence & Sensualité")

col_dir1, col_dir2 = st.columns(2)
with col_dir1:
    attaque_ouverture = st.selectbox(
        "Attaque d'ouverture (les 3 premières secondes) :",
        list(ATTAQUES_OUVERTURE.keys()),
    )

with col_dir2:
    objectif_vocal = st.selectbox(
        "Objectif global & courbe vocale :",
        list(OBJECTIFS_VOCAUX.keys()),
    )

if objectif_vocal != st.session_state.dernier_objectif:
    st.session_state.dernier_objectif = objectif_vocal
    _, vit_def, exp_def = OBJECTIFS_VOCAUX[objectif_vocal]
    st.session_state.vitesse_voix = vit_def
    st.session_state.expressivite_voix = exp_def

col_style1, col_style2 = st.columns(2)
with col_style1:
    niveau_eloquence = st.selectbox(
        "✨ Éloquence & articulation :",
        list(NIVEAUX_ELOQUENCE.keys()),
        index=1,
        help="Améliore la clarté de prononciation, les respirations et le rythme commercial/entrepreneurial.",
    )
with col_style2:
    niveau_sensualite = st.selectbox(
        "🎙️ Sensualité & chaleur vocale :",
        list(NIVEAUX_SENSUALITE.keys()),
        index=1,
        help="Ajoute de la proximité micro et une chaleur captivante sans ramollir le rythme publicitaire.",
    )

direction_perso = st.text_area(
    "Consignes précises d'intonation (comment faire varier la voix sur ce script) :",
    height=80,
    placeholder=(
        "Ex : Attaquer avec charisme et chaleur, bien articuler les chiffres clés avec une micro-pause avant, "
        "et terminer avec une invitation confiante sur WhatsApp."
    ),
)

st.subheader("2. Votre script")

texte_script = st.text_area(
    "Collez votre script publicitaire ici :",
    height=180,
    placeholder="Collez ici votre texte publicitaire...",
)

col_reg1, col_reg2 = st.columns(2)
with col_reg1:
    vitesse_voix = st.slider("Vitesse / Vivacité globale", 0.80, 1.35, step=0.02, key="vitesse_voix")
with col_reg2:
    expressivite_voix = st.slider(
        "Variation d'intonation (relief vocal)",
        0.60,
        0.98,
        step=0.02,
        key="expressivite_voix",
        help="Entre 0.86 et 0.94 : voix très vivante et expressive sans dénaturer votre timbre.",
    )

garder_mots = st.checkbox(
    "Conserver exactement mes mots (ajouter uniquement les variations d'intonation, ponctuation et pauses)",
    value=True,
)

if texte_script.strip():
    nb_mots, duree_est = estimer_metriques_orales(texte_script, vitesse_voix)
    st.caption(f"📊 {nb_mots} mots • Durée estimée à x{vitesse_voix:.2f} : ~{duree_est} s")

# --- BOUTON PRINCIPAL : COACHING + ENREGISTREMENT ---
if st.button("🚀 Coacher l'intonation & Générer la voix off", type="primary", use_container_width=True):
    clean_gemini = gemini_key.strip()
    clean_fish = fish_key.strip()

    if not texte_script.strip():
        st.warning("Collez d'abord votre script ci-dessus.")
    elif not clean_fish or not id_actif_final:
        st.error("Renseignez votre clé Fish Audio et sélectionnez une voix (ou une favorite) dans le menu à gauche.")
    else:
        script_a_lire = texte_script.strip()
        erreur_blocage = False

        if "Direct" not in objectif_vocal:
            if not clean_gemini:
                st.error("Renseignez votre clé API Gemini (ou choisissez le mode Direct).")
                erreur_blocage = True
            else:
                prompt_coach = construire_prompt_coach_vocal(
                    texte_script.strip(),
                    attaque_ouverture,
                    objectif_vocal,
                    niveau_eloquence,
                    niveau_sensualite,
                    direction_perso,
                    garder_mots,
                )
                with st.spinner("🎭 Coaching de l'éloquence, de la chaleur et des variations avec Gemini..."):
                    try:
                        script_a_lire = nettoyer_script_audio(appeler_gemini(prompt_coach, clean_gemini))
                        st.session_state.script_coache = script_a_lire
                    except Exception as e:
                        st.error(f"Erreur Gemini : {e}")
                        erreur_blocage = True
        else:
            st.session_state.script_coache = nettoyer_script_audio(script_a_lire)

        if not erreur_blocage:
            with st.spinner("🎙️ Enregistrement en studio avec Fish Audio S3 Pro..."):
                try:
                    voix_bytes, script_envoye = generer_audio_fish(
                        script_a_lire,
                        id_actif_final,
                        vitesse_voix,
                        expressivite_voix,
                        clean_fish,
                    )
                    st.session_state.voix_bytes = voix_bytes
                    st.session_state.script_coache = script_envoye
                    st.session_state.blocs_audio = {}
                except Exception as e:
                    st.error(f"Erreur Fish Audio : {e}")

# --- LECTEUR AUDIO + AJUSTEMENT FIN DU SCRIPT COACHÉ ---
if st.session_state.voix_bytes:
    st.divider()
    st.success("🎉 Voix off prête !")
    st.audio(st.session_state.voix_bytes, format="audio/mp3")
    st.download_button(
        label="⬇️ Télécharger la voix off complète (MP3)",
        data=st.session_state.voix_bytes,
        file_name="voix_off_pub.mp3",
        mime="audio/mp3",
        key="dl_voix_off",
    )

if st.session_state.script_coache:
    st.divider()
    st.subheader("3. Ajustement fin de l'intonation (optionnel)")
    st.caption(
        "Vous pouvez modifier directement les balises ([excited], [curious], [confident], [warm], [soft], [calm], [emphasis], [delighted], [pause]) "
        "ou la ponctuation puis ré-enregistrer sans repasser par Gemini :"
    )
    script_modifie = st.text_area(
        "Script coaché prêt pour Fish Audio :",
        value=st.session_state.script_coache,
        height=170,
        key="zone_script_coache",
    )
    if st.button("🔁 Ré-enregistrer uniquement ce script ajusté (Fish Audio)", use_container_width=True):
        clean_fish = fish_key.strip()
        if not clean_fish or not id_actif_final:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans le menu à gauche.")
        elif not script_modifie.strip():
            st.warning("Le script est vide.")
        else:
            with st.spinner("🎙️ Nouvel enregistrement avec vos ajustements..."):
                try:
                    voix_bytes, script_envoye = generer_audio_fish(
                        script_modifie,
                        id_actif_final,
                        vitesse_voix,
                        expressivite_voix,
                        clean_fish,
                    )
                    st.session_state.voix_bytes = voix_bytes
                    st.session_state.script_coache = script_envoye
                    st.session_state.blocs_audio = {}
                    st.rerun()
                except Exception as e:
                    st.error(f"Erreur Fish Audio : {e}")

    # --- PRÉPARATION EXPRESS POUR VIDÉO LABIALE (BLOCS 10-14 s) ---
    with st.expander("🎬 Préparer en blocs courts pour Vidéo Labiale (EchoMimicV2 / Dreamina)"):
        st.caption(
            "Les moteurs gratuits de vidéo labiale réaliste (Hugging Face ZeroGPU, EchoMimicV2, Dreamina) "
            "donnent un bien meilleur rendu sans timeout sur des blocs de 10 à 14 secondes."
        )
        blocs = decouper_script_pour_lipsync(script_modifie, vitesse_voix, duree_cible_sec=12)
        st.write(f"**{len(blocs)} bloc(s) détecté(s)** pour ce script :")

        for idx, bloc in enumerate(blocs, start=1):
            nb_m, dur_b = estimer_metriques_orales(bloc, vitesse_voix)
            st.markdown(f"**Bloc {idx}** (~{dur_b} s • {nb_m} mots)")
            st.code(bloc, language=None)
            col_bl1, col_bl2 = st.columns(2)
            with col_bl1:
                if st.button(f"🎙️ Générer MP3 Bloc {idx}", key=f"btn_bloc_{idx}", use_container_width=True):
                    clean_fish = fish_key.strip()
                    if not clean_fish or not id_actif_final:
                        st.error("Renseignez votre clé Fish Audio et sélectionnez une voix.")
                    else:
                        with st.spinner(f"Enregistrement Bloc {idx}..."):
                            try:
                                audio_b, _ = generer_audio_fish(
                                    bloc,
                                    id_actif_final,
                                    vitesse_voix,
                                    expressivite_voix,
                                    clean_fish,
                                )
                                st.session_state.blocs_audio[idx] = audio_b
                            except Exception as e:
                                st.error(f"Erreur Bloc {idx} : {e}")
            with col_bl2:
                if idx in st.session_state.blocs_audio:
                    st.download_button(
                        label=f"⬇️ Télécharger Bloc {idx}.mp3",
                        data=st.session_state.blocs_audio[idx],
                        file_name=f"bloc_{idx:02d}_lipsync.mp3",
                        mime="audio/mp3",
                        key=f"dl_bloc_{idx}",
                        use_container_width=True,
                    )
            if idx in st.session_state.blocs_audio:
                st.audio(st.session_state.blocs_audio[idx], format="audio/mp3")
