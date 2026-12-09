"""
« Mot de passe oublié » : lien par e-mail quand un serveur d'e-mails est configuré, sinon
demande transmise aux administrateurs ; réponse identique que le compte existe ou non.
"""

import re
from unittest import mock

import pytest
from django.core import mail
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.models import JournalAudit
from apps.authentication.models import DemandeReinitialisation

from .factories import UtilisateurFactory

URL_DEMANDE = "/api/v1/auth/mot-de-passe-oublie/"
URL_REINIT = "/api/v1/auth/reinitialiser/"
NOUVEAU = "MonNouveau456!"
PAR_EMAIL = override_settings(REINITIALISATION_PAR_EMAIL=True, URL_APPLICATION="https://carto-imf.intranet.local")
SANS_EMAIL = override_settings(REINITIALISATION_PAR_EMAIL=False)


@pytest.fixture
def api_client():
    return APIClient()


def _lien(message) -> tuple[str, str]:
    uid, jeton = re.search(r"/reinitialiser-mot-de-passe/([^/\s]+)/([^/\s]+)", message.body).groups()
    return uid, jeton


@pytest.mark.django_db
class TestParEmail:
    @PAR_EMAIL
    def test_lien_envoye_a_l_adresse_du_compte(self, api_client):
        user = UtilisateurFactory(email="agent@drs-sfd.sn")
        resp = api_client.post(URL_DEMANDE, {"email": "AGENT@drs-sfd.sn"})
        assert resp.status_code == status.HTTP_200_OK and resp.data["mode"] == "email"
        assert len(mail.outbox) == 1 and mail.outbox[0].to == [user.email]
        assert "https://carto-imf.intranet.local/reinitialiser-mot-de-passe/" in mail.outbox[0].body
        assert not DemandeReinitialisation.objects.exists()

    @PAR_EMAIL
    @override_settings(ALLOWED_HOSTS=["testserver", "pirate.example"])
    def test_le_lien_ne_suit_pas_l_en_tete_host(self, api_client):
        UtilisateurFactory(email="agent@drs-sfd.sn")
        api_client.post(URL_DEMANDE, {"email": "agent@drs-sfd.sn"}, HTTP_HOST="pirate.example")
        assert "pirate.example" not in mail.outbox[0].body

    @PAR_EMAIL
    def test_reponse_identique_compte_inconnu_ou_inactif(self, api_client):
        UtilisateurFactory(email="inactif@drs-sfd.sn", is_active=False)
        connu = api_client.post(URL_DEMANDE, {"email": "inconnu@drs-sfd.sn"})
        inactif = api_client.post(URL_DEMANDE, {"email": "inactif@drs-sfd.sn"})
        assert connu.status_code == inactif.status_code == status.HTTP_200_OK
        assert connu.data == inactif.data
        assert mail.outbox == []

    @PAR_EMAIL
    def test_nouveau_mot_de_passe_puis_lien_inutilisable(self, api_client):
        user = UtilisateurFactory(email="agent@drs-sfd.sn", doit_changer_mot_de_passe=True)
        api_client.post(URL_DEMANDE, {"email": user.email})
        uid, jeton = _lien(mail.outbox[0])
        corps = {"uid": uid, "jeton": jeton, "nouveau_mot_de_passe": NOUVEAU, "confirmation": NOUVEAU}
        assert api_client.post(URL_REINIT, corps).status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.check_password(NOUVEAU) and not user.doit_changer_mot_de_passe
        assert JournalAudit.objects.filter(utilisateur=user, action="CHANGEMENT_MOT_DE_PASSE").exists()
        # Le jeton dépend du mot de passe : une seconde utilisation est refusée.
        assert api_client.post(URL_REINIT, corps).status_code == status.HTTP_400_BAD_REQUEST
        assert api_client.post("/api/v1/auth/login/", {"email": user.email, "password": NOUVEAU}).status_code == 200

    @PAR_EMAIL
    def test_sessions_ouvertes_fermees(self, api_client):
        user = UtilisateurFactory(email="agent@drs-sfd.sn")
        refresh = api_client.post("/api/v1/auth/login/", {"email": user.email, "password": "TestPass123!"}).data["refresh"]
        api_client.post(URL_DEMANDE, {"email": user.email})
        uid, jeton = _lien(mail.outbox[0])
        api_client.post(URL_REINIT, {"uid": uid, "jeton": jeton, "nouveau_mot_de_passe": NOUVEAU, "confirmation": NOUVEAU})
        assert api_client.post("/api/v1/auth/token/refresh/", {"refresh": refresh}).status_code == status.HTTP_401_UNAUTHORIZED

    @PAR_EMAIL
    def test_jeton_altere_ou_mot_de_passe_faible_refuses(self, api_client):
        user = UtilisateurFactory(email="agent@drs-sfd.sn")
        api_client.post(URL_DEMANDE, {"email": user.email})
        uid, jeton = _lien(mail.outbox[0])
        altere = api_client.post(URL_REINIT, {"uid": uid, "jeton": jeton + "x", "nouveau_mot_de_passe": NOUVEAU, "confirmation": NOUVEAU})
        assert altere.status_code == status.HTTP_400_BAD_REQUEST and "jeton" in altere.data
        faible = api_client.post(URL_REINIT, {"uid": uid, "jeton": jeton, "nouveau_mot_de_passe": "12345678", "confirmation": "12345678"})
        assert faible.status_code == status.HTTP_400_BAD_REQUEST and "nouveau_mot_de_passe" in faible.data
        assert api_client.post(URL_REINIT, {"uid": "nimporte", "jeton": jeton, "nouveau_mot_de_passe": NOUVEAU, "confirmation": NOUVEAU}).status_code == 400

    @PAR_EMAIL
    def test_envoi_en_echec_bascule_sur_les_administrateurs(self, api_client):
        user = UtilisateurFactory(email="agent@drs-sfd.sn")
        with mock.patch("apps.authentication.reinitialisation.send_mail", side_effect=OSError("SMTP injoignable")):
            resp = api_client.post(URL_DEMANDE, {"email": user.email})
        assert resp.status_code == status.HTTP_200_OK
        assert DemandeReinitialisation.objects.filter(utilisateur=user, traitee=False).count() == 1


@pytest.mark.django_db
class TestSansEmail:
    @SANS_EMAIL
    def test_demande_transmise_aux_administrateurs(self, api_client):
        user = UtilisateurFactory(email="agent@drs-sfd.sn")
        resp = api_client.post(URL_DEMANDE, {"email": user.email})
        assert resp.status_code == status.HTTP_200_OK and resp.data["mode"] == "administrateur"
        assert mail.outbox == []
        assert DemandeReinitialisation.objects.filter(utilisateur=user, traitee=False).count() == 1
        assert JournalAudit.objects.filter(utilisateur=user, action="DEMANDE_REINITIALISATION").exists()

    @SANS_EMAIL
    def test_clics_repetes_une_seule_demande(self, api_client):
        user = UtilisateurFactory(email="agent@drs-sfd.sn")
        for _ in range(3):
            api_client.post(URL_DEMANDE, {"email": user.email})
        assert DemandeReinitialisation.objects.filter(utilisateur=user).count() == 1

    @SANS_EMAIL
    def test_mot_de_passe_provisoire_cloture_la_demande(self, api_client):
        from apps.authentication.admin import MotDePasseProvisoireForm

        user = UtilisateurFactory(email="agent@drs-sfd.sn")
        api_client.post(URL_DEMANDE, {"email": user.email})
        form = MotDePasseProvisoireForm(user, {"password1": "Provisoire789!", "password2": "Provisoire789!"})
        assert form.is_valid(), form.errors
        form.save()
        user.refresh_from_db()
        assert user.doit_changer_mot_de_passe
        assert not DemandeReinitialisation.objects.filter(utilisateur=user, traitee=False).exists()


@pytest.mark.django_db
@SANS_EMAIL
def test_demandes_limitees_par_adresse_ip(api_client):
    from rest_framework.throttling import ScopedRateThrottle

    with mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"mot_de_passe_oublie": "2/min"}):
        codes = [api_client.post(URL_DEMANDE, {"email": "x@drs-sfd.sn"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
