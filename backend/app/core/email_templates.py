"""Localized transactional email templates (ADR-0021)."""

from __future__ import annotations

import html
from dataclasses import dataclass

from app.domain.enums import Locale


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str


_INVITE: dict[Locale, tuple[str, str, str]] = {
    Locale.EN: ("You're invited to {club} on CardSnap Golf", "You have been invited to join {club} as {role}.", "Accept invite"),
    Locale.ES: ("Invitación a {club} en CardSnap Golf", "Te han invitado a unirte a {club} como {role}.", "Aceptar invitación"),
    Locale.FR: ("Invitation à {club} sur CardSnap Golf", "Vous êtes invité(e) à rejoindre {club} en tant que {role}.", "Accepter"),
    Locale.DE: ("Einladung zu {club} bei CardSnap Golf", "Sie wurden eingeladen, {club} als {role} beizutreten.", "Einladung annehmen"),
    Locale.IT: ("Invito a {club} su CardSnap Golf", "Sei stato invitato a unirti a {club} come {role}.", "Accetta invito"),
    Locale.PT: ("Convite para {club} no CardSnap Golf", "Foi convidado para se juntar a {club} como {role}.", "Aceitar convite"),
    Locale.NL: ("Uitnodiging voor {club} op CardSnap Golf", "Je bent uitgenodigd om lid te worden van {club} als {role}.", "Uitnodiging accepteren"),
    Locale.SV: ("Inbjudan till {club} på CardSnap Golf", "Du har bjudits in till {club} som {role}.", "Acceptera inbjudan"),
}


def invite_email(locale: Locale, club_name: str, role: str, accept_url: str) -> RenderedEmail:
    subject_tpl, body_tpl, cta = _INVITE.get(locale, _INVITE[Locale.EN])
    subject = subject_tpl.format(club=club_name)
    body = body_tpl.format(club=club_name, role=role)
    safe_url = html.escape(accept_url, quote=True)
    html_body = (
        f"<p>{html.escape(body)}</p>"
        f'<p><a href="{safe_url}">{html.escape(cta)}</a></p>'
        f"<p>{safe_url}</p>"
    )
    text_body = f"{body}\n\n{cta}: {accept_url}\n"
    return RenderedEmail(subject, html_body, text_body)
