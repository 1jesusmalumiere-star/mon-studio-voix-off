import time
import streamlit as st
import requests

st.set_page_config(page_title="Studio Voix Off IA", page_icon="🎙️", layout="centered")

st.title("🎙️ Mon Studio Voix Off IA")
st.write("Générez des voix off publicitaires ou explicatives avec votre voix clonée.")

if "voix_trouvees" not in st.session_state:
    st.session_state.voix_trouvees = []


def charger_voix_fish(api_key, recherche_nom=""):
    url = "https://api.fish.audio/model"
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
    if recherche_nom.strip():
        params = {"title": recherche_nom.strip(), "page_size": 15}
    else:
        params = {"self": "true", "page_size": 20}

    resp = requests.get(url, headers=headers, params=params, timeout=20)
    if not resp.ok:
        raise Exception(f"Code {resp.status_code} : {resp.text}")
    items = resp.json().get("items", [])
    resultats = []
    for v in items:
        vid = v.get("_id") or v.get("id")
        titre = v.get("title", "Voix sans nom")
        if vid:
            resultats.append({"id": vid, "title": titre})
    return resultats


with st.sidebar:
    st.header("⚙️ Configuration")
    gemini_key = st.text_input("Clé API Google Gemini", type="password")
    fish_key = st.text_input("Clé API Fish Audio", type="password")

    st.divider()
    st.subheader("🗣️ Choisir votre voix")

    if st.button("🔍 Charger mes voix Fish Audio"):
        if not fish_key.strip():
            st.warning("Collez d'abord votre clé API Fish Audio ci-dessus.")
        else:
            try:
                voix = charger_voix_fish(fish_key.strip())
                st.session_state.voix_trouvees = voix
                if voix:
                    st.success(f"{len(voix)} voix trouvée(s) !")
                else:
                    st.info("Aucune voix trouvée sur ce compte. Essayez la recherche par nom ci-dessous.")
            except Exception as e:
                st.error(f"Erreur chargement voix : {e}")

    nom_recherche = st.text_input("Ou chercher votre voix publique par son nom :")
    if st.button("🔎 Chercher par nom"):
        if not fish_key.strip() or not nom_recherche.strip():
            st.warning("Renseignez la clé Fish Audio et le nom de la voix.")
        else:
            try:
                voix = charger_voix_fish(fish_key.strip(), nom_recherche)
                st.session_state.voix_trouvees = voix
                if voix:
                    st.success(f"{len(voix)} voix trouvée(s) !")
                else:
                    st.warning("Aucune voix publique trouvée avec ce nom.")
            except Exception as e:
                st.error(f"Erreur recherche : {e}")

    voice_id_choisi = ""
    if st.session_state.voix_trouvees:
        options = {f"{v['title']} ({v['id'][:8]}...)": v["id"] for v in st.session_state.voix_trouvees}
        choix_label = st.selectbox("Sélectionnez votre voix :", list(options.keys()))
        voice_id_choisi = options[choix_label]
        st.caption(f"ID utilisé : `{voice_id_choisi}`")

    voice_id_manuel = st.text_input("Ou collez un ID manuellement (optionnel) :")
    st.caption("Utilise Gemini (gratuit) et Fish Audio s3-pro-free (0 $).")

ambiance = st.radio(
    "Choisissez l'ambiance souhaitée :",
    [
        "🔥 Publicité dynamique (vendeur, énergique)",
        "📘 Explication de méthode (calme, clair, pédagogique)",
        "🎯 Direct (lire mon texte tel quel sans Gemini)"
    ]
)

garder_mots = st.checkbox(
    "Conserver exactement mes mots (décochez pour laisser Gemini corriger les fautes et améliorer le style)",
    value=False
)

vitesse_defaut = 1.08 if "Publicité" in ambiance else (0.95 if "Explication" in ambiance else 1.0)
vitesse = st.slider("Vitesse de la voix", min_value=0.7, max_value=1.4, value=vitesse_defaut, step=0.02)

texte_brut = st.text_area(
    "Votre texte :",
    height=180,
    placeholder="Ex : Bonjour et bienvenue au Panier de PiJé ! Nous vendons du ndolè propre..."
)


def preparer_script_avec_gemini(texte, style, strict, api_key):
    if "Publicité" in style:
        consigne_style = (
            "un style PUBLICITAIRE dynamique, enthousiaste, convaincant et rythmé. "
            "Utilise au début des phrases clés des balises Fish Audio entre crochets comme "
            "[excited], [confident], [happy] ou [delighted]."
        )
    else:
        consigne_style = (
            "un style EXPLICATION DE MÉTHODE, posé, rassurant, structuré et pédagogique. "
            "Utilise des pauses naturelles (virgules, points) et des balises Fish Audio entre crochets "
            "comme [calm], [confident] ou [satisfied]."
        )

    consigne_mots = (
        "NE CHANGE PAS les mots de l'utilisateur : corrige uniquement l'orthographe évidente et ajoute la ponctuation et les balises [entre crochets]."
        if strict else
        "Corrige les fautes d'orthographe et reformule légèrement pour que le texte sonne très fluide, naturel et percutant à l'oral."
    )

    prompt = (
        f"Tu es un directeur artistique de voix off francophone.\n"
        f"Prépare le texte suivant pour une synthèse vocale dans {consigne_style}\n"
        f"{consigne_mots}\n"
        f"Règles strictes : renvoie UNIQUEMENT le script prêt à être lu (aucun commentaire avant ou après), "
        f"garde les balises en anglais entre crochets (ex: [excited]), et n'en mets pas plus d'une par phrase.\n\n"
        f"Texte :\n{texte}"
    )

    modeles_gratuits = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-4-hydrogen"]
    derniere_erreur = ""

    for modele in modeles_gratuits:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent"
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
        payload = {"contents": [{"parts": [{"text": prompt}]}]}

        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        if resp.ok:
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        derniere_erreur = f"{modele} -> Code {resp.status_code} : {resp.text}"
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep(1)
            continue
        break

    raise Exception(derniere_erreur)


def generer_audio_fish(texte, ref_id, speed, api_key):
    url = "https://api.fish.audio/v1/tts"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": "s3-pro-free"
    }
    payload = {
        "text": texte,
        "reference_id": ref_id,
        "format": "mp3"
    }
    if round(float(speed), 2) != 1.0:
        payload["prosody"] = {"speed": round(float(speed), 2), "volume": 0}

    resp = requests.post(url, headers=headers, json=payload, timeout=90)
    if not resp.ok:
        raise Exception(f"Code {resp.status_code} — Détail : {resp.text}")
    return resp.content


if st.button("🚀 Générer la voix off", type="primary"):
    clean_gemini = gemini_key.strip()
    clean_fish = fish_key.strip()
    raw_voice = voice_id_manuel.strip() if voice_id_manuel.strip() else voice_id_choisi
    clean_voice = raw_voice.strip().rstrip("/").split("/")[-1].split("?")[0]

    if not texte_brut.strip():
        st.warning("Veuillez saisir un texte.")
    elif not clean_fish:
        st.error("Veuillez renseigner votre clé API Fish Audio dans le menu à gauche.")
    elif not clean_voice:
        st.error("Cliquez sur '🔍 Charger mes voix Fish Audio' à gauche pour sélectionner votre voix.")
    else:
        script_final = texte_brut.strip()

        if "Direct" not in ambiance:
            if not clean_gemini:
                st.error("Veuillez renseigner votre clé API Gemini (ou choisissez le mode Direct).")
                st.stop()
            with st.spinner("✨ Mise en scène du texte avec Gemini..."):
                try:
                    script_final = preparer_script_avec_gemini(texte_brut, ambiance, garder_mots, clean_gemini)
                    with st.expander("Voir le script mis en scène (avec balises d'intonation)"):
                        st.write(script_final)
                except Exception as e:
                    st.error(f"Erreur Gemini : {e}")
                    st.stop()

        with st.spinner("🎙️ Génération de votre voix off avec Fish Audio..."):
            try:
                audio_bytes = generer_audio_fish(script_final, clean_voice, vitesse, clean_fish)
                st.success("🎉 Audio généré avec succès !")
                st.audio(audio_bytes, format="audio/mp3")
                st.download_button(
                    label="⬇️ Télécharger le MP3",
                    data=audio_bytes,
                    file_name="ma_voix_off.mp3",
                    mime="audio/mp3"
                )
            except Exception as e:
                st.error(f"Erreur Fish Audio : {e}")
