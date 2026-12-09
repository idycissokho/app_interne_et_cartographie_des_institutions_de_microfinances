import logging
import time

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.models import JournalAudit

from . import reinitialisation
from .models import DemandeReinitialisation
from .serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    MotDePasseOublieSerializer,
    ReinitialisationSerializer,
    UtilisateurSerializer,
)

audit_logger = logging.getLogger("audit")


class LoginView(APIView):
    """
    POST /api/v1/auth/login/
    Retourne une paire de tokens JWT (access + refresh).
    """

    permission_classes = [AllowAny]
    # Au plus LIMITE_CONNEXION tentatives par adresse IP (10/min par défaut) : frein à la force brute.
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "connexion"

    def post(self, request):
        ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR"))
        if ip:
            ip = ip.split(",")[0].strip()

        serializer = LoginSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            # Échec tracé dans le journal applicatif (sans le mot de passe).
            audit_logger.warning("LOGIN_ECHEC email=%s ip=%s", request.data.get("email", ""), ip)
            raise ValidationError(serializer.errors)

        user = serializer.validated_data["user"]

        # Enregistrement de l'IP de dernière connexion
        user.derniere_connexion_ip = ip
        user.save(update_fields=["derniere_connexion_ip"])

        refresh = RefreshToken.for_user(user)
        refresh["role"] = user.role
        refresh["nom_complet"] = user.nom_complet
        # Heure de connexion : conservée à chaque rotation, elle borne la durée de la session.
        refresh["debut_session"] = int(time.time())

        audit_logger.info("LOGIN user=%s ip=%s", user.email, ip)
        JournalAudit.enregistrer(
            user, JournalAudit.Action.CONNEXION, f"authentication.Utilisateur:{user.pk}", {"ip": ip}
        )

        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "utilisateur": UtilisateurSerializer(user).data,
                # Règles de session appliquées aussi par l'interface (déconnexion pour inactivité).
                "session": {
                    "inactivite_minutes": settings.SESSION_INACTIVITE_MINUTES,
                    "duree_max_heures": settings.SESSION_DUREE_MAX_HEURES,
                },
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """
    POST /api/v1/auth/logout/
    Invalide le refresh token (blacklist).
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"detail": "Le token refresh est requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return Response(
                {"detail": "Token invalide ou déjà révoqué."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        audit_logger.info("LOGOUT user=%s", request.user.email)
        JournalAudit.enregistrer(
            request.user, JournalAudit.Action.DECONNEXION, f"authentication.Utilisateur:{request.user.pk}"
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProfilView(APIView):
    """
    GET  /api/v1/auth/profil/  — Retourne le profil de l'utilisateur connecté.
    PATCH /api/v1/auth/profil/ — Met à jour nom et prénom uniquement.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UtilisateurSerializer(request.user).data)

    def patch(self, request):
        serializer = UtilisateurSerializer(
            request.user, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordView(APIView):
    """
    POST /api/v1/auth/change-password/
    Permet à l'utilisateur connecté de changer son mot de passe.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        audit_logger.info("PASSWORD_CHANGED user=%s", request.user.email)
        JournalAudit.enregistrer(
            request.user,
            JournalAudit.Action.CHANGEMENT_MOT_DE_PASSE,
            f"authentication.Utilisateur:{request.user.pk}",
        )
        return Response(
            {"detail": "Mot de passe modifié avec succès."},
            status=status.HTTP_200_OK,
        )


class MotDePasseOublieView(APIView):
    """
    POST /api/v1/auth/mot-de-passe-oublie/   {"email": "..."}
    Envoie un lien de réinitialisation par e-mail si un serveur d'e-mails est configuré, sinon
    transmet la demande aux administrateurs. Réponse identique que le compte existe ou non.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mot_de_passe_oublie"

    def post(self, request):
        serializer = MotDePasseOublieSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # IP lue comme pour les limites de requêtes (proxy de confiance, NUM_PROXIES).
        reinitialisation.demander(serializer.validated_data["email"], BaseThrottle().get_ident(request))
        mode = reinitialisation.mode_reinitialisation()
        detail = (
            "Si un compte actif correspond à cette adresse, un e-mail contenant un lien de réinitialisation "
            "vient de lui être envoyé. Sans nouvelles d'ici quelques minutes, contactez un administrateur."
            if mode == "email"
            else "Si un compte actif correspond à cette adresse, votre demande a été transmise aux administrateurs. "
            "Ils vous communiqueront un mot de passe provisoire, à remplacer à votre prochaine connexion."
        )
        return Response({"mode": mode, "detail": detail}, status=status.HTTP_200_OK)


class ReinitialisationView(APIView):
    """
    POST /api/v1/auth/reinitialiser/   {"uid", "jeton", "nouveau_mot_de_passe", "confirmation"}
    Applique le nouveau mot de passe choisi depuis le lien reçu par e-mail : le lien ne sert plus
    ensuite, et les sessions ouvertes du compte sont fermées.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mot_de_passe_oublie"

    def post(self, request):
        serializer = ReinitialisationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        utilisateur = serializer.validated_data["utilisateur"]
        utilisateur.set_password(serializer.validated_data["nouveau_mot_de_passe"])
        utilisateur.doit_changer_mot_de_passe = False
        utilisateur.save(update_fields=["password", "doit_changer_mot_de_passe", "date_modification"])
        DemandeReinitialisation.clore(utilisateur)
        # Sessions ouvertes ailleurs (poste partagé, appareil perdu) : jetons de renouvellement révoqués.
        from rest_framework_simplejwt.token_blacklist.models import (
            BlacklistedToken,
            OutstandingToken,
        )

        for jeton in OutstandingToken.objects.filter(user=utilisateur):
            BlacklistedToken.objects.get_or_create(token=jeton)

        audit_logger.info("PASSWORD_RESET user=%s", utilisateur.email)
        JournalAudit.enregistrer(
            utilisateur,
            JournalAudit.Action.CHANGEMENT_MOT_DE_PASSE,
            f"authentication.Utilisateur:{utilisateur.pk}",
            {"motif": "mot de passe oublié"},
        )
        return Response({"detail": "Mot de passe modifié. Vous pouvez vous connecter."}, status=status.HTTP_200_OK)
