import json
import time
import streamlit as st
import requests

st.set_page_config(page_title="Studio Pub Stratégique & Voix Off IA", page_icon="🎙️", layout="centered")

st.title("🎙️ Studio Pub Stratégique & Voix Off IA")
st.write("Créez des publicités conformes Meta/Facebook, bâties sur la psychologie et la confiance.")

if "voix_trouvees" not in st.session_state:
    st.session_state.voix_trouvees = []
if "propositions_pub" not in st.session_state:
    st.session_state.propositions_pub = None
if "script_pub" not in st.session_state:
    st.session_state.script_pub = ""


def charger_voix_fish(api_key, mode="self", recherche=""):
    url = "https://api.fish.audio/model"
    headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}

    if mode == "self":
        params = {"self": "true", "page_size": 25}
    elif mode == "fr_pro":
        params = {"language": "fr", "sort_by": "task_count", "page_size": 30}
    else:
        params = {"title": recherche.strip(), "sort_by": "score", "page_size": 25}

    resp = requests.get(url, headers=headers, params=params, timeout=20)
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


def appeler_gemini(prompt, api_key, force_json=False):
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
                "temperature": 0.7
            }

        resp = requests.post(url, headers=headers, json=payload, timeout=50)
        if resp.ok:
            return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        derniere_erreur = f"{modele} -> Code {resp.status_code} : {resp.text}"
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep(1)
            continue
        break

    raise Exception(derniere_erreur)


def parser_json_gemini(texte):
    propre = texte.strip()
    if propre.startswith("```"):
        lignes = propre.splitlines()
        if lignes[0].startswith("```"):
            lignes = lignes[1:]
        if lignes and lignes[-1].startswith("```"):
            lignes = lignes[:-1]
        propre = "\n".join(lignes).strip()
    return json.loads(propre)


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


# --- Barre latérale : Clés + Casting de voix ---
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
                st.warning("Collez votre clé Fish Audio.")
            else:
                try:
                    st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="self")
                except Exception as e:
                    st.error(f"Erreur : {e}")
    with col2:
        if st.button("🇫🇷 Voix FR Pro", use_container_width=True):
            if not fish_key.strip():
                st.warning("Collez votre clé Fish Audio.")
            else:
                try:
                    st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="fr_pro")
                except Exception as e:
                    st.error(f"Erreur : {e}")

    nom_recherche = st.text_input("Chercher une voix (ex: french, narration, pub) :")
    if st.button("🔎 Rechercher dans la bibliothèque", use_container_width=True):
        if not fish_key.strip() or not nom_recherche.strip():
            st.warning("Renseignez la clé Fish Audio et un mot-clé.")
        else:
            try:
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
    st.caption("Modèles gratuits : Gemini Flash + Fish Audio s3-pro-free.")


def recuperer_id_voix():
    raw = voice_id_manuel.strip() if voice_id_manuel.strip() else voice_id_choisi
    return raw.strip().rstrip("/").split("/")[-1].split("?")[0]


# --- Onglets principaux ---
onglet_pub, onglet_texte = st.tabs([
    "🧠 Stratégie Pub (2 Approches Pro)",
    "🎙️ Lire / Améliorer mon texte"
])

# ==========================================================
# ONGLET 1 : STRATÈGE MARKETING + CONFORMITÉ FACEBOOK + 2 APPROCHES
# ==========================================================
with onglet_pub:
    st.subheader("1. Définissez votre objectif et votre réalité")

    type_pub = st.radio(
        "Type de campagne :",
        [
            "📦 Publicité Produit / Service (Objectif : déclencher des ventes et contacts immédiats)",
            "🏢 Publicité Institutionnelle / Entreprise (Objectif : bâtir la confiance, l'image et la crédibilité)"
        ]
    )

    col_a, col_b = st.columns(2)
    with col_a:
        nom_entite = st.text_input(
            "Nom du produit, service ou entreprise :",
            placeholder="Ex : Le Panier de PiJé / Société XYZ"
        )
        cible = st.text_input(
            "Qui voulez-vous toucher (Cible) ?",
            placeholder="Ex : Familles actives à Yaoundé / Directeurs d'entreprises"
        )
    with col_b:
        point_contact = st.text_input(
            "Point de contact à maximiser :",
            placeholder="Ex : Écrire 'NDOLÈ' sur WhatsApp / Envoyer un message / Visiter le local à Bastos"
        )
        duree = st.select_slider(
            "Durée visée :",
            options=["20 sec (Court/Reels)", "30 sec (Standard Pub)", "45 sec (Persuasif)", "60 sec (Institutionnel/Complet)"],
            value="30 sec (Standard Pub)"
        )

    offre_details = st.text_area(
        "Ce que vous proposez et ses vrais bénéfices :",
        height=95,
        placeholder="Ex : Ndolè déjà trié, lavé, prêt à cuire (frais, congelé ou sec). Fait gagner 2h de préparation en cuisine..."
    )

    preuves_confiance = st.text_area(
        "Preuves de réalité & Confiance (pour prouver que c'est sérieux et réel) :",
        height=85,
        placeholder="Ex : Préparation visible en vidéo, paiement à la livraison à Yaoundé, boutique physique visitable, clients réguliers, entreprise déclarée depuis 5 ans..."
    )

    conformite_fb = st.checkbox(
        "🛡️ Respecter strictement les règles Facebook / Meta Ads (pas d'accusation personnelle, pas de fausses promesses)",
        value=True
    )

    if st.button("🧠 Analyser & Proposer les 2 meilleures approches", type="primary"):
        if not gemini_key.strip():
            st.error("Renseignez votre clé API Google Gemini dans le menu à gauche.")
        elif not nom_entite.strip() or not offre_details.strip():
            st.warning("Indiquez au moins le nom et ce que vous proposez.")
        else:
            est_institutionnel = "Institutionnelle" in type_pub
            regle_meta = (
                "CONTRAINTES FACEBOOK / META ADS OBLIGATOIRES :\n"
                "- N'utilise JAMAIS de formulation accusatrice visant les attributs personnels du spectateur (ex: ne dis pas 'Vous avez des difficultés financières', 'Vous êtes fatigué/malade/en surpoids', 'Vous galérez'). Parle plutôt d'expériences générales, de situations positives ou de ceux qui recherchent une solution.\n"
                "- Aucune promesse miracle, garantie absolue irréaliste ('100% garanti sans effort') ni fausse urgence trompeuse.\n"
                "- Ton authentique, respectueux et centré sur la valeur réelle."
                if conformite_fb else
                "Style libre mais réaliste et crédible."
            )

            consigne_type = (
                "C'est une PUBLICITÉ INSTITUTIONNELLE (Présentation d'entreprise / marque). "
                "L'objectif n'est pas de crier une promo agressive, mais d'installer l'autorité, les valeurs, la fiabilité, "
                "le sérieux organisationnel et l'envie d'entrer en relation durable."
                if est_institutionnel else
                "C'est une PUBLICITÉ PRODUIT / SERVICE (Réponse directe). "
                "L'objectif est de capter l'attention en 3 secondes, montrer le bénéfice concret, briser le doute 'est-ce réel ?', "
                "et rendre le passage au point de contact irrésistible et sans friction."
            )

            prompt_stratege = f"""
Tu es un stratège en psychologie publicitaire, copywriter senior et expert des règles Meta/Facebook Ads.

Analyse ce brief :
- Nature : {consigne_type}
- Nom : {nom_entite}
- Offre & Bénéfices : {offre_details}
- Cible : {cible if cible else "Grand public pertinent"}
- Preuves de réalité / Confiance fournies : {preuves_confiance if preuves_confiance else "Non précisées (recommande d'en ajouter ou reste très factuel et transparent)"}
- Point de contact à maximiser : {point_contact if point_contact else "Message privé / WhatsApp"}
- Durée cible par script : {duree}

{regle_meta}

Mission :
1. Choisis les DEUX approches psychologiques et publicitaires les PLUS appropriées pour ce cas précis (elles doivent être vraiment différentes l'une de l'autre dans leur angle d'attaque).
2. Intègre subtilement les preuves de réalité pour rassurer le client ("c'est réel, c'est sérieux").
3. Optimise la fin de chaque script pour maximiser le point de contact avec une micro-action facile et rassurante.
4. Dans chaque "script", insère des balises d'intonation Fish Audio en anglais entre crochets ([curious], [confident], [excited], [calm], [happy], [delighted], [satisfied], maximum 1 balise par phrase) pour maintenir l'attention à l'oral. Le champ "script" doit contenir UNIQUEMENT le texte prêt à être lu par la voix off.

Réponds STRICTEMENT en JSON valide selon cette structure exacte :
{{
  "diagnostic": "2 phrases max sur le défi psychologique de ce produit/entreprise et comment inspirer confiance.",
  "approche_a": {{
    "titre": "Nom court de l'Approche A (ex: L'Angle Preuve & Transparence)",
    "psychologie": "Pourquoi cet angle fonctionne psychologiquement sur cette cible (2 phrases).",
    "confiance_et_meta": "Comment elle prouve que c'est réel et respecte Facebook Ads (1-2 phrases).",
    "script": "Le script complet prêt à être lu avec balises [entre crochets]..."
  }},
  "approche_b": {{
    "titre": "Nom court de l'Approche B (ex: L'Angle Problème Vécu / Gain de Vie)",
    "psychologie": "Pourquoi ce second angle différent est aussi très fort (2 phrases).",
    "confiance_et_meta": "Comment elle prouve que c'est réel et respecte Facebook Ads (1-2 phrases).",
    "script": "Le second script complet prêt à être lu avec balises [entre crochets]..."
  }}
}}
"""
            with st.spinner("🧠 Le stratège IA analyse la psychologie, la confiance et les règles Facebook..."):
                try:
                    brut = appeler_gemini(prompt_stratege, gemini_key.strip(), force_json=True)
                    st.session_state.propositions_pub = parser_json_gemini(brut)
                except Exception as e:
                    st.error(f"Erreur d'analyse Gemini : {e}")

    # Affichage des 2 propositions si générées
    if st.session_state.propositions_pub:
        props = st.session_state.propositions_pub
        st.info(f"💡 **Diagnostic du Stratège :** {props.get('diagnostic', '')}")

        col_p1, col_p2 = st.columns(2)

        with col_p1:
            app_a = props["approche_a"]
            with st.container(border=True):
                st.markdown(f"### 🅰️ {app_a['titre']}")
                st.markdown(f"**Psychologie :** {app_a['psychologie']}")
                st.markdown(f"**Confiance & Meta Ads :** {app_a['confiance_et_meta']}")
                st.text_area("Aperçu Script A :", value=app_a["script"], height=190, disabled=True, key="apercu_a")
                if st.button("✅ Choisir l'Approche A pour la voix", use_container_width=True):
                    st.session_state.script_pub = app_a["script"]
                    st.rerun()

        with col_p2:
            app_b = props["approche_b"]
            with st.container(border=True):
                st.markdown(f"### 🅱️ {app_b['titre']}")
                st.markdown(f"**Psychologie :** {app_b['psychologie']}")
                st.markdown(f"**Confiance & Meta Ads :** {app_b['confiance_et_meta']}")
                st.text_area("Aperçu Script B :", value=app_b["script"], height=190, disabled=True, key="apercu_b")
                if st.button("✅ Choisir l'Approche B pour la voix", use_container_width=True):
                    st.session_state.script_pub = app_b["script"]
                    st.rerun()

    st.divider()
    st.subheader("2. Studio d'enregistrement (Script choisi)")
    script_pub_final = st.text_area(
        "Relisez ou personnalisez votre script avant de lancer la voix off :",
        key="script_pub",
        height=190,
        placeholder="Cliquez sur '✅ Choisir l'Approche A' ou 'B' ci-dessus pour charger le texte ici..."
    )

    vitesse_pub = st.slider("Vitesse de lecture", 0.8, 1.35, 1.04, 0.02, key="vitesse_pub")

    if st.button("🎙️ 3. Enregistrer la voix off (Fish Audio)", type="primary"):
        clean_fish = fish_key.strip()
        clean_voice = recuperer_id_voix()
        if not script_pub_final.strip():
            st.warning("Choisissez d'abord l'Approche A ou B ci-dessus.")
        elif not clean_fish or not clean_voice:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans le menu à gauche.")
        else:
            with st.spinner("🎙️ Enregistrement en studio avec Fish Audio..."):
                try:
                    audio_bytes = generer_audio_fish(script_pub_final.strip(), clean_voice, vitesse_pub, clean_fish)
                    st.success("🎉 Publicité audio générée avec succès !")
                    st.audio(audio_bytes, format="audio/mp3")
                    st.download_button(
                        label="⬇️ Télécharger la pub (MP3)",
                        data=audio_bytes,
                        file_name="publicite_pro.mp3",
                        mime="audio/mp3"
                    )
                except Exception as e:
                    st.error(f"Erreur Fish Audio (réessayez si besoin) : {e}")


# ==========================================================
# ONGLET 2 : LECTURE / AMÉLIORATION DE TEXTE EXISTANT
# ==========================================================
with onglet_texte:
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
    vitesse_txt = st.slider("Vitesse de la voix", 0.7, 1.4, vitesse_defaut, 0.02, key="vitesse_txt")

    texte_brut = st.text_area(
        "Votre texte :",
        height=170,
        placeholder="Collez ici votre texte publicitaire ou explicatif..."
    )

    if st.button("🚀 Générer la voix off", type="primary", key="btn_texte"):
        clean_gemini = gemini_key.strip()
        clean_fish = fish_key.strip()
        clean_voice = recuperer_id_voix()

        if not texte_brut.strip():
            st.warning("Veuillez saisir un texte.")
        elif not clean_fish or not clean_voice:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans le menu à gauche.")
        else:
            script_final = texte_brut.strip()

            if "Direct" not in ambiance:
                if not clean_gemini:
                    st.error("Renseignez votre clé API Gemini (ou choisissez le mode Direct).")
                    st.stop()
                style_txt = (
                    "un style PUBLICITAIRE dynamique, enthousiaste, convaincant et rythmé avec les balises [excited], [confident], [happy] ou [delighted]."
                    if "Publicité" in ambiance else
                    "un style EXPLICATION DE MÉTHODE posé, rassurant et pédagogique avec les balises [calm], [confident] ou [satisfied]."
                )
                mots_txt = (
                    "NE CHANGE PAS les mots : corrige seulement les fautes évidentes et ajoute ponctuation et balises."
                    if garder_mots else
                    "Corrige l'orthographe et rends les phrases très naturelles, fluides et percutantes à l'oral."
                )
                prompt_txt = (
                    f"Tu es directeur artistique voix off francophone. Prépare ce texte dans {style_txt}\n"
                    f"{mots_txt}\nRenvoie UNIQUEMENT le script prêt à être lu (balises en anglais entre crochets, max 1 par phrase).\n\n"
                    f"Texte :\n{texte_brut}"
                )
                with st.spinner("✨ Mise en scène du texte avec Gemini..."):
                    try:
                        script_final = appeler_gemini(prompt_txt, clean_gemini)
                        with st.expander("Voir le script mis en scène"):
                            st.write(script_final)
                    except Exception as e:
                        st.error(f"Erreur Gemini : {e}")
                        st.stop()

            with st.spinner("🎙️ Génération de votre voix off avec Fish Audio..."):
                try:
                    audio_bytes = generer_audio_fish(script_final, clean_voice, vitesse_txt, clean_fish)
                    st.success("🎉 Audio généré avec succès !")
                    st.audio(audio_bytes, format="audio/mp3")
                    st.download_button(
                        label="⬇️ Télécharger le MP3",
                        data=audio_bytes,
                        file_name="ma_voix_off.mp3",
                        mime="audio/mp3"
                    )
                except Exception as e:
                    st.error(f"Erreur Fish Audio (réessayez si besoin) : {e}")
