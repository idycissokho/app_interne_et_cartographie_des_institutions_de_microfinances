"""
authentication/reinitialisation.py
==================================
« Mot de passe oublié » :
- serveur d'e-mails configuré (REINITIALISATION_PAR_EMAIL) : lien de réinitialisation envoyé à
  l'adresse du compte, valable PASSWORD_RESET_TIMEOUT secondes et utilisable une seule fois
  (le jeton dépend du mot de passe actuel : il ne sert plus dès que celui-ci change) ;
- sinon, ou si l'envoi échoue : demande transmise aux administrateurs (DemandeReinitialisation),
  visible dans l'administration et le journal d'audit.
La réponse est la même que le compte existe ou non : la page ne révèle pas quels e-mails sont inscrits.
"""

import logging

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from apps.audit.models import JournalAudit

from .models import DemandeReinitialisation, Utilisateur

logger = logging.getLogger("audit")

ACTION_DEMANDE = "DEMANDE_REINITIALISATION"
ACTION_LIEN = "LIEN_REINITIALISATION_ENVOYE"


def mode_reinitialisation() -> str:
    return "email" if settings.REINITIALISATION_PAR_EMAIL else "administrateur"


def url_application() -> str:
    """Adresse de l'interface, fixée par la configuration (jamais lue dans la requête : un en-tête
    Host forgé ne doit pas pouvoir détourner le lien envoyé par e-mail)."""
    if settings.URL_APPLICATION:
        return settings.URL_APPLICATION.rstrip("/")
    return settings.CSRF_TRUSTED_ORIGINS[0].rstrip("/") if settings.CSRF_TRUSTED_ORIGINS else ""


def lien_reinitialisation(utilisateur: Utilisateur) -> str:
    base = url_application()
    if not base:
        return ""
    uid = urlsafe_base64_encode(force_bytes(utilisateur.pk))
    return f"{base}/reinitialiser-mot-de-passe/{uid}/{default_token_generator.make_token(utilisateur)}"


def _envoyer_lien(utilisateur: Utilisateur) -> bool:
    lien = lien_reinitialisation(utilisateur)
    if not lien:
        logger.error("REINITIALISATION lien impossible : DJANGO_URL_APPLICATION non renseignée")
        return False
    minutes = settings.PASSWORD_RESET_TIMEOUT // 60
    try:
        send_mail(
            "Réinitialisation de votre mot de passe — Cartographie des IMF",
            (
                f"Bonjour {utilisateur.prenom},\n\n"
                "Une réinitialisation du mot de passe de votre compte a été demandée.\n"
                f"Pour choisir un nouveau mot de passe, ouvrez ce lien (valable {minutes} minutes, une seule fois) :\n\n"
                f"{lien}\n\n"
                "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message : "
                "votre mot de passe actuel reste valable.\n\n"
                "DRS-SFD — Direction de la Réglementation et de la Supervision des SFD"
            ),
            None,
            [utilisateur.email],
        )
    except Exception:  # noqa: BLE001 — serveur SMTP injoignable, refus… : on bascule sur les administrateurs
        logger.exception("REINITIALISATION envoi de l'e-mail impossible user=%s", utilisateur.email)
        return False
    return True


def demander(email: str, ip: str | None) -> None:
    """Traite une demande : e-mail si possible, sinon demande aux administrateurs. Ne lève rien."""
    utilisateur = Utilisateur.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if utilisateur is None:
        logger.info("REINITIALISATION compte inconnu ou inactif email=%s ip=%s", email, ip)
        return
    objet = f"authentication.Utilisateur:{utilisateur.pk}"
    if mode_reinitialisation() == "email" and _envoyer_lien(utilisateur):
        logger.info("REINITIALISATION lien envoyé user=%s ip=%s", utilisateur.email, ip)
        JournalAudit.enregistrer(utilisateur, ACTION_LIEN, objet, {"ip": ip})
        return
    # Une seule demande en attente par compte : les clics répétés ne la multiplient pas.
    if not DemandeReinitialisation.objects.filter(utilisateur=utilisateur, traitee=False).exists():
        DemandeReinitialisation.objects.create(utilisateur=utilisateur, adresse_ip=ip)
        JournalAudit.enregistrer(utilisateur, ACTION_DEMANDE, objet, {"ip": ip})
    logger.info("REINITIALISATION demande transmise aux administrateurs user=%s ip=%s", utilisateur.email, ip)


def utilisateur_du_lien(uid: str, jeton: str) -> Utilisateur | None:
    """Compte désigné par un lien encore valable, sinon None (lien expiré, déjà utilisé, altéré)."""
    try:
        pk = force_str(urlsafe_base64_decode(uid))
        utilisateur = Utilisateur.objects.get(pk=pk, is_active=True)
    except (TypeError, ValueError, OverflowError, Utilisateur.DoesNotExist, ValidationError):
        return None
    return utilisateur if default_token_generator.check_token(utilisateur, jeton) else None
