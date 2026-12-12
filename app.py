import time
import streamlit as st
import requests

st.set_page_config(page_title="Studio Voix Off IA", page_icon="🎙️", layout="centered")

st.title("🎙️ Mon Studio Voix Off IA")
st.write("Générez des voix off publicitaires ou explicatives avec votre voix clonée.")

with st.sidebar:
    st.header("⚙️ Configuration")
    gemini_key = st.text_input("Clé API Google Gemini", type="password")
    fish_key = st.text_input("Clé API Fish Audio", type="password")
    voice_id = st.text_input("ID de votre voix (reference_id)")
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
    placeholder="Ex : Découvrez notre nouvelle formation pour maîtriser le montage vidéo en 7 jours..."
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
    clean_voice = voice_id.strip().rstrip("/").split("/")[-1].split("?")[0]

    if not texte_brut.strip():
        st.warning("Veuillez saisir un texte.")
    elif not clean_fish or not clean_voice:
        st.error("Veuillez renseigner votre clé API Fish Audio et votre ID de voix dans le menu à gauche.")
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
