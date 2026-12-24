import re
import unicodedata
from urllib.parse import quote

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="Gestion de Stock - QR", page_icon="📦", layout="centered")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SPREADSHEET_ID = "1yjYXiqY7uX1VpV4JVwTTKS3GIW5n1ktrReTxPWBi8WM"
SHEET_NAME = "Inventaire"  # nom exact de l'onglet
CSV_URL = (
    f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/gviz/tq"
    f"?tqx=out:csv&sheet={quote(SHEET_NAME)}"
)

ZONES_URL = (
    f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/gviz/tq"
    f"?tqx=out:csv&sheet={quote('Zones')}"
)  # onglet « Zones » : colonnes Zone | Photo | Description

COL_CODE = "Code ID"
COL_ARTICLE = "Article / Description"
COL_CAT = "Catégorie"
COL_SOUSCAT = "Sub-Catégorie"
COL_MODELE = "Modèle / Réf."
COL_QTE = "Qté en Stock"
COL_STATUT = "État / Statut"
COL_LOC = "Localization"  # rack / emplacement (cellules fusionnées dans le Sheets)

TOUTES = "Toutes les zones"


# ---------------------------------------------------------------------------
# Lecture du Google Sheets (CSV public)
# ---------------------------------------------------------------------------
def _en_entier(serie: pd.Series) -> pd.Series:
    propre = (
        serie.fillna("")
        .astype(str)
        .str.replace(r"[\s\u00a0]", "", regex=True)
        .str.replace(",", ".", regex=False)
    )
    return pd.to_numeric(propre, errors="coerce").fillna(0).astype(int)


def _norm(s) -> str:
    """Minuscules, sans accents, espaces normalisés : 'Qté  en Stock' -> 'qte en stock'."""
    s = unicodedata.normalize("NFKD", str(s).replace("\u00a0", " "))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip().lower()


_CANON = {
    _norm(c): c
    for c in (COL_CODE, COL_ARTICLE, COL_CAT, COL_SOUSCAT, COL_MODELE, COL_QTE, COL_STATUT)
}
_FALLBACKS = [
    (r"^q.*stock", COL_QTE),
    (r"^(etat|statut)", COL_STATUT),
    (r"^(modele|marque|ref)", COL_MODELE),
    (r"^article|^description|^designation", COL_ARTICLE),
    (r"^sub|^sous", COL_SOUSCAT),
    (r"^categorie", COL_CAT),
    (r"^localis", COL_LOC),
]


def _nom_canonique(c) -> str:
    n = _norm(c)
    if n in _CANON:
        return _CANON[n]
    for motif, canon in _FALLBACKS:
        if re.search(motif, n):
            return canon
    return str(c).strip()


@st.cache_data(ttl=20)
def charger_donnees() -> pd.DataFrame:
    raw = pd.read_csv(CSV_URL, header=None, dtype=str)

    header_idx = None
    for idx, row in raw.iterrows():
        if row.astype(str).map(_norm).eq(_norm(COL_CODE)).any():
            header_idx = idx
            break
    if header_idx is None:
        raise ValueError(
            f"Colonne '{COL_CODE}' introuvable dans l'onglet '{SHEET_NAME}'. "
            f"Première ligne lue : {[str(x) for x in raw.iloc[0].tolist()]}"
        )

    df = raw.iloc[header_idx + 1:].copy()
    noms = [_nom_canonique(c) for c in raw.iloc[header_idx]]

    # Google (gviz) efface le titre des colonnes numériques : « Qté en Stock »,
    # « Prix Unitaire » et « Valeur Totale » arrivent donc sans nom.
    # On les nomme d'après leur position, juste après « Modèle / Réf. ».
    if COL_QTE not in noms and COL_MODELE in noms:
        i = noms.index(COL_MODELE)
        for decalage, nom in enumerate((COL_QTE, "Prix Unitaire", "Valeur Totale"), start=1):
            if i + decalage < len(noms) and noms[i + decalage] == "nan":
                noms[i + decalage] = nom
            else:
                break

    # Colonne « Localization » : si son titre n'est pas lu, c'est la colonne juste avant « Code ID »
    if COL_LOC not in noms and COL_CODE in noms:
        i = noms.index(COL_CODE)
        if i > 0 and noms[i - 1] == "nan":
            noms[i - 1] = COL_LOC

    df.columns = noms
    df = df.loc[:, df.columns != "nan"]

    requises = [COL_CODE, COL_ARTICLE, COL_CAT, COL_SOUSCAT, COL_MODELE, COL_QTE, COL_STATUT]
    manquantes = [c for c in requises if c not in df.columns]
    if manquantes:
        raise ValueError(
            f"Colonnes introuvables : {manquantes}. "
            f"Colonnes lues dans le Sheets : {[str(c) for c in df.columns]}"
        )

    df = df.fillna("")

    # Cellules fusionnées : seule la 1re ligne d'un rack contient son nom -> on le propage
    # (avant de filtrer les lignes, pour ne pas perdre le rack des lignes suivantes)
    if COL_LOC in df.columns:
        df[COL_LOC] = df[COL_LOC].astype(str).str.strip().replace("", pd.NA).ffill().fillna("")

    # On garde les lignes qui ont un article (même sans Code ID) ;
    # on retire les lignes vides pré-numérotées (INV-457...) et la ligne de total.
    df = df[df[COL_ARTICLE].astype(str).str.strip() != ""]
    est_total = (
        df[COL_CODE].astype(str).str.contains("total", case=False)
        | df[COL_ARTICLE].astype(str).str.contains(r"^\s*total", case=False)
    )
    df = df[~est_total]
    df = df.reset_index(drop=True)

    df["_qte"] = _en_entier(df[COL_QTE])
    return df


# ---------------------------------------------------------------------------
# Écriture via Google Apps Script (voir Code.gs)
# ---------------------------------------------------------------------------
def ecriture_possible() -> bool:
    try:
        return "APPS_SCRIPT_URL" in st.secrets and "APPS_SCRIPT_SECRET" in st.secrets
    except Exception:
        return False


def envoyer(payload: dict) -> dict:
    payload = {**payload, "secret": st.secrets["APPS_SCRIPT_SECRET"]}
    r = requests.post(st.secrets["APPS_SCRIPT_URL"], json=payload, timeout=40)
    r.raise_for_status()
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(
            "Réponse inattendue d'Apps Script. Vérifiez le déploiement "
            "(Exécuter en tant que : moi / Accès : tout le monde)."
        )
    if not data.get("ok"):
        raise RuntimeError(data.get("erreur", "Erreur inconnue"))
    return data


def valider(payload: dict, message) -> None:
    """Envoie le mouvement, puis recharge la page avec un message de confirmation."""
    if not ecriture_possible():
        st.error(
            "Écriture non configurée : ajoutez APPS_SCRIPT_URL et APPS_SCRIPT_SECRET "
            "dans les Secrets de l'application."
        )
        return
    try:
        with st.spinner("Enregistrement…"):
            rep = envoyer(payload)
    except Exception as e:
        st.error(f"❌ Échec de l'enregistrement : {e}")
        return
    charger_donnees.clear()
    st.session_state["msg"] = message(rep)
    st.rerun()


# ---------------------------------------------------------------------------
# Utilitaires d'affichage
# ---------------------------------------------------------------------------
def _id_drive(lien: str):
    m = re.search(r"/d/([A-Za-z0-9_-]{10,})", lien) or re.search(r"[?&]id=([A-Za-z0-9_-]{10,})", lien)
    return m.group(1) if m else None


def url_image(lien) -> str:
    """Transforme un lien de partage Google Drive en lien d'image affichable."""
    lien = str(lien).strip()
    if not lien:
        return ""
    if "drive.google.com" in lien or "docs.google.com" in lien:
        i = _id_drive(lien)
        if i:
            return f"https://drive.google.com/thumbnail?id={i}&sz=w1200"
    return lien


@st.cache_data(ttl=300, show_spinner=False)
def _lire_zones() -> dict:
    """Lit l'onglet « Zones » (Zone | Photo | Description).
    En cas d'erreur, l'exception remonte : Streamlit ne met pas les erreurs en cache."""
    raw = pd.read_csv(ZONES_URL, header=None, dtype=str).fillna("")

    # Ligne d'en-tête = celle qui contient « Zone » (Google peut la renvoyer comme simple ligne)
    h = next((i for i, row in raw.iterrows() if any(_norm(c) == "zone" for c in row)), None)
    if h is None:
        raise ValueError(f"En-tête « Zone » introuvable dans l'onglet Zones. Colonnes lues : {raw.iloc[0].tolist()}")

    cols = {_norm(c): i for i, c in enumerate(raw.iloc[h])}
    if "photo" not in cols:
        raise ValueError(f"Colonne « Photo » introuvable dans l'onglet Zones. Colonnes lues : {raw.iloc[h].tolist()}")
    i_zone, i_photo = cols["zone"], cols["photo"]
    i_desc = next((cols[k] for k in ("description", "emplacement", "localisation") if k in cols), None)

    resultat = {}
    for _, r in raw.iloc[h + 1:].iterrows():
        nom = str(r.iloc[i_zone]).strip()
        if nom:
            resultat[_norm(nom)] = {  # clé normalisée : « Grand Armoire » = « Grand armoire »
                "nom": nom,
                "photo": str(r.iloc[i_photo]).strip(),
                "description": str(r.iloc[i_desc]).strip() if i_desc is not None else "",
            }
    return resultat


def charger_zones() -> dict:
    try:
        st.session_state.pop("err_zones", None)
        return _lire_zones()
    except Exception as e:
        st.session_state["err_zones"] = str(e)
        return {}


@st.cache_data(ttl=3600, show_spinner=False)
def _telecharger_image(lien: str) -> bytes:
    """Télécharge l'image côté serveur (plus fiable que de laisser le navigateur
    appeler Google Drive). Lève une exception avec le détail si tout échoue."""
    i = _id_drive(lien)
    candidats = (
        [
            f"https://drive.google.com/thumbnail?id={i}&sz=w1200",
            f"https://drive.google.com/uc?export=view&id={i}",
            f"https://lh3.googleusercontent.com/d/{i}=w1200",
        ]
        if i
        else [lien]
    )
    erreurs = []
    for u in candidats:
        try:
            r = requests.get(u, timeout=25, allow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
            if r.ok and r.headers.get("content-type", "").lower().startswith("image"):
                return r.content
            erreurs.append(f"HTTP {r.status_code} ({r.headers.get('content-type', '?')})")
        except Exception as e:
            erreurs.append(str(e)[:100])
    raise RuntimeError(" | ".join(erreurs))


def afficher_photo(lien: str) -> None:
    lien = str(lien).strip()
    if not lien:
        return
    try:
        st.image(_telecharger_image(lien), use_container_width=True)
    except Exception as e:
        st.warning(f"Photo impossible à charger : {e}")
        if lien.startswith("http"):
            st.markdown(f"[Ouvrir la photo dans Google Drive]({lien})")


def _cle_naturelle(s) -> list:
    """Tri naturel : Rack 2 avant Rack 10."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def filtrer(d: pd.DataFrame, texte: str) -> pd.DataFrame:
    if not texte:
        return d
    masque = (
        d[COL_ARTICLE].str.contains(texte, case=False, na=False, regex=False)
        | d[COL_CODE].str.contains(texte, case=False, na=False, regex=False)
        | d[COL_MODELE].str.contains(texte, case=False, na=False, regex=False)
    )
    return d[masque]


def libelle(r: pd.Series) -> str:
    modele = str(r[COL_MODELE]).strip()
    suffixe = f" [{modele}]" if modele not in ("", "-") else ""
    code = str(r[COL_CODE]).strip() or "sans code"
    return f"{code} - {str(r[COL_ARTICLE]).strip()}{suffixe} (stock : {r['_qte']})"


# ---------------------------------------------------------------------------
# Interface
# ---------------------------------------------------------------------------
st.title("📦 Gestion de Stock")
st.caption("Version 24/12 · racks + photos")

try:
    df = charger_donnees()
except Exception as e:
    st.error(f"❌ Erreur de connexion ou de chargement Google Sheets : {e}")
    st.caption(f"Source : {CSV_URL}")
    st.stop()

if "msg" in st.session_state:
    st.success(st.session_state.pop("msg"))

# Zone : préselectionnée par le QR Code (?zone=Rack 1).
# La zone est le rack (colonne « Localization ») s'il est renseigné, sinon la catégorie.
categories = sorted(c for c in df[COL_CAT].unique() if str(c).strip())
if COL_LOC in df.columns and df[COL_LOC].str.strip().ne("").any():
    COL_ZONE = COL_LOC
    libelle_zone = "📍 Zone / Rack :"
else:
    COL_ZONE = COL_CAT
    libelle_zone = "📍 Zone / Catégorie :"
zones = sorted((z for z in df[COL_ZONE].unique() if str(z).strip()), key=_cle_naturelle)
if COL_ZONE == COL_LOC:
    # racks décrits dans l'onglet « Zones » mais encore sans article (ex. Rack 4)
    deja = {_norm(z) for z in zones}
    zones += [infos["nom"] for cle, infos in charger_zones().items() if cle not in deja]
options_zone = [TOUTES] + zones
zone_url = st.query_params.get("zone", "")
index_defaut = options_zone.index(zone_url) if zone_url in options_zone else 0
zone = st.selectbox(libelle_zone, options_zone, index=index_defaut)

df_zone = df if zone == TOUTES else df[df[COL_ZONE] == zone]

# Photo / localisation de la zone (onglet « Zones » du Google Sheets)
infos_zone = charger_zones().get(_norm(zone))
if infos_zone and (infos_zone["photo"] or infos_zone["description"]):
    with st.expander(f"📍 Emplacement : {zone}", expanded=True):
        if infos_zone["description"]:
            st.write(infos_zone["description"])
        afficher_photo(infos_zone["photo"])
elif "err_zones" in st.session_state:
    st.caption(f"ℹ️ Onglet « Zones » illisible, pas de photo : {st.session_state['err_zones']}")

c1, c2, c3 = st.columns(3)
c1.metric("Articles", len(df_zone))
c2.metric("Quantité totale", int(df_zone["_qte"].sum()))
c3.metric("Stock bas", int(df_zone[COL_STATUT].str.contains("Bas", case=False, na=False).sum()))

operation = st.radio(
    "Opération :", ["SORTIE 🔴", "ENTRÉE 🟢", "Consulter 📋"], horizontal=True
)
operateur_defaut = st.session_state.get("operateur", "")

# ---------------------------------------------------------------------------
# SORTIE : équipement + quantité
# ---------------------------------------------------------------------------
if operation == "SORTIE 🔴":
    filtre = st.text_input("🔍 Rechercher (code, nom, modèle) :", key="f_sortie")
    df_sel = filtrer(df_zone, filtre)

    if df_sel.empty:
        st.warning("Aucun article ne correspond.")
    else:
        idx = st.selectbox(
            "Équipement :", list(df_sel.index), format_func=lambda i: libelle(df.loc[i])
        )
        ligne = df.loc[idx]
        stock = int(ligne["_qte"])
        st.info(f"**Stock actuel :** {stock} | **Statut :** {ligne[COL_STATUT]}")

        if stock <= 0:
            st.error("Stock épuisé : sortie impossible.")
        else:
            qte = st.number_input(
                "Quantité sortie :",
                min_value=1,
                max_value=stock,
                step=1,
                value=1,
                key=f"qte_sortie_{idx}_{stock}",
            )
            operateur = st.text_input("Votre nom (optionnel) :", value=operateur_defaut, key="op_sortie")

            if st.button("Valider la sortie", type="primary"):
                st.session_state["operateur"] = operateur
                nom = str(ligne[COL_ARTICLE]).strip()
                valider(
                    {
                        "action": "mouvement",
                        "code": ligne[COL_CODE],
                        "article": ligne[COL_ARTICLE],
                        "modele": ligne[COL_MODELE],
                        "delta": -int(qte),
                        "operateur": operateur,
                    },
                    lambda rep: f"✅ Sortie enregistrée : {int(qte)} × {nom}. Nouveau stock : {rep['nouveau']}",
                )

# ---------------------------------------------------------------------------
# ENTRÉE : équipement existant, ou nouvel article (équipement + marque + quantité)
# ---------------------------------------------------------------------------
elif operation == "ENTRÉE 🟢":
    mode = st.radio("Type d'entrée :", ["Article existant", "Nouvel article"], horizontal=True)

    if mode == "Article existant":
        filtre = st.text_input("🔍 Rechercher (code, nom, modèle) :", key="f_entree")
        df_sel = filtrer(df_zone, filtre)

        if df_sel.empty:
            st.warning("Aucun article ne correspond. Essayez « Nouvel article ».")
        else:
            idx = st.selectbox(
                "Équipement :", list(df_sel.index), format_func=lambda i: libelle(df.loc[i])
            )
            ligne = df.loc[idx]
            stock = int(ligne["_qte"])
            marque = str(ligne[COL_MODELE]).strip() or "-"
            st.info(f"**Marque / modèle :** {marque} | **Stock actuel :** {stock}")

            qte = st.number_input(
                "Quantité reçue :", min_value=1, step=1, value=1, key=f"qte_entree_{idx}_{stock}"
            )
            operateur = st.text_input("Votre nom (optionnel) :", value=operateur_defaut, key="op_entree")

            if st.button("Valider l'entrée", type="primary"):
                st.session_state["operateur"] = operateur
                nom = str(ligne[COL_ARTICLE]).strip()
                valider(
                    {
                        "action": "mouvement",
                        "code": ligne[COL_CODE],
                        "article": ligne[COL_ARTICLE],
                        "modele": ligne[COL_MODELE],
                        "delta": int(qte),
                        "operateur": operateur,
                    },
                    lambda rep: f"✅ Entrée enregistrée : {int(qte)} × {nom}. Nouveau stock : {rep['nouveau']}",
                )

    else:
        designation = st.text_input("Équipement / désignation :", key="n_designation")
        marque = st.text_input("Marque / modèle / réf. (mettre - si inconnu) :", key="n_marque")

        loc_new = ""
        if COL_ZONE == COL_LOC:
            loc_defaut = zones.index(zone) if zone in zones else 0
            loc_new = st.selectbox("Rack / emplacement :", zones, index=loc_defaut, key="n_loc")

        cat_defaut = categories.index(zone) if zone in categories else 0
        cat_new = st.selectbox("Catégorie :", categories, index=cat_defaut, key="n_cat")
        souscats = sorted(
            {s for s in df[df[COL_CAT] == cat_new][COL_SOUSCAT].unique() if str(s).strip()} | {"Général"}
        )
        souscat_new = st.selectbox("Sous-catégorie :", souscats, key="n_souscat")

        qte = st.number_input("Quantité reçue :", min_value=1, step=1, value=1, key="n_qte")
        operateur = st.text_input("Votre nom (optionnel) :", value=operateur_defaut, key="op_nouveau")

        if st.button("Ajouter le nouvel article", type="primary"):
            if not designation.strip() or not marque.strip():
                st.error("Indiquez l'équipement et la marque (ou - si inconnue).")
            else:
                doublon = df[
                    (df[COL_ARTICLE].str.strip().str.lower() == designation.strip().lower())
                    & (df[COL_MODELE].str.strip().str.lower() == marque.strip().lower())
                ]
                if not doublon.empty:
                    st.warning(
                        f"Cet article existe déjà ({doublon.iloc[0][COL_CODE]}). "
                        "Utilisez « Article existant »."
                    )
                else:
                    st.session_state["operateur"] = operateur
                    valider(
                        {
                            "action": "ajout",
                            "article": designation.strip(),
                            "modele": marque.strip(),
                            "categorie": cat_new,
                            "localisation": loc_new,
                            "sous_categorie": souscat_new,
                            "quantite": int(qte),
                            "operateur": operateur,
                        },
                        lambda rep: (
                            f"✅ Nouvel article ajouté : {rep['code']} - {designation.strip()} "
                            f"({int(qte)} en stock)"
                        ),
                    )

# ---------------------------------------------------------------------------
# CONSULTER
# ---------------------------------------------------------------------------
else:
    recherche = st.text_input("🔍 Rechercher un article, un code ou un modèle :")
    seulement_bas = st.checkbox("Afficher uniquement le stock bas")

    df_affiche = filtrer(df_zone, recherche)
    if seulement_bas:
        df_affiche = df_affiche[df_affiche[COL_STATUT].str.contains("Bas", case=False, na=False)]

    colonnes = [c for c in [COL_CODE, COL_ARTICLE, COL_CAT, COL_MODELE, COL_QTE, COL_STATUT] if c in df.columns]
    st.dataframe(df_affiche[colonnes], use_container_width=True, hide_index=True)
    st.caption(f"{len(df_affiche)} article(s) affiché(s)")
