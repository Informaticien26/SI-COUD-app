import streamlit as st
import sqlite3
import pandas as pd
import hashlib
from datetime import datetime, date
import io

from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import cm

st.set_page_config(page_title="SI-COUD | Gestion des Espaces Commerciaux", layout="wide", page_icon="🏛️")

DB_PATH = "sicoud.db"

# ==========================================
# 1. BASE DE DONNÉES : CONNEXION & INITIALISATION
# ==========================================

def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def hash_pwd(pwd: str) -> str:
    return hashlib.sha256(pwd.encode()).hexdigest()

def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS users (
        role TEXT PRIMARY KEY,
        label TEXT,
        password TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS sites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS espaces (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code_espace TEXT,
        superficie REAL,
        nature TEXT,
        site_id INTEGER,
        etat_occupation TEXT DEFAULT 'Libre',
        FOREIGN KEY(site_id) REFERENCES sites(id)
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS demandeurs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT, prenom TEXT, cni TEXT, telephone TEXT, email TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS demandes (
        id TEXT PRIMARY KEY,
        demandeur_id INTEGER,
        site_id INTEGER,
        description_projet TEXT,
        prix_propose REAL,
        date_depot TEXT,
        statut_demande TEXT,
        notification_agent TEXT,
        pieces TEXT,
        FOREIGN KEY(demandeur_id) REFERENCES demandeurs(id),
        FOREIGN KEY(site_id) REFERENCES sites(id)
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS votes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        demande_id TEXT,
        membre TEXT,
        vote TEXT,
        FOREIGN KEY(demande_id) REFERENCES demandes(id)
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS contrats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        num_contrat TEXT,
        demande_id TEXT,
        espace_id INTEGER,
        montant REAL,
        date_signature_directeur TEXT,
        date_signature_exploitant TEXT,
        FOREIGN KEY(demande_id) REFERENCES demandes(id),
        FOREIGN KEY(espace_id) REFERENCES espaces(id)
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS inspections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        espace_id INTEGER,
        note_h REAL,
        note_s REAL,
        note_globale REAL,
        observations TEXT,
        date_inspection TEXT,
        FOREIGN KEY(espace_id) REFERENCES espaces(id)
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS historique (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        horodatage TEXT,
        role TEXT,
        action TEXT
    )""")

    conn.commit()

    # Seed : utilisateurs par défaut (mot de passe = nom du rôle + "123")
    c.execute("SELECT COUNT(*) FROM users")
    if c.fetchone()[0] == 0:
        defaults = [
            ("demandeur", "1. Demandeur (Candidat)", "demandeur123"),
            ("agent", "2. Agent d'Instruction", "agent123"),
            ("commission", "3. Membre Commission", "commission123"),
            ("directeur", "4. Directeur du COUD", "directeur123"),
            ("technique", "5. Service Technique & QHSE", "technique123"),
        ]
        for role, label, pwd in defaults:
            c.execute("INSERT INTO users (role, label, password) VALUES (?, ?, ?)",
                       (role, label, hash_pwd(pwd)))

    # Seed : sites et espaces
    c.execute("SELECT COUNT(*) FROM sites")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO sites (nom) VALUES ('Campus Claudel')")
        c.execute("INSERT INTO sites (nom) VALUES ('Campus Aline Sitoé Diatta')")
        conn.commit()
        c.execute("SELECT id FROM sites WHERE nom='Campus Claudel'")
        s1 = c.fetchone()["id"]
        c.execute("SELECT id FROM sites WHERE nom='Campus Aline Sitoé Diatta'")
        s2 = c.fetchone()["id"]
        c.execute("INSERT INTO espaces (code_espace, superficie, nature, site_id) VALUES (?,?,?,?)",
                   ("CANT-C1", 25.0, "Cantine", s1))
        c.execute("INSERT INTO espaces (code_espace, superficie, nature, site_id) VALUES (?,?,?,?)",
                   ("BOUT-C2", 15.0, "Boutique", s1))
        c.execute("INSERT INTO espaces (code_espace, superficie, nature, site_id) VALUES (?,?,?,?)",
                   ("KIOS-A1", 10.0, "Kiosque", s2))

    conn.commit()
    conn.close()

def log_action(role_label: str, action: str):
    conn = get_conn()
    conn.execute("INSERT INTO historique (horodatage, role, action) VALUES (?, ?, ?)",
                 (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), role_label, action))
    conn.commit()
    conn.close()

def df_query(query, params=()):
    conn = get_conn()
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df

def run_query(query, params=()):
    conn = get_conn()
    conn.execute(query, params)
    conn.commit()
    conn.close()

init_db()

# ==========================================
# 2. GÉNÉRATION PDF DU CONTRAT
# ==========================================

def generer_pdf_contrat(contrat_row, demande_row, espace_row, site_nom, demandeur_row):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=16, spaceAfter=20)
    story = []

    story.append(Paragraph("CENTRE DES ŒUVRES UNIVERSITAIRES (COUD)", title_style))
    story.append(Paragraph("CONTRAT D'OCCUPATION D'ESPACE COMMERCIAL", styles["Heading2"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph(f"N° de contrat : <b>{contrat_row['num_contrat']}</b>", styles["Normal"]))
    story.append(Spacer(1, 20))

    data = [
        ["Locataire (exploitant)", f"{demandeur_row['prenom']} {demandeur_row['nom']}"],
        ["CNI", demandeur_row["cni"]],
        ["Téléphone", demandeur_row["telephone"]],
        ["Email", demandeur_row["email"]],
        ["Site", site_nom],
        ["Local attribué", espace_row["code_espace"] if espace_row is not None else "N/A"],
        ["Nature de l'activité", demande_row["description_projet"]],
        ["Loyer mensuel", f"{contrat_row['montant']:,.0f} FCFA"],
        ["Date de dépôt du dossier", demande_row["date_depot"]],
        ["Date de signature (Directeur)", contrat_row["date_signature_directeur"] or "-"],
        ["Date de signature (Exploitant)", contrat_row["date_signature_exploitant"] or "-"],
    ]
    table = Table(data, colWidths=[7*cm, 9*cm])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    story.append(Spacer(1, 30))
    story.append(Paragraph("Le présent contrat engage les deux parties au respect du règlement intérieur "
                           "du COUD ainsi que des normes d'hygiène, de sécurité et de bonne conduite "
                           "commerciale en vigueur sur le campus.", styles["Normal"]))
    story.append(Spacer(1, 40))

    sig_data = [["Le Directeur du COUD", "Le Locataire (Exploitant)"], ["", ""]]
    sig_table = Table(sig_data, colWidths=[8*cm, 8*cm])
    sig_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("TOPPADDING", (0, 1), (-1, 1), 40),
    ]))
    story.append(sig_table)

    doc.build(story)
    buffer.seek(0)
    return buffer

# ==========================================
# 3. AUTHENTIFICATION
# ==========================================

if "auth_role" not in st.session_state:
    st.session_state["auth_role"] = None

def login_screen():
    st.title("🏛️ SI-COUD — Connexion")
    st.caption("Système d'Information pour la Gestion des Espaces Commerciaux du COUD")

    users_df = df_query("SELECT role, label FROM users ORDER BY role")
    labels = users_df["label"].tolist()
    roles = users_df["role"].tolist()

    choix_label = st.selectbox("Profil d'accès", labels)
    choix_role = roles[labels.index(choix_label)]
    pwd = st.text_input("Mot de passe", type="password")

    if st.button("Se connecter", type="primary"):
        row = df_query("SELECT * FROM users WHERE role=?", (choix_role,)).iloc[0]
        if hash_pwd(pwd) == row["password"]:
            st.session_state["auth_role"] = choix_role
            st.session_state["auth_label"] = choix_label
            log_action(choix_label, "Connexion au système")
            st.rerun()
        else:
            st.error("Mot de passe incorrect.")

    with st.expander("ℹ️ Identifiants de démonstration"):
        st.markdown("""
        | Profil | Mot de passe |
        |---|---|
        | Demandeur | `demandeur123` |
        | Agent d'Instruction | `agent123` |
        | Membre Commission | `commission123` |
        | Directeur du COUD | `directeur123` |
        | Service Technique & QHSE | `technique123` |
        """)

if not st.session_state["auth_role"]:
    login_screen()
    st.stop()

role = st.session_state["auth_role"]
role_label = st.session_state["auth_label"]

# ==========================================
# 4. BARRE LATÉRALE : NAVIGATION
# ==========================================

st.sidebar.title("🏛️ SI-COUD")
st.sidebar.success(f"Connecté en tant que :\n**{role_label}**")
if st.sidebar.button("🔒 Se déconnecter"):
    log_action(role_label, "Déconnexion du système")
    st.session_state["auth_role"] = None
    st.rerun()

menu_options = [role_label, "📊 Tableau de bord", "🕒 Historique des actions"]
page = st.sidebar.radio("Navigation", menu_options)

# ==========================================
# 5. PROFIL : DEMANDEUR
# ==========================================
if page == role_label and role == "demandeur":
    st.title("📄 Espace Candidat — Dépôt & Suivi de Dossier")
    tab1, tab2 = st.tabs(["Soumettre une Demande", "Suivi & Signature du Contrat"])

    with tab1:
        st.subheader("Formulaire d'expression de besoin")
        nom = st.text_input("Nom")
        prenom = st.text_input("Prénom")
        cni = st.text_input("N° CNI")
        tel = st.text_input("Téléphone")
        email = st.text_input("Email")

        sites_df = df_query("SELECT * FROM sites")
        site_nom_choisi = st.selectbox("Site visé", sites_df["nom"].tolist())
        projet = st.text_area("Description du Projet Commercial")
        prix = st.number_input("Proposition de loyer mensuel (FCFA)", min_value=5000, step=1000)

        f1 = st.file_uploader("Joindre pièce CNI (PDF/JPG)", type=["pdf", "jpg", "png"])
        f2 = st.file_uploader("Joindre Registre de commerce / Carte Étudiant", type=["pdf", "jpg", "png"])

        if st.button("Déposer mon dossier", type="primary"):
            if nom and cni and f1 and f2:
                conn = get_conn()
                c = conn.cursor()
                c.execute("INSERT INTO demandeurs (nom, prenom, cni, telephone, email) VALUES (?,?,?,?,?)",
                          (nom, prenom, cni, tel, email))
                demandeur_id = c.lastrowid
                site_id = int(sites_df[sites_df["nom"] == site_nom_choisi]["id"].iloc[0])

                c.execute("SELECT COUNT(*) FROM demandes")
                n = c.fetchone()[0] + 1
                id_dem = f"DEM-{date.today().year}-{n:03d}"

                c.execute("""INSERT INTO demandes
                    (id, demandeur_id, site_id, description_projet, prix_propose, date_depot, statut_demande, notification_agent, pieces)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (id_dem, demandeur_id, site_id, projet, prix, str(date.today()),
                     "Déposé", "Dossier bien reçu. En attente de contrôle de conformité.",
                     f"{f1.name}, {f2.name}"))
                conn.commit()
                conn.close()
                log_action(role_label, f"Dépôt du dossier {id_dem} par {nom} {prenom}")
                st.success(f"Dossier déposé sous la référence : **{id_dem}**")
            else:
                st.error("Veuillez remplir tous les champs et inclure les 2 pièces requises.")

    with tab2:
        st.subheader("Mes demandes et contrats")
        demandes_df = df_query("SELECT * FROM demandes ORDER BY date_depot DESC")
        if demandes_df.empty:
            st.info("Aucune demande enregistrée.")
        for _, dem in demandes_df.iterrows():
            with st.expander(f"Demande {dem['id']} — Statut : {dem['statut_demande']}"):
                st.write(f"**Notification système :** {dem['notification_agent']}")

                contrat_df = df_query("SELECT * FROM contrats WHERE demande_id=?", (dem["id"],))
                if not contrat_df.empty:
                    contrat = contrat_df.iloc[0]
                    if contrat["date_signature_directeur"] and not contrat["date_signature_exploitant"]:
                        st.success("🎉 Le Directeur du COUD a signé votre contrat !")
                        if st.button(f"✍️ Signer le Contrat ({contrat['num_contrat']})", key=f"sig_{dem['id']}"):
                            run_query("UPDATE contrats SET date_signature_exploitant=? WHERE id=?",
                                      (str(date.today()), int(contrat["id"])))
                            run_query("UPDATE demandes SET statut_demande=? WHERE id=?",
                                      ("Contrat Actif (Local Occupé)", dem["id"]))
                            run_query("UPDATE espaces SET etat_occupation=? WHERE id=?",
                                      ("Occupé", int(contrat["espace_id"])))
                            log_action(role_label, f"Signature du contrat {contrat['num_contrat']} par l'exploitant")
                            st.success("Contrat signé ! Vous êtes officiellement locataire.")
                            st.rerun()
                    elif contrat["date_signature_exploitant"]:
                        st.info(f"Contrat **{contrat['num_contrat']}** actif — signé par les deux parties.")
                        pdf_buf = generer_pdf_contrat(
                            contrat,
                            dem,
                            df_query("SELECT * FROM espaces WHERE id=?", (int(contrat["espace_id"]),)).iloc[0],
                            df_query("SELECT nom FROM sites WHERE id=?", (int(dem["site_id"]),)).iloc[0]["nom"],
                            df_query("SELECT * FROM demandeurs WHERE id=?", (int(dem["demandeur_id"]),)).iloc[0],
                        )
                        st.download_button("📥 Télécharger mon contrat (PDF)", pdf_buf,
                                            file_name=f"{contrat['num_contrat']}.pdf", mime="application/pdf")

# ==========================================
# 6. PROFIL : AGENT D'INSTRUCTION
# ==========================================
if page == role_label and role == "agent":
    st.title("📋 Espace Instruction des Dossiers")
    a_traiter = df_query("SELECT * FROM demandes WHERE statut_demande IN ('Déposé','Incomplet') ORDER BY date_depot")

    if a_traiter.empty:
        st.info("Aucun dossier en attente d'instruction.")
    for _, dem in a_traiter.iterrows():
        demandeur = df_query("SELECT * FROM demandeurs WHERE id=?", (int(dem["demandeur_id"]),)).iloc[0]
        with st.expander(f"Dossier {dem['id']} — {demandeur['nom']} {demandeur['prenom']}"):
            st.write(f"**Projet :** {dem['description_projet']}")
            st.write(f"**Pièces fournies :** {dem['pieces']}")

            obs = st.text_input("Remarque si dossier incomplet", key=f"obs_{dem['id']}")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("✅ Valider & Transmettre en Commission", key=f"v_{dem['id']}"):
                    run_query("UPDATE demandes SET statut_demande=?, notification_agent=? WHERE id=?",
                              ("En commission", "Dossier conforme et transmis à la commission d'attribution.", dem["id"]))
                    log_action(role_label, f"Validation et transmission du dossier {dem['id']} en commission")
                    st.success("Transmis à la commission !")
                    st.rerun()
            with c2:
                if st.button("⚠️ Signaler Incomplet", key=f"i_{dem['id']}"):
                    run_query("UPDATE demandes SET statut_demande=?, notification_agent=? WHERE id=?",
                              ("Incomplet", f"Dossier incomplet : {obs}", dem["id"]))
                    log_action(role_label, f"Signalement du dossier {dem['id']} comme incomplet")
                    st.warning("Notification d'incomplétude transmise.")
                    st.rerun()

# ==========================================
# 7. PROFIL : MEMBRE DE LA COMMISSION
# ==========================================
if page == role_label and role == "commission":
    st.title("⚖️ Espace Commission (Vote Tripartite)")
    membre_nom = st.text_input("Identifiant du membre", "Membre_1")

    en_com = df_query("SELECT * FROM demandes WHERE statut_demande='En commission'")
    if en_com.empty:
        st.info("Aucun dossier soumis à délibération.")
    for _, dem in en_com.iterrows():
        votes_df = df_query("SELECT * FROM votes WHERE demande_id=?", (dem["id"],))
        with st.expander(f"Délibération {dem['id']} — {dem['description_projet']}"):
            st.write(f"**Prix proposé :** {dem['prix_propose']:,.0f} FCFA")
            st.write(f"**Votes enregistrés ({len(votes_df)}/3) :**")
            if not votes_df.empty:
                st.dataframe(votes_df[["membre", "vote"]], hide_index=True, width="stretch")

            deja_vote = membre_nom in votes_df["membre"].values
            c1, c2 = st.columns(2)
            with c1:
                if st.button("👍 Vote Favorable", key=f"fav_{dem['id']}", disabled=deja_vote):
                    run_query("INSERT INTO votes (demande_id, membre, vote) VALUES (?,?,?)",
                              (dem["id"], membre_nom, "Favorable"))
                    log_action(role_label, f"Vote Favorable de {membre_nom} sur {dem['id']}")
                    st.rerun()
            with c2:
                if st.button("👎 Vote Défavorable", key=f"def_{dem['id']}", disabled=deja_vote):
                    run_query("INSERT INTO votes (demande_id, membre, vote) VALUES (?,?,?)",
                              (dem["id"], membre_nom, "Défavorable"))
                    log_action(role_label, f"Vote Défavorable de {membre_nom} sur {dem['id']}")
                    st.rerun()

            votes_df = df_query("SELECT * FROM votes WHERE demande_id=?", (dem["id"],))
            if len(votes_df) >= 3:
                favs = (votes_df["vote"] == "Favorable").sum()
                if favs >= 2:
                    run_query("UPDATE demandes SET statut_demande=? WHERE id=?",
                              ("Validé par la Commission", dem["id"]))
                    espace_libre = df_query("SELECT * FROM espaces WHERE etat_occupation='Libre' LIMIT 1")
                    if not espace_libre.empty:
                        espace_id = int(espace_libre.iloc[0]["id"])
                        num_contrat = f"CTR-COUD-{dem['id']}"
                        run_query("""INSERT INTO contrats (num_contrat, demande_id, espace_id, montant)
                                     VALUES (?,?,?,?)""",
                                  (num_contrat, dem["id"], espace_id, dem["prix_propose"]))
                        log_action(role_label, f"Dossier {dem['id']} approuvé — contrat {num_contrat} généré")
                        st.success("Dossier APPROUVÉ à la majorité ! Contrat transmis au Directeur.")
                    else:
                        st.warning("Dossier approuvé mais aucun espace libre disponible actuellement.")
                else:
                    run_query("UPDATE demandes SET statut_demande=? WHERE id=?",
                              ("Rejeté par la Commission", dem["id"]))
                    log_action(role_label, f"Dossier {dem['id']} rejeté par la commission")
                    st.error("Dossier REJETÉ.")
                st.rerun()

# ==========================================
# 8. PROFIL : DIRECTEUR DU COUD
# ==========================================
if page == role_label and role == "directeur":
    st.title("✍️ Espace Direction — Signature des PV & Contrats")
    a_signer = df_query("SELECT * FROM contrats WHERE date_signature_directeur IS NULL")

    if a_signer.empty:
        st.info("Aucun contrat en attente de signature directionnelle.")
    for _, c in a_signer.iterrows():
        dem = df_query("SELECT * FROM demandes WHERE id=?", (c["demande_id"],)).iloc[0]
        demandeur = df_query("SELECT * FROM demandeurs WHERE id=?", (int(dem["demandeur_id"]),)).iloc[0]
        with st.expander(f"Contrat {c['num_contrat']} pour {demandeur['nom']}"):
            st.write(f"**Projet :** {dem['description_projet']}")
            st.write(f"**Loyer retenu :** {c['montant']:,.0f} FCFA / mois")
            if st.button("Signer le Contrat & le PV", key=f"dir_{c['num_contrat']}"):
                run_query("UPDATE contrats SET date_signature_directeur=? WHERE id=?",
                          (str(date.today()), int(c["id"])))
                run_query("UPDATE demandes SET statut_demande=? WHERE id=?",
                          ("Signé Directeur / En attente Signature Demandeur", dem["id"]))
                log_action(role_label, f"Signature directoriale du contrat {c['num_contrat']}")
                st.success("Contrat signé par le Directeur ! Transmis au demandeur.")
                st.rerun()

# ==========================================
# 9. PROFIL : SERVICE TECHNIQUE & QHSE
# ==========================================
if page == role_label and role == "technique":
    st.title("🛡️ Espace Contrôle Quality, Hygiene & Safety (QHSE)")
    espaces_df = df_query("SELECT * FROM espaces")
    esp_code = st.selectbox("Local commercial à inspecter", espaces_df["code_espace"].tolist())

    nh = st.slider("Note Hygiène & Salubrité (/20)", 0, 20, 15)
    ns = st.slider("Note Sécurité & Normes (/20)", 0, 20, 14)
    obs = st.text_area("Observations de la visite")

    if st.button("Enregistrer l'inspection QHSE", type="primary"):
        espace_id = int(espaces_df[espaces_df["code_espace"] == esp_code]["id"].iloc[0])
        note_globale = (nh + ns) / 2
        run_query("""INSERT INTO inspections (espace_id, note_h, note_s, note_globale, observations, date_inspection)
                     VALUES (?,?,?,?,?,?)""",
                  (espace_id, nh, ns, note_globale, obs, str(date.today())))
        avis = "Favorable" if note_globale >= 12.0 else "Défavorable"
        log_action(role_label, f"Inspection QHSE de {esp_code} — note {note_globale}/20 — avis {avis}")
        st.metric("Note Globale QHSE", f"{note_globale} / 20")
        if avis == "Favorable":
            st.success("Avis Favorable : Le bail peut être reconduit.")
        else:
            st.error("Avis Défavorable : Avertissement transmis à l'exploitant.")

    st.divider()
    st.subheader("Historique des inspections")
    insp_df = df_query("""SELECT i.date_inspection, e.code_espace, i.note_h, i.note_s, i.note_globale, i.observations
                           FROM inspections i JOIN espaces e ON i.espace_id = e.id
                           ORDER BY i.date_inspection DESC""")
    if insp_df.empty:
        st.info("Aucune inspection enregistrée.")
    else:
        st.dataframe(insp_df, hide_index=True, width="stretch")

# ==========================================
# 10. TABLEAU DE BORD (visible pour tous les rôles connectés)
# ==========================================
if page == "📊 Tableau de bord":
    st.title("📊 Tableau de bord — Vue d'ensemble du COUD")

    demandes_df = df_query("SELECT * FROM demandes")
    espaces_df = df_query("SELECT * FROM espaces")
    contrats_df = df_query("SELECT * FROM contrats")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Demandes totales", len(demandes_df))
    col2.metric("Contrats actifs", int((contrats_df["date_signature_exploitant"].notna()).sum()) if not contrats_df.empty else 0)
    taux_occ = 0
    if not espaces_df.empty:
        taux_occ = round(100 * (espaces_df["etat_occupation"] == "Occupé").sum() / len(espaces_df), 1)
    col3.metric("Taux d'occupation des locaux", f"{taux_occ} %")
    revenu_mensuel = contrats_df[contrats_df["date_signature_exploitant"].notna()]["montant"].sum() if not contrats_df.empty else 0
    col4.metric("Revenu mensuel généré", f"{revenu_mensuel:,.0f} FCFA")

    st.divider()
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Répartition des demandes par statut")
        if not demandes_df.empty:
            statut_counts = demandes_df["statut_demande"].value_counts().reset_index()
            statut_counts.columns = ["Statut", "Nombre"]
            st.bar_chart(statut_counts.set_index("Statut"))
        else:
            st.info("Aucune donnée disponible.")

    with c2:
        st.subheader("État d'occupation des espaces")
        if not espaces_df.empty:
            etat_counts = espaces_df["etat_occupation"].value_counts().reset_index()
            etat_counts.columns = ["État", "Nombre"]
            st.bar_chart(etat_counts.set_index("État"))
        else:
            st.info("Aucune donnée disponible.")

    st.divider()
    st.subheader("Liste des espaces commerciaux")
    espaces_join = df_query("""SELECT e.code_espace AS "Code", s.nom AS "Site", e.nature AS "Nature",
                                       e.superficie AS "Superficie (m²)", e.etat_occupation AS "État"
                                FROM espaces e JOIN sites s ON e.site_id = s.id""")
    st.dataframe(espaces_join, hide_index=True, width="stretch")

# ==========================================
# 11. HISTORIQUE DES ACTIONS (traçabilité)
# ==========================================
if page == "🕒 Historique des actions":
    st.title("🕒 Historique & Traçabilité des Actions")
    hist_df = df_query("SELECT horodatage AS Date, role AS Profil, action AS Action FROM historique ORDER BY id DESC")
    if hist_df.empty:
        st.info("Aucune action enregistrée pour le moment.")
    else:
        filtre_role = st.multiselect("Filtrer par profil", sorted(hist_df["Profil"].unique().tolist()))
        if filtre_role:
            hist_df = hist_df[hist_df["Profil"].isin(filtre_role)]
        st.dataframe(hist_df, hide_index=True, width="stretch")
        st.caption(f"{len(hist_df)} action(s) enregistrée(s).")
