import streamlit as st
import pandas as pd
import os
from datetime import date

# --- Config ---
st.set_page_config(page_title="Carnet de Candidatures", page_icon="🗂️", layout="wide")

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Libre+Baskerville:ital,wght@0,400;0,700;1,400&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap');

html, body, [class*="css"] {
    font-family: 'IBM Plex Sans', sans-serif;
}

/* En-tête façon dossier officiel */
.dossier-header {
    border: 2px solid #1F2D50;
    padding: 1.4rem 1.8rem;
    margin-bottom: 1.6rem;
    background: repeating-linear-gradient(135deg, #F7F4EC, #F7F4EC 22px, #F1ECE0 22px, #F1ECE0 24px);
    position: relative;
}
.dossier-header::before {
    content: "DOSSIER PERSONNEL";
    position: absolute;
    top: -11px;
    left: 1.6rem;
    background: #EDE9DF;
    padding: 0 0.6rem;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.68rem;
    letter-spacing: 0.12em;
    color: #6b5b3a;
}
.dossier-title {
    font-family: 'Libre Baskerville', serif;
    font-size: 2.1rem;
    font-weight: 700;
    color: #1F2D50;
    margin: 0;
}
.dossier-sub {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.82rem;
    color: #5a5a68;
    letter-spacing: 0.03em;
    margin-top: 0.3rem;
}

/* Carimbos de estatísticas */
.stamp-row { display: flex; gap: 0.9rem; flex-wrap: wrap; margin: 0.6rem 0 1.2rem 0; }
.stamp {
    font-family: 'IBM Plex Mono', monospace;
    border: 2.5px solid var(--stamp-color);
    color: var(--stamp-color);
    border-radius: 6px;
    padding: 0.5rem 0.9rem;
    transform: rotate(var(--stamp-rot, -1.5deg));
    min-width: 108px;
    text-align: center;
    background: rgba(255,255,255,0.35);
    box-shadow: 0 1px 0 rgba(0,0,0,0.04);
}
.stamp .n { font-size: 1.5rem; font-weight: 700; line-height: 1; }
.stamp .l { font-size: 0.62rem; letter-spacing: 0.08em; text-transform: uppercase; margin-top: 2px; }

.section-label {
    font-family: 'Libre Baskerville', serif;
    font-style: italic;
    font-size: 1.15rem;
    color: #1F2D50;
    border-bottom: 1px solid #1F2D50;
    padding-bottom: 0.25rem;
    margin-bottom: 0.6rem;
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def stamp(label, value, color, rot=-1.5):
    st.markdown(
        f'<div class="stamp" style="--stamp-color:{color}; --stamp-rot:{rot}deg;">'
        f'<div class="n">{value}</div><div class="l">{label}</div></div>',
        unsafe_allow_html=True,
    )


COL_ACCEPTE = "#2F6B4F"
COL_REJETE = "#9C3B34"
COL_ATTENTE = "#B8863B"
COL_NEUTRE = "#1F2D50"

DATA_DIR = "data"
ECOLES_FILE = os.path.join(DATA_DIR, "ecoles.csv")
ALTERNANCE_FILE = os.path.join(DATA_DIR, "alternance.csv")

ECOLES_COLS = [
    "Institution", "Formation", "État du Dossier", "Date Clôture",
    "Site Candidature", "À Faire / Notes", "Frais (€)",
    "Date Candidature", "Résultat Final"
]

ALTERNANCE_COLS = [
    "Type Contrat", "Formation / Poste", "Entreprise", "Lieu", "État",
    "Date Candidature", "Relancer ?", "Date Entretien",
    "Notes Entretien", "Site / Offre", "Résultat"
]

ETATS = ["À faire", "Postulé", "Entretien", "En attente", "Accepté", "Rejeté"]


def ensure_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(ECOLES_FILE):
        pd.DataFrame(columns=ECOLES_COLS).to_csv(ECOLES_FILE, index=False)
    if not os.path.exists(ALTERNANCE_FILE):
        pd.DataFrame(columns=ALTERNANCE_COLS).to_csv(ALTERNANCE_FILE, index=False)


def load(path, cols):
    df = pd.read_csv(path)
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    return df[cols]


def save(df, path):
    df.to_csv(path, index=False)


ensure_data()

st.markdown(
    '<div class="dossier-header">'
    '<div class="dossier-title">Carnet de Candidatures</div>'
    '<div class="dossier-sub">RÉF. ÉCOLES · MASTERS · ALTERNANCE — MIS À JOUR EN TEMPS RÉEL</div>'
    '</div>',
    unsafe_allow_html=True,
)

tab_dash, tab_ecoles, tab_alt = st.tabs(["Tableau de bord", "Écoles", "Alternance"])

# ------------------ DASHBOARD ------------------
with tab_dash:
    df_e = load(ECOLES_FILE, ECOLES_COLS)
    df_a = load(ALTERNANCE_FILE, ALTERNANCE_COLS)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown('<div class="section-label">Écoles &amp; Masters</div>', unsafe_allow_html=True)
        total_e = len(df_e)
        c0, c1, c2, c3, c4 = st.columns(5)
        with c0: stamp("Total", total_e, COL_NEUTRE, -2)
        with c1: stamp("Accepté", int((df_e["Résultat Final"] == "Accepté").sum()), COL_ACCEPTE, 1.5)
        with c2: stamp("Rejeté", int((df_e["Résultat Final"] == "Rejeté").sum()), COL_REJETE, -1)
        with c3: stamp("Attente", int((df_e["Résultat Final"] == "En attente").sum()), COL_ATTENTE, 2)
        with c4: stamp("Entretien", int((df_e["État du Dossier"] == "Entretien").sum()), COL_NEUTRE, -1.5)
        if total_e:
            st.bar_chart(df_e["État du Dossier"].value_counts())

    with col2:
        st.markdown('<div class="section-label">Alternance</div>', unsafe_allow_html=True)
        total_a = len(df_a)
        c0, c1, c2, c3, c4 = st.columns(5)
        with c0: stamp("Total", total_a, COL_NEUTRE, 2)
        with c1: stamp("Accepté", int((df_a["Résultat"] == "Accepté").sum()), COL_ACCEPTE, -1.5)
        with c2: stamp("Rejeté", int((df_a["Résultat"] == "Rejeté").sum()), COL_REJETE, 1)
        with c3: stamp("Attente", int((df_a["Résultat"] == "En attente").sum()), COL_ATTENTE, -2)
        with c4: stamp("Entretien", int((df_a["État"] == "Entretien").sum()), COL_NEUTRE, 1.5)
        if total_a:
            st.bar_chart(df_a["État"].value_counts())

    # Relances à faire
    relances = df_a[df_a["Relancer ?"].astype(str).str.contains("Relancer", na=False)]
    if len(relances):
        st.warning(f"⚠️ {len(relances)} candidature(s) alternance à relancer")
        st.dataframe(relances[["Entreprise", "Formation / Poste", "Date Candidature"]], use_container_width=True)

# ------------------ ÉCOLES ------------------
with tab_ecoles:
    st.markdown('<div class="section-label">Nouvelle candidature — École / Master</div>', unsafe_allow_html=True)
    with st.form("form_ecoles", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        institution = c1.text_input("Institution")
        formation = c2.text_input("Formation")
        etat = c3.selectbox("État du Dossier", ETATS)

        c1, c2, c3 = st.columns(3)
        date_cloture = c1.date_input("Date Clôture", value=None)
        date_cand = c2.date_input("Date Candidature", value=date.today())
        frais = c3.number_input("Frais (€)", min_value=0, step=5)

        site = st.text_input("Site Candidature (URL)")
        notes = st.text_area("À Faire / Notes")
        resultat = st.selectbox("Résultat Final", ["En attente", "Accepté", "Rejeté"])

        submitted = st.form_submit_button("Ajouter")
        if submitted and institution:
            df = load(ECOLES_FILE, ECOLES_COLS)
            new_row = pd.DataFrame([{
                "Institution": institution, "Formation": formation,
                "État du Dossier": etat,
                "Date Clôture": str(date_cloture) if date_cloture else "",
                "Site Candidature": site, "À Faire / Notes": notes,
                "Frais (€)": frais, "Date Candidature": str(date_cand),
                "Résultat Final": resultat
            }])
            df = pd.concat([df, new_row], ignore_index=True)
            save(df, ECOLES_FILE)
            st.success(f"Candidature '{institution}' ajoutée !")
            st.rerun()

    st.divider()
    st.markdown('<div class="section-label">Registre complet</div>', unsafe_allow_html=True)
    df_e = load(ECOLES_FILE, ECOLES_COLS)
    edited_e = st.data_editor(df_e, num_rows="dynamic", use_container_width=True, key="editor_ecoles")
    if st.button("💾 Sauvegarder modifications (Écoles)"):
        save(edited_e, ECOLES_FILE)
        st.success("Sauvegardé !")
        st.rerun()

# ------------------ ALTERNANCE ------------------
with tab_alt:
    st.markdown('<div class="section-label">Nouvelle candidature — Alternance</div>', unsafe_allow_html=True)
    with st.form("form_alt", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        type_contrat = c1.selectbox("Type Contrat", ["Contrat d'apprentissage", "Contrat de professionnalisation", "Stage", "Spontanée"])
        poste = c2.text_input("Formation / Poste")
        entreprise = c3.text_input("Entreprise")

        c1, c2, c3 = st.columns(3)
        lieu = c1.text_input("Lieu")
        etat = c2.selectbox("État", ETATS)
        date_cand = c3.date_input("Date Candidature", value=date.today())

        c1, c2 = st.columns(2)
        relancer = c1.selectbox("Relancer ?", ["", "⚠️ Relancer !", "Non nécessaire"])
        date_entretien = c2.date_input("Date Entretien", value=None)

        notes_entretien = st.text_area("Notes Entretien")
        site = st.text_input("Site / Offre (URL)")
        resultat = st.selectbox("Résultat", ["En attente", "Accepté", "Rejeté"])

        submitted = st.form_submit_button("Ajouter")
        if submitted and entreprise:
            df = load(ALTERNANCE_FILE, ALTERNANCE_COLS)
            new_row = pd.DataFrame([{
                "Type Contrat": type_contrat, "Formation / Poste": poste,
                "Entreprise": entreprise, "Lieu": lieu, "État": etat,
                "Date Candidature": str(date_cand), "Relancer ?": relancer,
                "Date Entretien": str(date_entretien) if date_entretien else "",
                "Notes Entretien": notes_entretien, "Site / Offre": site,
                "Résultat": resultat
            }])
            df = pd.concat([df, new_row], ignore_index=True)
            save(df, ALTERNANCE_FILE)
            st.success(f"Candidature '{entreprise}' ajoutée !")
            st.rerun()

    st.divider()
    st.markdown('<div class="section-label">Registre complet</div>', unsafe_allow_html=True)
    df_a = load(ALTERNANCE_FILE, ALTERNANCE_COLS)
    edited_a = st.data_editor(df_a, num_rows="dynamic", use_container_width=True, key="editor_alt")
    if st.button("💾 Sauvegarder modifications (Alternance)"):
        save(edited_a, ALTERNANCE_FILE)
        st.success("Sauvegardé !")
        st.rerun()
