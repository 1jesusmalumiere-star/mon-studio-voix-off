import os
import re
import shutil
import subprocess
import tempfile
import time
import streamlit as st
import requests

# ==========================================================
# CONFIGURATION DE LA PAGE & CONSTANTES
# ==========================================================
st.set_page_config(
    page_title="Studio Voix Off IA — Pub & Storytelling",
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

MODELES_FISH = {
    "s3-pro-free (Gratuit)": "s3-pro-free",
    "s3-pro (Payant)": "s3-pro",
}


# ==========================================================
# PRESETS — VOLET 1 : VOIX OFF PUBLICITAIRE
# ==========================================================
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
        1.04,
        0.88,
    ),
    "⚡ Pub choc / Reels / Promo (Rythme rapide & haut relief)": (
        "Rythme nerveux et captivant : phrases courtes qui claquent, forte variation entre surprise, enthousiasme "
        "et conviction, zéro longueur, appel à l'action percutant.",
        1.14,
        0.93,
    ),
    "🏢 Institutionnel, crédible & engagé (Entreprise / B2B)": (
        "Voix posée mais jamais plate : alternance entre autorité calme, fierté maîtrisée sur le savoir-faire "
        "et chaleur humaine sur l'invitation au contact.",
        1.02,
        0.82,
    ),
    "🤝 Storytelling complice & humain (Proximité / Témoignage)": (
        "Interprétation naturelle comme une vraie discussion : empathie sincère au départ, sourire franc sur la solution, "
        "nuances humaines et micro-pauses naturelles.",
        1.06,
        0.88,
    ),
    "📘 Pédagogique & vivant (Explication / Méthode)": (
        "Clair, structuré et dynamique : garde l'attention grâce à des accents d'emphase sur les mots-clés "
        "et des transitions fluides.",
        1.02,
        0.80,
    ),
    "🎯 Direct (Lire mon texte tel quel sans coaching Gemini)": (
        "Lecture directe sans modification par Gemini.",
        1.06,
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


# ==========================================================
# PRESETS — VOLET 2 : VOIX OFF STORYTELLING
# ==========================================================
OUVERTURES_STORYTELLING = {
    "🪝 Hook narratif immédiat (plonge directement dans l'action)": (
        "OUVERTURE IN MEDIAS RES : démarre immédiatement dans le vif de la scène avec une voix vivante et incarnée "
        "([curious] ou [surprised] ou [serious]), comme si l'histoire avait déjà commencé, suivie d'une courte respiration [pause] "
        "qui happe l'auditeur."
    ),
    "🤫 Confidence proche du micro (intrigue douce & captivante)": (
        "OUVERTURE EN CONFIDENCE : commence proche du micro, posé et intrigant ([soft] ou [warm]), "
        "comme si tu confiais un secret ou une vraie anecdote personnelle, pour forcer l'auditeur à tendre l'oreille."
    ),
    "❓ Constat vécu / Question miroir (identification immédiate)": (
        "OUVERTURE PAR IDENTIFICATION : attaque avec une intonation complice et interrogative ([curious] ou [empathetic]) "
        "qui reflète exactement ce que vit l'auditeur, avant de basculer dans le récit."
    ),
    "🌅 Pose de décor cinématique (installe l'ambiance puis accélère)": (
        "OUVERTURE CINÉMATIQUE : voix posée, claire et visuelle ([calm] ou [warm]) qui peint la scène d'entrée "
        "avec précision, puis accélère progressivement dès l'arrivée du premier événement."
    ),
}

STYLES_STORYTELLING = {
    "🎬 Storytelling Motion Design / Pub Narrative (Accroche → Galère → Déclic → Triomphe)": (
        "Arc narratif complet calibré pour le motion design et la pub narrative : démarre avec une accroche vivante, "
        "descend en tension réaliste et humaine sur la galère/le problème ([concerned], [serious], [sigh] ou [empathetic]), "
        "marque une vraie bascule au moment du déclic ([pause] + [curious] ou [surprised]), puis accélère avec un dynamisme "
        "croissant sur la transformation et les résultats ([excited], [confident]) jusqu'à une chute chaleureuse et mémorable ([warm], [delighted]).",
        1.08,
        0.92,
    ),
    "🔥 Récit à Suspense & Retournement (Tension → Pause → Révélation)": (
        "Arc à suspense très contrasté : alterne moments retenus proches du micro ([soft], [whispering], [serious]), "
        "montées de tension vive ([anxious], [concerned]), silence dramatique juste avant le tournant ([pause]), "
        "puis libération nette et percutante sur la révélation ([surprised], [excited], [satisfied]).",
        1.06,
        0.94,
    ),
    "❤️ Histoire Humaine & Émotionnelle (Empathie → Vulnérabilité → Espoir)": (
        "Interprétation sincère, incarnée et profondément humaine (jamais monotone ni mélodramatique) : "
        "commence avec authenticité et proximité ([empathetic], [soft], [sad] ou [concerned] sur les difficultés), "
        "laisse respirer les moments forts avec [pause], puis illumine progressivement la voix vers le soulagement et la fierté ([warm], [happy], [delighted]).",
        1.04,
        0.90,
    ),
    "⚡ Anecdote / Chronique Rythmée (Complice, Vivant & Percutant)": (
        "Narration orale ultra-vivante comme un excellent conteur qui raconte une vraie histoire : "
        "ton complice et expressif ([curious], [amused], [excited]), rebondissements rythmés, changements de ton nets "
        "entre les scènes et chute finale qui claque ([confident] ou [delighted]).",
        1.10,
        0.92,
    ),
    "🎭 Documentaire / Récit d'Autorité (Posé, Profond & Cinématique)": (
        "Voix de narrateur documentaire moderne : posée mais constamment habitée, alternant gravité maîtrisée ([calm], [serious]), "
        "emphase sculptée sur les faits marquants ([emphasis], [confident]) et montées d'intensité contrôlées sur les moments décisifs.",
        1.02,
        0.86,
    ),
    "🎯 Direct (Lire mon texte tel quel sans coaching Gemini)": (
        "Lecture directe sans modification par Gemini.",
        1.06,
        0.88,
    ),
}

DYNAMISMES_STORYTELLING = {
    "🎢 Montagnes russes émotionnelles (forts contrastes tension / déclic / énergie)": (
        "VARIATION DE DYNAMISME FORTE : crée de vrais écarts d'énergie d'une scène à l'autre. "
        "Ralentis et baisse légèrement l'intensité sur les doutes ou les confidences ([soft], [concerned], [calm]), "
        "puis relance franchement avec de la vigueur et du relief dès qu'un événement survient ou que la solution agit ([surprised], [excited], [confident])."
    ),
    "🌊 Montée en puissance progressive (calme au départ → apogée à la fin)": (
        "VARIATION DE DYNAMISME PROGRESSIVE : commence posé et immersif pour installer l'histoire, "
        "augmente graduellement la vivacité, l'engagement et l'intensité vocale à mesure que l'intrigue avance, "
        "jusqu'au sommet d'énergie sur le dénouement."
    ),
    "🎬 Rythme Motion Design fluide (cadence vivante, zéro temps mort)": (
        "VARIATION DE DYNAMISME MOTION DESIGN : garde une cadence narrative toujours vivante et synchronisable sur l'animation 2D/3D, "
        "sans jamais ramollir. Chaque changement de scène visuelle doit s'entendre par un changement clair d'intonation et une relance rythmique nette."
    ),
    "🎙️ Intime & nuancé (micro-variations subtiles et naturelles)": (
        "VARIATION DE DYNAMISME SUBTILE : privilégie le naturel d'une vraie voix humaine qui raconte avec finesse. "
        "Évite les excès théâtraux mais change régulièrement de couleur émotionnelle ([warm], [curious], [empathetic], [confident], [soft]) "
        "pour que la voix reste captivante sans jamais devenir plate."
    ),
}

PAUSES_STORYTELLING = {
    "🎬 Cinématiques (pauses [pause] placées avant les déclics & retournements)": (
        "GESTION DES PAUSES : insère [pause] de manière stratégique juste avant chaque bascule narrative, "
        "révélation, chiffre marquant ou changement de scène, et utilise des points de suspension (...) pour faire sentir les hésitations humaines."
    ),
    "🌊 Naturelles (respirations fluides au fil des phrases)": (
        "GESTION DES PAUSES : aère naturellement le récit avec des virgules respiratoires, des sauts de ligne entre scènes "
        "et quelques [pause] légères pour que le débit reste fluide et agréable."
    ),
    "⚡ Serrées / Nerveuses (rythme rapide type Reels / TikTok storytelling)": (
        "GESTION DES PAUSES : garde un rythme tendu et nerveux avec très peu de temps morts ; "
        "réserve [pause] uniquement à 1 ou 2 moments charnières majeurs pour créer un effet de rupture immédiat."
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
    premier_obj_pub = list(OBJECTIFS_VOCAUX.keys())[0]
    _, pub_vit_def, pub_exp_def = OBJECTIFS_VOCAUX[premier_obj_pub]

    premier_style_story = list(STYLES_STORYTELLING.keys())[0]
    _, story_vit_def, story_exp_def = STYLES_STORYTELLING[premier_style_story]

    defaults = {
        # Voix & favoris partagés
        "voix_trouvees": [],
        "voix_favorites": dict(VOIX_FAVORITES_PAR_DEFAUT),
        "voix_active_id": "",
        "voix_active_nom": "",
        # État Volet 1 : Publicitaire
        "pub_dernier_objectif": premier_obj_pub,
        "pub_expressivite_voix": pub_exp_def,
        "pub_script_coache": "",
        "pub_voix_bytes": None,
        "pub_vitesse_post": pub_vit_def,
        "pub_voix_acceleree_bytes": None,
        "pub_vitesse_appliquee": 1.0,
        # État Volet 2 : Storytelling
        "story_dernier_style": premier_style_story,
        "story_expressivite_voix": story_exp_def,
        "story_script_coache": "",
        "story_voix_bytes": None,
        "story_vitesse_post": story_vit_def,
        "story_voix_acceleree_bytes": None,
        "story_vitesse_appliquee": 1.0,
    }
    for cle, valeur in defaults.items():
        if cle not in st.session_state:
            st.session_state[cle] = valeur


init_session_state()


# ==========================================================
# UTILITAIRES DE NETTOYAGE, MÉTRIQUES & VITESSE AUDIO (FFMPEG)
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


def ffmpeg_disponible():
    return shutil.which("ffmpeg") is not None


def ajuster_vitesse_audio_ffmpeg(audio_bytes, facteur_vitesse):
    """Accélère ou ralentit un MP3 localement via FFmpeg (filtre atempo) sans modifier le pitch/timbre."""
    facteur = round(float(facteur_vitesse), 2)
    if abs(facteur - 1.0) < 0.005:
        return audio_bytes

    if not ffmpeg_disponible():
        raise RuntimeError(
            "FFmpeg n'est pas installé sur ce serveur. Ajoutez un fichier `packages.txt` contenant uniquement `ffmpeg` "
            "à la racine de votre dépôt GitHub puis redémarrez l'application Streamlit."
        )

    # Construit une chaîne de filtres atempo valide (chaque maillon entre 0.5 et 2.0)
    filtres = []
    reste = facteur
    while reste > 2.0:
        filtres.append("atempo=2.0")
        reste /= 2.0
    while reste < 0.5:
        filtres.append("atempo=0.5")
        reste /= 0.5
    filtres.append(f"atempo={reste:.4f}")
    chaine_atempo = ",".join(filtres)

    with tempfile.TemporaryDirectory(prefix="voix_speed_") as tmpdir:
        in_path = os.path.join(tmpdir, "entree.mp3")
        out_path = os.path.join(tmpdir, "sortie.mp3")
        with open(in_path, "wb") as f_in:
            f_in.write(audio_bytes)

        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            in_path,
            "-filter:a",
            chaine_atempo,
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            out_path,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not os.path.exists(out_path):
            raise RuntimeError(f"Échec FFmpeg : {(res.stderr or '')[-300:]}")

        with open(out_path, "rb") as f_out:
            return f_out.read()


def afficher_bloc_vitesse_post_traitement(
    prefix,
    audio_original_bytes,
    nom_fichier_base,
):
    """Affiche le studio de réglage de vitesse après génération (aperçu + téléchargement MP3)."""
    st.markdown("#### ⚡ Ajuster la vitesse (sans déformer le timbre)")
    if not ffmpeg_disponible():
        st.info(
            "Pour activer le réglage de vitesse ici sur Streamlit Cloud, ajoute un fichier `packages.txt` "
            "contenant simplement le mot `ffmpeg` à la racine de ton dépôt GitHub, puis redémarre l'app."
        )
        return

    cle_slider = f"{prefix}_vitesse_post"
    cle_bytes = f"{prefix}_voix_acceleree_bytes"
    cle_vitesse_app = f"{prefix}_vitesse_appliquee"

    col_v1, col_v2 = st.columns([2, 1])
    with col_v1:
        vitesse_cible = st.slider(
            "Vitesse souhaitée (0.80x = plus posé • 1.00x = normal • 1.20x+ = plus dynamique) :",
            min_value=0.80,
            max_value=1.50,
            step=0.02,
            key=cle_slider,
        )
    with col_v2:
        st.write("")
        st.write("")
        lancer_vitesse = st.button(
            f"⚡ Appliquer x{vitesse_cible:.2f}",
            use_container_width=True,
            key=f"btn_speed_{prefix}",
        )

    if lancer_vitesse:
        with st.spinner(f"Traitement audio à x{vitesse_cible:.2f} (timbre préservé)..."):
            try:
                audio_mod = ajuster_vitesse_audio_ffmpeg(audio_original_bytes, vitesse_cible)
                st.session_state[cle_bytes] = audio_mod
                st.session_state[cle_vitesse_app] = vitesse_cible
            except Exception as exc:
                st.error(f"Erreur réglage vitesse : {exc}")

    if st.session_state[cle_bytes]:
        vit_app = st.session_state[cle_vitesse_app]
        st.caption(f"🎧 Aperçu avec vitesse appliquée (**x{vit_app:.2f}**) :")
        st.audio(st.session_state[cle_bytes], format="audio/mp3")
        tag_vit = f"{vit_app:.2f}".replace(".", "_")
        st.download_button(
            label=f"⬇️ Télécharger la voix off à x{vit_app:.2f} (MP3)",
            data=st.session_state[cle_bytes],
            file_name=f"{nom_fichier_base}_x{tag_vit}.mp3",
            mime="audio/mp3",
            key=f"dl_speed_{prefix}",
        )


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


def generer_audio_fish(texte, ref_id, temperature, api_key, fish_model="s3-pro-free", max_essais=3):
    texte_propre = nettoyer_script_audio(texte)
    if not texte_propre:
        raise RuntimeError("Le script audio est vide après nettoyage.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": fish_model,
    }
    # On génère toujours proprement à 1.0x côté API (compatible s3-pro-free sans erreur 400),
    # puis on ajuste librement la vitesse en post-traitement juste en dessous du lecteur.
    payload = {
        "text": texte_propre,
        "reference_id": ref_id,
        "format": "mp3",
        "temperature": round(float(temperature), 2),
        "top_p": 0.88,
        "repetition_penalty": 1.15,
    }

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


# ==========================================================
# CONSTRUCTEURS DE PROMPTS GEMINI (PUB vs STORYTELLING)
# ==========================================================
def construire_prompt_coach_pub(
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


def construire_prompt_coach_storytelling(
    texte_brut,
    ouverture_label,
    style_label,
    dynamisme_label,
    pauses_label,
    direction_perso,
    garder_mots,
):
    consigne_ouverture = OUVERTURES_STORYTELLING[ouverture_label]
    consigne_style = STYLES_STORYTELLING[style_label][0]
    consigne_dynamisme = DYNAMISMES_STORYTELLING[dynamisme_label]
    consigne_pauses = PAUSES_STORYTELLING[pauses_label]

    bloc_perso = (
        f"\nCONSIGNE NARRATIVE SPÉCIFIQUE DE L'AUTEUR (PRIORITAIRE) :\n{direction_perso.strip()}\n"
        if direction_perso.strip()
        else ""
    )

    if garder_mots:
        regle_mots = (
            "CONSERVE EXACTEMENT LES MOTS DE L'AUTEUR : ne remplace et ne supprime aucun mot du récit, "
            "corrige uniquement les fautes d'orthographe évidentes, sculpte la ponctuation narrative "
            "(..., !, ?, virgules respiratoires, sauts de ligne entre scènes) et place les balises vocales."
        )
    else:
        regle_mots = (
            "Garde intacte l'histoire, les faits et l'émotion de l'auteur, corrige les fautes et fluidifie "
            "uniquement les phrases trop lourdes à l'oral pour un storytelling naturel, vivant et respirable "
            "(zéro cliché IA, zéro ton vendeur artificiel), puis place la ponctuation narrative et les balises vocales."
        )

    return f"""
Tu es un Directeur Artistique & Coach Vocal Storytelling francophone expert de Fish Audio S3 Pro.
Mission critique : INTERPRÉTER UNE HISTOIRE VIVANTE ET INCARNÉE, JAMAIS EN MODE « VENDEUR PUBLICITAIRE » CONSTANT NI MONOTONE.
La voix doit respirer, suivre fidèlement les montées et descentes émotionnelles du récit, changer clairement d'énergie entre chaque scène (décor, doute/problème, tension, déclic, transformation, chute) tout en restant 100 % naturelle et crédible.

1. OUVERTURE NARRATIVE :
{consigne_ouverture}

2. ARC NARRATIF & COULEUR DU RÉCIT ({style_label}) :
{consigne_style}

3. VARIATION DE DYNAMISME AU FIL DE L'HISTOIRE :
{consigne_dynamisme}

4. RYTHME & PAUSES DRAMATIQUES :
{consigne_pauses}
{bloc_perso}
5. RÈGLE SUR LES MOTS :
{regle_mots}

RÈGLES TECHNIQUES OBLIGATOIRES POUR FISH AUDIO S3 PRO (MODE STORYTELLING) :
- ANALYSE LA STRUCTURE DU TEXTE avant de poser tes balises : repère la situation initiale, la tension/galère, le moment de bascule/déclic, la montée en puissance et la conclusion.
- INTERDIT de répéter la même balise émotionnelle sur deux phrases consécutives : crée une VRAIE COURBE NARRATIVE avec des contrastes audibles.
  Exemple de progression storytelling :
  * Mise en situation / Hook : [curious], [warm], [calm] ou [soft]
  * Problème / Frustration / Tension : [concerned], [serious], [empathetic], [anxious], [sad] ou [sigh]
  * Bascule / Déclic / Retournement : [pause] suivi de [surprised], [curious] ou [whispering]
  * Transformation / Résultats / Montée d'énergie : [confident], [excited], [happy] ou [emphasis]
  * Chute / Morale / Ouverture finale : [warm], [satisfied], [delighted] ou [confident]
- Balises autorisées en anglais entre crochets : [curious], [warm], [soft], [calm], [serious], [concerned], [empathetic], [sad], [anxious], [surprised], [excited], [confident], [happy], [delighted], [satisfied], [amused], [emphasis], [whispering], [sigh], [pause].
- Place toujours la balise d'émotion AU DÉBUT de la phrase (jamais au milieu d'un groupe nominal), max 1 balise d'émotion par phrase. Tu peux combiner avec [pause] avant un mot-clé ou une bascule narrative forte.
- Utilise des retours à la ligne à chaque changement de scène ou d'énergie narrative, ainsi qu'une ponctuation expressive (..., !, ?, virgules respiratoires) pour guider le tempo naturel de la voix.
- Renvoie UNIQUEMENT le script prêt à être lu (aucun commentaire, aucun titre de scène, aucun Markdown, aucun émoji).

Histoire à mettre en voix :
{texte_brut}
"""


# ==========================================================
# BARRE LATÉRALE : CLÉS + MODÈLE + FAVORIS + RECHERCHE DE VOIX
# ==========================================================
with st.sidebar:
    st.header("⚙️ Configuration")
    gemini_key = st.text_input("Clé API Google Gemini", type="password")
    fish_key = st.text_input("Clé API Fish Audio", type="password")

    modele_fish_label = st.selectbox(
        "Modèle Fish Audio :",
        list(MODELES_FISH.keys()),
        index=0,
    )
    fish_model_actif = MODELES_FISH[modele_fish_label]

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
        st.caption("Aucune favorite encore. Chargez une voix ci-dessous puis cliquez sur ⭐ Favori.")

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
# INTERFACE PRINCIPALE : 2 ONGLETS (PUBLICITAIRE & STORYTELLING)
# ==========================================================
st.title("🎙️ Studio Voix Off IA")
st.write("Générez vos voix off à vitesse normale, puis ajustez librement la vitesse sans déformer votre timbre.")

onglet_pub, onglet_story = st.tabs(["📢 Voix Off Publicitaire", "📖 Voix Off Storytelling"])


# ----------------------------------------------------------
# ONGLET 1 : VOIX OFF PUBLICITAIRE
# ----------------------------------------------------------
with onglet_pub:
    st.subheader("1. Direction d'intonation, Éloquence & Sensualité")

    col_dir1, col_dir2 = st.columns(2)
    with col_dir1:
        attaque_ouverture = st.selectbox(
            "Attaque d'ouverture (les 3 premières secondes) :",
            list(ATTAQUES_OUVERTURE.keys()),
            key="pub_attaque_ouverture",
        )

    with col_dir2:
        objectif_vocal = st.selectbox(
            "Objectif global & courbe vocale :",
            list(OBJECTIFS_VOCAUX.keys()),
            key="pub_objectif_vocal",
        )

    if objectif_vocal != st.session_state.pub_dernier_objectif:
        st.session_state.pub_dernier_objectif = objectif_vocal
        _, vit_def, exp_def = OBJECTIFS_VOCAUX[objectif_vocal]
        st.session_state.pub_vitesse_post = vit_def
        st.session_state.pub_expressivite_voix = exp_def

    col_style1, col_style2 = st.columns(2)
    with col_style1:
        niveau_eloquence = st.selectbox(
            "✨ Éloquence & articulation :",
            list(NIVEAUX_ELOQUENCE.keys()),
            index=1,
            key="pub_niveau_eloquence",
            help="Améliore la clarté de prononciation, les respirations et le rythme commercial/entrepreneurial.",
        )
    with col_style2:
        niveau_sensualite = st.selectbox(
            "🎙️ Sensualité & chaleur vocale :",
            list(NIVEAUX_SENSUALITE.keys()),
            index=1,
            key="pub_niveau_sensualite",
            help="Ajoute de la proximité micro et une chaleur captivante sans ramollir le rythme publicitaire.",
        )

    direction_perso_pub = st.text_area(
        "Consignes précises d'intonation (comment faire varier la voix sur ce script) :",
        height=80,
        key="pub_direction_perso",
        placeholder=(
            "Ex : Attaquer avec charisme et chaleur, bien articuler les chiffres clés avec une micro-pause avant, "
            "et terminer avec une invitation confiante sur WhatsApp."
        ),
    )

    st.subheader("2. Votre script publicitaire")

    texte_script_pub = st.text_area(
        "Collez votre script publicitaire ici :",
        height=180,
        key="pub_texte_script",
        placeholder="Collez ici votre texte publicitaire...",
    )

    expressivite_pub = st.slider(
        "Variation d'intonation (relief vocal)",
        0.60,
        0.98,
        step=0.02,
        key="pub_expressivite_voix",
        help="Entre 0.86 et 0.94 : voix très vivante et expressive sans dénaturer votre timbre.",
    )

    garder_mots_pub = st.checkbox(
        "Conserver exactement mes mots (ajouter uniquement les variations d'intonation, ponctuation et pauses)",
        value=True,
        key="pub_garder_mots",
    )

    if texte_script_pub.strip():
        nb_mots_pub, duree_est_pub = estimer_metriques_orales(texte_script_pub, 1.0)
        st.caption(f"📊 {nb_mots_pub} mots • Durée estimée à vitesse normale (x1.00) : ~{duree_est_pub} s")

    if st.button(
        "🚀 Coacher l'intonation & Générer la voix off publicitaire",
        type="primary",
        use_container_width=True,
        key="btn_gen_pub",
    ):
        clean_gemini = gemini_key.strip()
        clean_fish = fish_key.strip()

        if not texte_script_pub.strip():
            st.warning("Collez d'abord votre script publicitaire ci-dessus.")
        elif not clean_fish or not id_actif_final:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix (ou une favorite) dans le menu à gauche.")
        else:
            script_a_lire = texte_script_pub.strip()
            erreur_blocage = False

            if "Direct" not in objectif_vocal:
                if not clean_gemini:
                    st.error("Renseignez votre clé API Gemini (ou choisissez le mode Direct).")
                    erreur_blocage = True
                else:
                    prompt_coach = construire_prompt_coach_pub(
                        texte_script_pub.strip(),
                        attaque_ouverture,
                        objectif_vocal,
                        niveau_eloquence,
                        niveau_sensualite,
                        direction_perso_pub,
                        garder_mots_pub,
                    )
                    with st.spinner("🎭 Coaching de l'éloquence, de la chaleur et des variations avec Gemini..."):
                        try:
                            script_a_lire = nettoyer_script_audio(appeler_gemini(prompt_coach, clean_gemini))
                            st.session_state.pub_script_coache = script_a_lire
                            st.session_state["zone_script_pub_coache"] = script_a_lire
                        except Exception as e:
                            st.error(f"Erreur Gemini : {e}")
                            erreur_blocage = True
            else:
                script_propre = nettoyer_script_audio(script_a_lire)
                st.session_state.pub_script_coache = script_propre
                st.session_state["zone_script_pub_coache"] = script_propre

            if not erreur_blocage:
                with st.spinner(f"🎙️ Enregistrement en studio avec Fish Audio ({fish_model_actif})..."):
                    try:
                        voix_bytes, script_envoye = generer_audio_fish(
                            script_a_lire,
                            id_actif_final,
                            expressivite_pub,
                            clean_fish,
                            fish_model=fish_model_actif,
                        )
                        st.session_state.pub_voix_bytes = voix_bytes
                        st.session_state.pub_voix_acceleree_bytes = None
                        st.session_state.pub_script_coache = script_envoye
                        st.session_state["zone_script_pub_coache"] = script_envoye
                    except Exception as e:
                        st.error(f"Erreur Fish Audio : {e}")

    if st.session_state.pub_voix_bytes:
        st.divider()
        st.success("🎉 Voix off publicitaire prête (vitesse normale x1.00) !")
        st.audio(st.session_state.pub_voix_bytes, format="audio/mp3")
        st.download_button(
            label="⬇️ Télécharger la voix off originale x1.00 (MP3)",
            data=st.session_state.pub_voix_bytes,
            file_name="voix_off_pub.mp3",
            mime="audio/mp3",
            key="dl_voix_off_pub",
        )
        st.divider()
        afficher_bloc_vitesse_post_traitement(
            prefix="pub",
            audio_original_bytes=st.session_state.pub_voix_bytes,
            nom_fichier_base="voix_off_pub",
        )

    if st.session_state.pub_script_coache:
        st.divider()
        st.subheader("3. Ajustement fin de l'intonation (optionnel)")
        st.caption(
            "Modifiez directement les balises ([excited], [curious], [confident], [warm], [soft], [calm], [emphasis], [delighted], [pause]) "
            "ou la ponctuation puis ré-enregistrez sans repasser par Gemini :"
        )
        script_pub_modifie = st.text_area(
            "Script publicitaire coaché prêt pour Fish Audio :",
            value=st.session_state.pub_script_coache,
            height=170,
            key="zone_script_pub_coache",
        )
        if st.button(
            "🔁 Ré-enregistrer uniquement ce script publicitaire ajusté (Fish Audio)",
            use_container_width=True,
            key="btn_regen_pub",
        ):
            clean_fish = fish_key.strip()
            if not clean_fish or not id_actif_final:
                st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans le menu à gauche.")
            elif not script_pub_modifie.strip():
                st.warning("Le script est vide.")
            else:
                with st.spinner("🎙️ Nouvel enregistrement avec vos ajustements..."):
                    try:
                        voix_bytes, script_envoye = generer_audio_fish(
                            script_pub_modifie,
                            id_actif_final,
                            expressivite_pub,
                            clean_fish,
                            fish_model=fish_model_actif,
                        )
                        st.session_state.pub_voix_bytes = voix_bytes
                        st.session_state.pub_voix_acceleree_bytes = None
                        st.session_state.pub_script_coache = script_envoye
                        st.session_state["zone_script_pub_coache"] = script_envoye
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erreur Fish Audio : {e}")


# ----------------------------------------------------------
# ONGLET 2 : VOIX OFF STORYTELLING
# ----------------------------------------------------------
with onglet_story:
    st.subheader("1. Mise en scène narrative & Variations de dynamisme")

    col_st1, col_st2 = st.columns(2)
    with col_st1:
        ouverture_story = st.selectbox(
            "Ouverture de l'histoire :",
            list(OUVERTURES_STORYTELLING.keys()),
            key="story_ouverture",
        )

    with col_st2:
        style_story = st.selectbox(
            "Arc narratif & ambiance du récit :",
            list(STYLES_STORYTELLING.keys()),
            key="story_style",
        )

    if style_story != st.session_state.story_dernier_style:
        st.session_state.story_dernier_style = style_story
        _, vit_def, exp_def = STYLES_STORYTELLING[style_story]
        st.session_state.story_vitesse_post = vit_def
        st.session_state.story_expressivite_voix = exp_def

    col_st3, col_st4 = st.columns(2)
    with col_st3:
        dynamisme_story = st.selectbox(
            "🎢 Variation de dynamisme :",
            list(DYNAMISMES_STORYTELLING.keys()),
            key="story_dynamisme",
            help="Définit comment l'énergie vocale monte, descend et rebondit au fil des scènes de l'histoire.",
        )
    with col_st4:
        pauses_story = st.selectbox(
            "⏸️ Respiration & pauses dramatiques :",
            list(PAUSES_STORYTELLING.keys()),
            key="story_pauses",
            help="Contrôle les silences stratégiques avant les déclics, révélations et transitions de scène.",
        )

    direction_perso_story = st.text_area(
        "Consignes précises pour cette histoire (optionnel) :",
        height=80,
        key="story_direction_perso",
        placeholder=(
            "Ex : Commencer fatigué et préoccupé sur la galère du début, marquer une vraie pause avant le déclic, "
            "puis monter en énergie et sourire sur la réussite finale."
        ),
    )

    st.subheader("2. Votre script storytelling")

    texte_script_story = st.text_area(
        "Collez votre script storytelling ici :",
        height=200,
        key="story_texte_script",
        placeholder="Collez ici votre histoire ou votre script motion design narratif...",
    )

    expressivite_story = st.slider(
        "Amplitude des variations d'intonation",
        0.60,
        0.98,
        step=0.02,
        key="story_expressivite_voix",
        help="Entre 0.88 et 0.95 : de vraies nuances émotionnelles entre tension, confidences et pics d'énergie.",
    )

    garder_mots_story = st.checkbox(
        "Conserver exactement mes mots (ajouter uniquement les nuances storytelling, ponctuation et pauses)",
        value=True,
        key="story_garder_mots",
    )

    if texte_script_story.strip():
        nb_mots_story, duree_est_story = estimer_metriques_orales(texte_script_story, 1.0)
        st.caption(f"📊 {nb_mots_story} mots • Durée estimée à vitesse normale (x1.00) : ~{duree_est_story} s")

    if st.button(
        "🎬 Coacher le storytelling & Générer la voix off narrative",
        type="primary",
        use_container_width=True,
        key="btn_gen_story",
    ):
        clean_gemini = gemini_key.strip()
        clean_fish = fish_key.strip()

        if not texte_script_story.strip():
            st.warning("Collez d'abord votre script storytelling ci-dessus.")
        elif not clean_fish or not id_actif_final:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix (ou une favorite) dans le menu à gauche.")
        else:
            script_a_lire = texte_script_story.strip()
            erreur_blocage = False

            if "Direct" not in style_story:
                if not clean_gemini:
                    st.error("Renseignez votre clé API Gemini (ou choisissez le mode Direct).")
                    erreur_blocage = True
                else:
                    prompt_story = construire_prompt_coach_storytelling(
                        texte_script_story.strip(),
                        ouverture_story,
                        style_story,
                        dynamisme_story,
                        pauses_story,
                        direction_perso_story,
                        garder_mots_story,
                    )
                    with st.spinner("🎭 Mise en scène narrative et variations d'intonation avec Gemini..."):
                        try:
                            script_a_lire = nettoyer_script_audio(appeler_gemini(prompt_story, clean_gemini))
                            st.session_state.story_script_coache = script_a_lire
                            st.session_state["zone_script_story_coache"] = script_a_lire
                        except Exception as e:
                            st.error(f"Erreur Gemini : {e}")
                            erreur_blocage = True
            else:
                script_propre = nettoyer_script_audio(script_a_lire)
                st.session_state.story_script_coache = script_propre
                st.session_state["zone_script_story_coache"] = script_propre

            if not erreur_blocage:
                with st.spinner(f"🎙️ Enregistrement storytelling avec Fish Audio ({fish_model_actif})..."):
                    try:
                        voix_bytes, script_envoye = generer_audio_fish(
                            script_a_lire,
                            id_actif_final,
                            expressivite_story,
                            clean_fish,
                            fish_model=fish_model_actif,
                        )
                        st.session_state.story_voix_bytes = voix_bytes
                        st.session_state.story_voix_acceleree_bytes = None
                        st.session_state.story_script_coache = script_envoye
                        st.session_state["zone_script_story_coache"] = script_envoye
                    except Exception as e:
                        st.error(f"Erreur Fish Audio : {e}")

    if st.session_state.story_voix_bytes:
        st.divider()
        st.success("🎉 Voix off storytelling prête (vitesse normale x1.00) !")
        st.audio(st.session_state.story_voix_bytes, format="audio/mp3")
        st.download_button(
            label="⬇️ Télécharger la voix off originale x1.00 (MP3)",
            data=st.session_state.story_voix_bytes,
            file_name="voix_off_storytelling.mp3",
            mime="audio/mp3",
            key="dl_voix_off_story",
        )
        st.divider()
        afficher_bloc_vitesse_post_traitement(
            prefix="story",
            audio_original_bytes=st.session_state.story_voix_bytes,
            nom_fichier_base="voix_off_storytelling",
        )

    if st.session_state.story_script_coache:
        st.divider()
        st.subheader("3. Ajustement fin des nuances narratives (optionnel)")
        st.caption(
            "Ajustez librement les balises ([curious], [concerned], [serious], [empathetic], [sad], [anxious], [sigh], "
            "[whispering], [surprised], [excited], [confident], [warm], [soft], [delighted], [pause]) "
            "puis ré-enregistrez sans repasser par Gemini :"
        )
        script_story_modifie = st.text_area(
            "Script storytelling coaché prêt pour Fish Audio :",
            value=st.session_state.story_script_coache,
            height=190,
            key="zone_script_story_coache",
        )
        if st.button(
            "🔁 Ré-enregistrer uniquement ce script storytelling ajusté (Fish Audio)",
            use_container_width=True,
            key="btn_regen_story",
        ):
            clean_fish = fish_key.strip()
            if not clean_fish or not id_actif_final:
                st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans le menu à gauche.")
            elif not script_story_modifie.strip():
                st.warning("Le script est vide.")
            else:
                with st.spinner("🎙️ Nouvel enregistrement storytelling avec vos ajustements..."):
                    try:
                        voix_bytes, script_envoye = generer_audio_fish(
                            script_story_modifie,
                            id_actif_final,
                            expressivite_story,
                            clean_fish,
                            fish_model=fish_model_actif,
                        )
                        st.session_state.story_voix_bytes = voix_bytes
                        st.session_state.story_voix_acceleree_bytes = None
                        st.session_state.story_script_coache = script_envoye
                        st.session_state["zone_script_story_coache"] = script_envoye
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erreur Fish Audio : {e}")
