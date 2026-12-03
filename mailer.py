"""Invio email di conferma, cancellazione, ricevuta, lezione prova e registrazione."""

import smtplib
from email.message import EmailMessage

import streamlit as st

APP_URL_DEFAULT = "https://alessandratisatoyoga.streamlit.app/"


def _cfg() -> dict:
    """Legge e valida la configurazione email dai secrets."""
    try:
        cfg = dict(st.secrets["email"])
    except KeyError:
        raise RuntimeError(
            "Configurazione email assente: manca la sezione [email] nei secrets."
        )
    mancanti = [k for k in ("sender", "app_password", "studio_name") if not cfg.get(k)]
    if mancanti:
        raise RuntimeError(f"Configurazione email incompleta: {', '.join(mancanti)}")
    return cfg


def _link_app(cfg: dict | None = None) -> str:
    """Link dell'app di prenotazione: dai secrets se c'è, altrimenti quello fisso."""
    return (cfg or _cfg()).get("app_url", APP_URL_DEFAULT)


def _prenota() -> str:
    """Frase standard con il link per prenotare, da mettere prima dei saluti."""
    return (
        "Per vedere le lezioni in programma e prenotare puoi usare questo link:\n\n"
        f"  {_link_app()}\n\n"
    )


def _altre_lezioni() -> str:
    """Frase standard per le mail con registrazione: rimanda alle altre lezioni e pacchetti."""
    return (
        "Per vedere le altre lezioni e gli altri pacchetti vai qui:\n\n"
        f"  {_link_app()}\n\n"
    )


def _send(to: str, subject: str, body: str) -> None:
    cfg = _cfg()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{cfg['studio_name']} <{cfg['sender']}>"
    msg["To"] = to
    msg["Reply-To"] = cfg.get("reply_to", cfg["sender"])
    msg.set_content(body)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as smtp:
        smtp.login(cfg["sender"], cfg["app_password"])
        smtp.send_message(msg)


def send_confirmation(
    to: str,
    name: str,
    title: str,
    date_str: str,
    time_str: str,
    teacher: str,
    ref: str,
    payment_note: str = "",
    mode: str = "presenza",
    location: str = "",
    pay_link: str = "",
    prima_volta: bool = False,
    app_link: str = "",
) -> None:
    cfg = _cfg()
    studio = cfg["studio_name"]
    link_app = app_link or _link_app(cfg)

    if mode == "online":
        dove = (
            "La lezione è online. Ecco il link per collegarti:\n\n"
            f"  {location}\n\n"
            "Ti consiglio di entrare qualche minuto prima."
            if location.strip()
            else "La lezione è online. Ti mando il link a breve."
        )
        dove += (
            "\n\nDopo la lezione live riceverai via mail il link alla registrazione "
            "su YouTube, così potrai rivederla quando vuoi.\n\n"
            "Se non la trovi, controlla la tua cartella SPAM o Promozioni e "
            "salvala in Posta in arrivo, oppure contattami via mail."
        )
    else:
        dove = (
            f"Ci vediamo qui: {location}"
            if location.strip()
            else "Ci vediamo in studio."
        )

    avviso_prova = (
        f"Se è la tua prima volta in {title} non procedere con il pagamento, "
        "in quanto hai diritto a una lezione di prova.\n\n"
        if prima_volta
        else ""
    )

    pagamento = f"Puoi pagare qui: {pay_link}\n\n" if pay_link else ""

    ritorno = (
        "La prossima volta, per vedere le lezioni in programma e prenotare, "
        "ti basta cliccare qui:\n\n"
        f"  {link_app}\n\n"
        "Salva questo link tra i preferiti, così lo ritrovi facilmente.\n\n"
        if link_app
        else ""
    )

    body = f"""Ciao {name},

il tuo posto per {title} di {date_str} alle {time_str} è confermato.

{dove}

{avviso_prova}{payment_note}{pagamento}{ritorno}Se non riesci a venire fammelo sapere rispondendo a questa mail.

A presto,
{studio}

--
Codice prenotazione: {ref}
"""
    _send(to, f"{title} — {date_str}, ore {time_str}", body)


def send_cancellation(
    to: str, name: str, title: str, date_str: str, time_str: str
) -> None:
    studio = _cfg()["studio_name"]
    body = f"""Ciao {name},

ho annullato la tua prenotazione per {title} del {date_str} alle {time_str}.

Se è stato un errore puoi prenotare di nuovo da qui:

  {_link_app()}

{studio}
"""
    _send(to, f"Annullata — {title}, {date_str}", body)


def send_payment_receipt(
    to: str, name: str, categoria: str, credits: int,
    amount_eur: float, saldo: int, method: str = "",
) -> None:
    studio = _cfg()["studio_name"]

    parola = "lezione" if credits == 1 else "lezioni"
    metodo = f" via {method}" if method else ""

    if saldo > 0:
        residuo = f"Ora hai {saldo} ingressi disponibili per {categoria}."
    elif saldo == 0:
        residuo = f"Il tuo saldo per {categoria} è in pari."
    else:
        resta = abs(saldo)
        residuo = (
            f"Restano {resta} {'lezione' if resta == 1 else 'lezioni'} "
            f"da saldare per {categoria}."
        )

    body = f"""Ciao {name},

ho registrato il tuo pagamento di € {amount_eur:.2f}{metodo} per {credits} {parola} di {categoria}.

{residuo}

{_prenota()}Grazie,
{studio}
"""
    _send(to, f"Pagamento registrato — {categoria}", body)


def send_trial_gift(
    to: str, name: str, categoria: str, date_str: str, time_str: str,
    price_single: float, price_package: float, package_credits: int,
    pay_base: str = "",
) -> None:
    studio = _cfg()["studio_name"]

    if pay_base and package_credits:
        offerta = (
            f"Se vorrai continuare puoi acquistare un pacchetto da "
            f"{package_credits} lezioni a € {price_package:.2f}:\n"
            f"  {pay_base}/{price_package:.2f}EUR\n\n"
            f"Oppure, se preferisci, puoi acquistare le lezioni di volta in volta "
            f"a € {price_single:.2f} l'una:\n"
            f"  {pay_base}/{price_single:.2f}EUR\n\n"
        )
    elif package_credits:
        offerta = (
            f"Se vorrai continuare puoi acquistare un pacchetto da "
            f"{package_credits} lezioni a € {price_package:.2f}, oppure le "
            f"lezioni di volta in volta a € {price_single:.2f} l'una.\n\n"
        )
    else:
        offerta = ""

    body = f"""Ciao {name},

benvenuta in {categoria}. Essendo la tua prima volta con me ho deciso di regalarti una lezione di prova:

  {categoria} — {date_str} alle {time_str}

{offerta}{_prenota()}Grazie per aver praticato con me,
{studio}
"""
    _send(to, "Grazie per aver praticato con me", body)


def send_recording(to: str, categoria: str, date_str: str, link: str) -> None:
    studio = _cfg()["studio_name"]
    body = f"""Grazie per aver partecipato a {categoria},

trovi la registrazione al seguente link:

  {link}

{_altre_lezioni()}Grazie per aver praticato con me,
{studio}
"""
    _send(to, f"La registrazione di {categoria} del {date_str} è online", body)


def send_recording_share(
    to: str, name: str, categoria: str, date_str: str, link: str,
    regalo: bool = False,
) -> None:
    studio = _cfg()["studio_name"]
    intro = (
        f"questa registrazione di {categoria} è un mio regalo, puoi vederla al seguente link:"
        if regalo
        else f"puoi vedere la registrazione di {categoria} al seguente link:"
    )
    body = f"""Ciao {name},

{intro}

  {link}

{_altre_lezioni()}Grazie e a presto,
{studio}
"""
    _send(to, f"La registrazione di {categoria} del {date_str}", body)


def send_package_purchase(
    to: str, name: str, categoria: str, credits: int,
    price: float, pay_link: str = "",
) -> None:
    studio = _cfg()["studio_name"]
    pagamento = (
        f"Puoi pagare qui:\n\n  {pay_link}\n\n"
        if pay_link
        else "Ti scrivo a breve con le indicazioni per il pagamento.\n\n"
    )
    body = f"""Ciao {name},

grazie per aver scelto il pacchetto di {credits} lezioni registrate di {categoria}, al prezzo di € {price:.2f}.

{pagamento}Dopo il pagamento aggiorno io il tuo saldo e riceverai le prossime {credits} registrazioni via mail.

Ogni registrazione ti arriverà dopo la lezione live, con il link per vederla su YouTube.

Se non la trovi, controlla la tua cartella SPAM o Promozioni e salvala in Posta in arrivo, oppure contattami via mail.

Grazie per aver scelto di praticare con me,
{studio}
"""
    _send(to, f"Pacchetto lezioni registrate — {categoria}", body)


def send_package_finished(
    to: str, name: str, categoria: str, credits: int,
    price: float, pay_link: str = "",
) -> None:
    """Invito a riacquistare: il pacchetto di registrazioni è terminato."""
    studio = _cfg()["studio_name"]
    if pay_link:
        rinnovo = (
            f"Se vuoi continuare a praticare con me puoi acquistarne un altro "
            f"da {credits} lezioni a € {price:.2f}:\n\n"
            f"  {pay_link}\n\n"
            "Dopo il pagamento aggiorno io il tuo saldo e continuerai a ricevere "
            "le registrazioni via mail dopo ogni lezione live.\n\n"
        )
    else:
        rinnovo = (
            "Se vuoi continuare a praticare con me rispondi a questa mail e ti "
            "mando le indicazioni per acquistare un nuovo pacchetto.\n\n"
        )
    body = f"""Ciao {name},

con l'ultima registrazione che ti ho mandato hai concluso il tuo pacchetto di {credits} lezioni registrate di {categoria}.

{rinnovo}Grazie per aver praticato con me,
{studio}
"""
    _send(
        to, f"Il tuo pacchetto di lezioni registrate di {categoria} è terminato", body
    )


def send_package_request_admin(
    name: str, email: str, categoria: str, credits: int, price: float,
) -> None:
    """Avviso allo studio: nuova richiesta di pacchetto dalla pagina pubblica."""
    cfg = _cfg()
    body = f"""Nuova richiesta di pacchetto registrazioni.

Persona: {name}
Email: {email}
Pacchetto: {categoria} — {credits} lezioni
Prezzo: € {price:.2f}

Quando ricevi il pagamento, registralo da Persone e pagamenti → Registra un pagamento.
"""
    _send(cfg["sender"], f"Nuova richiesta pacchetto — {name}", body)


def send_gift_confirmation(
    to: str, name: str, categoria: str, credits: int,
) -> None:
    """Conferma all'utente dell'iscrizione a un pacchetto gratuito."""
    nome = (name.split() or [""])[0]
    body = f"""Ciao {nome},

Sono contenta che tu voglia praticare con me. Questa lezione è un mio regalo e la riceverai registrata via mail, con il link per vederla su YouTube.

Se vuoi continuare a praticare con me puoi prenotare una lezione online o acquistare un pacchetto di registrazioni al link:

  {_link_app()}

Se non trovi la mail, controlla la tua cartella SPAM o Promozioni e salvala in Posta in arrivo, oppure contattami via mail.

Alessandra
"""
    _send(to, f"Iscrizione confermata — {categoria}", body)


def send_gift_request_admin(
    name: str, email: str, categoria: str, credits: int,
) -> None:
    """Avviso allo studio: nuova iscrizione a un pacchetto gratuito."""
    cfg = _cfg()
    body = f"""Nuova iscrizione a un pacchetto gratuito.

Persona: {name}
Email: {email}
Pacchetto: {categoria} — {credits} lezioni

Il saldo è già stato caricato (pagamento «Omaggio»): invia la registrazione dalla scheda delle registrazioni, scegliendo la categoria {categoria}.
"""
    _send(cfg["sender"], f"Nuova iscrizione gratuita — {name}", body)


def send_periodic_receipt(
    to: str, name: str, categoria: str, periodo: str,
    amount_eur: float, method: str = "",
) -> None:
    studio = _cfg()["studio_name"]
    metodo = f" via {method}" if method else ""
    body = f"""Ciao {name},

ho registrato il tuo pagamento di € {amount_eur:.2f}{metodo} per il pacchetto periodico di {categoria}, valido per {periodo}.

{_prenota()}Grazie,
{studio}
"""
    _send(to, f"Pacchetto periodico registrato — {categoria}", body)


def send_custom(to: str, subject: str, body: str) -> None:
    """Mail libera scritta dalla scheda Comunicazione."""
    _send(to, subject, body)