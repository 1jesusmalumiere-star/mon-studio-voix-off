import base64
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
    page_title="Studio Voix Off & Mixage Pub IA",
    page_icon="🎙️",
    layout="centered",
)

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
GEMINI_INTERACTIONS_URL = PROTO + GEMINI_HOST + "/v1beta/interactions"
FISH_FREE_MODEL = "s3-pro-free"

OBJECTIFS_VOCAUX = {
    "🔥 Vente directe dynamique & chaleureuse (Produit / WhatsApp)": (
        "Commencer par capter l'attention avec proximité ou empathie, monter en énergie positive sur les bénéfices, "
        "poser un ton calme et très rassurant sur la confiance/livraison, et finir enthousiaste et invitant sur l'appel à l'action.",
        1.06,
        0.86,
    ),
    "🏢 Institutionnel, crédible & posé (Entreprise / B2B)": (
        "Voix assurée, maîtrisée, chaleureuse sans crier. Rythme fluide avec de vraies respirations, "
        "mise en valeur naturelle de la rigueur et de l'expertise, conclusion invitante et professionnelle.",
        0.98,
        0.78,
    ),
    "⚡ Accroche rapide & énergie forte (Reels / TikTok / Promo)": (
        "Entrée percutante dès la première seconde, phrases rythmées et vivantes, micro-pauses d'impact avant les points clés, "
        "montée d'enthousiasme claire et appel à l'action direct.",
        1.10,
        0.90,
    ),
    "🤝 Storytelling complice & humain (Proximité / Témoignage)": (
        "Ton naturel comme une confidence à un ami : sincère, souriant, nuancé, avec de légères pauses humaines "
        "et zéro ton téléshopping.",
        1.02,
        0.85,
    ),
    "📘 Pédagogique & rassurant (Explication / Méthode)": (
        "Voix claire, structurée, bienveillante et posée. Intonation qui accompagne chaque étape pour garder l'écoute active.",
        0.95,
        0.76,
    ),
    "🎯 Direct (Lire mon texte tel quel sans coaching Gemini)": (
        "Lecture directe sans modification du texte.",
        1.02,
        0.80,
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
        "dernier_objectif": premier_obj,
        "vitesse_voix": vit_def,
        "expressivite_voix": exp_def,
        "script_coache": "",
        "voix_bytes": None,
        "musique_bytes": None,
        "musique_source": "",
        "mix_bytes": None,
        "prompt_musique_pret": "",
    }
    for cle, valeur in defaults.items():
        if cle not in st.session_state:
            st.session_state[cle] = valeur


init_session_state()


# ==========================================================
# UTILITAIRES AUDIO, NETTOYAGE & FFMPEG
# ==========================================================
def nettoyer_script_audio(texte):
    """Nettoie émojis et Markdown tout en préservant les balises vocales [entre crochets] de Fish Audio S3 Pro."""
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

    # Normaliser les balises entre crochets (garder uniquement des balises courtes propres en ASCII/anglais)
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


def trouver_ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def mixer_voix_et_musique(voix_bytes, musique_bytes, volume_musique_pct):
    """Mixe la voix off (100 %) avec la musique de fond bouclée au volume choisi, avec fondu doux."""
    ffmpeg_bin = trouver_ffmpeg()
    if not ffmpeg_bin:
        raise RuntimeError(
            "Le module de mixage audio n'est pas encore installé. "
            "Vérifiez que 'imageio-ffmpeg' est bien ajouté dans requirements.txt sur GitHub."
        )

    vol_factor = max(0.01, min(1.0, float(volume_musique_pct) / 100.0))

    with tempfile.TemporaryDirectory() as tmpdir:
        chemin_voix = os.path.join(tmpdir, "voix.mp3")
        chemin_musique = os.path.join(tmpdir, "musique.audio")
        chemin_sortie = os.path.join(tmpdir, "spot_mixe.mp3")

        with open(chemin_voix, "wb") as f:
            f.write(voix_bytes)
        with open(chemin_musique, "wb") as f:
            f.write(musique_bytes)

        filtre = (
            "[0:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[v];"
            f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
            f"volume={vol_factor:.3f},afade=t=in:st=0:d=0.6[m];"
            "[v][m]amix=inputs=2:duration=first:dropout_transition=1.5:normalize=0,"
            "alimiter=limit=0.95[out]"
        )

        cmd = [
            ffmpeg_bin,
            "-y",
            "-i", chemin_voix,
            "-stream_loop", "-1",
            "-i", chemin_musique,
            "-filter_complex", filtre,
            "-map", "[out]",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            chemin_sortie,
        ]

        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if res.returncode != 0 or not os.path.exists(chemin_sortie):
            detail = res.stderr.decode("utf-8", errors="ignore")[-300:]
            raise RuntimeError(f"Erreur de mixage audio : {detail}")

        with open(chemin_sortie, "rb") as f:
            return f.read()


# ==========================================================
# APPELS API (FISH AUDIO + GEMINI TEXTE + GEMINI LYRIA)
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
            "generationConfig": {"temperature": 0.7},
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
                    sortie = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict) and p.get("text")).strip()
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


def generer_musique_lyria(description_ambiance, api_key):
    """Tente de générer un clip instrumental 30s via Gemini Lyria (nécessite une clé Gemini avec facturation activée)."""
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    prompt_musical = (
        f"Instrumental background music only for a commercial voice-over, strictly no vocals, no singing, no lyrics, "
        f"clean mix leaving space for speech. Mood and style: {description_ambiance}"
    )
    payload = {
        "model": "lyria-3-clip-preview",
        "input": prompt_musical,
    }

    try:
        resp = requests.post(GEMINI_INTERACTIONS_URL, headers=headers, json=payload, timeout=120)
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(f"Erreur réseau Lyria : {exc}") from exc

    if resp.status_code in (400, 402, 403, 429):
        raise RuntimeError(
            "La génération musicale directe via l'API Gemini Lyria demande une clé avec facturation activée "
            "(~0,04 $/clip, non incluse dans le palier gratuit). "
            "Astuce 100 % gratuite : cliquez sur '✨ Créer le prompt musical', générez le MP3 gratuitement "
            "dans l'application Gemini ou Suno, puis importez-le juste ci-dessous."
        )

    if not resp.ok:
        raise RuntimeError(f"Erreur Lyria ({resp.status_code}) : {resp.text[:300]}")

    data = resp.json()

    # Recherche récursive du bloc audio encodé en base64 dans la réponse Interactions API
    def _trouver_audio_b64(obj):
        if isinstance(obj, dict):
            mime = str(obj.get("mime_type") or obj.get("mimeType") or "")
            if mime.startswith("audio/") and obj.get("data"):
                return obj["data"]
            if obj.get("type") == "audio" and obj.get("data"):
                return obj["data"]
            for v in obj.values():
                trouve = _trouver_audio_b64(v)
                if trouve:
                    return trouve
        elif isinstance(obj, list):
            for elem in obj:
                trouve = _trouver_audio_b64(elem)
                if trouve:
                    return trouve
        return None

    audio_b64 = _trouver_audio_b64(data)
    if not audio_b64:
        raise RuntimeError("Lyria a répondu sans fichier audio exploitable.")

    return base64.b64decode(audio_b64)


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
        "top_p": 0.85,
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


def construire_prompt_coach_vocal(texte_brut, objectif_label, direction_perso, garder_mots):
    consigne_base = OBJECTIFS_VOCAUX[objectif_label][0]
    bloc_perso = (
        f"\nCONSIGNE VOCALE SPÉCIFIQUE DE L'AUTEUR (PRIORITAIRE) :\n{direction_perso.strip()}\n"
        if direction_perso.strip()
        else ""
    )

    if garder_mots:
        regle_mots = (
            "CONSERVE EXACTEMENT LES MOTS DE L'AUTEUR : ne remplace aucun mot, corrige uniquement les fautes "
            "d'orthographe évidentes, ajuste la ponctuation orale (!, ?, ..., virgules, sauts de ligne) et place les balises vocales."
        )
    else:
        regle_mots = (
            "Garde le sens exact du texte, corrige les fautes et rends le phrasé encore plus naturel à l'oral "
            "(zéro cliché IA, zéro phrase robotique), puis place la ponctuation orale et les balises vocales."
        )

    return f"""
Tu es un Directeur Artistique Voix Off Publicitaire francophone spécialisé sur le moteur Fish Audio S3 Pro.
Ton unique mission : transformer une lecture plate en une VRAIE interprétation publicitaire humaine, vivante et nuancée, qui garde le timbre de la voix clonée mais fait VARIER L'INTONATION selon l'objectif du message.

OBJECTIF VOCAL CHOISI : {objectif_label}
Ligne directrice : {consigne_base}
{bloc_perso}
{regle_mots}

RÈGLES TECHNIQUES FISH AUDIO S3 PRO (CRUCIAL POUR ÉVITER UNE VOIX MONOTONE) :
1. Crée une VRAIE COURBE D'INTONATION : ne mets PAS la même balise partout. Varie l'émotion d'un bloc à l'autre selon le sens (ex : tension/empathie au début -> soulagement/enthousiasme sur la solution -> calme rassurant sur la preuve -> chaleur entraînante sur l'appel à l'action).
2. Utilise des balises en anglais entre crochets comprises par S3 Pro :
   - Émotions : [empathetic], [curious], [excited], [confident], [warm], [happy], [delighted], [calm], [serious], [surprised], [satisfied], [soft], [emphasis].
   - Pauses naturelles si utile entre deux idées fortes : [pause].
3. Place toujours les balises d'émotion AU DÉBUT de la phrase (jamais au milieu d'un groupe de mots), maximum 1 balise d'émotion par phrase.
4. Utilise la ponctuation orale (!, ?, ...) et les retours à la ligne entre les temps forts pour forcer la voix à respirer et changer d'inflexion.
5. Renvoie UNIQUEMENT le script prêt à être lu (aucun commentaire, aucun titre, aucun Markdown, aucun émoji).

Texte à mettre en scène :
{texte_brut}
"""


# ==========================================================
# BARRE LATÉRALE : CLÉS API + CASTING DE VOIX
# ==========================================================
with st.sidebar:
    st.header("⚙️ Configuration")
    gemini_key = st.text_input("Clé API Google Gemini", type="password")
    fish_key = st.text_input("Clé API Fish Audio", type="password")

    st.divider()
    st.subheader("🗣️ Votre Voix (Timbre)")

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

    nom_recherche = st.text_input("Chercher une voix (ex: french, narration, pub) :")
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

    voice_id_choisi = ""
    if st.session_state.voix_trouvees:
        options = {}
        for idx, v in enumerate(st.session_state.voix_trouvees, start=1):
            tag_txt = f" [{v['tags']}]" if v["tags"] else ""
            label = f"{idx}. {v['title']}{tag_txt} ({v['id'][:8]})"
            options[label] = v["id"]
        choix_label = st.selectbox("Voix sélectionnée :", list(options.keys()))
        voice_id_choisi = options[choix_label]
        st.caption(f"ID actif : `{voice_id_choisi}`")
    else:
        st.info("Cliquez sur '👤 Mes voix' pour charger votre voix clonée.")

    voice_id_manuel = st.text_input("Ou collez un ID / lien de voix :")
    st.caption("Gemini Flash + Fish Audio s3-pro-free.")


def recuperer_id_voix():
    raw = voice_id_manuel.strip() if voice_id_manuel.strip() else voice_id_choisi
    if not raw:
        return ""
    propre = raw.strip().split("?")[0].split("#")[0].rstrip("/")
    return propre.split("/")[-1].strip()


# ==========================================================
# INTERFACE PRINCIPALE : STUDIO VOIX OFF & MIXAGE PUB
# ==========================================================
st.title("🎙️ Studio Voix Off & Mixage Pub")
st.write("Gardez votre timbre vocal, dirigez l'intonation selon l'objectif de la pub, et mixez votre musique de fond.")

# --- ÉTAPE 1 : SCRIPT & DIRECTION D'INTONATION ---
st.subheader("1. Script & Direction d'intonation")

objectif_vocal = st.selectbox(
    "Objectif de la publicité / Style vocal :",
    list(OBJECTIFS_VOCAUX.keys()),
)

# Met à jour vitesse & expressivité automatiquement quand on change d'objectif
if objectif_vocal != st.session_state.dernier_objectif:
    st.session_state.dernier_objectif = objectif_vocal
    _, vit_def, exp_def = OBJECTIFS_VOCAUX[objectif_vocal]
    st.session_state.vitesse_voix = vit_def
    st.session_state.expressivite_voix = exp_def

direction_perso = st.text_area(
    "Comment voulez-vous que votre voix interprète ce texte ? (Optionnel mais très efficace) :",
    height=80,
    placeholder=(
        "Ex : Commencer compatissant et un peu fatigué sur le problème du soir, "
        "puis monter en énergie joyeuse dès qu'on cite la marque, devenir très calme et rassurant "
        "sur le paiement à la livraison, et finir chaleureux et entraînant sur l'appel WhatsApp."
    ),
)

texte_script = st.text_area(
    "Votre script publicitaire :",
    height=180,
    placeholder="Collez ici votre script publicitaire...",
)

col_reg1, col_reg2 = st.columns(2)
with col_reg1:
    vitesse_voix = st.slider("Vitesse de lecture", 0.75, 1.35, step=0.02, key="vitesse_voix")
with col_reg2:
    expressivite_voix = st.slider(
        "Expressivité de l'intonation (relief vocal)",
        0.55,
        0.98,
        step=0.02,
        key="expressivite_voix",
        help="Plus élevé = plus de variations d'intonation et d'émotion, tout en gardant le même timbre.",
    )

garder_mots = st.checkbox(
    "Conserver exactement mes mots (ajouter uniquement les variations d'intonation et pauses)",
    value=True,
)

if texte_script.strip():
    nb_mots, duree_est = estimer_metriques_orales(texte_script, vitesse_voix)
    st.caption(f"📊 {nb_mots} mots • Durée estimée à x{vitesse_voix:.2f} : ~{duree_est} s")

st.divider()

# --- ÉTAPE 2 : MUSIQUE DE FOND & VOLUME RÉGLABLE ---
st.subheader("2. Musique de fond & Ambiance (optionnel)")

activer_musique = st.checkbox("🎵 Ajouter une musique de fond sous la voix off", value=True)

volume_musique = 16
if activer_musique:
    volume_musique = st.slider(
        "Volume de la musique de fond (%)",
        min_value=5,
        max_value=50,
        value=16,
        step=1,
        help="Entre 12 % et 20 % est idéal en publicité : la musique crée l'ambiance sans jamais couvrir la voix.",
    )

    ambiance_musique = st.text_area(
        "Décrivez l'ambiance musicale souhaitée :",
        height=75,
        placeholder="Ex : Afrobeat moderne doux et lumineux, guitare acoustique chaleureuse, rythme positif pour pub locale, 100 % instrumental sans voix...",
    )

    col_m1, col_m2 = st.columns(2)
    with col_m1:
        if st.button("✨ Créer le prompt musical (Gratuit)", use_container_width=True):
            if not ambiance_musique.strip():
                st.warning("Décrivez d'abord l'ambiance musicale souhaitée.")
            else:
                st.session_state.prompt_musique_pret = (
                    f"Instrumental background music only (strictly no vocals, no singing, no lyrics), "
                    f"warm commercial underscore leaving clear space for a voice-over. "
                    f"Style & mood: {ambiance_musique.strip()}. Smooth loopable groove, clean modern production."
                )

    with col_m2:
        if st.button("🎵 Générer via Gemini Lyria (API payante)", use_container_width=True):
            if not gemini_key.strip():
                st.error("Renseignez votre clé API Google Gemini dans le menu à gauche.")
            elif not ambiance_musique.strip():
                st.warning("Décrivez d'abord l'ambiance musicale souhaitée.")
            else:
                with st.spinner("🎵 Génération de la musique avec Gemini Lyria..."):
                    try:
                        st.session_state.musique_bytes = generer_musique_lyria(
                            ambiance_musique.strip(), gemini_key.strip()
                        )
                        st.session_state.musique_source = "Musique générée par Gemini Lyria"
                        st.success("🎵 Musique générée et prête pour le mixage !")
                    except Exception as e:
                        st.warning(str(e))

    if st.session_state.prompt_musique_pret:
        st.info("Copiez ce prompt dans l'application Gemini (Lyria gratuit) ou Suno, téléchargez le MP3, puis importez-le ci-dessous :")
        st.code(st.session_state.prompt_musique_pret, language=None)

    fichier_musique = st.file_uploader(
        "Ou importez votre musique de fond (MP3 / WAV) :",
        type=["mp3", "wav", "m4a", "ogg"],
    )
    if fichier_musique is not None:
        st.session_state.musique_bytes = fichier_musique.read()
        st.session_state.musique_source = f"Fichier importé : {fichier_musique.name}"

    if st.session_state.musique_bytes:
        st.caption(f"✅ Piste musicale active : {st.session_state.musique_source}")
        st.audio(st.session_state.musique_bytes)

st.divider()

# --- ÉTAPE 3 : ENREGISTREMENT & MIXAGE ---
st.subheader("3. Enregistrement & Mixage final")

if st.button("🚀 Générer la voix off (et mixer si musique active)", type="primary", use_container_width=True):
    clean_gemini = gemini_key.strip()
    clean_fish = fish_key.strip()
    clean_voice = recuperer_id_voix()

    if not texte_script.strip():
        st.warning("Collez d'abord votre script publicitaire dans l'étape 1.")
    elif not clean_fish or not clean_voice:
        st.error("Renseignez votre clé Fish Audio et sélectionnez votre voix dans le menu à gauche.")
    else:
        script_a_lire = texte_script.strip()
        erreur_blocage = False

        if "Direct" not in objectif_vocal:
            if not clean_gemini:
                st.error("Renseignez votre clé API Gemini (ou choisissez le mode Direct).")
                erreur_blocage = True
            else:
                prompt_coach = construire_prompt_coach_vocal(
                    texte_script.strip(), objectif_vocal, direction_perso, garder_mots
                )
                with st.spinner("🎭 Direction artistique & coaching de l'intonation avec Gemini..."):
                    try:
                        script_a_lire = nettoyer_script_audio(appeler_gemini(prompt_coach, clean_gemini))
                        st.session_state.script_coache = script_a_lire
                    except Exception as e:
                        st.error(f"Erreur Gemini : {e}")
                        erreur_blocage = True
        else:
            st.session_state.script_coache = nettoyer_script_audio(script_a_lire)

        if not erreur_blocage:
            with st.spinner("🎙️ Enregistrement avec votre voix (Fish Audio S3 Pro)..."):
                try:
                    voix_bytes, script_envoye = generer_audio_fish(
                        script_a_lire,
                        clean_voice,
                        vitesse_voix,
                        expressivite_voix,
                        clean_fish,
                    )
                    st.session_state.voix_bytes = voix_bytes
                    st.session_state.script_coache = script_envoye
                    st.session_state.mix_bytes = None
                except Exception as e:
                    st.error(f"Erreur Fish Audio : {e}")
                    erreur_blocage = True

        if not erreur_blocage and activer_musique and st.session_state.musique_bytes and st.session_state.voix_bytes:
            with st.spinner(f"🎚️ Mixage voix off + musique de fond ({volume_musique} %)..."):
                try:
                    st.session_state.mix_bytes = mixer_voix_et_musique(
                        st.session_state.voix_bytes,
                        st.session_state.musique_bytes,
                        volume_musique,
                    )
                except Exception as e:
                    st.error(str(e))

# --- AFFICHAGE PERSISTANT DES RÉSULTATS & RÉ-MIXAGE INSTANTANÉ ---
if st.session_state.voix_bytes:
    st.success("🎉 Voix off prête !")
    st.markdown("**🎙️ Voix off seule :**")
    st.audio(st.session_state.voix_bytes, format="audio/mp3")
    st.download_button(
        label="⬇️ Télécharger la voix seule (MP3)",
        data=st.session_state.voix_bytes,
        file_name="voix_off_seule.mp3",
        mime="audio/mp3",
        key="dl_voix_seule",
    )

    if activer_musique and st.session_state.musique_bytes:
        if st.button(f"🎚️ Ré-ajuster uniquement le mixage au volume {volume_musique} % (instantané)"):
            with st.spinner("🎚️ Mise à jour du mixage..."):
                try:
                    st.session_state.mix_bytes = mixer_voix_et_musique(
                        st.session_state.voix_bytes,
                        st.session_state.musique_bytes,
                        volume_musique,
                    )
                except Exception as e:
                    st.error(str(e))

    if st.session_state.mix_bytes:
        st.markdown(f"**🎬 Spot publicitaire mixé (Voix + Musique à {volume_musique} %) :**")
        st.audio(st.session_state.mix_bytes, format="audio/mp3")
        st.download_button(
            label="⬇️ Télécharger le spot mixé (MP3)",
            data=st.session_state.mix_bytes,
            file_name="spot_pub_mixe.mp3",
            mime="audio/mp3",
            key="dl_spot_mixe",
        )

    if st.session_state.script_coache:
        with st.expander("Voir le script coaché envoyé à Fish Audio (avec balises d'intonation)"):
            st.write(st.session_state.script_coache)
