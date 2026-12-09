"""
authentication/admin.py
=======================
Enregistrement du modèle Utilisateur dans l'interface d'administration Django.
Hérite de UserAdmin pour conserver la gestion native des mots de passe.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm
from django.urls import reverse
from django.utils.html import format_html

from .models import DemandeReinitialisation, Utilisateur


class MotDePasseProvisoireForm(AdminPasswordChangeForm):
    """Mot de passe fixé par un administrateur : provisoire, l'utilisateur devra le changer."""

    def save(self, commit=True):
        self.user.doit_changer_mot_de_passe = True
        utilisateur = super().save(commit=commit)
        DemandeReinitialisation.clore(self.user)  # « mot de passe oublié » : demande traitée
        return utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    """Interface d'administration pour le modèle Utilisateur custom."""

    list_display = ("email", "nom", "prenom", "role", "is_active", "doit_changer_mot_de_passe", "date_creation")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("email", "nom", "prenom")
    ordering = ("nom", "prenom")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Informations personnelles", {"fields": ("nom", "prenom", "role")}),
        ("Permissions", {"fields": ("is_active", "doit_changer_mot_de_passe", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Métadonnées", {"fields": ("date_creation", "date_modification", "derniere_connexion_ip")}),
    )
    readonly_fields = ("date_creation", "date_modification", "derniere_connexion_ip")

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "nom", "prenom", "role", "password1", "password2"),
        }),
    )

    change_password_form = MotDePasseProvisoireForm

    # Nécessaire car notre modèle n'a pas de champ username
    USERNAME_FIELD = "email"

    def save_model(self, request, obj, form, change):
        # Compte créé par un administrateur : le mot de passe saisi est provisoire.
        if not change:
            obj.doit_changer_mot_de_passe = True
        super().save_model(request, obj, form, change)


@admin.register(DemandeReinitialisation)
class DemandeReinitialisationAdmin(admin.ModelAdmin):
    """Demandes « mot de passe oublié » transmises aux administrateurs (pas d'envoi d'e-mail)."""

    list_display = ("utilisateur", "date_demande", "traitee", "action")
    list_filter = ("traitee",)
    search_fields = ("utilisateur__email", "utilisateur__nom", "utilisateur__prenom")
    readonly_fields = ("utilisateur", "date_demande", "adresse_ip", "traitee", "date_traitement", "action")

    def has_add_permission(self, request):
        return False

    @admin.display(description="Traitement")
    def action(self, obj):
        if obj.traitee:
            return "Mot de passe changé"
        url = reverse("admin:authentication_utilisateur_password_change", args=[obj.utilisateur_id])
        return format_html('<a href="{}">Donner un mot de passe provisoire</a>', url)
