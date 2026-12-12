import json
import re
import time
import unicodedata
import streamlit as st
import requests

# Configuration de la page
st.set_page_config(
    page_title="Studio Pub Stratégique & Voix Off IA",
    page_icon="🎙️",
    layout="centered"
)

st.title("🎙️ Studio Pub Stratégique & Voix Off IA")
st.write("Concevez des publicités à haute conversion, 100% orales et conformes aux exigences Meta Ads.")

# --- Initialisation sécurisée du Session State ---
if "voix_trouvees" not in st.session_state:
    st.session_state.voix_trouvees = []
if "propositions_pub" not in st.session_state:
    st.session_state.propositions_pub = None
if "script_pub" not in st.session_state:
    st.session_state.script_pub = ""
if "audio_pub_bytes" not in st.session_state:
    st.session_state.audio_pub_bytes = None
if "audio_txt_bytes" not in st.session_state:
    st.session_state.audio_txt_bytes = None

# --- Balises Fish Audio autorisées ---
BALISES_FISH_AUTORISEES = {
    "curious", "confident", "excited", "calm", "happy", "delighted", "satisfied"
}

# --- Utilitaires de nettoyage et parsing ---

def nettoyer_script_tts(texte: str) -> str:
    """
    Nettoie le texte pour la synthèse vocale :
    - Supprime les émojis
    - Supprime le markdown (*, **, _, #, `, etc.)
    - Supprime les indications scéniques entre parenthèses
    - Préserve STRICTEMENT les balises Fish Audio autorisées [tag] et élimine les autres
    - Normalise les espaces et la ponctuation
    """
    if not texte:
        return ""

    # 1. Traitement des crochets : ne conserver que les balises Fish Audio autorisées
    def filtrer_balise(match):
        contenu = match.group(1).strip().lower()
        if contenu in BALISES_FISH_AUTORISEES:
            return f"[{contenu}]"
        return ""

    texte = re.sub(r"\[(.*?)\]", filtrer_balise, texte)

    # 2. Supprimer les indications de mise en scène entre parenthèses ex: (voix souriante), (musique)
    texte = re.sub(r"\([^)]*\)", "", texte)

    # 3. Supprimer le formatage Markdown
    texte = re.sub(r"[*_~`#>]", "", texte)

    # 4. Supprimer les émojis et symboles non vocaux
    caracteres_propres = []
    for char in texte:
        cat = unicodedata.category(char)
        # Exclure les symboles spéciaux, pictographes et emojis
        if cat.startswith("S") and char not in "€$£%+=/°":
            continue
        if ord(char) > 0x1F600 and ord(char) < 0x1FAFF:  # Plages emojis étendues
            continue
        if ord(char) > 0x2600 and ord(char) < 0x27BF:   # Symboles divers
            continue
        caracteres_propres.append(char)
    texte = "".join(caracteres_propres)

    # 5. Normaliser les espaces et sauts de ligne
    lignes = [re.sub(r"\s+", " ", l).strip() for l in texte.splitlines()]
    texte_final = " ".join([l for l in lignes if l])
    return texte_final.strip()


def parser_json_gemini(texte: str) -> dict:
    """
    Parseur JSON tolérant aux préambules, postambules et blocs Markdown de Gemini.
    """
    propre = texte.strip()

    # Extraction si présent dans un bloc de code markdown
    if "```" in propre:
        match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", propre)
        if match:
            propre = match.group(1).strip()

    # Extraction entre la première accolade ouvrante et la dernière fermante
    if not (propre.startswith("{") and propre.endswith("}")):
        debut = propre.find("{")
        fin = propre.rfind("}")
        if debut != -1 and fin != -1 and fin > debut:
            propre = propre[debut:fin + 1]

    try:
        return json.loads(propre)
    except json.JSONDecodeError:
        # Nettoyage des caractères de contrôle invisibles si nécessaire
        propre_nettoye = re.sub(r"[\x00-\x1f\x7f-\x9f]", lambda m: "\n" if m.group(0) in "\n\r" else " ", propre)
        return json.loads(propre_nettoye)


# --- Fonctions API avec Retry & Fallback ---

def charger_voix_fish(api_key: str, mode: str = "self", recherche: str = ""):
    url = "https://api.fish.audio/model"
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    
    if mode == "self":
        params = {"self": "true", "page_size": 25}
    elif mode == "fr_pro":
        params = {"language": "fr", "sort_by": "task_count", "page_size": 30}
    else:
        params = {"title": recherche.strip(), "sort_by": "score", "page_size": 25}

    resp = requests.get(url, headers=headers, params=params, timeout=25)
    if not resp.ok:
        raise Exception(f"Code {resp.status_code} : {resp.text}")
    
    items = resp.json().get("items", [])
    resultats = []
    for v in items:
        vid = v.get("_id") or v.get("id")
        titre = v.get("title", "Voix sans nom")
        tags = ", ".join(v.get("tags", [])[:3])
        if vid:
            resultats.append({"id": vid, "title": titre, "tags": tags})
    return resultats


def appeler_gemini(prompt: str, api_key: str, force_json: bool = False, max_retries_par_modele: int = 2) -> str:
    """
    Appel sécurisé à Gemini avec basculement automatique de modèle et réessais.
    """
    modeles_gratuits = [
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-4-hydrogen"
    ]
    
    derniere_erreur = ""
    for modele in modeles_gratuits:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent"
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        
        if force_json:
            payload["generationConfig"] = {
                "responseMimeType": "application/json",
                "temperature": 0.65
            }
        else:
            payload["generationConfig"] = {
                "temperature": 0.7
            }

        for tentative in range(max_retries_par_modele):
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=50)
                if resp.ok:
                    data = resp.json()
                    candidates = data.get("candidates", [])
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        if parts:
                            return parts[0].get("text", "").strip()
                
                derniere_erreur = f"{modele} (Tentative {tentative + 1}) -> Code {resp.status_code} : {resp.text}"
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.2 * (tentative + 1))
                    continue
                else:
                    break  # Erreur client non temporaire (ex: 400), passer au modèle suivant
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                derniere_erreur = f"{modele} -> Erreur réseau : {e}"
                time.sleep(1.2 * (tentative + 1))
                continue

    raise Exception(f"Échec de l'ensemble des modèles Gemini. Détails : {derniere_erreur}")


def generer_audio_fish(texte: str, ref_id: str, speed: float, api_key: str, max_retries: int = 3) -> bytes:
    """
    Génération audio Fish Audio avec nettoyage anti-émoji et retry intelligent pour le palier gratuit.
    """
    texte_propre = nettoyer_script_tts(texte)
    if not texte_propre:
        raise Exception("Le script audio est vide après nettoyage.")

    url = "https://api.fish.audio/v1/tts"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": "s3-pro-free"
    }
    payload = {
        "text": texte_propre,
        "reference_id": ref_id,
        "format": "mp3"
    }
    if round(float(speed), 2) != 1.0:
        payload["prosody"] = {"speed": round(float(speed), 2), "volume": 0}

    derniere_err = ""
    for tentative in range(max_retries):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=90)
            if resp.ok:
                return resp.content
            
            derniere_err = f"Code {resp.status_code} : {resp.text}"
            if resp.status_code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (tentative + 1))
                continue
            else:
                break
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            derniere_err = f"Erreur réseau/timeout : {e}"
            time.sleep(1.5 * (tentative + 1))
            continue

    raise Exception(f"Échec Fish Audio ({max_retries} essais) : {derniere_err}")


# --- Barre latérale : Clés API & Casting de voix ---
with st.sidebar:
    st.header("⚙️ Configuration")
    gemini_key = st.text_input("Clé API Google Gemini", type="password")
    fish_key = st.text_input("Clé API Fish Audio", type="password")
    st.divider()

    st.subheader("🗣️ Casting de Voix")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("👤 Mes voix", use_container_width=True):
            if not fish_key.strip():
                st.warning("Renseignez votre clé Fish Audio.")
            else:
                try:
                    with st.spinner("Chargement de vos voix..."):
                        st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="self")
                except Exception as e:
                    st.error(f"Erreur : {e}")

    with col2:
        if st.button("🇫🇷 Voix FR Pro", use_container_width=True):
            if not fish_key.strip():
                st.warning("Renseignez votre clé Fish Audio.")
            else:
                try:
                    with st.spinner("Chargement des voix françaises..."):
                        st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="fr_pro")
                except Exception as e:
                    st.error(f"Erreur : {e}")

    nom_recherche = st.text_input("Chercher une voix (ex: french, pub, narrateur) :")
    if st.button("🔎 Rechercher dans la bibliothèque", use_container_width=True):
        if not fish_key.strip() or not nom_recherche.strip():
            st.warning("Clé Fish Audio et mot-clé requis.")
        else:
            try:
                with st.spinner("Recherche..."):
                    st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="search", recherche=nom_recherche)
            except Exception as e:
                st.error(f"Erreur : {e}")

    voice_id_choisi = ""
    if st.session_state.voix_trouvees:
        options = {}
        for v in st.session_state.voix_trouvees:
            tag_txt = f" [{v['tags']}]" if v["tags"] else ""
            label = f"{v['title']}{tag_txt} ({v['id'][:6]})"
            options[label] = v["id"]
        choix_label = st.selectbox("Voix sélectionnée :", list(options.keys()))
        voice_id_choisi = options[choix_label]
        st.caption(f"ID actif : `{voice_id_choisi}`")
    else:
        st.info("Cliquez sur '👤 Mes voix' ou '🇫🇷 Voix FR Pro' pour charger des voix.")

    voice_id_manuel = st.text_input("Ou collez un ID de voix manuellement :")
    st.caption("Modèles optimisés : Gemini Flash + Fish Audio S3 Pro.")


def recuperer_id_voix() -> str:
    raw = voice_id_manuel.strip() if voice_id_manuel.strip() else voice_id_choisi
    if not raw:
        return ""
    return raw.strip().rstrip("/").split("/")[-1].split("?")[0]


# --- Onglets principaux ---
onglet_pub, onglet_texte = st.tabs([
    "🧠 Stratégie Pub & Voix Off (2 Approches)",
    "🎙️ Amélioration & Lecture de Texte"
])

# ==========================================================
# ONGLET 1 : STRATÈGE PUBLICITAIRE & CONFORMITÉ META
# ==========================================================
with onglet_pub:
    st.subheader("1. Brief Stratégique & Réalité Terrain")
    type_pub = st.radio(
        "Objectif prioritaire de la campagne :",
        [
            "📦 Publicité Produit / Service (Action rapide, déclenchement immédiat de messages et ventes)",
            "🏢 Publicité Institutionnelle / Entreprise (Notoriété, autorité, crédibilité de structure et confiance durable)"
        ]
    )

    col_a, col_b = st.columns(2)
    with col_a:
        nom_entite = st.text_input(
            "Nom du produit, service ou entreprise :",
            placeholder="Ex : Le Panier Frais / Cabinet Orbinov"
        )
        cible = st.text_input(
            "Cible précise :",
            placeholder="Ex : Professionnels débordés / Familles urbaines"
        )
    with col_b:
        point_contact = st.text_input(
            "Point de contact à maximiser :",
            placeholder="Ex : Écrire 'DISPO' sur WhatsApp au +237... / Cliquer sur Messenger"
        )
        duree = st.select_slider(
            "Format sonore cible :",
            options=["20 sec (Court / Reels)", "30 sec (Standard Pub)", "45 sec (Argumenté)", "60 sec (Complet / Histoire)"],
            value="30 sec (Standard Pub)"
        )

    offre_details = st.text_area(
        "Ce que vous proposez et le problème concret résolu :",
        height=100,
        placeholder="Ex : Préparation et livraison de repas sains prêts en 5 min. Fait gagner 2h de cuisine chaque soir sans compromis sur le goût..."
    )

    preuves_confiance = st.text_area(
        "Preuves de réalité & Éléments de réassurance (Lieu, méthode, garanties) :",
        height=85,
        placeholder="Ex : Boutique physique visitable à Yaoundé, paiement à la réception du colis, vidéo de préparation en direct, plus de 300 clients réguliers..."
    )

    conformite_fb = st.checkbox(
        "🛡️ Calibrer selon les normes publicitaires Meta / Facebook Ads (Non accusateur, crédible, sans fausses promesses)",
        value=True
    )

    if st.button("🧠 Générer les 2 Approches Publicitaires Stratégiques", type="primary"):
        if not gemini_key.strip():
            st.error("Veuillez renseigner votre clé API Google Gemini dans le volet latéral gauche.")
        elif not nom_entite.strip() or not offre_details.strip():
            st.warning("Veuillez remplir au minimum le nom de l'entité et les détails de l'offre.")
        else:
            est_institutionnel = "Institutionnelle" in type_pub
            
            cadre_meta = (
                "RÈGLES STRICTES DE CONFORMITÉ META / FACEBOOK ADS (ZONE OPTIMALE) :\n"
                "- Ne jamais employer d'attaques personnelles directes sur un état négatif (Bannir : 'Vous êtes fauché', 'Vous êtes malade/en surpoids', 'Vous galérez').\n"
                "- Recommence par des situations de vie partagées, des constats observés ou le désir de simplification.\n"
                "- Bannir toute promesse financière/médicale irréaliste ('100% garanti sans effort', 'Devenez riche en 48h').\n"
                "- Conserver un ton commercial percutant, énergique et authentique sans affadir les vrais bénéfices."
                if conformite_fb else
                "Style libre, direct et axé sur la persuasion commerciale."
            )

            cadre_positionnement = (
                "NATURE : PUBLICITÉ INSTITUTIONNELLE / AUTORITÉ DE MARQUE.\n"
                "Objectif : Asseoir la légitimité, la structure, la vision et le sérieux organisationnel. Pas de promo agressive, mais un sentiment de partenariat solide et fiable."
                if est_institutionnel else
                "NATURE : PUBLICITÉ PRODUIT / SERVICE (RÉPONSE DIRECTE).\n"
                "Objectif : Capter l'attention dès les 3 premières secondes, prouver la valeur concrète, éliminer la peur de l'arnaque et déclencher une prise de contact fluide et immédiate."
            )

            prompt_stratege = f"""
Tu es un Directeur de Création Publicitaire Senior et Copywriter d'élite francophone, expert en psychologie de vente orale et en conformité Meta Ads.

BRIEF DE CAMPAGNE :
{cadre_positionnement}
Nom : {nom_entite}
Offre & Bénéfices : {offre_details}
Cible : {cible if cible else "Audience qualifiée pertinente"}
Preuves de réalité / Confiance : {preuves_confiance if preuves_confiance else "Non précisées (mettre en avant la transparence, la proximité et le sérieux)"}
Point de contact principal : {point_contact if point_contact else "Message privé / WhatsApp"}
Durée estimée : {duree}

{cadre_meta}

DIRECTIVES DE RÉDACTION STRICTES (ANTI-CLICHÉS IA & VOIX ORALE NATURELLE) :
1. INTERDICTION ABSOLUE des clichés robotiques d'IA : "Dans un monde où...", "Ne cherchez plus !", "Découvrez la révolution...", "Faites passer votre X au niveau supérieur", "N'attendez plus !", "Plongez dans l'univers de...", "Que vous soyez X ou Y...".
2. ÉCRITURE STRICTEMENT PARLÉE : Rédige pour l'oreille d'un être humain. Phrases au rythme vivant, courtes respirations avec une ponctuation orale précise (virgules, points). Un ton direct, chaleureux et percutant, adapté à la culture francophone réelle.
3. PREUVES DE RÉALITÉ : Intègre naturellement les éléments concrets (lieu, paiement sécurisé/à la livraison, réactivité) pour briser la méfiance.
4. TRANSITION VERS LE CONTACT : La fin du script doit rendre le passage à l'action naturel, simple et sans friction.
5. BALISES D'INTONATION FISH AUDIO : Insère au maximum une balise en anglais entre crochets par phrase choisie STRICTEMENT parmi : [curious], [confident], [excited], [calm], [happy], [delighted], [satisfied]. Place la balise en début de phrase ou juste avant l'intonation clé. Le texte doit être prêt à être lu sans aucune note de mise en scène.

Génère DEUX approches stratégiques avec des angles d'attaque psychologiques nettement distincts.

RÉPONDS STRICTEMENT AU FORMAT JSON VALIDE SUIVANT :
{{
  "diagnostic": "2 phrases d'analyse sur le verrou psychologique principal et l'axe de confiance.",
  "approche_a": {{
    "titre": "Nom percutant de l'Approche A (ex : L'Angle de la Preuve Concrète & Transparence)",
    "psychologie": "Pourquoi cet angle convertit cette cible précise (2 phrases).",
    "confiance_et_meta": "Comment cet angle prouve la réalité et respecte les règles publicitaires (1-2 phrases).",
    "script": "Script complet 100% oral avec balises [tag] intégrées..."
  }},
  "approche_b": {{
    "titre": "Nom percutant de l'Approche B (ex : L'Angle de la Transformation du Quotidien)",
    "psychologie": "Pourquoi ce second angle différent est tout aussi puissant (2 phrases).",
    "confiance_et_meta": "Comment cet angle prouve la réalité et respecte les règles publicitaires (1-2 phrases).",
    "script": "Script complet 100% oral avec balises [tag] intégrées..."
  }}
}}
"""
            with st.spinner("🧠 Analyse stratégique et rédaction des 2 scripts par l'IA..."):
                try:
                    reponse_brute = appeler_gemini(prompt_stratege, gemini_key.strip(), force_json=True)
                    st.session_state.propositions_pub = parser_json_gemini(reponse_brute)
                except Exception as e:
                    st.error(f"Erreur lors de la génération du brief : {e}")

    # Affichage des 2 approches
    if st.session_state.propositions_pub:
        props = st.session_state.propositions_pub
        st.info(f"💡 **Diagnostic Stratégique :** {props.get('diagnostic', '')}")
        
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            app_a = props.get("approche_a", {})
            with st.container(border=True):
                st.markdown(f"### 🅰️ {app_a.get('titre', 'Approche A')}")
                st.markdown(f"**Psychologie :** {app_a.get('psychologie', '')}")
                st.markdown(f"**Confiance & Meta :** {app_a.get('confiance_et_meta', '')}")
                st.text_area("Script A :", value=app_a.get("script", ""), height=180, disabled=True, key="view_a")
                if st.button("✅ Retenir l'Approche A", use_container_width=True, key="btn_app_a"):
                    st.session_state.script_pub = app_a.get("script", "")
                    st.session_state.audio_pub_bytes = None
                    st.rerun()

        with col_p2:
            app_b = props.get("approche_b", {})
            with st.container(border=True):
                st.markdown(f"### 🅱️ {app_b.get('titre', 'Approche B')}")
                st.markdown(f"**Psychologie :** {app_b.get('psychologie', '')}")
                st.markdown(f"**Confiance & Meta :** {app_b.get('confiance_et_meta', '')}")
                st.text_area("Script B :", value=app_b.get("script", ""), height=180, disabled=True, key="view_b")
                if st.button("✅ Retenir l'Approche B", use_container_width=True, key="btn_app_b"):
                    st.session_state.script_pub = app_b.get("script", "")
                    st.session_state.audio_pub_bytes = None
                    st.rerun()

    st.divider()
    st.subheader("2. Studio d'Enregistrement Voix Off")
    
    script_a_enregistrer = st.text_area(
        "Script prêt pour la voix off (modifiable librement) :",
        value=st.session_state.script_pub,
        height=180,
        placeholder="Sélectionnez une approche ci-dessus ou écrivez votre texte directement...",
        key="zone_script_pub"
    )
    # Synchronisation de l'état
    st.session_state.script_pub = script_a_enregistrer

    vitesse_pub = st.slider("Cadence / Vitesse vocale :", 0.80, 1.30, 1.02, 0.02, key="slider_vit_pub")

    if st.button("🎙️ Générer l'Audio Haute Qualité (Fish Audio)", type="primary", key="btn_audio_pub"):
        cle_fish_clean = fish_key.strip()
        id_voix_clean = recuperer_id_voix()

        if not script_a_enregistrer.strip():
            st.warning("Veuillez d'abord rédiger ou choisir un script.")
        elif not cle_fish_clean or not id_voix_clean:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans la barre latérale.")
        else:
            with st.spinner("🎙️ Enregistrement du spot en studio Fish Audio..."):
                try:
                    audio_res = generer_audio_fish(
                        texte=script_a_enregistrer,
                        ref_id=id_voix_clean,
                        speed=vitesse_pub,
                        api_key=cle_fish_clean
                    )
                    st.session_state.audio_pub_bytes = audio_res
                    st.success("🎉 Voix off publicitaire générée avec succès !")
                except Exception as e:
                    st.error(f"Erreur de synthèse vocale : {e}")

    if st.session_state.audio_pub_bytes:
        st.audio(st.session_state.audio_pub_bytes, format="audio/mp3")
        st.download_button(
            label="⬇️ Télécharger le spot publicitaire (MP3)",
            data=st.session_state.audio_pub_bytes,
            file_name="spot_publicitaire_pro.mp3",
            mime="audio/mp3"
        )

# ==========================================================
# ONGLET 2 : AMÉLIORATION & LECTURE DE TEXTE EXISTANT
# ==========================================================
with onglet_texte:
    st.subheader("Transformation et Mise en Voix de Vos Textes")
    
    style_lecture = st.radio(
        "Intention et tonalité :",
        [
            "🔥 Publicité percutante (Dynamique, persuasif, vendeur)",
            "📘 Narration & Explication (Posé, clair, pédagogique, rassurant)",
            "🎯 Mode Direct (Lire mot à mot sans modification par Gemini)"
        ]
    )

    garder_structure = st.checkbox(
        "Conserver l'intégralité exacte des mots (corrige uniquement la ponctuation et ajoute les balises vocales)",
        value=False
    )

    vitesse_suggeree = 1.06 if "Publicité" in style_lecture else (0.96 if "Narration" in style_lecture else 1.0)
    vitesse_custom = st.slider("Vitesse de lecture :", 0.75, 1.35, vitesse_suggeree, 0.02, key="slider_vit_txt")

    texte_brut_input = st.text_area(
        "Collez votre texte à sonoriser :",
        height=180,
        placeholder="Collez ici votre script, annonce ou explication..."
    )

    if st.button("🚀 Mettre en scène & Générer la Voix Off", type="primary", key="btn_generer_texte"):
        cle_gemini_clean = gemini_key.strip()
        cle_fish_clean = fish_key.strip()
        id_voix_clean = recuperer_id_voix()

        if not texte_brut_input.strip():
            st.warning("Veuillez saisir un texte.")
        elif not cle_fish_clean or not id_voix_clean:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans la barre latérale.")
        else:
            texte_final_a_lire = texte_brut_input.strip()

            if "Mode Direct" not in style_lecture:
                if not cle_gemini_clean:
                    st.error("Renseignez votre clé API Gemini pour l'optimisation ou activez le 'Mode Direct'.")
                    st.stop()

                consigne_style = (
                    "un style PUBLICITAIRE percutant, entraînant et captivant avec les balises [excited], [confident], [happy] ou [delighted]."
                    if "Publicité" in style_lecture else
                    "un style NARRATIF / PÉDAGOGIQUE clair, posé et rassurant avec les balises [calm], [confident] ou [satisfied]."
                )

                consigne_fidelite = (
                    "CONSERVE ABSOLUMENT LES MOTS D'ORIGINE : corrige uniquement les fautes évidentes, calibre la ponctuation orale et insère les balises."
                    if garder_structure else
                    "Optimise la fluidité orale, élimine toute lourdeur ou cliché artificiel et rends le texte percutant à l'écoute."
                )

                prompt_mise_en_scene = f"""
Tu es un Directeur Artistique spécialisé en enregistrement voix off.
Adapte ce texte pour une lecture orale parfaite dans {consigne_style}
{consigne_fidelite}

RÈGLES IMPORTANTES :
- BANNIS les clichés IA ('Dans un monde...', 'Ne cherchez plus').
- Insère au maximum une balise Fish Audio en anglais par phrase parmi ([curious], [confident], [excited], [calm], [happy], [delighted], [satisfied]).
- Renvoie UNIQUEMENT le texte final prêt à être lu, sans commentaire ni titre.

TEXTE :
{texte_brut_input}
"""
                with st.spinner("✨ Direction artistique et mise en rythme par Gemini..."):
                    try:
                        texte_final_a_lire = appeler_gemini(prompt_mise_en_scene, cle_gemini_clean)
                        with st.expander("👁️ Voir le script optimisé pour la voix", expanded=True):
                            st.write(texte_final_a_lire)
                    except Exception as e:
                        st.error(f"Erreur d'optimisation Gemini : {e}")
                        st.stop()

            with st.spinner("🎙️ Synthèse vocale Fish Audio en cours..."):
                try:
                    audio_txt = generer_audio_fish(
                        texte=texte_final_a_lire,
                        ref_id=id_voix_clean,
                        speed=vitesse_custom,
                        api_key=cle_fish_clean
                    )
                    st.session_state.audio_txt_bytes = audio_txt
                    st.success("🎉 Voix off générée avec succès !")
                except Exception as e:
                    st.error(f"Erreur Fish Audio : {e}")

    if st.session_state.audio_txt_bytes:
        st.audio(st.session_state.audio_txt_bytes, format="audio/mp3")
        st.download_button(
            label="⬇️ Télécharger l'enregistrement (MP3)",
            data=st.session_state.audio_txt_bytes,
            file_name="enregistrement_voix_off.mp3",
            mime="audio/mp3"
        )
