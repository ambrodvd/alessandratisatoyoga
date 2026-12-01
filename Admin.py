import re
import unicodedata
from datetime import date, time, timedelta
from urllib.parse import quote

import pandas as pd
import streamlit as st

import data
import mailer

st.title("🔒 Gestione")

if "admin_ok" not in st.session_state:
    st.session_state.admin_ok = False

if not st.session_state.admin_ok:
    pw = st.text_input("Password", type="password")
    if st.button("Entra"):
        if pw == st.secrets["admin_password"]:
            st.session_state.admin_ok = True
            st.rerun()
        else:
            st.error("Password errata.")
    st.stop()

if st.button("Aggiorna dati"):
    data.load_lessons.clear()
    data.load_bookings.clear()
    data.load_payments.clear()
    data.load_categories.clear()
    data.load_recordings.clear()
    data.load_recording_shares.clear()
    data.load_recording_packages.clear()
    data.load_package_requests.clear()
    st.rerun()

lessons = data.load_lessons()
bookings = data.load_bookings()
payments = data.load_payments()
categories = data.load_categories()

PAYPAL = st.secrets.get("paypal_me", "")

MODALITA = {
    "presenza": "📍 In presenza",
    "online": "💻 Online",
    "privata": "🔒 Lezione privata",
}


SENZA_EMAIL = "Senza email (usa quella dello studio)"


def _email_studio(nome: str) -> str:
    """Email dello studio con il nome della persona dopo il '+'
    (es. alessandratisatoyoga+maria.rossi@gmail.com): arriva comunque nella
    casella dello studio, ma ogni persona resta distinta e ha il suo saldo."""
    base = st.secrets["email"]["sender"]
    utente, dominio = base.split("@", 1)
    slug = (
        unicodedata.normalize("NFKD", str(nome or ""))
        .encode("ascii", "ignore").decode().lower()
    )
    slug = re.sub(r"[^a-z0-9]+", ".", slug).strip(".")
    return f"{utente}+{slug}@{dominio}" if slug else base


def _nome_cat(cid: str) -> str:
    """Nome della categoria a partire dall'ID (per le etichette dei pulsanti)."""
    match = categories.loc[categories["category_id"] == cid, "name"]
    return match.iloc[0] if not match.empty else str(cid)


tab_lezioni, tab_pren, tab_persone, tab_rec, tab_com, tab_pack, = st.tabs(
    ["Calendario", "Prenotazioni e private", "Pagamenti",
     "Registrazioni", "Comunicazione", "Pacchetti"]
)

# =============================================================
# LEZIONI
# =============================================================
with tab_lezioni:
    sub_add, sub_cal, sub_mod, sub_cat = st.tabs(
        ["Aggiungi una lezione", "Calendario", "Modifica o elimina lezione", "Categorie"]
    )

    # ---------- categorie ----------
    with sub_cat:
        st.subheader("Crea una categoria")
        st.caption(
            "Le categorie sono i tipi di lezione ricorrenti. "
            "Definisci una volta nome, modalità, luogo e prezzi; "
            "poi crei le singole lezioni scegliendo la categoria."
        )

        cat_mode = st.radio(
            "Modalità",
            options=list(MODALITA),
            format_func=lambda m: MODALITA[m],
            horizontal=True,
            key="cat_mode_new",
        )

        st.markdown("**Prezzi disponibili**")
        k1, k2, k3 = st.columns(3)
        has_single = k1.checkbox("Lezione singola", value=True, key="cat_has_single")
        has_pack = k2.checkbox("Pacchetto", value=True, key="cat_has_pack")
        has_per = k3.checkbox("Periodico", value=False, key="cat_has_per")

        with st.form("nuova_categoria"):
            cat_name = st.text_input("Nome", placeholder="es. Morning Glory")
            if cat_mode == "online":
                cat_location = st.text_input(
                    "Link Zoom", placeholder="https://zoom.us/j/..."
                )
            else:
                cat_location = st.text_input("Luogo", placeholder="Via Roma 12, Milano")

            cat_single, cat_pack, cat_credits = 0.0, 0.0, 0
            cat_per, cat_months = 0.0, 0

            if has_single:
                cat_single = st.number_input(
                    "Prezzo singola €", min_value=0.0, value=15.0, step=1.0
                )
            if has_pack:
                c2, c3 = st.columns(2)
                cat_pack = c2.number_input(
                    "Prezzo pacchetto €", min_value=0.0, value=120.0, step=5.0
                )
                cat_credits = c3.number_input(
                    "Lezioni nel pacchetto", min_value=1, max_value=100, value=10
                )
            if has_per:
                p1, p2 = st.columns(2)
                cat_per = p1.number_input(
                    "Prezzo periodico €", min_value=0.0, value=150.0, step=5.0
                )
                cat_months = p2.number_input(
                    "Durata in mesi", min_value=1, max_value=12, value=1
                )
            crea_cat = st.form_submit_button("Crea categoria", type="primary")

        if crea_cat:
            if not cat_name.strip():
                st.error("Il nome è obbligatorio.")
            elif not (has_single or has_pack or has_per):
                st.error("Scegli almeno un tipo di prezzo.")
            elif cat_mode == "online" and not cat_location.strip().startswith("http"):
                st.error("Per le categorie online serve un link valido.")
            else:
                cid = data.add_category(
                    name=cat_name, mode=cat_mode, location=cat_location,
                    price_single=cat_single, price_package=cat_pack,
                    package_credits=int(cat_credits),
                    price_periodic=cat_per, period_months=int(cat_months),
                )
                st.success(f"Categoria {cid} creata.")
                st.rerun()

        st.divider()
        st.subheader("Categorie esistenti")

        if categories.empty:
            st.info("Nessuna categoria. Creane una qui sopra per iniziare.")
        else:
            st.dataframe(categories, use_container_width=True, hide_index=True)

            def _label_cat(cid: str) -> str:
                return f"{cid} · {_nome_cat(cid)}"

            st.markdown("**Modifica una categoria**")
            cid_sel = st.pills(
                "Categoria",
                options=list(categories["category_id"]),
                format_func=_label_cat,
                selection_mode="single",
                default=None,
                key="cat_edit_pills",
            )

            if cid_sel is None:
                st.caption("Scegli la categoria da modificare.")
            else:
                row = categories[categories["category_id"] == cid_sel].iloc[0]

                e_mode = st.radio(
                    "Modalità",
                    options=list(MODALITA),
                    index=(
                        list(MODALITA).index(row["mode"])
                        if row["mode"] in MODALITA else 0
                    ),
                    format_func=lambda m: MODALITA[m],
                    horizontal=True,
                    key=f"cat_mode_edit_{cid_sel}",
                )

                st.markdown("**Prezzi disponibili**")
                h1, h2, h3 = st.columns(3)
                e_has_single = h1.checkbox(
                    "Lezione singola", value=float(row["price_single"]) > 0,
                    key=f"cat_e_has_single_{cid_sel}",
                )
                e_has_pack = h2.checkbox(
                    "Pacchetto",
                    value=float(row["price_package"]) > 0
                    and int(row["package_credits"]) > 0,
                    key=f"cat_e_has_pack_{cid_sel}",
                )
                e_has_per = h3.checkbox(
                    "Periodico",
                    value=float(row["price_periodic"]) > 0
                    and int(row["period_months"]) > 0,
                    key=f"cat_e_has_per_{cid_sel}",
                )

                with st.form("modifica_categoria"):
                    e_name = st.text_input(
                        "Nome", value=row["name"], key=f"cat_e_name_{cid_sel}"
                    )
                    e_location = st.text_input(
                        "Link Zoom" if e_mode == "online" else "Luogo",
                        value=row["location"], key=f"cat_e_location_{cid_sel}",
                    )

                    e_single, e_pack, e_credits = 0.0, 0.0, 0
                    e_per, e_months = 0.0, 0

                    if e_has_single:
                        e_single = st.number_input(
                            "Prezzo singola €", min_value=0.0,
                            value=float(row["price_single"]) or 15.0, step=1.0,
                            key=f"cat_e_single_{cid_sel}",
                        )
                    if e_has_pack:
                        d2, d3 = st.columns(2)
                        e_pack = d2.number_input(
                            "Prezzo pacchetto €", min_value=0.0,
                            value=float(row["price_package"]) or 120.0, step=5.0,
                            key=f"cat_e_pack_{cid_sel}",
                        )
                        e_credits = d3.number_input(
                            "Lezioni nel pacchetto", min_value=1, max_value=100,
                            value=int(row["package_credits"]) or 10,
                            key=f"cat_e_credits_{cid_sel}",
                        )
                    if e_has_per:
                        d4, d5 = st.columns(2)
                        e_per = d4.number_input(
                            "Prezzo periodico €", min_value=0.0,
                            value=float(row["price_periodic"]) or 150.0, step=5.0,
                            key=f"cat_e_per_{cid_sel}",
                        )
                        e_months = d5.number_input(
                            "Durata in mesi", min_value=1, max_value=12,
                            value=int(row["period_months"]) or 1,
                            key=f"cat_e_months_{cid_sel}",
                        )
                    salva = st.form_submit_button("Salva modifiche")

                if salva and not (e_has_single or e_has_pack or e_has_per):
                    st.error("Scegli almeno un tipo di prezzo.")
                elif salva:
                    if data.update_category(
                        category_id=cid_sel, name=e_name, mode=e_mode,
                        location=e_location, price_single=e_single,
                        price_package=e_pack, package_credits=int(e_credits),
                        price_periodic=e_per, period_months=int(e_months),
                    ):
                        st.success("Categoria aggiornata.")
                        st.caption(
                            "Le lezioni già create mantengono i dati precedenti: "
                            "la modifica vale per quelle nuove."
                        )
                        st.rerun()
                    else:
                        st.error("Categoria non trovata.")

            st.markdown("**Elimina una categoria**")
            cid_del = st.pills(
                "Categoria da eliminare",
                options=list(categories["category_id"]),
                format_func=_label_cat,
                selection_mode="single",
                default=None,
                key="cat_del_pills",
            )
            ok_del = st.checkbox(
                "Seleziona la casella se sei sicura di voler cancellare",
                key="cat_del_ok",
            )
            if st.button("Elimina categoria", key="cat_del_btn") and ok_del:
                if cid_del is None:
                    st.error("Scegli la categoria da eliminare.")
                elif data.delete_category(cid_del):
                    st.success(f"{cid_del} eliminata.")
                    st.rerun()
                else:
                    st.error("Categoria non trovata.")

    # ---------- aggiungi una lezione ----------
    with sub_add:
        st.subheader("Aggiungi lezioni")

        if categories.empty:
            st.warning("Crea prima almeno una categoria nella scheda Categorie.")
        else:
            docenti_noti = (
                sorted(lessons["teacher"].unique()) if not lessons.empty else []
            )

            def _label_cat_new(cid: str) -> str:
                r = categories[categories["category_id"] == cid].iloc[0]
                dove = (
                    "💻 online" if r["mode"] == "online"
                    else "📍 " + (r["location"] or "in presenza")
                )
                return f"{r['name']} · {dove}"

            with st.form("nuova_lezione"):
                l_cat = st.pills(
                    "Categoria",
                    options=list(categories["category_id"]),
                    format_func=_label_cat_new,
                    selection_mode="single",
                    default=None,
                    key="les_cat_pills",
                )
                c1, c2 = st.columns(2)
                l_teacher = c1.text_input(
                    "Insegnante", value=docenti_noti[0] if docenti_noti else "",
                    key="les_teacher",
                )
                l_capacity = c2.number_input(
                    "Posti", min_value=1, max_value=100, value=12, key="les_capacity"
                )
                c3, c4 = st.columns(2)
                l_date = c3.date_input(
                    "Data", value=date.today() + timedelta(days=1), key="les_date"
                )
                l_time = c4.time_input(
                    "Ora", value=time(18, 30), step=timedelta(minutes=15),
                    key="les_time",
                )
                st.markdown("**Ripeti** — lascia a 1 per una lezione singola")
                c5, c6 = st.columns(2)
                ripetizioni = c5.number_input(
                    "Numero di settimane", min_value=1, max_value=52, value=1,
                    key="les_ripeti",
                )
                c6.caption("Stessa lezione ogni settimana, stesso giorno e ora.")
                crea = st.form_submit_button("Crea", type="primary")

            if crea:
                if l_cat is None:
                    st.error("Scegli una categoria.")
                else:
                    cat = categories[categories["category_id"] == l_cat].iloc[0]
                    creati, errori = [], []
                    for i in range(int(ripetizioni)):
                        giorno = l_date + timedelta(weeks=i)
                        try:
                            lid = data.add_lesson(
                                date_str=giorno.isoformat(),
                                time_str=l_time.strftime("%H:%M"),
                                title=cat["name"], teacher=l_teacher,
                                capacity=int(l_capacity), mode=cat["mode"],
                                location=cat["location"], category_id=l_cat,
                            )
                            creati.append(f"{lid} — {giorno.strftime('%d/%m/%Y')}")
                        except Exception as exc:
                            errori.append(f"{giorno.strftime('%d/%m/%Y')}: {exc}")

                    if creati:
                        st.success(f"Create {len(creati)} lezioni.")
                        st.write("\n".join(f"- {c}" for c in creati))
                    if errori:
                        st.error("Alcune non sono state create:")
                        st.write("\n".join(f"- {e}" for e in errori))
                    data.load_lessons.clear()

    # partecipanti per lezione: nome se è una sola persona, "Gruppo" se più
    attive_cal = (
        bookings[bookings["status"] != "cancelled"] if not bookings.empty else bookings
    )
    nomi_per_lez = (
        attive_cal.groupby("lesson_id")["name"].apply(list).to_dict()
        if not attive_cal.empty else {}
    )

    def _partecipanti(lid: str) -> str:
        nomi = nomi_per_lez.get(str(lid), [])
        if not nomi:
            return "—"
        return nomi[0] if len(nomi) == 1 else "Gruppo"

    def _ora_da_testo(valore) -> time:
        try:
            hh, mm = str(valore).strip().split(":")[:2]
            return time(int(hh), int(mm))
        except (ValueError, TypeError):
            return time(18, 30)

    taken = data.seats_taken(bookings)

    # ---------- calendario ----------
    with sub_cal:
        st.subheader("Calendario")

        if lessons.empty:
            st.info("Nessuna lezione in calendario.")
        else:
            cat_cal = st.pills(
                "Categorie",
                options=list(categories["category_id"]),
                format_func=_nome_cat,
                selection_mode="multi",
                default=None,
                key="cal_cat_pills",
            )
            st.caption("Seleziona una o più categorie per vedere il calendario.")

            solo_future = st.checkbox(
                "Mostra solo le future", value=False, key="cal_solo_future"
            )
            vista = lessons[lessons["date"] >= date.today()] if solo_future else lessons
            vista = vista[vista["category_id"].astype(str).isin(cat_cal)]
            vista = vista.sort_values(["date", "time"])

            if not cat_cal:
                pass
            elif vista.empty:
                st.info("Nessuna lezione con questi filtri.")
            else:
                vista = vista.assign(
                    prenotati=lambda d: d["lesson_id"].map(taken).fillna(0).astype(int),
                    partecipanti=lambda d: d["lesson_id"].map(_partecipanti),
                )
                vista = vista.assign(
                    liberi=lambda d: (d["capacity"] - d["prenotati"]).clip(lower=0)
                )
                st.dataframe(
                    vista[["lesson_id", "date", "time", "title", "partecipanti",
                           "teacher", "mode", "location", "capacity",
                           "prenotati", "liberi"]],
                    use_container_width=True, hide_index=True,
                )

    # ---------- modifica o elimina lezione ----------
    with sub_mod:
        if lessons.empty:
            st.info("Nessuna lezione in calendario.")
        else:
            tutte = lessons.sort_values(["date", "time"]).reset_index(drop=True)
            tutte = tutte.assign(
                prenotati=tutte["lesson_id"].map(taken).fillna(0).astype(int)
            )

            # di default propone la prima lezione da oggi in poi
            future_pos = [i for i, d in enumerate(tutte["date"]) if d >= date.today()]
            pos_default = future_pos[0] if future_pos else len(tutte) - 1

            def _label_mod(lid: str) -> str:
                r = tutte[tutte["lesson_id"] == lid].iloc[0]
                return (
                    f"{r['date'].strftime('%d/%m/%Y')} {r['time']} · {r['title']} · "
                    f"{_partecipanti(lid)} ({lid})"
                )

            lid_sel = st.selectbox(
                "Lezione",
                options=list(tutte["lesson_id"]),
                index=pos_default,
                format_func=_label_mod,
                key="mod_les_sel",
            )
            r_mod = tutte[tutte["lesson_id"] == lid_sel].iloc[0]
            n_pren = int(r_mod["prenotati"])

            # ---- modifica ----
            st.subheader("Modifica lezione")

            lista_c = list(categories["category_id"])
            cat_att = str(r_mod["category_id"])
            m_cat = st.pills(
                "Categoria",
                options=lista_c,
                format_func=_nome_cat,
                selection_mode="single",
                default=cat_att if cat_att in lista_c else None,
                key=f"mod_cat_{lid_sel}",
            )

            with st.form(f"mod_les_{lid_sel}"):
                m_title = st.text_input(
                    "Titolo", value=r_mod["title"], key=f"mod_title_{lid_sel}",
                    help="Se cambi categoria e lasci il titolo invariato, "
                         "uso il nome della nuova categoria.",
                )
                m1, m2 = st.columns(2)
                m_date = m1.date_input(
                    "Data", value=r_mod["date"], key=f"mod_date_{lid_sel}"
                )
                m_time = m2.time_input(
                    "Ora", value=_ora_da_testo(r_mod["time"]),
                    step=timedelta(minutes=15), key=f"mod_time_{lid_sel}",
                )
                m3, m4 = st.columns(2)
                m_teacher = m3.text_input(
                    "Insegnante", value=r_mod["teacher"], key=f"mod_teacher_{lid_sel}"
                )
                m_capacity = m4.number_input(
                    "Posti", min_value=1, max_value=100,
                    value=max(1, int(r_mod["capacity"])),
                    key=f"mod_capacity_{lid_sel}",
                )
                salva_les = st.form_submit_button("Salva modifiche", type="primary")

            if salva_les:
                if m_cat is None:
                    st.error("Scegli una categoria.")
                elif int(m_capacity) < n_pren:
                    st.error(
                        f"Ci sono {n_pren} prenotati: i posti non possono essere meno."
                    )
                else:
                    cambiata = m_cat != cat_att
                    if cambiata:
                        nuova = categories[categories["category_id"] == m_cat].iloc[0]
                        mode_m, location_m = nuova["mode"], nuova["location"]
                        if m_title.strip() == str(r_mod["title"]).strip():
                            m_title = nuova["name"]
                    else:
                        mode_m, location_m = r_mod["mode"], r_mod["location"]

                    if data.update_lesson(
                        lesson_id=lid_sel,
                        date_str=m_date.isoformat(),
                        time_str=m_time.strftime("%H:%M"),
                        title=m_title,
                        teacher=m_teacher,
                        capacity=int(m_capacity),
                        mode=mode_m,
                        location=location_m,
                        category_id=m_cat,
                    ):
                        st.success(f"Lezione {lid_sel} aggiornata.")
                        st.rerun()
                    else:
                        st.error("Lezione non trovata.")

            # ---- elimina ----
            st.divider()
            st.subheader("Elimina lezione")
            st.caption(
                "Le prenotazioni già registrate restano nel foglio ma perdono "
                "il collegamento: annullale prima."
            )
            if n_pren:
                st.warning(f"Questa lezione ha {n_pren} prenotati.")

            conferma = st.checkbox(
                "Seleziona la casella se sei sicura di voler cancellare",
                key=f"les_del_ok_{lid_sel}",
            )
            if st.button("Elimina lezione", key="les_del_btn") and conferma:
                if data.delete_lesson(lid_sel):
                    st.success(f"{lid_sel} eliminata.")
                    st.rerun()
                else:
                    st.error("Lezione non trovata.")

# =============================================================
# PRENOTAZIONI E PRIVATE
# =============================================================
with tab_pren:

    # ---------- avviso prenotazioni doppie ----------
    if not bookings.empty:
        attive_dup = bookings[bookings["status"] != "cancelled"].assign(
            email_n=lambda d: d["email"].astype(str).map(data.norm_email)
        )
        doppie = attive_dup[
            attive_dup.duplicated(["lesson_id", "email_n"], keep=False)
        ]
        if not doppie.empty:
            doppie = doppie.merge(
                lessons[["lesson_id", "date", "time", "title"]],
                on="lesson_id", how="left",
            ).sort_values(["date", "time", "name", "timestamp"])
            st.warning(
                "⚠️ Ci sono prenotazioni doppie: annulla quelle in più "
                "da «Annulla una prenotazione» qui sotto."
            )
            st.dataframe(
                doppie[["date", "time", "title", "name", "email",
                        "booking_id", "timestamp"]],
                use_container_width=True, hide_index=True,
            )

    # ---------- lezione privata ----------
    with st.expander("➕  Aggiungi lezione privata"):
        st.caption(
            "Per una lezione che non è nel gestionale: la creo io e ci aggancio "
            "la presenza, così il saldo si scala."
        )

        GIORNI_IT = [
            "lunedì", "martedì", "mercoledì", "giovedì",
            "venerdì", "sabato", "domenica",
        ]

        def _fmt_giorno(d) -> str:
            return f"{GIORNI_IT[d.weekday()]} {d.strftime('%d/%m/%Y')}"

        if categories.empty:
            st.warning("Crea prima almeno una categoria.")
        else:
            # ---- prima di tutto: appuntamenti dal calendario ----
            MANUALE_FC = "manuale"
            ev_fc = None
            eventi_fc = pd.DataFrame(columns=data.ICAL_COLUMNS)

            if st.secrets.get("ical_url"):
                if st.button("Ricarica calendario", key="fc_ical_reload"):
                    data.load_ical_events.clear()

                try:
                    eventi_fc = data.load_ical_events()
                except Exception as exc:
                    st.error(f"Non riesco a leggere il calendario: {exc}")
                    eventi_fc = pd.DataFrame(columns=data.ICAL_COLUMNS)

                # nasconde gli appuntamenti già registrati come lezione privata
                if not eventi_fc.empty and not lessons.empty:
                    priv = lessons[lessons["mode"] == "privata"]
                    gia = set(zip(priv["date"], priv["time"].astype(str).str[:5]))
                    eventi_fc = eventi_fc[
                        [
                            (d, t) not in gia
                            for d, t in zip(eventi_fc["date"], eventi_fc["time"])
                        ]
                    ]
            else:
                st.caption(
                    "Per importare gli appuntamenti aggiungi il link del "
                    "calendario nei secrets come `ical_url`."
                )

            if eventi_fc.empty:
                st.info(
                    "Nessun appuntamento da inserire dal calendario: "
                    "inserisci la lezione a mano."
                )
            else:
                def _label_ev_fc(i) -> str:
                    if i == MANUALE_FC:
                        return "— nessuno, inserisco a mano —"
                    r = eventi_fc.loc[i]
                    return (
                        f"{_fmt_giorno(r['date'])} ore {r['time']} — "
                        f"{r['titolo'] or '(senza titolo)'}"
                    )

                scelta_ev_fc = st.selectbox(
                    "Appuntamento dal calendario",
                    options=list(eventi_fc.index) + [MANUALE_FC],
                    format_func=_label_ev_fc,
                    key="fc_ical_evento",
                )
                if scelta_ev_fc != MANUALE_FC:
                    ev_fc = eventi_fc.loc[scelta_ev_fc]
                    if ev_fc["note"]:
                        st.caption(f"Note: {ev_fc['note']}")

            st.divider()

            noti_fc = pd.DataFrame(columns=["email", "name"])
            if not bookings.empty:
                noti_fc = (
                    bookings.groupby("email", as_index=False)
                    .agg(name=("name", "last"))
                    .sort_values("name")
                )

            opz_fc = ["— nuova persona —"] + list(noti_fc["email"])
            sel_fc = st.selectbox(
                "Persona",
                options=opz_fc,
                format_func=lambda e: (
                    e if e == "— nuova persona —"
                    else f"{noti_fc.loc[noti_fc['email'] == e, 'name'].iloc[0]} ({e})"
                ),
                key="fc_persona",
            )

            if sel_fc != "— nuova persona —":
                fc_email_pre = sel_fc
                fc_name_pre = noti_fc.loc[noti_fc["email"] == sel_fc, "name"].iloc[0]
            else:
                fc_email_pre, fc_name_pre = "", ""

            sfx_fc = sel_fc.replace("@", "_").replace(".", "_")

            # la data va chiesta solo se non arriva dal calendario
            con_data = (
                st.checkbox("Conosco la data", value=True, key="fc_con_data")
                if ev_fc is None else True
            )

            cat_private = categories[categories["mode"] == "privata"]

            if cat_private.empty:
                st.warning(
                    "Nessuna categoria privata. Creane una con modalità «privata» "
                    "in Modifica calendario → Categorie."
                )
                fc_cat = None
            else:
                fc_cat = st.pills(
                    "Categoria",
                    options=list(cat_private["category_id"]),
                    format_func=_nome_cat,
                    selection_mode="single",
                    default=None,
                    key="fc_cat_pills",
                )

            # ---- date ----
            if ev_fc is not None:
                # ora modificabile; la chiave cambia con l'appuntamento
                fc_time = st.time_input(
                    "Ora", value=time.fromisoformat(ev_fc["time"]),
                    step=timedelta(minutes=15),
                    key=f"fc_ical_ora_{ev_fc['uid']}_{ev_fc['date']}",
                )
                giorni_fc = [ev_fc["date"]]
                ora_fc = fc_time.strftime("%H:%M")
            elif con_data:
                ripeti_fc = st.radio(
                    "Quando",
                    options=["singola", "settimanale", "date"],
                    format_func=lambda m: {
                        "singola": "Una data",
                        "settimanale": "Ogni settimana",
                        "date": "Più date",
                    }[m],
                    horizontal=True,
                    key="fc_quando",
                )

                if ripeti_fc == "date":
                    opz_date = [
                        date.today() + timedelta(days=i) for i in range(-60, 366)
                    ]
                    fc_date_multi = st.multiselect(
                        "Date",
                        options=opz_date,
                        format_func=_fmt_giorno,
                        placeholder="Scegli una o più date",
                        key="fc_date_multi",
                    )
                    fc_time = st.time_input(
                        "Ora", value=time(18, 30), step=timedelta(minutes=15),
                        key="fc_time",
                    )
                    giorni_fc = sorted(fc_date_multi)
                else:
                    fd1, fd2 = st.columns(2)
                    fc_date = fd1.date_input("Data", value=date.today(), key="fc_date")
                    fc_time = fd2.time_input(
                        "Ora", value=time(18, 30), step=timedelta(minutes=15),
                        key="fc_time",
                    )
                    if ripeti_fc == "settimanale":
                        n_sett_fc = st.number_input(
                            "Numero di settimane", min_value=1, max_value=52,
                            value=4, key="fc_n_sett",
                        )
                        giorni_fc = [
                            fc_date + timedelta(weeks=i) for i in range(int(n_sett_fc))
                        ]
                    else:
                        giorni_fc = [fc_date]

                ora_fc = fc_time.strftime("%H:%M")
            else:
                giorni_fc = [date.today()]
                ora_fc = ""
                st.caption("Senza data userò la data di oggi come riferimento.")

            fc1, fc2 = st.columns(2)
            fc_name = fc1.text_input(
                "Nome e cognome", value=fc_name_pre, key=f"fc_name_{sfx_fc}"
            )
            fc_email = fc2.text_input(
                "Email", value=fc_email_pre, key=f"fc_email_{sfx_fc}"
            )
            if fc2.checkbox(SENZA_EMAIL, key=f"fc_no_email_{sfx_fc}"):
                fc_email = _email_studio(fc_name)
                fc2.caption(f"Userò {fc_email}")
            fc_note = st.text_input(
                "Nota (facoltativa)",
                placeholder="es. lezione privata, sostituzione",
                key="fc_note",
            )

            # ---- riepilogo ----
            if fc_cat is None:
                st.info("Scegli una categoria per vedere il riepilogo e registrare.")
            else:
                cat_fc = categories[categories["category_id"] == fc_cat].iloc[0]
                titolo = cat_fc["name"]
                if fc_note.strip():
                    titolo = f"{titolo} ({fc_note.strip()})"
                n_fc = len(giorni_fc)

                email_fc = data.norm_email(fc_email)
                saldo_fc = None
                if "@" in email_fc:
                    saldi_fc = data.balances_all(
                        payments, bookings, lessons, categories
                    )
                    m_fc = saldi_fc[
                        (saldi_fc["email"] == email_fc)
                        & (saldi_fc["category_id"] == fc_cat)
                    ]
                    saldo_fc = int(m_fc["saldo"].iloc[0]) if not m_fc.empty else 0

                if n_fc == 0:
                    date_txt = "**Date:** nessuna data selezionata"
                elif n_fc == 1:
                    date_txt = (
                        f"**Data:** {_fmt_giorno(giorni_fc[0])}"
                        + (f" ore {ora_fc}" if ora_fc else " (data non nota, uso oggi)")
                    )
                else:
                    date_txt = (
                        f"**Date ({n_fc}), ore {ora_fc}:**  \n"
                        + "  \n".join(f"· {_fmt_giorno(g)}" for g in giorni_fc)
                    )

                prezzo_singola_fc = float(cat_fc["price_single"])
                prezzo_pack_fc = float(cat_fc["price_package"])
                crediti_pack_fc = int(cat_fc["package_credits"])

                costi_fc = f"**Lezione singola:** € {prezzo_singola_fc:.2f}"
                if crediti_pack_fc and prezzo_pack_fc:
                    costi_fc += (
                        f"  \n**Pacchetto:** € {prezzo_pack_fc:.2f} "
                        f"per {crediti_pack_fc} lezioni"
                    )
                if n_fc > 1:
                    costi_fc += (
                        f"  \n**Valore delle lezioni:** {n_fc} × "
                        f"€ {prezzo_singola_fc:.2f} = "
                        f"€ {n_fc * prezzo_singola_fc:.2f}"
                    )
                if saldo_fc is not None and saldo_fc - n_fc < 0:
                    da_saldare_fc = abs(saldo_fc - n_fc)
                    costi_fc += (
                        f"  \n**Da saldare dopo queste lezioni:** {da_saldare_fc} × "
                        f"€ {prezzo_singola_fc:.2f} = "
                        f"**€ {da_saldare_fc * prezzo_singola_fc:.2f}**"
                    )

                with st.container(border=True):
                    st.markdown("**Riepilogo**")
                    st.markdown(
                        f"**Persona:** {fc_name.strip() or '—'}  \n"
                        f"**Email:** {email_fc or '—'}  \n"
                        f"**Lezione:** {titolo}  \n"
                        f"{date_txt}  \n"
                        + (
                            f"**Saldo {cat_fc['name']}:** {saldo_fc} → "
                            f"**{saldo_fc - n_fc}**"
                            if saldo_fc is not None
                            else "**Saldo:** inserisci l'email per vederlo"
                        )
                    )
                    st.divider()
                    st.markdown(costi_fc)

                etichetta_btn = (
                    "Registra presenza" if n_fc <= 1
                    else f"Registra {n_fc} lezioni private"
                )
                if st.button(etichetta_btn, type="primary", key="fc_registra"):
                    if "@" not in fc_email:
                        st.error("Email non valida.")
                    elif not fc_name.strip():
                        st.error("Inserisci il nome.")
                    elif n_fc == 0:
                        st.error("Scegli almeno una data.")
                    else:
                        creati, errori = [], []
                        for g in giorni_fc:
                            try:
                                lid_fc = data.add_lesson(
                                    date_str=g.isoformat(),
                                    time_str=ora_fc,
                                    title=titolo,
                                    teacher="",
                                    capacity=1,
                                    mode=cat_fc["mode"],
                                    location=cat_fc["location"],
                                    category_id=fc_cat,
                                )
                                data.add_manual_booking(lid_fc, fc_name, fc_email)
                                creati.append(_fmt_giorno(g))
                            except Exception as exc:
                                errori.append(f"{_fmt_giorno(g)}: {exc}")

                        if creati:
                            saldo = data.balance_live(fc_email, fc_cat)
                            st.success(
                                f"Registrate {len(creati)} lezioni private per "
                                f"{fc_name}. Saldo {cat_fc['name']}: {saldo}."
                            )
                        if errori:
                            st.error("Alcune lezioni non sono state registrate:")
                            st.write("\n".join(f"- {e}" for e in errori))
                        if creati and not errori:
                            st.rerun()

    # ---------- presenza senza prenotazione ----------
    with st.expander("➕  Aggiungi presenza per lezione senza prenotazione"):
        st.caption(
            "Per chi si è presentato senza prenotare. "
            "La lezione viene scalata dal suo saldo."
        )

        recenti = (
            lessons[lessons["date"] >= date.today() - timedelta(days=30)]
            if not lessons.empty else lessons
        )
        if not recenti.empty:
            recenti = recenti.sort_values("date", ascending=False)

        if recenti.empty:
            st.info("Nessuna lezione disponibile.")
        else:
            noti = pd.DataFrame(columns=["email", "name"])
            if not bookings.empty:
                noti = (
                    bookings.groupby("email", as_index=False)
                    .agg(name=("name", "last"))
                    .sort_values("name")
                )

            opz_noti = ["— nuova persona —"] + list(noti["email"])
            sel_pres = st.selectbox(
                "Persona",
                options=opz_noti,
                format_func=lambda e: (
                    e if e == "— nuova persona —"
                    else f"{noti.loc[noti['email'] == e, 'name'].iloc[0]} ({e})"
                ),
                key="pres_persona",
            )

            if sel_pres != "— nuova persona —":
                pres_email_pre = sel_pres
                pres_name_pre = noti.loc[noti["email"] == sel_pres, "name"].iloc[0]
            else:
                pres_email_pre, pres_name_pre = "", ""

            sfx = sel_pres.replace("@", "_").replace(".", "_")

            def _label_pres(lid: str) -> str:
                r = recenti[recenti["lesson_id"] == lid].iloc[0]
                return f"{r['title']} · {r['date'].strftime('%d/%m/%Y')} ore {r['time']}"

            with st.form("nuova_presenza"):
                lid_pres = st.selectbox(
                    "Lezione",
                    options=list(recenti["lesson_id"]),
                    format_func=_label_pres,
                    key="pres_lezione",
                )
                pc1, pc2 = st.columns(2)
                pres_name = pc1.text_input(
                    "Nome e cognome", value=pres_name_pre, key=f"pres_name_{sfx}"
                )
                pres_email = pc2.text_input(
                    "Email", value=pres_email_pre, key=f"pres_email_{sfx}"
                )
                if pc2.checkbox(SENZA_EMAIL, key=f"pres_no_email_{sfx}"):
                    pres_email = _email_studio(pres_name)
                ok_pres = st.form_submit_button("Aggiungi presenza", type="primary")

            if ok_pres:
                if "@" not in pres_email:
                    st.error("Email non valida.")
                elif not pres_name.strip():
                    st.error("Inserisci il nome.")
                elif data.already_booked(lid_pres, pres_email):
                    st.warning("Questa persona risulta già iscritta a questa lezione.")
                else:
                    lez = recenti[recenti["lesson_id"] == lid_pres].iloc[0]
                    bid = data.add_manual_booking(lid_pres, pres_name, pres_email)
                    saldo = data.balance_live(pres_email, str(lez["category_id"]))
                    st.success(
                        f"Presenza {bid} registrata per {pres_name}. "
                        f"Saldo {lez['title']}: {saldo}."
                    )
                    st.rerun()

    st.divider()

    # ---------- prenotazioni ----------
    if bookings.empty:
        st.info("Nessuna prenotazione.")
        merged = pd.DataFrame()
    else:
        merged = bookings.merge(lessons, on="lesson_id", how="left")
        merged["date"] = pd.to_datetime(merged["date"], errors="coerce")
        merged = merged.sort_values(["date", "time", "timestamp"], na_position="last")
        active = merged[merged["status"] != "cancelled"]
        oggi = pd.Timestamp(date.today())

        c1, c2, c3 = st.columns(3)
        c1.metric("Confermate", len(active))
        c2.metric("Annullate", len(merged) - len(active))
        c3.metric(
            "Future", int((active["date"] >= oggi).sum()) if not active.empty else 0
        )

        st.subheader("Filtra")
        f1, f3 = st.columns([2, 1])
        periodo = f1.selectbox(
            "Periodo",
            options=["questa_settimana", "prossima_settimana", "oggi", "giorno",
                     "future", "tutte"],
            format_func=lambda p: {
                "questa_settimana": "Questa settimana",
                "prossima_settimana": "Prossima settimana",
                "oggi": "Oggi",
                "giorno": "Un giorno preciso",
                "future": "Tutte le future",
                "tutte": "Tutte, anche passate",
            }[p],
            key="pren_periodo",
        )

        solo_attive = f3.checkbox(
            "Solo confermate", value=True, key="pren_solo_attive"
        )

        filtro_cat = st.pills(
            "Categoria (nessuna selezionata = tutte)",
            options=list(categories["category_id"]) if not categories.empty else [],
            format_func=_nome_cat,
            selection_mode="single",
            default=None,
            key="pren_categoria_pills",
        )

        giorno_sel = None
        if periodo == "giorno":
            giorno_sel = st.date_input("Giorno", value=date.today(), key="pren_giorno")

        d_oggi = date.today()
        dom = pd.Timestamp(d_oggi + timedelta(days=6 - d_oggi.weekday()))

        vp = active if solo_attive else merged
        if periodo == "future":
            vp = vp[vp["date"] >= oggi]
        elif periodo == "oggi":
            vp = vp[vp["date"] == oggi]
        elif periodo == "questa_settimana":
            vp = vp[(vp["date"] >= oggi) & (vp["date"] <= dom)]
        elif periodo == "prossima_settimana":
            vp = vp[(vp["date"] > dom) & (vp["date"] <= dom + pd.Timedelta(days=7))]
        elif periodo == "giorno":
            vp = vp[vp["date"] == pd.Timestamp(giorno_sel)]

        if filtro_cat is not None and "category_id" in vp.columns:
            vp = vp[vp["category_id"].astype(str) == filtro_cat]

        st.caption(f"{len(vp)} prenotazioni")

        if vp.empty:
            st.info("Nessuna prenotazione con questi filtri.")
        else:
            st.markdown("**Per lezione**")
            per_lezione = (
                vp.groupby(["date", "time", "title"], dropna=False)
                .size()
                .reset_index(name="prenotati")
                .sort_values(["date", "time"])
            )
            st.dataframe(per_lezione, use_container_width=True, hide_index=True)

            st.markdown("**Dettaglio**")
            colonne = [
                c for c in ["date", "time", "title", "name", "email",
                            "booking_id", "timestamp", "status"]
                if c in vp.columns
            ]
            st.dataframe(vp[colonne], use_container_width=True, hide_index=True)
            st.download_button(
                "Scarica CSV",
                vp.to_csv(index=False).encode("utf-8"),
                file_name=f"prenotazioni_{date.today().isoformat()}.csv",
                mime="text/csv", key="dl_pren",
            )

    # ---------- annulla ----------
    st.divider()
    st.subheader("Annulla una prenotazione")

    annullabili = (
        merged[merged["status"] != "cancelled"].copy()
        if not merged.empty else pd.DataFrame()
    )
    if not annullabili.empty:
        annullabili = annullabili.sort_values("date", na_position="last")

    if annullabili.empty:
        st.info("Nessuna prenotazione attiva.")
    else:
        def _label_annulla(bid: str) -> str:
            r = annullabili[annullabili["booking_id"] == bid].iloc[0]
            giorno = (
                r["date"].strftime("%d/%m/%Y")
                if pd.notna(r.get("date")) else "data ignota"
            )
            return (
                f"{r['name']} — {r.get('title', '?')} — "
                f"{giorno} ore {r.get('time', '')}"
            )

        bid_annulla = st.selectbox(
            "Prenotazione",
            options=list(annullabili["booking_id"]),
            format_func=_label_annulla,
            key="pren_sel_annulla",
        )
        avvisa = st.checkbox(
            "Invia email di annullamento", value=True, key="pren_avvisa"
        )
        conferma_ann = st.checkbox(
            "Seleziona la casella se sei sicura di voler cancellare",
            key="pren_conferma",
        )

        if st.button("Annulla", type="primary", key="pren_btn") and conferma_ann:
            r = annullabili[annullabili["booking_id"] == bid_annulla].iloc[0]
            if data.cancel_booking(bid_annulla):
                st.success(f"Prenotazione di {r['name']} annullata.")
                if avvisa:
                    try:
                        mailer.send_cancellation(
                            to=r["email"],
                            name=r["name"],
                            title=r.get("title", ""),
                            date_str=(
                                r["date"].strftime("%d/%m/%Y")
                                if pd.notna(r.get("date")) else ""
                            ),
                            time_str=r.get("time", ""),
                        )
                    except Exception:
                        st.warning("Annullata, ma l'email non è partita.")
                st.rerun()
            else:
                st.error("Prenotazione non trovata.")

# =============================================================
# PERSONE E PAGAMENTI
# =============================================================
with tab_persone:
    balances = data.balances_all(payments, bookings, lessons, categories)

    # ---------- da incassare ----------
    st.subheader("Da incassare")
    if balances.empty:
        st.info("Nessun dato.")
        debtors = pd.DataFrame()
    else:
        debtors = balances[balances["saldo"] < 0]
        c1, c2 = st.columns(2)
        c1.metric("Da saldare", len(debtors))
        c2.metric(
            "Lezioni non saldate",
            int(-debtors["saldo"].sum()) if not debtors.empty else 0,
        )
        if debtors.empty:
            st.success("Tutti i saldi sono in pari.")
        else:
            dv = debtors.copy()
            dv["da_saldare"] = -dv["saldo"]
            st.dataframe(
                dv[["name", "categoria", "usati", "da_saldare", "email"]].rename(
                    columns={
                        "name": "persona",
                        "usati": "lezioni usate",
                        "da_saldare": "da saldare",
                    }
                ),
                use_container_width=True, hide_index=True,
            )

    # ---------- tutti i saldi ----------
    st.divider()
    st.subheader("Tutti i saldi")

    if balances.empty:
        st.info("Nessun dato.")
    else:
        st.dataframe(
            balances[["name", "categoria", "acquistati", "usati", "extra",
                      "saldo", "coperto_fino", "email"]]
            .rename(columns={
                "name": "persona",
                "usati": "lezioni usate",
                "extra": "registrazioni",
                "coperto_fino": "coperto fino a",
            }),
            use_container_width=True, hide_index=True,
        )

    # ---------- registra pagamento ----------
    st.divider()
    st.subheader("Registra un pagamento")

    PAG_WIDGETS = (
        "sel_utente", "pag_tipo", "pag_method", "pag_date", "pag_note", "pag_avvisa",
    )
    PAG_PREFISSI = (
        "pag_email_", "pag_name_", "pag_credits_", "pag_amount_", "pag_cat_",
        "pag_mese_",
    )

    def _reset_pagamento():
        """Svuota tutti i campi del form di pagamento."""
        for k in list(st.session_state.keys()):
            if k in PAG_WIDGETS or str(k).startswith(PAG_PREFISSI):
                del st.session_state[k]

    @st.dialog("Conferma pagamento")
    def _conferma_pagamento():
        p = st.session_state.get("pag_pending")
        if not p:
            st.info("Nessun pagamento da confermare.")
            return

        periodico = bool(p.get("period_from"))
        parola = "lezione" if p["credits"] == 1 else "lezioni"
        saldo_dopo = p["saldo_prima"] + p["credits"]
        riga_cosa = (
            f"**Periodico:** "
            f"{data.testo_copertura(p['period_from'], p['period_months'])}  \n"
            if periodico
            else f"**Lezioni:** {p['credits']} {parola}  \n"
        )
        with st.container(border=True):
            st.markdown(
                f"**{p['name'] or '—'}**  \n{p['email']}\n\n"
                f"**Categoria:** {p['categoria']}  \n"
                + riga_cosa
                + f"**Importo:** € {p['amount']:.2f}  \n"
                f"**Metodo:** {p['method']}  \n"
                f"**Data:** {p['date_txt']}"
                + (f"  \n**Nota:** {p['note']}" if p["note"] else "")
            )
            if periodico:
                st.markdown(
                    "Nei mesi coperti le lezioni di questa categoria "
                    "non scalano il saldo."
                )
            else:
                st.markdown(f"**Saldo:** {p['saldo_prima']} → **{saldo_dopo}**")
            st.caption(
                "Verrà inviata la mail di conferma."
                if p["avvisa"] else "Nessuna mail verrà inviata."
            )

        c_ok, c_no = st.columns(2)
        conferma_pag = c_ok.button(
            "Conferma e registra", type="primary",
            use_container_width=True, key="pag_dlg_ok",
        )
        annulla_pag = c_no.button(
            "Annulla", use_container_width=True, key="pag_dlg_no",
        )

        if annulla_pag:
            st.session_state.pop("pag_pending", None)
            st.rerun()

        if conferma_pag:
            # pop: un secondo click non trova più nulla da registrare
            p = st.session_state.pop("pag_pending", None)
            if p is None:
                st.rerun()

            esito = []
            pid = None
            try:
                pid = data.add_payment(
                    email=p["email"], name=p["name"], category_id=p["category_id"],
                    credits=p["credits"], amount_eur=p["amount"],
                    date_str=p["date"], method=p["method"], note=p["note"],
                    period_from=p.get("period_from", ""),
                    period_months=p.get("period_months", 0),
                )
            except Exception as exc:
                esito.append(("error", f"Pagamento NON registrato: {exc}"))

            if pid:
                periodo_txt = data.testo_copertura(
                    p.get("period_from", ""), p.get("period_months", 0)
                )
                saldo = data.balance_live(p["email"], p["category_id"])
                esito.append((
                    "success",
                    f"Pagamento {pid} registrato per {p['name'] or p['email']}. "
                    + (
                        f"{p['categoria']} coperto per {periodo_txt}."
                        if periodo_txt
                        else f"Saldo {p['categoria']}: {saldo} lezioni."
                    ),
                ))

                if p["avvisa"]:
                    try:
                        if periodo_txt:
                            mailer.send_periodic_receipt(
                                to=p["email"], name=p["name"] or p["email"],
                                categoria=p["categoria"], periodo=periodo_txt,
                                amount_eur=p["amount"], method=p["method"],
                            )
                        else:
                            mailer.send_payment_receipt(
                                to=p["email"], name=p["name"] or p["email"],
                                categoria=p["categoria"], credits=p["credits"],
                                amount_eur=p["amount"], saldo=saldo,
                                method=p["method"],
                            )
                        esito.append(("caption", "Mail di conferma inviata."))
                    except Exception as exc:
                        esito.append((
                            "warning",
                            f"Pagamento salvato, ma la mail non è partita: {exc}",
                        ))

                _reset_pagamento()

            st.session_state.pag_esito = esito
            st.rerun()

    for livello, testo in st.session_state.pop("pag_esito", []):
        getattr(st, livello)(testo)

    if balances.empty:
        coppie = []
    else:
        coppie = list(
            balances[["email", "name", "categoria", "category_id", "saldo"]]
            .itertuples(index=False)
        )

    opzioni = ["— nuovo utente —"] + [f"{c.email}||{c.category_id}" for c in coppie]
    mappa_coppie = {f"{c.email}||{c.category_id}": c for c in coppie}

    def _label_coppia(key: str) -> str:
        if key == "— nuovo utente —":
            return key
        c = mappa_coppie[key]
        return f"{c.name or c.email} — {c.categoria}  ·  saldo {c.saldo}"

    sel_key = st.selectbox(
        "Persona e categoria",
        options=opzioni,
        format_func=_label_coppia,
        key="sel_utente",
        help="Seleziona per precompilare persona, categoria e importo.",
    )

    if sel_key != "— nuovo utente —":
        scelta = mappa_coppie[sel_key]
        pre_email = scelta.email
        pre_name = scelta.name
        pre_cat = scelta.category_id
        pre_saldo = int(scelta.saldo)
    else:
        pre_email, pre_name, pre_cat, pre_saldo = "", "", "", 0

    suffix = sel_key.replace("@", "_").replace(".", "_").replace("|", "_")

    if categories.empty:
        st.warning("Crea prima almeno una categoria.")
    else:
        tipo = st.radio(
            "Tipo",
            options=["pacchetto", "singola", "periodico", "personalizzato", "prova"],
            format_func=lambda t: {
                "pacchetto": "Pacchetto",
                "singola": "Lezione singola",
                "periodico": "📅 Periodico",
                "personalizzato": "Personalizzato",
                "prova": "🎁 Lezione prova gratuita",
            }[t],
            horizontal=True,
            key="pag_tipo",
        )

        # ---- lezione prova ----
        if tipo == "prova":
            if not pre_email:
                st.warning("Seleziona prima la persona qui sopra.")
            else:
                mie = data.bookings_of(pre_email, bookings, lessons)
                mie = (
                    mie[mie["category_id"].astype(str) != ""]
                    if not mie.empty else mie
                )

                if mie.empty:
                    st.warning("Questa persona non ha prenotazioni registrate.")
                else:
                    def _label_prova(bid: str) -> str:
                        r = mie[mie["booking_id"] == bid].iloc[0]
                        giorno = (
                            r["date"].strftime("%d/%m/%Y")
                            if pd.notna(r.get("date")) else "?"
                        )
                        return f"{r['title']} · {giorno} · {r.get('time', '')}"

                    bid_sel = st.selectbox(
                        "Lezione da regalare",
                        options=list(mie["booking_id"]),
                        format_func=_label_prova,
                        key=f"prova_bid_{suffix}",
                    )
                    r = mie[mie["booking_id"] == bid_sel].iloc[0]
                    cat_prova = categories[
                        categories["category_id"] == str(r["category_id"])
                    ]

                    if cat_prova.empty:
                        st.error("La categoria di questa lezione non esiste più.")
                    else:
                        cp = cat_prova.iloc[0]
                        giorno_txt = (
                            r["date"].strftime("%d/%m/%Y")
                            if pd.notna(r.get("date")) else "?"
                        )
                        st.info(
                            f"Regali **{cp['name']}** del {giorno_txt} "
                            f"alle {r.get('time', '')} — 1 credito gratuito."
                        )
                        avvisa_prova = st.checkbox(
                            "Invia mail di benvenuto", value=True, key="prova_avvisa"
                        )
                        if st.button(
                            "Registra lezione prova", type="primary", key="prova_btn"
                        ):
                            pid = data.add_payment(
                                email=pre_email, name=pre_name,
                                category_id=str(r["category_id"]),
                                credits=1, amount_eur=0.0,
                                date_str=date.today().isoformat(),
                                method="Omaggio", note="lezione prova",
                            )
                            saldo = data.balance_live(
                                pre_email, str(r["category_id"])
                            )
                            st.success(
                                f"Lezione prova {pid} registrata. "
                                f"Saldo {cp['name']}: {saldo}."
                            )
                            if avvisa_prova:
                                try:
                                    mailer.send_trial_gift(
                                        to=pre_email,
                                        name=pre_name or pre_email,
                                        categoria=cp["name"],
                                        date_str=giorno_txt,
                                        time_str=str(r.get("time", "")),
                                        price_single=float(cp["price_single"]),
                                        price_package=float(cp["price_package"]),
                                        package_credits=int(cp["package_credits"]),
                                        pay_base=PAYPAL,
                                    )
                                    st.caption("Mail di benvenuto inviata.")
                                except Exception as exc:
                                    st.warning(
                                        f"Registrata, ma la mail non è partita: {exc}"
                                    )

        # ---- pagamento normale ----
        else:
            if tipo == "periodico":
                # solo le categorie che prevedono il pagamento periodico
                lista_cat_pag = list(
                    categories.loc[
                        (categories["price_periodic"] > 0)
                        & (categories["period_months"] > 0),
                        "category_id",
                    ]
                )
            else:
                lista_cat_pag = list(categories["category_id"])

            pag_cat = (
                st.pills(
                    "Categoria acquistata",
                    options=lista_cat_pag,
                    format_func=_nome_cat,
                    selection_mode="single",
                    default=None,
                    key=f"pag_cat_{suffix}_{tipo == 'periodico'}",
                )
                if lista_cat_pag else None
            )

            if not lista_cat_pag:
                st.warning(
                    "Nessuna categoria con pagamento periodico. Attivalo in "
                    "Modifica calendario → Categorie."
                )
            elif pag_cat is None:
                st.info("Scegli la categoria acquistata.")
            else:
                cat_row = categories[categories["category_id"] == pag_cat].iloc[0]
                n_mesi_cat = int(cat_row["period_months"])

                listino = []
                if float(cat_row["price_single"]) > 0:
                    listino.append(f"singola € {cat_row['price_single']:.2f}")
                if float(cat_row["price_package"]) > 0 and int(cat_row["package_credits"]) > 0:
                    listino.append(
                        f"pacchetto € {cat_row['price_package']:.2f} "
                        f"per {int(cat_row['package_credits'])} lezioni"
                    )
                if float(cat_row["price_periodic"]) > 0 and n_mesi_cat > 0:
                    listino.append(
                        f"periodico € {cat_row['price_periodic']:.2f} "
                        f"per {n_mesi_cat} {'mese' if n_mesi_cat == 1 else 'mesi'}"
                    )
                st.caption("Listino: " + (" · ".join(listino) or "nessun prezzo"))

                if tipo == "pacchetto":
                    pre_credits = int(cat_row["package_credits"]) or 1
                    pre_amount = float(cat_row["price_package"])
                elif tipo == "singola":
                    pre_credits = abs(pre_saldo) if pre_saldo < 0 else 1
                    pre_amount = float(cat_row["price_single"]) * pre_credits
                elif tipo == "periodico":
                    pre_credits = 0
                    pre_amount = float(cat_row["price_periodic"])
                else:
                    pre_credits, pre_amount = 1, 0.0

                # mesi tra cui scegliere l'inizio del periodico: da 2 mesi fa a 12 avanti
                oggi_m = date.today()
                base_m = oggi_m.year * 12 + oggi_m.month - 1
                opz_mesi = [
                    f"{(base_m + i) // 12:04d}-{(base_m + i) % 12 + 1:02d}"
                    for i in range(-2, 13)
                ]

                if PAYPAL and pre_amount:
                    st.markdown(
                        f"**Link da inviare:** `{PAYPAL}/{pre_amount:.2f}EUR`"
                    )

                with st.form("nuovo_pagamento"):
                    c1, c2 = st.columns(2)
                    p_email = c1.text_input(
                        "Email", value=pre_email, key=f"pag_email_{suffix}"
                    )
                    p_name = c2.text_input(
                        "Nome", value=pre_name, key=f"pag_name_{suffix}"
                    )
                    if c1.checkbox(SENZA_EMAIL, key=f"pag_no_email_{suffix}"):
                        p_email = _email_studio(p_name)
                    c3, c4, c5 = st.columns(3)
                    if tipo == "periodico":
                        p_mese = c3.selectbox(
                            "Mese di inizio",
                            options=opz_mesi,
                            index=2,  # mese corrente
                            format_func=data.nome_mese,
                            key=f"pag_mese_{suffix}_{pag_cat}",
                        )
                        p_credits = 0
                    else:
                        p_mese = ""
                        p_credits = c3.number_input(
                            "Lezioni acquistate", min_value=1, value=pre_credits,
                            step=1, key=f"pag_credits_{suffix}_{pag_cat}_{tipo}",
                        )
                    p_amount = c4.number_input(
                        "Importo €", min_value=0.0, value=pre_amount,
                        step=5.0, key=f"pag_amount_{suffix}_{pag_cat}_{tipo}",
                    )
                    p_method = c5.selectbox(
                        "Metodo",
                        ["PayPal", "Bonifico", "Contanti", "Satispay", "Altro"],
                        key="pag_method",
                    )
                    p_date = st.date_input(
                        "Data pagamento", value=date.today(), key="pag_date"
                    )
                    p_note = st.text_input("Nota (facoltativa)", key="pag_note")
                    avvisa_pag = st.checkbox(
                        "Invia mail di conferma", value=True, key="pag_avvisa"
                    )
                    if tipo == "periodico":
                        st.caption(
                            f"Durata: {n_mesi_cat} "
                            f"{'mese' if n_mesi_cat == 1 else 'mesi'} dal mese di inizio."
                        )
                    ok = st.form_submit_button("Rivedi e conferma", type="primary")

                if ok:
                    if "@" not in p_email:
                        st.error("Email non valida.")
                    else:
                        email_n = data.norm_email(p_email)
                        match = (
                            balances[
                                (balances["email"] == email_n)
                                & (balances["category_id"] == pag_cat)
                            ]
                            if not balances.empty else balances
                        )
                        st.session_state.pag_pending = {
                            "email": email_n,
                            "name": p_name.strip(),
                            "category_id": pag_cat,
                            "categoria": cat_row["name"],
                            "credits": int(p_credits),
                            "amount": float(p_amount),
                            "method": p_method,
                            "date": p_date.isoformat(),
                            "date_txt": p_date.strftime("%d/%m/%Y"),
                            "note": p_note.strip(),
                            "avvisa": bool(avvisa_pag),
                            "period_from": p_mese if tipo == "periodico" else "",
                            "period_months": (
                                n_mesi_cat if tipo == "periodico" else 0
                            ),
                            "saldo_prima": (
                                int(match["saldo"].iloc[0]) if not match.empty else 0
                            ),
                        }
                        _conferma_pagamento()

    st.divider()
    st.subheader("Storico pagamenti")
    if payments.empty:
        st.info("Nessun pagamento registrato.")
    else:
        vista_pag = payments.copy()
        if not categories.empty:
            nomi = dict(zip(categories["category_id"], categories["name"]))
            vista_pag["categoria"] = vista_pag["category_id"].map(nomi).fillna("—")
        st.metric("Incassato totale", f"€ {payments['amount_eur'].sum():,.2f}")
        st.dataframe(vista_pag, use_container_width=True, hide_index=True)
        if not balances.empty:
            st.download_button(
                "Scarica saldi CSV",
                balances.to_csv(index=False).encode("utf-8"),
                file_name=f"saldi_{date.today().isoformat()}.csv",
                mime="text/csv", key="dl_saldi",
            )

# =============================================================
# GESTIONE REGISTRAZIONI
# =============================================================
with tab_rec:
    nomi_cat = (
        dict(zip(categories["category_id"].astype(str), categories["name"]))
        if not categories.empty else {}
    )

    def _invia_registrazione(destinatari, categoria, giorno, link, altri=False):
        barra = st.progress(0.0)
        inviate, fallite = [], []
        for i, (email, nome) in enumerate(destinatari, 1):
            try:
                if altri:
                    mailer.send_recording_share(
                        to=email, name=nome or email, categoria=categoria,
                        date_str=giorno, link=link,
                    )
                else:
                    mailer.send_recording(
                        to=email, categoria=categoria, date_str=giorno, link=link,
                    )
                inviate.append((email, nome))
            except Exception as exc:
                fallite.append(f"{nome} ({email}): {exc}")
            barra.progress(i / len(destinatari))
        if inviate:
            st.success(f"Inviate {len(inviate)} mail.")
        if fallite:
            st.error("Non inviate:")
            st.write("\n".join(f"- {f}" for f in fallite))
        return inviate

    def _avvisa_fine_pacchetto(inviati, cat_id, saldi_prima):
        """Invita a riacquistare chi, con questo invio, ha esaurito il pacchetto
        di registrazioni (saldo passato da 1 a 0)."""
        try:
            if cat_id not in list(data.load_recording_packages()):
                return
        except Exception:
            return
        cat = categories[categories["category_id"] == cat_id]
        if cat.empty:
            return
        c = cat.iloc[0]
        prezzo = float(c["price_package"])
        crediti = int(c["package_credits"])
        if prezzo <= 0 or crediti <= 0:
            return
        link = f"{PAYPAL}/{prezzo:.2f}EUR" if PAYPAL else ""

        avvisati, fallite = [], []
        for email, nome in inviati:
            if saldi_prima.get((data.norm_email(email), cat_id), 0) != 1:
                continue
            try:
                mailer.send_package_finished(
                    to=email, name=nome or email, categoria=c["name"],
                    credits=crediti, price=prezzo, pay_link=link,
                )
                avvisati.append(nome or email)
            except Exception as exc:
                fallite.append(f"{nome or email}: {exc}")
        if avvisati:
            st.caption(
                "Pacchetto terminato, mail di invito inviata a: "
                + ", ".join(avvisati)
            )
        if fallite:
            st.warning(
                "Mail di fine pacchetto non inviata a: " + "; ".join(fallite)
            )

    reg = None

    # ---------- carica il link ----------
    with st.container(border=True):
        st.subheader("Carica una registrazione")

        recordings = data.load_recordings()
        con_link = set(recordings["lesson_id"]) if not recordings.empty else set()

        if lessons.empty:
            st.info("Nessuna lezione in calendario.")
        else:
            solo_online = st.checkbox(
                "Solo lezioni online", value=True, key="rec_solo_online"
            )
            passate = lessons[lessons["date"] <= date.today()]
            if solo_online:
                passate = passate[passate["mode"] == "online"]
            passate = passate.sort_values(["date", "time"], ascending=False)

            if passate.empty:
                st.info("Nessuna lezione passata con questi filtri.")
            else:
                def _label_rec(lid: str) -> str:
                    r = passate[passate["lesson_id"] == lid].iloc[0]
                    segno = " · ✅ link caricato" if lid in con_link else ""
                    return (
                        f"{r['title']} · {r['date'].strftime('%d/%m/%Y')} "
                        f"ore {r['time']}{segno}"
                    )

                with st.form("rec_link"):
                    rec_lid = st.selectbox(
                        "Lezione",
                        options=list(passate["lesson_id"]),
                        format_func=_label_rec,
                        key="rec_lezione",
                    )
                    rec_link = st.text_input(
                        "Link YouTube",
                        placeholder="https://youtu.be/...",
                        key="rec_link_input",
                    )
                    salva_link = st.form_submit_button("Salva link", type="primary")

                if salva_link:
                    link = rec_link.strip()
                    if not link.startswith("http") or "youtu" not in link:
                        st.error("Inserisci un link YouTube valido.")
                    else:
                        try:
                            data.set_recording(rec_lid, link)
                            st.success(
                                "Link salvato."
                                + (" Ha sostituito quello precedente."
                                   if rec_lid in con_link else "")
                            )
                            recordings = data.load_recordings()
                        except Exception as exc:
                            st.error(f"Link non salvato: {exc}")

        if recordings.empty:
            st.caption("Nessuna registrazione caricata.")
        else:
            reg = recordings.merge(lessons, on="lesson_id", how="left")
            reg["categoria"] = (
                reg["category_id"].astype(str).map(nomi_cat).fillna(reg["title"])
            )
            reg["giorno"] = reg["date"].map(
                lambda d: d.strftime("%d/%m/%Y") if pd.notna(d) else "?"
            )
            reg = reg.sort_values(
                ["date", "time"], ascending=False, na_position="last"
            )

            st.markdown("**Registrazioni caricate**")
            st.dataframe(
                reg[["giorno", "time", "categoria", "url"]],
                column_config={
                    "giorno": "data",
                    "time": "ora",
                    "url": st.column_config.LinkColumn("link"),
                },
                use_container_width=True, hide_index=True,
            )

    def _label_reg(lid: str) -> str:
        r = reg[reg["lesson_id"] == lid].iloc[0]
        return f"{r['categoria']} · {r['giorno']} ore {r['time']}"

    # ---------- invio ai presenti live ----------
    with st.container(border=True):
        st.subheader("Invia la registrazione ai presenti LIVE")

        if reg is None:
            st.info("Carica prima una registrazione.")
        else:
            lid_live = st.selectbox(
                "Registrazione",
                options=list(reg["lesson_id"]),
                format_func=_label_reg,
                key="rec_live_lez",
            )

            if st.button("Genera lista partecipanti", type="primary", key="rec_live_gen"):
                st.session_state.rec_live_attiva = lid_live

            # la lista resta visibile solo per la registrazione per cui è stata generata
            if st.session_state.get("rec_live_attiva") == lid_live:
                r_live = reg[reg["lesson_id"] == lid_live].iloc[0]

                if bookings.empty:
                    iscritti = pd.DataFrame(columns=["booking_id", "name", "email"])
                else:
                    iscritti = (
                        bookings[
                            (bookings["lesson_id"] == lid_live)
                            & (bookings["status"] != "cancelled")
                        ]
                        .drop_duplicates(subset="email")
                        .sort_values("name")
                    )

                st.divider()
                st.markdown(f"**{r_live['categoria']} del {r_live['giorno']}**")

                inviata_il = str(r_live.get("live_sent_at", "") or "").strip()
                if inviata_il and inviata_il.lower() != "nan":
                    quando = pd.to_datetime(inviata_il, errors="coerce")
                    quando_txt = (
                        quando.strftime("%d/%m/%Y alle %H:%M")
                        if pd.notna(quando) else inviata_il
                    )
                    st.warning(
                        f"⚠️ Questa registrazione è già stata inviata ai presenti "
                        f"il {quando_txt}."
                    )

                st.caption(
                    f"Oggetto: La registrazione di {r_live['categoria']} "
                    f"del {r_live['giorno']} è online"
                )

                if iscritti.empty:
                    st.info("Nessuna prenotazione attiva per questa lezione.")
                else:
                    with st.form(f"rec_invio_{lid_live}"):
                        selezionati = []
                        for r in iscritti.itertuples(index=False):
                            chk = st.checkbox(
                                f"{r.name} ({r.email})",
                                value=True,
                                key=f"rec_chk_{lid_live}_{r.booking_id}",
                            )
                            if chk:
                                selezionati.append((r.email, r.name))
                        invia_live = st.form_submit_button("Invia mail", type="primary")

                    if invia_live:
                        if not selezionati:
                            st.warning("Nessuna persona selezionata.")
                        else:
                            inviati_live = _invia_registrazione(
                                selezionati, r_live["categoria"], r_live["giorno"],
                                r_live["url"],
                            )
                            if inviati_live:
                                mittente = st.secrets["email"]["sender"]
                                try:
                                    mailer.send_recording(
                                        to=mittente,
                                        categoria=r_live["categoria"],
                                        date_str=r_live["giorno"],
                                        link=r_live["url"],
                                    )
                                    st.caption(f"Copia di prova inviata a {mittente}.")
                                except Exception as exc:
                                    st.warning(f"Copia di prova non inviata: {exc}")

                                try:
                                    data.mark_live_sent(lid_live)
                                except Exception as exc:
                                    st.warning(
                                        f"Mail inviate, ma l'invio non è stato "
                                        f"segnato sul foglio: {exc}"
                                    )

    # ---------- invio a posteriori ----------
    with st.container(border=True):
        st.subheader("Invia la registrazione a posteriori")

        if reg is None:
            st.info("Carica prima una registrazione.")
        else:
            fonti = [
                df[["email", "name"]]
                for df in (bookings, payments, data.load_package_requests())
                if not df.empty
            ]
            utenti = (
                pd.concat(fonti, ignore_index=True)
                if fonti else pd.DataFrame(columns=["email", "name"])
            )
            utenti = utenti[utenti["email"].astype(str).str.contains("@")].copy()

            if utenti.empty:
                st.info("Nessun utente registrato.")
            elif categories.empty:
                st.warning("Crea prima almeno una categoria.")
            else:
                utenti["name"] = (
                    utenti["name"].astype(str).str.strip().replace("", pd.NA)
                )
                utenti = (
                    utenti.groupby("email", as_index=False)
                    .agg(name=("name", "last"))
                    .fillna({"name": ""})
                    .sort_values("name")
                )
                nome_utente = dict(zip(utenti["email"], utenti["name"]))

                saldi_rec = data.balances_all(payments, bookings, lessons, categories)
                saldo_di = {
                    (r.email, r.category_id): int(r.saldo)
                    for r in saldi_rec.itertuples(index=False)
                }
                lista_cat = sorted(
                    categories["category_id"],
                    key=lambda c: "registrazion" not in nomi_cat.get(c, "").lower(),
                )

                solo_positivi = st.checkbox(
                    "Invia lezione a persone con saldo positivo",
                    value=True,
                    key="rec_pos_on",
                )

                if solo_positivi:
                    # ---------- invio a chi ha saldo positivo ----------
                    cat_pos = st.pills(
                        "Categoria",
                        options=lista_cat,
                        format_func=lambda c: nomi_cat.get(c, c),
                        selection_mode="single",
                        default=None,
                        key="rec_pos_cat_pills",
                    )

                    if cat_pos is None:
                        st.info("Scegli una categoria per vedere chi ha saldo positivo.")
                    else:
                        lid_pos = st.selectbox(
                            "Registrazione da inviare",
                            options=list(reg["lesson_id"]),
                            format_func=_label_reg,
                            key="rec_pos_lez",
                        )

                        # esclude chi era prenotato o ha già ricevuto la registrazione
                        esclusi = set()
                        if not bookings.empty:
                            esclusi |= set(
                                bookings.loc[
                                    (bookings["lesson_id"] == lid_pos)
                                    & (bookings["status"] != "cancelled"),
                                    "email",
                                ]
                            )
                        gia_inviati = data.load_recording_shares()
                        if not gia_inviati.empty:
                            esclusi |= set(
                                gia_inviati.loc[
                                    gia_inviati["lesson_id"] == lid_pos, "email"
                                ]
                            )

                        positivi = saldi_rec[
                            (saldi_rec["category_id"] == cat_pos)
                            & (saldi_rec["saldo"] > 0)
                        ]
                        n_esclusi = int(positivi["email"].isin(esclusi).sum())
                        positivi = (
                            positivi[~positivi["email"].isin(esclusi)]
                            .sort_values("name")
                            .reset_index(drop=True)
                        )

                        if n_esclusi:
                            st.caption(
                                f"{n_esclusi} persone escluse perché hanno "
                                f"partecipato alla lezione o hanno già ricevuto "
                                f"la registrazione."
                            )

                        if positivi.empty:
                            st.info(
                                "Nessuna persona a cui inviarla in questa categoria."
                            )
                        else:
                            tabella = positivi.assign(invia=True)[
                                ["invia", "name", "email", "saldo"]
                            ].rename(columns={"name": "persona"})

                            modificata = st.data_editor(
                                tabella,
                                column_config={
                                    "invia": st.column_config.CheckboxColumn(
                                        "invia", default=True
                                    ),
                                },
                                disabled=["persona", "email", "saldo"],
                                hide_index=True,
                                use_container_width=True,
                                key=f"rec_pos_tab_{cat_pos}_{lid_pos}",
                            )
                            scelti = modificata[modificata["invia"]]

                            non_scalare = st.checkbox(
                                "Non scalare la lezione", value=False,
                                key="rec_pos_no_scala",
                            )
                            nome_cat_pos = nomi_cat.get(cat_pos, cat_pos)
                            st.caption(
                                f"{len(scelti)} persone selezionate · "
                                + (
                                    "nessuna lezione verrà scalata"
                                    if non_scalare
                                    else f"verrà scalata 1 lezione di {nome_cat_pos}"
                                )
                            )

                            if st.button(
                                "Invia mail", type="primary", key="rec_pos_btn"
                            ):
                                if scelti.empty:
                                    st.warning("Nessuna persona selezionata.")
                                else:
                                    r_pos = reg[reg["lesson_id"] == lid_pos].iloc[0]
                                    inviati = _invia_registrazione(
                                        list(zip(scelti["email"], scelti["persona"])),
                                        r_pos["categoria"], r_pos["giorno"],
                                        r_pos["url"], altri=True,
                                    )
                                    if inviati:
                                        try:
                                            data.add_recording_shares(
                                                lid_pos, inviati,
                                                "" if non_scalare else cat_pos,
                                            )
                                            st.caption(
                                                "Invio registrato, nessuna lezione "
                                                "scalata."
                                                if non_scalare
                                                else f"Scalata 1 lezione di "
                                                f"{nome_cat_pos} a {len(inviati)} "
                                                f"persone."
                                            )
                                        except Exception as exc:
                                            st.warning(
                                                f"Mail inviate, ma l'invio non è "
                                                f"stato registrato sul foglio: {exc}"
                                            )
                                        else:
                                            if not non_scalare:
                                                _avvisa_fine_pacchetto(
                                                    inviati, cat_pos, saldo_di
                                                )

                else:
                    # ---------- invio manuale ----------
                    lid_altri = st.selectbox(
                        "Registrazione",
                        options=list(reg["lesson_id"]),
                        format_func=_label_reg,
                        key="rec_altri_lez",
                    )
                    r_sel = reg[reg["lesson_id"] == lid_altri].iloc[0]

                    cat_addebito = st.pills(
                        "Scala 1 lezione dal saldo di",
                        options=lista_cat,
                        format_func=lambda c: nomi_cat.get(c, c),
                        selection_mode="single",
                        default=None,
                        key=f"rec_altri_cat_pills_{lid_altri}",
                    )

                    def _label_dest(e: str) -> str:
                        nome = nome_utente.get(e, "")
                        chi = f"{nome} ({e})" if nome else e
                        if cat_addebito is None:
                            return chi
                        return f"{chi} · saldo {saldo_di.get((e, cat_addebito), 0)}"

                    dest = st.multiselect(
                        "Destinatari",
                        options=list(utenti["email"]),
                        format_func=_label_dest,
                        placeholder="Aggiungi persone",
                        key="rec_altri_dest",
                    )

                    non_scalare_altri = st.checkbox(
                        "Non scalare la lezione", value=False, key="rec_altri_no_scala"
                    )
                    nome_cat_addebito = (
                        nomi_cat.get(cat_addebito, cat_addebito)
                        if cat_addebito is not None else ""
                    )
                    if non_scalare_altri:
                        nota_scalo = "nessuna lezione verrà scalata"
                    elif cat_addebito is None:
                        nota_scalo = "scegli la categoria da cui scalare"
                    else:
                        nota_scalo = f"verrà scalata 1 lezione di {nome_cat_addebito}"
                    st.caption(f"{len(dest)} persone selezionate · {nota_scalo}")

                    if st.button("Invia mail", type="primary", key="rec_altri_btn"):
                        if not dest:
                            st.warning("Nessuna persona selezionata.")
                        elif cat_addebito is None and not non_scalare_altri:
                            st.error(
                                "Scegli la categoria da cui scalare la lezione, "
                                "oppure spunta «Non scalare la lezione»."
                            )
                        else:
                            inviati = _invia_registrazione(
                                [(e, nome_utente.get(e, "")) for e in dest],
                                r_sel["categoria"], r_sel["giorno"], r_sel["url"],
                                altri=True,
                            )
                            if inviati:
                                try:
                                    data.add_recording_shares(
                                        lid_altri, inviati,
                                        "" if non_scalare_altri else cat_addebito,
                                    )
                                    st.caption(
                                        "Invio registrato, nessuna lezione scalata."
                                        if non_scalare_altri
                                        else f"Scalata 1 lezione di "
                                        f"{nome_cat_addebito} a {len(inviati)} persone."
                                    )
                                except Exception as exc:
                                    st.warning(
                                        f"Mail inviate, ma l'invio non è stato "
                                        f"registrato sul foglio: {exc}"
                                    )
                                else:
                                    if not non_scalare_altri:
                                        _avvisa_fine_pacchetto(
                                            inviati, cat_addebito, saldo_di
                                        )

    # ---------- storico invii extra ----------
    st.divider()
    st.subheader("Registrazioni inviate ad altre persone")

    shares = data.load_recording_shares()
    if "category_id" not in shares.columns:
        shares = shares.assign(category_id="")

    if shares.empty:
        st.info("Nessun invio registrato.")
    else:
        sh = shares.merge(
            lessons[["lesson_id", "date", "time", "title", "category_id"]]
            .rename(columns={"category_id": "cat_lezione"}),
            on="lesson_id", how="left",
        )
        sh["categoria"] = (
            sh["cat_lezione"].astype(str).map(nomi_cat)
            .fillna(sh["title"]).fillna("—")
        )
        sh["scalata da"] = sh["category_id"].map(nomi_cat).fillna("—")
        sh["lezione"] = sh.apply(
            lambda r: (
                f"{r['categoria']} · {r['date'].strftime('%d/%m/%Y')} ore {r['time']}"
                if pd.notna(r["date"]) else f"{r['categoria']} · lezione eliminata"
            ),
            axis=1,
        )
        sh["inviata il"] = (
            pd.to_datetime(sh["timestamp"], errors="coerce")
            .dt.strftime("%d/%m/%Y %H:%M").fillna(sh["timestamp"])
        )
        sh = sh.sort_values(
            ["date", "time", "name"], ascending=[False, False, True],
            na_position="last",
        )

        c1, c2 = st.columns(2)
        c1.metric("Invii totali", len(sh))
        c2.metric("Persone", sh["email"].nunique())

        st.markdown("**Per persona e categoria**")
        saldi_now = data.balances_all(payments, bookings, lessons, categories)
        saldo_now = {
            (r.email, r.category_id): int(r.saldo)
            for r in saldi_now.itertuples(index=False)
        }
        per_persona = (
            sh.groupby(["email", "category_id"], as_index=False)
            .agg(persona=("name", "last"), registrazioni=("lesson_id", "count"))
        )
        per_persona["categoria"] = (
            per_persona["category_id"].map(nomi_cat).fillna("— non scalata —")
        )
        per_persona["saldo"] = pd.Series(
            [
                saldo_now.get((e, c)) if c else None
                for e, c in zip(per_persona["email"], per_persona["category_id"])
            ],
            dtype="Int64",
        )
        per_persona = per_persona.sort_values(["persona", "categoria"])
        st.dataframe(
            per_persona[["persona", "email", "categoria", "registrazioni", "saldo"]],
            use_container_width=True, hide_index=True,
        )

        st.markdown("**Per lezione**")
        opz_lez = ["tutte"] + list(dict.fromkeys(sh["lesson_id"]))
        filtro_lez = st.selectbox(
            "Lezione",
            options=opz_lez,
            format_func=lambda l: (
                "Tutte le lezioni" if l == "tutte"
                else sh.loc[sh["lesson_id"] == l, "lezione"].iloc[0]
            ),
            key="share_filtro_lez",
        )
        vd = sh if filtro_lez == "tutte" else sh[sh["lesson_id"] == filtro_lez]
        st.caption(f"{len(vd)} invii")
        st.dataframe(
            vd[["lezione", "name", "email", "scalata da", "inviata il"]].rename(
                columns={"name": "persona"}
            ),
            use_container_width=True, hide_index=True,
        )

# =============================================================
# PACCHETTI REGISTRAZIONI
# =============================================================
with tab_pack:
    st.subheader("Categorie in vendita")
    st.caption(
        "Le categorie selezionate compaiono nella pagina «Acquista un pacchetto "
        "di lezioni registrate», con prezzo e numero di lezioni del pacchetto."
    )

    if categories.empty:
        st.warning("Crea prima almeno una categoria.")
    else:
        in_vendita = data.load_recording_packages()
        lista_pack = list(categories["category_id"])

        def _label_pack(cid: str) -> str:
            r = categories[categories["category_id"] == cid].iloc[0]
            prezzo = (
                "Gratis" if float(r["price_package"]) <= 0
                else f"€ {r['price_package']:.2f}"
            )
            return f"{r['name']} · {int(r['package_credits'])} lezioni · {prezzo}"

        # qui la selezione iniziale è quella già salvata: mostra cosa è in vendita ora
        scelte = st.pills(
            "Categorie",
            options=lista_pack,
            format_func=_label_pack,
            selection_mode="multi",
            default=[c for c in in_vendita if c in lista_pack],
            key="pack_cats_pills",
        )

        senza_lezioni = [
            c for c in scelte
            if categories.loc[categories["category_id"] == c, "package_credits"].iloc[0] <= 0
        ]
        if senza_lezioni:
            st.warning(
                "Queste categorie non hanno il numero di lezioni del "
                "pacchetto e non verranno mostrate: "
                + ", ".join(_label_pack(c) for c in senza_lezioni)
            )
        st.caption(
            "Un pacchetto con prezzo 0 € compare come «Gratis»: chi si iscrive "
            "riceve subito il saldo (pagamento «Omaggio») e trovi la persona tra "
            "quelle con saldo positivo nella scheda delle registrazioni."
        )

        if st.button("Salva", type="primary", key="pack_save"):
            salvato = False
            try:
                data.set_recording_packages(list(scelte))
                salvato = True
            except Exception as exc:
                st.error(f"Non sono riuscito a salvare: {exc}")
            if salvato:
                st.rerun()

# =============================================================
# COMUNICAZIONE
# =============================================================
with tab_com:
    # ---------- utenti: da prenotazioni, pagamenti e richieste pacchetti ----------
    fonti_com = [
        df[["email", "name"]]
        for df in (bookings, payments, data.load_package_requests())
        if not df.empty
    ]
    utenti_com = (
        pd.concat(fonti_com, ignore_index=True)
        if fonti_com else pd.DataFrame(columns=["email", "name"])
    )
    utenti_com["email"] = utenti_com["email"].astype(str).map(data.norm_email)
    utenti_com = utenti_com[utenti_com["email"].str.contains("@")].copy()
    utenti_com["name"] = (
        utenti_com["name"].astype(str).str.strip()
        .replace({"": pd.NA, "nan": pd.NA})
    )
    utenti_com = (
        utenti_com.groupby("email", as_index=False)
        .agg(name=("name", "last"))
        .fillna({"name": ""})
        .sort_values("name")
        .reset_index(drop=True)
    )

    # ---------- conteggio e tabella ----------
    st.metric("Utenti registrati", len(utenti_com))

    if utenti_com.empty:
        st.info("Nessun utente registrato.")
    else:
        tab_utenti = utenti_com.rename(columns={"name": "nome"})[["nome", "email"]]
        st.dataframe(tab_utenti, use_container_width=True, hide_index=True)

        st.markdown(
            """
            <style>
            .st-key-gs_apri a {
                background-color: #2e7d32;
                border-color: #2e7d32;
                color: white;
            }
            .st-key-gs_apri a:hover {
                background-color: #1b5e20;
                border-color: #1b5e20;
                color: white;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )

        g1, g2, _ = st.columns([1, 1, 2])
        if g1.button(
            "Aggiorna foglio Google", use_container_width=True, key="gs_utenti"
        ):
            try:
                data.export_users(tab_utenti)
                st.success("Lista aggiornata nella scheda «utenti».")
            except Exception as exc:
                st.error(f"Non sono riuscito ad aggiornare il foglio: {exc}")

        try:
            url_foglio = data.users_sheet_url()
        except Exception:
            url_foglio = (
                f"https://docs.google.com/spreadsheets/d/"
                f"{st.secrets['spreadsheet_id']}/edit"
            )
        with g2.container(key="gs_apri"):
            st.link_button("Apri foglio", url_foglio, use_container_width=True)

        # ---------- opzioni di invio ----------
        st.divider()
        st.subheader("Scrivi una mail")

        cat_com = st.pills(
            "Categorie (nessuna selezionata = tutte)",
            options=list(categories["category_id"]) if not categories.empty else [],
            format_func=_nome_cat,
            selection_mode="multi",
            default=None,
            key="com_cat_pills",
        ) or []

        chi_com = st.radio(
            "Destinatari",
            options=["tutti", "saldo_zero"],
            format_func=lambda c: {
                "tutti": "Tutti",
                "saldo_zero": "Solo chi è a saldo 0",
            }[c],
            horizontal=True,
            key="com_chi",
        )

        saldi_com = data.balances_all(payments, bookings, lessons, categories)
        if cat_com and not saldi_com.empty:
            saldi_com = saldi_com[saldi_com["category_id"].astype(str).isin(cat_com)]

        if chi_com == "saldo_zero":
            email_ok = (
                set(saldi_com.loc[saldi_com["saldo"] == 0, "email"])
                if not saldi_com.empty else set()
            )
            dest_com = utenti_com[utenti_com["email"].isin(email_ok)]
        elif cat_com:
            email_ok = set(saldi_com["email"]) if not saldi_com.empty else set()
            dest_com = utenti_com[utenti_com["email"].isin(email_ok)]
        else:
            dest_com = utenti_com

        st.caption(f"{len(dest_com)} destinatari con questi filtri")

        if dest_com.empty:
            st.info("Nessun destinatario con questi filtri.")
        else:
            tab_dest = dest_com.assign(invia=True)[["invia", "name", "email"]].rename(
                columns={"name": "nome"}
            )
            mod_dest = st.data_editor(
                tab_dest,
                column_config={
                    "invia": st.column_config.CheckboxColumn("invia", default=True),
                },
                disabled=["nome", "email"],
                hide_index=True,
                use_container_width=True,
                key=f"com_dest_{chi_com}_{'_'.join(sorted(cat_com))}",
            )
            scelti_com = mod_dest[mod_dest["invia"]]

            # ---------- apri in Gmail ----------
            if not scelti_com.empty:
                ccn = ",".join(scelti_com["email"])
                url_gmail = (
                    "https://mail.google.com/mail/?view=cm&fs=1"
                    f"&authuser={quote(st.secrets['email']['sender'])}"
                    f"&bcc={quote(ccn, safe=',@')}"
                )
                st.link_button(
                    f"Apri in Gmail ({len(scelti_com)} in Ccn)", url_gmail
                )
                if len(url_gmail) > 7000:
                    st.warning(
                        "Lista molto lunga: Gmail potrebbe non accettarla tutta. "
                        "Restringi i filtri o usa l'invio qui sotto."
                    )

            # ---------- oggetto e testo ----------
            with st.form("com_mail"):
                oggetto_com = st.text_input("Oggetto", key="com_oggetto")
                testo_com = st.text_area("Testo", height=250, key="com_testo")
                ok_com = st.checkbox(
                    "Seleziona la casella se sei sicura di voler inviare",
                    key="com_ok",
                )
                invia_com = st.form_submit_button(
                    f"Invia a {len(scelti_com)} persone", type="primary"
                )

            if invia_com:
                if not oggetto_com.strip() or not testo_com.strip():
                    st.error("Scrivi oggetto e testo.")
                elif scelti_com.empty:
                    st.warning("Nessuna persona selezionata.")
                elif not ok_com:
                    st.error("Spunta la casella di conferma.")
                else:
                    barra = st.progress(0.0)
                    inviate, fallite = 0, []
                    for i, r in enumerate(scelti_com.itertuples(index=False), 1):
                        try:
                            mailer.send_custom(
                                to=r.email, subject=oggetto_com.strip(),
                                body=testo_com,
                            )
                            inviate += 1
                        except Exception as exc:
                            fallite.append(f"{r.nome or r.email} ({r.email}): {exc}")
                        barra.progress(i / len(scelti_com))
                    if inviate:
                        st.success(f"Inviate {inviate} mail.")
                    if fallite:
                        st.error("Non inviate:")
                        st.write("\n".join(f"- {f}" for f in fallite))