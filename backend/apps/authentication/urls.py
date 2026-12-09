"""
authentication/urls.py
======================
Routes du module authentification :
  POST   login/            — Obtenir une paire de tokens JWT
  POST   logout/           — Révoquer le refresh token (blacklist)
  POST   token/refresh/    — Renouveler l'access token
  GET    profil/           — Lire le profil de l'utilisateur connecté
  PATCH  profil/           — Mettre à jour nom et prénom
  POST   change-password/  — Changer le mot de passe
  POST   mot-de-passe-oublie/ — Demander une réinitialisation (e-mail, sinon administrateurs)
  POST   reinitialiser/    — Choisir un nouveau mot de passe depuis le lien reçu
"""

from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    ChangePasswordView,
    LoginView,
    LogoutView,
    MotDePasseOublieView,
    ProfilView,
    ReinitialisationView,
)

app_name = "authentication"

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("profil/", ProfilView.as_view(), name="profil"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
    path("mot-de-passe-oublie/", MotDePasseOublieView.as_view(), name="mot-de-passe-oublie"),
    path("reinitialiser/", ReinitialisationView.as_view(), name="reinitialiser"),
]
