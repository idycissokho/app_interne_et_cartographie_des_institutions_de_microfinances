import uuid

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models

from .managers import UtilisateurManager


class Utilisateur(AbstractBaseUser, PermissionsMixin):
    """
    Modèle utilisateur custom de l'application DRS-SFD.
    Remplace le modèle auth.User de Django.
    Identifiant : email (pas le username).
    """

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Administrateur"
        SUPERVISEUR = "SUPERVISEUR", "Superviseur"
        CONSULTANT = "CONSULTANT", "Consultant"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, verbose_name="Adresse email")
    nom = models.CharField(max_length=100, verbose_name="Nom")
    prenom = models.CharField(max_length=100, verbose_name="Prénom")
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CONSULTANT,
        verbose_name="Rôle",
    )

    is_active = models.BooleanField(default=True, verbose_name="Compte actif")
    is_staff = models.BooleanField(default=False, verbose_name="Accès admin Django")
    # Coché à la création d'un compte (ou à la réinitialisation de son mot de passe) par un
    # administrateur : l'utilisateur ne peut rien faire d'autre que choisir son propre mot de passe.
    doit_changer_mot_de_passe = models.BooleanField(
        default=False,
        verbose_name="Doit changer son mot de passe",
        help_text="L'utilisateur devra choisir un nouveau mot de passe à sa prochaine connexion.",
    )

    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)
    derniere_connexion_ip = models.GenericIPAddressField(null=True, blank=True)

    objects = UtilisateurManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["nom", "prenom"]

    class Meta:
        verbose_name = "Utilisateur"
        verbose_name_plural = "Utilisateurs"
        ordering = ["nom", "prenom"]

    def __str__(self):
        return f"{self.prenom} {self.nom} ({self.email})"

    @property
    def nom_complet(self):
        return f"{self.prenom} {self.nom}"

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def is_superviseur(self):
        return self.role == self.Role.SUPERVISEUR


class DemandeReinitialisation(models.Model):
    """
    « Mot de passe oublié » sans envoi d'e-mail (aucun serveur SMTP configuré, ou envoi en échec) :
    la demande est transmise aux administrateurs, qui donnent un mot de passe provisoire depuis
    l'administration (l'utilisateur devra le changer à sa connexion suivante).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    utilisateur = models.ForeignKey(
        Utilisateur, on_delete=models.CASCADE, related_name="demandes_reinitialisation", verbose_name="Utilisateur"
    )
    date_demande = models.DateTimeField(auto_now_add=True, verbose_name="Demandée le")
    adresse_ip = models.GenericIPAddressField(null=True, blank=True, verbose_name="Adresse IP")
    traitee = models.BooleanField(default=False, verbose_name="Traitée")
    date_traitement = models.DateTimeField(null=True, blank=True, verbose_name="Traitée le")

    class Meta:
        verbose_name = "Demande de mot de passe oublié"
        verbose_name_plural = "Demandes de mot de passe oublié"
        ordering = ["traitee", "-date_demande"]

    def __str__(self):
        return f"{self.utilisateur.email} · {self.date_demande:%d/%m/%Y %H:%M}"

    @classmethod
    def clore(cls, utilisateur):
        """Clôt les demandes en attente d'un compte dont le mot de passe vient d'être changé."""
        from django.utils import timezone

        cls.objects.filter(utilisateur=utilisateur, traitee=False).update(traitee=True, date_traitement=timezone.now())
