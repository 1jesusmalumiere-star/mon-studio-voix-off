import json
import re
import time
import unicodedata
import streamlit as st
import requests

# ==========================================================
# CONFIGURATION DE LA PAGE & CONSTANTES
# ==========================================================
st.set_page_config(
    page_title="Studio Pub Stratégique & Voix Off IA",
    page_icon="🎙️",
    layout="centered",
)

MODELES_GEMINI_GRATUITS = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-4-hydrogen",
]

FISH_TTS_URL = "https://api.fish.audio/v1/tts"
FISH_MODEL_URL = "https://api.fish.audio/model"
FISH_FREE_MODEL = "s3-pro-free"

BALISES_FISH_AUTORISEES = {
    "curious",
    "confident",
    "excited",
    "calm",
    "happy",
    "delighted",
    "satisfied",
}

CALIBRAGE_DUREES = {
    "20 sec (Court/Reels)": "45 à 55 mots maximum (hors balises)",
    "30 sec (Standard Pub)": "70 à 85 mots maximum (hors balises)",
    "45 sec (Persuasif)": "105 à 125 mots maximum (hors balises)",
    "60 sec (Institutionnel/Complet)": "140 à 165 mots maximum (hors balises)",
}

SECTEURS_ACTIVITE = [
    "Multi-secteur / Libre (adapter au brief)",
    "Agroalimentaire, Restauration & Produits locaux",
    "Mode, Prêt-à-porter, Accessoires & Luxe",
    "Beauté, Cosmétiques & Soins (vigilance Meta renforcée)",
    "BTP, Services techniques, Maintenance & Artisanat",
    "Santé, Bien-être & Paramédical (vigilance Meta renforcée)",
    "Immobilier, Architecture & Habitat",
    "Formation, Éducation & Coaching",
    "Commerce, Distribution & E-commerce",
    "Tech, Digital, Agence & Services B2B",
    "Finance, Assurance & Conseil (vigilance Meta renforcée)",
]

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
# INITIALISATION SÉCURISÉE DU SESSION STATE
# ==========================================================
def init_session_state():
    defaults = {
        "voix_trouvees": [],
        "propositions_pub": None,
        "script_pub": "",
        "gen_counter": 0,
        "audio_pub_bytes": None,
        "audio_pub_filename": "publicite_pro.mp3",
        "audio_pub_script_clean": "",
        "audio_txt_bytes": None,
        "audio_txt_filename": "ma_voix_off.mp3",
        "script_txt_mis_en_scene": "",
        "derniere_ambiance": "🔥 Publicité dynamique (vendeur, énergique)",
        "vitesse_txt": 1.08,
    }
    for cle, valeur in defaults.items():
        if cle not in st.session_state:
            st.session_state[cle] = valeur


init_session_state()


# ==========================================================
# UTILITAIRES DE NETTOYAGE, PARSING & MÉTRIQUES ORALES
# ==========================================================
def slugifier_nom_fichier(texte, defaut="publicite_pro"):
    if not texte or not texte.strip():
        return defaut
    normalise = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", normalise).strip("_").lower()
    return slug[:40] if slug else defaut


def nettoyer_script_audio(texte):
    """Nettoie un script pour Fish Audio S3 Pro : supprime émojis, Markdown et balises non reconnues."""
    if not texte:
        return ""

    propre = str(texte).replace("\r\n", "\n").replace("\r", "\n")

    # 1. Supprimer les blocs de code éventuels et le Markdown décoratif
    propre = re.sub(r"```[a-zA-Z]*\n?", "", propre).replace("```", "")
    propre = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", propre)
    propre = re.sub(r"(?m)^\s*[-*•▪►]\s+", "", propre)
    propre = re.sub(r"\*\*(.*?)\*\*", r"\1", propre)
    propre = re.sub(r"__(.*?)__", r"\1", propre)
    propre = re.sub(r"`([^`]*)`", r"\1", propre)
    propre = propre.replace("*", "")

    # 2. Supprimer les émojis et pictographes perturbant la synthèse vocale
    propre = EMOJI_PATTERN.sub("", propre)

    # 3. Filtrer strictement les balises entre crochets sur la liste blanche S3 Pro
    def _filtrer_balise(match):
        contenu = match.group(1).strip().lower()
        if contenu in BALISES_FISH_AUTORISEES:
            return f"[{contenu}]"
        return ""

    propre = re.sub(r"\[([^\[\]]+)\]", _filtrer_balise, propre)

    # 4. Nettoyer les espaces superflus tout en gardant les respirations naturelles
    lignes = [re.sub(r"[ \t]+", " ", ligne).strip() for ligne in propre.split("\n")]
    propre = "\n".join(ligne for ligne in lignes if ligne)
    propre = re.sub(r"\s+([,.;!?])", r"\1", propre)
    propre = re.sub(r"(\[[a-z]+\])([^\s])", r"\1 \2", propre)

    return propre.strip()


def estimer_metriques_orales(texte, vitesse=1.0):
    """Retourne (nombre_de_mots, duree_estimee_en_secondes) hors balises entre crochets."""
    sans_balises = re.sub(r"\[[^\[\]]+\]", " ", texte or "")
    mots = re.findall(r"\b\w+(?:['’-]\w+)*\b", sans_balises, flags=re.UNICODE)
    nb_mots = len(mots)
    # Cadence orale française publicitaire moyenne : ~2.55 mots/seconde à vitesse 1.0
    vitesse_sure = max(0.7, float(vitesse))
    duree_sec = round(nb_mots / (2.55 * vitesse_sure)) if nb_mots else 0
    return nb_mots, duree_sec


def _extraire_bloc_json(texte):
    propre = (texte or "").strip()
    if "```" in propre:
        match_fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", propre, flags=re.IGNORECASE)
        if match_fence:
            propre = match_fence.group(1).strip()

    debut = propre.find("{")
    fin = propre.rfind("}")
    if debut != -1 and fin != -1 and fin > debut:
        return propre[debut : fin + 1].strip()
    return propre


def _echapper_sauts_ligne_json(chaine_json):
    """Échappe les retours à la ligne bruts situés à l'intérieur des chaînes JSON."""
    resultat = []
    dans_chaine = False
    echappe = False
    for ch in chaine_json:
        if echappe:
            resultat.append(ch)
            echappe = False
            continue
        if ch == "\\":
            resultat.append(ch)
            echappe = True
            continue
        if ch == '"':
            dans_chaine = not dans_chaine
            resultat.append(ch)
            continue
        if dans_chaine and ch == "\n":
            resultat.append("\\n")
        elif dans_chaine and ch == "\r":
            continue
        elif dans_chaine and ch == "\t":
            resultat.append(" ")
        else:
            resultat.append(ch)
    return "".join(resultat)


def parser_json_gemini(texte):
    """Parse et valide la réponse JSON de Gemini même en cas de texte parasite ou de guillemets capricieux."""
    candidat = _extraire_bloc_json(texte)
    if not candidat:
        raise ValueError("Réponse Gemini vide ou sans objet JSON exploitable.")

    donnees = None
    erreurs = []

    essais = [
        candidat,
        re.sub(r",\s*([}\]])", r"\1", candidat),
        re.sub(r",\s*([}\]])", r"\1", _echapper_sauts_ligne_json(candidat)),
    ]

    for version in essais:
        try:
            donnees = json.loads(version, strict=False)
            break
        except json.JSONDecodeError as err:
            erreurs.append(str(err))

    if not isinstance(donnees, dict):
        raise ValueError(f"Impossible de lire le JSON renvoyé par Gemini ({erreurs[-1] if erreurs else 'format invalide'}).")

    def _valider_approche(cle, nom_defaut):
        bloc = donnees.get(cle)
        if not isinstance(bloc, dict):
            raise ValueError(f"Le champ '{cle}' est manquant ou invalide dans la réponse Gemini.")
        script_brut = str(bloc.get("script") or "").strip()
        if not script_brut:
            raise ValueError(f"Le script de '{cle}' est vide dans la réponse Gemini.")
        return {
            "titre": str(bloc.get("titre") or nom_defaut).strip(),
            "psychologie": str(bloc.get("psychologie") or "Angle psychologique adapté au brief.").strip(),
            "confiance_et_meta": str(bloc.get("confiance_et_meta") or "Approche factuelle et conforme Meta Ads.").strip(),
            "script": nettoyer_script_audio(script_brut),
        }

    return {
        "diagnostic": str(donnees.get("diagnostic") or "Analyse stratégique complétée.").strip(),
        "approche_a": _valider_approche("approche_a", "Approche A"),
        "approche_b": _valider_approche("approche_b", "Approche B"),
    }


# ==========================================================
# APPELS API ROBUSTES (RETRY + FALLBACK + ZÉRO ERREUR SILENCIEUSE)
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
            try:
                data = resp.json()
            except ValueError as exc:
                raise RuntimeError("Réponse Fish Audio non-JSON lors du chargement des voix.") from exc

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
                if isinstance(raw_tags, list):
                    tags = ", ".join(str(t) for t in raw_tags[:3] if t)
                else:
                    tags = ""
                resultats.append({"id": str(vid).strip(), "title": titre, "tags": tags})
            return resultats

        derniere_erreur = f"Code {resp.status_code} : {resp.text[:300]}"
        if resp.status_code in (408, 429, 500, 502, 503, 504) and tentative < 2:
            time.sleep(1.2)
            continue
        break

    raise RuntimeError(derniere_erreur)


def appeler_gemini(prompt, api_key, force_json=False):
    derniere_erreur = "Aucun modèle Gemini gratuit n'a répondu."

    for modele in MODELES_GEMINI_GRATUITS:
        url = f"[https://generativelanguage.googleapis.com/v1beta/models/](https://generativelanguage.googleapis.com/v1beta/models/){modele}:generateContent"
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.72},
        }
        if force_json:
            payload["generationConfig"]["responseMimeType"] = "application/json"

        for tentative in range(1, 3):
            try:
                resp = requests.post(url, headers=headers, json=payload, timeout=55)
            except requests.exceptions.RequestException as exc:
                derniere_erreur = f"{modele} -> Erreur réseau/timeout : {exc}"
                if tentative < 2:
                    time.sleep(1.2)
                    continue
                break

            if resp.status_code in (401, 403):
                raise RuntimeError("Clé API Google Gemini invalide ou non autorisée (401/403).")

            if resp.ok:
                try:
                    data = resp.json()
                except ValueError:
                    derniere_erreur = f"{modele} -> Réponse HTTP 200 non-JSON."
                    if tentative < 2:
                        time.sleep(1.0)
                        continue
                    break

                candidates = data.get("candidates") or []
                if candidates and isinstance(candidates[0], dict):
                    content = candidates[0].get("content") or {}
                    parts = content.get("parts") or []
                    textes = [str(p.get("text", "")) for p in parts if isinstance(p, dict) and p.get("text")]
                    sortie = "".join(textes).strip()
                    if sortie:
                        return sortie

                raison_blocage = (data.get("promptFeedback") or {}).get("blockReason")
                derniere_erreur = f"{modele} -> Réponse vide" + (f" (blocage : {raison_blocage})" if raison_blocage else ".")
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
            if resp.status_code == 404:
                # Modèle temporairement indisponible : passer directement au modèle suivant
                break
            # Erreur client 400 : inutile de réessayer le même modèle, on tente le suivant
            break

    raise RuntimeError(derniere_erreur)


def generer_audio_fish(texte, ref_id, speed, api_key, max_essais=3):
    texte_propre = nettoyer_script_audio(texte)
    if not texte_propre:
        raise RuntimeError("Le script audio est vide après nettoyage des caractères spéciaux.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "model": FISH_FREE_MODEL,
    }
    payload = {
        "text": texte_propre,
        "reference_id": ref_id,
        "format": "mp3",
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
            derniere_erreur = f"Timeout ou erreur réseau Fish Audio (essai {essai}/{max_essais}) : {exc}"
            if essai < max_essais:
                time.sleep(delais[min(essai - 1, len(delais) - 1)])
                continue
            raise RuntimeError(derniere_erreur) from exc

        if resp.status_code in (401, 403):
            raise RuntimeError("Clé API Fish Audio invalide ou expirée (401/403).")

        if resp.ok:
            content_type = (resp.headers.get("Content-Type") or "").lower()
            if "application/json" in content_type or len(resp.content) < 200:
                derniere_erreur = f"Fish Audio a renvoyé un contenu audio invalide ou vide (essai {essai}/{max_essais})."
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
# CONSTRUCTION DES PROMPTS HAUTE CONVERSION & CONFORMITÉ META
# ==========================================================
def construire_prompt_stratege(
    est_institutionnel,
    secteur,
    nom_entite,
    offre_details,
    cible,
    preuves_confiance,
    point_contact,
    duree,
    conformite_fb,
):
    cible_mots = CALIBRAGE_DUREES.get(duree, "70 à 85 mots maximum (hors balises)")

    if conformite_fb:
        bloc_meta = (
            "CALIBRATION FACEBOOK / META ADS — ZONE IDÉALE (PERCUTANT MAIS SÛR) :\n"
            "- NE CENSURE PAS et N'ÉDULCORE PAS l'impact commercial : garde un marketing direct franc, vivant et désirable "
            "(nomme les vraies frustrations du quotidien, la valeur concrète, les preuves tangibles et un appel à l'action clair).\n"
            "- ÉVITE UNIQUEMENT les vrais déclencheurs de rejet/ban Meta :\n"
            "  1. Zéro attaque d'attribut personnel ciblant directement le spectateur (interdit : « Vous êtes gros / fauché / malade / endetté / en échec »). "
            "Remplace par la situation vécue, le contexte quotidien ou l'aspiration (ex : « Quand les journées défilent sans une minute à perdre… », « Pour ceux qui exigent du solide… »).\n"
            "  2. Zéro promesse miracle médicale ou financière irréaliste (interdit : « guérison assurée », « richesse garantie à 100 % sans effort »). "
            "Parle de bénéfices observables, d'accompagnement sérieux et de qualité vérifiable.\n"
            "  3. Zéro fausse urgence mensongère : n'invente jamais une pénurie ou un compte à rebours absent du brief."
        )
    else:
        bloc_meta = "Style commercial libre, direct, crédible et sans promesses absurdes."

    if est_institutionnel:
        bloc_type = (
            "TYPE : PUBLICITÉ INSTITUTIONNELLE / ENTREPRISE.\n"
            "Objectif : installer l'autorité, la maîtrise métier, le sérieux organisationnel et une confiance durable. "
            "Évite le ton criard ou promo discount. Montre la rigueur, la vision, la preuve terrain et donne envie d'entamer une relation professionnelle sérieuse."
        )
    else:
        bloc_type = (
            "TYPE : PUBLICITÉ PRODUIT / SERVICE (RÉPONSE DIRECTE).\n"
            "Objectif : capter l'attention dans les 3 premières secondes, faire ressentir le bénéfice concret dans la vie réelle, "
            "lever le doute « est-ce sérieux ou une arnaque ? », et rendre le passage au point de contact naturel et immédiat."
        )

    bloc_preuves = (
        preuves_confiance.strip()
        if preuves_confiance.strip()
        else "Aucune preuve spécifique fournie. N'INVENTE aucune fausse adresse, aucun faux nombre d'années d'existence ni fausse garantie : reste 100 % factuel et transparent, et signale dans 'confiance_et_meta' quelle preuve terrain le client devrait ajouter."
    )

    return f"""
Tu es un Directeur de Création Publicitaire francophone senior (copywriting oral haute conversion, zéro cliché IA) et un Spécialiste Meta / Facebook Ads.

BRIEF CLIENT :
- {bloc_type}
- Secteur d'activité : {secteur}
- Nom (produit, service ou entreprise) : {nom_entite}
- Offre & vrais bénéfices : {offre_details}
- Cible : {cible if cible.strip() else "Public francophone pertinent pour cette offre"}
- Preuves de réalité & de confiance : {bloc_preuves}
- Point de contact à maximiser : {point_contact if point_contact.strip() else "Message privé / WhatsApp"}
- Durée visée par script : {duree} -> IMPÉRATIF : {cible_mots}.

{bloc_meta}

EXIGENCES STRICTES D'ÉCRITURE ORALE (100 % HUMAIN, ZÉRO CLICHÉ IA) :
1. Écris pour l'OREILLE, jamais pour un article de blog : alterne phrases courtes qui claquent et phrases naturelles fluides, utilise une vraie ponctuation de respiration (virgules, points, points de suspension légers), des mots concrets et sensoriels, dans un français vivant, chaleureux et crédible (pas de téléshopping américain traduit).
2. INTERDICTION ABSOLUE des clichés IA vus partout : n'écris JAMAIS « Dans un monde où… », « Ne cherchez plus », « Découvrez la révolution », « Faites passer votre … au niveau supérieur », « N'attendez plus », « Plongez dans… », « Imaginez un instant… », « Et ce n'est pas tout ! », ni de structures scolaires trop symétriques.
3. ARCHITECTURE « RELANCE COGNITIVE PROGRESSIVE » :
   - Accroche immédiate (3 premières secondes) qui ancre une scène réelle du quotidien ou une vérité métier.
   - Micro-relance rythmique au milieu du script pour maintenir l'attention jusqu'au bout.
   - Intégration organique des preuves de réalité (lieu physique, transparence de fabrication/prestation, paiement sécurisé ou à la livraison, suivi réel) pour tuer la peur de l'arnaque.
   - Pont psychologique vers le point de contact : dis clairement l'action simple à faire (mot-clé WhatsApp, appel, message, visite) ET ce qui se passe juste après pour rassurer et déclencher le message.
4. BALISES FISH AUDIO S3 PRO :
   - Utilise UNIQUEMENT ces balises en anglais entre crochets : [curious], [confident], [excited], [calm], [happy], [delighted], [satisfied].
   - Place au maximum 1 balise par phrase, toujours en début de phrase ou juste avant un changement d'intonation (jamais au milieu d'un groupe nominal).
   - N'ajoute AUCUN émoji, AUCUN Markdown, AUCUNE didascalie entre parenthèses, AUCUNE autre balise inventée dans le champ "script".

MISSION :
Propose DEUX approches réellement différentes dans leur angle psychologique (pas deux variantes du même texte), chacune adaptée au secteur "{secteur}".

Réponds STRICTEMENT en JSON valide (aucun texte avant ou après) selon cette structure exacte :
{{
  "diagnostic": "2 phrases max : le vrai frein psychologique dans ce secteur et le levier de confiance prioritaire.",
  "approche_a": {{
    "titre": "Nom court et parlant de l'Approche A",
    "psychologie": "Pourquoi cet angle déclenche l'attention et la décision sur cette cible (2 phrases max).",
    "confiance_et_meta": "Comment cet angle prouve la réalité de l'offre tout en restant dans la zone idéale Meta Ads (1-2 phrases).",
    "script": "Script complet prêt à être lu à voix haute, calibré en durée, avec balises Fish Audio uniquement."
  }},
  "approche_b": {{
    "titre": "Nom court et parlant de l'Approche B (angle nettement différent)",
    "psychologie": "Pourquoi ce second angle est tout aussi performant sur cette cible (2 phrases max).",
    "confiance_et_meta": "Comment cet angle prouve la réalité de l'offre tout en restant dans la zone idéale Meta Ads (1-2 phrases).",
    "script": "Second script complet prêt à être lu à voix haute, calibré en durée, avec balises Fish Audio uniquement."
  }}
}}
"""


def construire_prompt_mise_en_scene(texte_brut, ambiance, garder_mots):
    if "Publicité" in ambiance:
        style_txt = (
            "un style PUBLICITAIRE oral dynamique, incarné, chaleureux et convaincant "
            "(balises autorisées : [curious], [confident], [excited], [happy], [delighted])."
        )
    else:
        style_txt = (
            "un style PÉDAGOGIQUE / EXPLICATIF posé, clair, fluide et rassurant "
            "(balises autorisées : [calm], [confident], [curious], [satisfied])."
        )

    if garder_mots:
        regle_mots = (
            "CONSERVE EXACTEMENT les mots de l'auteur : corrige uniquement les fautes évidentes "
            "d'orthographe/ponctuation et place les balises d'intonation aux bons endroits."
        )
    else:
        regle_mots = (
            "Corrige les fautes et fluidifie le rythme pour que ça sonne 100 % humain à l'oral "
            "(phrases respirables, vocabulaire naturel, zéro cliché IA comme 'Ne cherchez plus' ou 'Dans un monde où', "
            "sans trahir le sens ni inventer de promesses)."
        )

    return (
        f"Tu es directeur artistique voix off francophone.\n"
        f"Prépare ce texte dans {style_txt}\n"
        f"{regle_mots}\n"
        "RÈGLES STRICTES :\n"
        "- Renvoie UNIQUEMENT le script final prêt à être lu (aucune introduction, aucun commentaire).\n"
        "- Utilise uniquement les balises anglaises reconnues entre crochets : [curious], [confident], [excited], [calm], [happy], [delighted], [satisfied].\n"
        "- Maximum 1 balise par phrase, placée en début de phrase ou avant une bascule de ton.\n"
        "- Aucun émoji, aucun Markdown, aucune didascalie entre parenthèses.\n\n"
        f"Texte source :\n{texte_brut}"
    )


# ==========================================================
# EN-TÊTE & BARRE LATÉRALE (CLÉS + CASTING DE VOIX)
# ==========================================================
st.title("🎙️ Studio Pub Stratégique & Voix Off IA")
st.write("Concevez des scripts publicitaires multi-secteurs calibrés Meta Ads et enregistrez des voix off naturelles.")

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
                with st.spinner("Chargement de vos voix..."):
                    try:
                        st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="self")
                        if not st.session_state.voix_trouvees:
                            st.info("Aucune voix personnelle trouvée sur ce compte.")
                    except Exception as e:
                        st.error(f"Erreur : {e}")

    with col2:
        if st.button("🇫🇷 Voix FR Pro", use_container_width=True):
            if not fish_key.strip():
                st.warning("Collez votre clé Fish Audio.")
            else:
                with st.spinner("Chargement des voix FR..."):
                    try:
                        st.session_state.voix_trouvees = charger_voix_fish(fish_key.strip(), mode="fr_pro")
                        if not st.session_state.voix_trouvees:
                            st.info("Aucune voix FR trouvée.")
                    except Exception as e:
                        st.error(f"Erreur : {e}")

    nom_recherche = st.text_input("Chercher une voix (ex: french, narration, pub) :")
    if st.button("🔎 Rechercher dans la bibliothèque", use_container_width=True):
        if not fish_key.strip() or not nom_recherche.strip():
            st.warning("Renseignez la clé Fish Audio et un mot-clé.")
        else:
            with st.spinner("Recherche en cours..."):
                try:
                    st.session_state.voix_trouvees = charger_voix_fish(
                        fish_key.strip(), mode="search", recherche=nom_recherche
                    )
                    if not st.session_state.voix_trouvees:
                        st.info("Aucune voix trouvée pour ce mot-clé.")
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
        st.info("Cliquez sur '👤 Mes voix' ou '🇫🇷 Voix FR Pro' pour charger des voix.")

    voice_id_manuel = st.text_input("Ou collez un ID / lien de voix manuellement :")
    st.caption("Modèles gratuits : Gemini Flash + Fish Audio s3-pro-free.")


def recuperer_id_voix():
    raw = voice_id_manuel.strip() if voice_id_manuel.strip() else voice_id_choisi
    if not raw:
        return ""
    propre = raw.strip().split("?")[0].split("#")[0].rstrip("/")
    return propre.split("/")[-1].strip()


# ==========================================================
# ONGLETS PRINCIPAUX
# ==========================================================
onglet_pub, onglet_texte = st.tabs([
    "🧠 Stratégie Pub (2 Approches Pro)",
    "🎙️ Lire / Améliorer mon texte",
])


# ==========================================================
# ONGLET 1 : STRATÈGE MARKETING MULTI-SECTEURS + META ADS + STUDIO
# ==========================================================
with onglet_pub:
    st.subheader("1. Définissez votre objectif, secteur et réalité")

    type_pub = st.radio(
        "Type de campagne :",
        [
            "📦 Publicité Produit / Service (Objectif : déclencher des ventes et contacts immédiats)",
            "🏢 Publicité Institutionnelle / Entreprise (Objectif : bâtir l'autorité, l'image et la crédibilité)",
        ],
    )

    secteur = st.selectbox("Secteur d'activité :", SECTEURS_ACTIVITE)

    col_a, col_b = st.columns(2)
    with col_a:
        nom_entite = st.text_input(
            "Nom du produit, service ou entreprise :",
            placeholder="Ex : ORBINOV / Atelier BTP / Marque Cosmétique / Boutique...",
        )
        cible = st.text_input(
            "Qui voulez-vous toucher (Cible) ?",
            placeholder="Ex : Gérants de PME, familles actives, jeunes professionnels...",
        )

    with col_b:
        point_contact = st.text_input(
            "Point de contact à maximiser :",
            placeholder="Ex : Envoyer 'INFO' sur WhatsApp / Appeler / Visiter l'agence...",
        )
        duree = st.select_slider(
            "Durée visée :",
            options=list(CALIBRAGE_DUREES.keys()),
            value="30 sec (Standard Pub)",
        )

    offre_details = st.text_area(
        "Ce que vous proposez et ses vrais bénéfices :",
        height=95,
        placeholder="Décrivez concrètement le produit ou service, ce qu'il résout et le bénéfice réel pour le client...",
    )

    preuves_confiance = st.text_area(
        "Preuves de réalité & Confiance (anti-arnaque) :",
        height=85,
        placeholder="Ex : Local physique visitable, paiement à la livraison ou sécurisé, réalisation visible en vidéo, garantie claire, clients réguliers...",
    )

    conformite_fb = st.checkbox(
        "🛡️ Calibrage Zone Idéale Facebook / Meta Ads (percutant et vendeur, sans franchir les lignes rouges)",
        value=True,
    )

    if st.button("🧠 Analyser & Proposer les 2 meilleures approches", type="primary"):
        if not gemini_key.strip():
            st.error("Renseignez votre clé API Google Gemini dans le menu à gauche.")
        elif not nom_entite.strip() or not offre_details.strip():
            st.warning("Indiquez au moins le nom et ce que vous proposez.")
        else:
            est_institutionnel = "Institutionnelle" in type_pub
            prompt_stratege = construire_prompt_stratege(
                est_institutionnel=est_institutionnel,
                secteur=secteur,
                nom_entite=nom_entite.strip(),
                offre_details=offre_details.strip(),
                cible=cible.strip(),
                preuves_confiance=preuves_confiance.strip(),
                point_contact=point_contact.strip(),
                duree=duree,
                conformite_fb=conformite_fb,
            )

            with st.spinner("🧠 Le Directeur de Création analyse la psychologie, les preuves et les règles Meta..."):
                try:
                    brut = appeler_gemini(prompt_stratege, gemini_key.strip(), force_json=True)
                    st.session_state.propositions_pub = parser_json_gemini(brut)
                    st.session_state.gen_counter += 1
                except Exception as e:
                    st.error(f"Erreur d'analyse Gemini : {e}")

    # Affichage des 2 propositions générées
    if st.session_state.propositions_pub:
        props = st.session_state.propositions_pub
        st.info(f"💡 **Diagnostic du Stratège :** {props.get('diagnostic', '')}")

        gen_id = st.session_state.gen_counter
        col_p1, col_p2 = st.columns(2)

        with col_p1:
            app_a = props["approche_a"]
            mots_a, sec_a = estimer_metriques_orales(app_a["script"])
            with st.container(border=True):
                st.markdown(f"### 🅰️ {app_a['titre']}")
                st.markdown(f"**Psychologie :** {app_a['psychologie']}")
                st.markdown(f"**Confiance & Meta Ads :** {app_a['confiance_et_meta']}")
                st.caption(f"⏱️ ~{mots_a} mots (environ {sec_a} s à vitesse normale)")
                st.text_area(
                    "Aperçu Script A :",
                    value=app_a["script"],
                    height=190,
                    disabled=True,
                    key=f"apercu_a_{gen_id}",
                )
                if st.button("✅ Choisir l'Approche A pour la voix", use_container_width=True, key=f"btn_a_{gen_id}"):
                    st.session_state.script_pub = app_a["script"]
                    st.session_state.audio_pub_bytes = None
                    st.rerun()

        with col_p2:
            app_b = props["approche_b"]
            mots_b, sec_b = estimer_metriques_orales(app_b["script"])
            with st.container(border=True):
                st.markdown(f"### 🅱️ {app_b['titre']}")
                st.markdown(f"**Psychologie :** {app_b['psychologie']}")
                st.markdown(f"**Confiance & Meta Ads :** {app_b['confiance_et_meta']}")
                st.caption(f"⏱️ ~{mots_b} mots (environ {sec_b} s à vitesse normale)")
                st.text_area(
                    "Aperçu Script B :",
                    value=app_b["script"],
                    height=190,
                    disabled=True,
                    key=f"apercu_b_{gen_id}",
                )
                if st.button("✅ Choisir l'Approche B pour la voix", use_container_width=True, key=f"btn_b_{gen_id}"):
                    st.session_state.script_pub = app_b["script"]
                    st.session_state.audio_pub_bytes = None
                    st.rerun()

    st.divider()
    st.subheader("2. Studio d'enregistrement (Script choisi)")

    script_pub_final = st.text_area(
        "Relisez ou personnalisez votre script avant de lancer la voix off :",
        key="script_pub",
        height=190,
        placeholder="Cliquez sur '✅ Choisir l'Approche A' ou 'B' ci-dessus pour charger le texte ici...",
    )

    vitesse_pub = st.slider("Vitesse de lecture", 0.8, 1.35, 1.04, 0.02, key="vitesse_pub")

    if script_pub_final.strip():
        nb_mots_pub, duree_est_pub = estimer_metriques_orales(script_pub_final, vitesse_pub)
        st.caption(f"📊 {nb_mots_pub} mots parlés • Durée estimée à x{vitesse_pub:.2f} : ~{duree_est_pub} s")

    if st.button("🎙️ 3. Enregistrer la voix off (Fish Audio)", type="primary"):
        clean_fish = fish_key.strip()
        clean_voice = recuperer_id_voix()

        if not script_pub_final.strip():
            st.warning("Choisissez d'abord l'Approche A ou B ci-dessus (ou collez un script).")
        elif not clean_fish or not clean_voice:
            st.error("Renseignez votre clé Fish Audio et sélectionnez une voix dans le menu à gauche.")
        else:
            with st.spinner("🎙️ Enregistrement en studio avec Fish Audio (avec réessai auto si besoin)..."):
                try:
                    audio_bytes, script_envoye = generer_audio_fish(
                        script_pub_final, clean_voice, vitesse_pub, clean_fish
                    )
                    st.session_state.audio_pub_bytes = audio_bytes
                    st.session_state.audio_pub_script_clean = script_envoye
                    st.session_state.audio_pub_filename = f"pub_{slugifier_nom_fichier(nom_entite)}.mp3"
                except Exception as e:
                    st.error(f"Erreur Fish Audio : {e}")

    if st.session_state.audio_pub_bytes:
        st.success("🎉 Publicité audio prête !")
        st.audio(st.session_state.audio_pub_bytes, format="audio/mp3")
        st.download_button(
            label="⬇️ Télécharger la pub (MP3)",
            data=st.session_state.audio_pub_bytes,
            file_name=st.session_state.audio_pub_filename,
            mime="audio/mp3",
            key="dl_pub_mp3",
        )
        with st.expander("Voir le script exact envoyé à la synthèse vocale"):
            st.write(st.session_state.audio_pub_script_clean)


# ==========================================================
# ONGLET 2 : LECTURE / AMÉLIORATION DE TEXTE EXISTANT
# ==========================================================
with onglet_texte:
    ambiance = st.radio(
        "Choisissez l'ambiance souhaitée :",
        [
            "🔥 Publicité dynamique (vendeur, énergique)",
            "📘 Explication de méthode (calme, clair, pédagogique)",
            "🎯 Direct (lire mon texte tel quel sans Gemini)",
        ],
    )

    # Met à jour la vitesse par défaut uniquement quand l'utilisateur change d'ambiance
    if ambiance != st.session_state.derniere_ambiance:
        st.session_state.derniere_ambiance = ambiance
        st.session_state.vitesse_txt = (
            1.08 if "Publicité" in ambiance else (0.95 if "Explication" in ambiance else 1.0)
        )

    garder_mots = st.checkbox(
        "Conserver exactement mes mots (décochez pour laisser Gemini corriger les fautes et fluidifier l'oral)",
        value=False,
    )

    vitesse_txt = st.slider("Vitesse de la voix", 0.7, 1.4, step=0.02, key="vitesse_txt")

    texte_brut = st.text_area(
        "Votre texte :",
        height=170,
        placeholder="Collez ici votre texte publicitaire ou explicatif...",
    )

    if texte_brut.strip():
        nb_mots_txt, duree_est_txt = estimer_metriques_orales(texte_brut, vitesse_txt)
        st.caption(f"📊 {nb_mots_txt} mots parlés • Durée estimée à x{vitesse_txt:.2f} : ~{duree_est_txt} s")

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
            erreur_gemini = False

            if "Direct" not in ambiance:
                if not clean_gemini:
                    st.error("Renseignez votre clé API Gemini (ou choisissez le mode Direct).")
                    erreur_gemini = True
                else:
                    prompt_txt = construire_prompt_mise_en_scene(texte_brut.strip(), ambiance, garder_mots)
                    with st.spinner("✨ Mise en scène orale du texte avec Gemini..."):
                        try:
                            script_final = nettoyer_script_audio(appeler_gemini(prompt_txt, clean_gemini))
                            st.session_state.script_txt_mis_en_scene = script_final
                        except Exception as e:
                            st.error(f"Erreur Gemini : {e}")
                            erreur_gemini = True
            else:
                st.session_state.script_txt_mis_en_scene = nettoyer_script_audio(script_final)

            if not erreur_gemini:
                with st.spinner("🎙️ Génération de votre voix off avec Fish Audio (avec réessai auto si besoin)..."):
                    try:
                        audio_bytes, script_envoye = generer_audio_fish(
                            script_final, clean_voice, vitesse_txt, clean_fish
                        )
                        st.session_state.audio_txt_bytes = audio_bytes
                        st.session_state.script_txt_mis_en_scene = script_envoye
                        st.session_state.audio_txt_filename = "ma_voix_off.mp3"
                    except Exception as e:
                        st.error(f"Erreur Fish Audio : {e}")

    if st.session_state.audio_txt_bytes:
        st.success("🎉 Audio prêt !")
        st.audio(st.session_state.audio_txt_bytes, format="audio/mp3")
        st.download_button(
            label="⬇️ Télécharger le MP3",
            data=st.session_state.audio_txt_bytes,
            file_name=st.session_state.audio_txt_filename,
            mime="audio/mp3",
            key="dl_txt_mp3",
        )
        if st.session_state.script_txt_mis_en_scene:
            with st.expander("Voir le script exact envoyé à la synthèse vocale"):
                st.write(st.session_state.script_txt_mis_en_scene)
