from datetime import time

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from lecteurs.models import Lecteur

from .models import (
    Affectation,
    DisponibiliteLecteur,
    HistoriqueMesse,
    LectureLiturgique,
    Messe,
    RemplacementMesse,
)


class LecteurAvecNiveauChoiceField(forms.ModelChoiceField):
    """Affiche une identité lisible et le niveau utile à la programmation."""

    def label_from_instance(self, lecteur):
        return f"{lecteur} — niveau {lecteur.get_niveau_display()}"


class LectureLiturgiqueChoiceField(forms.ModelChoiceField):
    """Distingue clairement les formes longue et brève d'une lecture."""

    def label_from_instance(self, lecture):
        titre = f" — {lecture.titre}" if lecture.titre else ""
        return (
            f"{lecture.get_variante_display()} — "
            f"{lecture.reference_biblique}{titre}"
        )


class MesseForm(forms.ModelForm):
    class Meta:
        model = Messe
        fields = [
            "type_messe",
            "date_messe",
            "heure_debut",
            "heure_fin",
            "nombre_lecteurs_requis",
            "lieu",
            "description",
        ]
        labels = {
            "type_messe": "Type de messe",
            "nombre_lecteurs_requis": "Nombre de lecteurs requis",
            "description": "Commentaire",
        }
        help_texts = {
            "nombre_lecteurs_requis": (
                "Calculé automatiquement pour les messes de semaine, du samedi et dominicales. "
                "Modifiable pour les grandes célébrations."
            ),
        }
        widgets = {
            "type_messe": forms.Select(attrs={"class": "form-select"}),
            "date_messe": forms.DateInput(
                attrs={
                    "class": "form-control",
                    "type": "date",
                    "aria-describedby": "app-liturgical-preview-status",
                }
            ),
            "heure_debut": forms.TimeInput(
                attrs={"class": "form-control", "type": "time"}
            ),
            "heure_fin": forms.TimeInput(
                attrs={"class": "form-control", "type": "time"}
            ),
            "nombre_lecteurs_requis": forms.NumberInput(
                attrs={"class": "form-control", "min": 1}
            ),
            "lieu": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        type_messe = cleaned_data.get("type_messe")
        if type_messe in Messe.NOMBRES_AUTOMATIQUES:
            cleaned_data["nombre_lecteurs_requis"] = Messe.NOMBRES_AUTOMATIQUES[
                type_messe
            ]
        return cleaned_data


class AffectationForm(forms.ModelForm):
    class Meta:
        model = Affectation
        fields = [
            "messe",
            "lecteur",
            "ordre",
            "role_liturgique",
            "lecture_liturgique",
            "observation",
        ]
        widgets = {
            "messe": forms.Select(attrs={"class": "form-select"}),
            "lecteur": forms.Select(attrs={"class": "form-select"}),
            "ordre": forms.NumberInput(
                attrs={"class": "form-control", "min": 1}
            ),
            "role_liturgique": forms.Select(attrs={"class": "form-select"}),
            "lecture_liturgique": forms.Select(
                attrs={"class": "form-select"}
            ),
            "observation": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["messe"].queryset = Messe.objects.order_by(
            "-date_messe",
            "-heure_debut",
        )
        messe_id = self.data.get("messe") or getattr(
            self.instance, "messe_id", None
        ) or self.initial.get("messe")
        messe = Messe.objects.filter(pk=messe_id).first()
        lecteurs = (
            DisponibiliteLecteur.lecteurs_disponibles_pour(messe.date_messe)
            if messe is not None
            else Lecteur.objects.filter(statut="ACTIF")
        )
        self.fields["lecteur"].queryset = lecteurs.select_related("candidat").order_by(
            "candidat__nom",
            "candidat__post_nom",
            "candidat__prenom",
        )
        self.fields["lecture_liturgique"].queryset = (
            LectureLiturgique.objects.filter(
                celebration=messe.celebration_liturgique
            ).order_by("ordre")
            if messe is not None and messe.celebration_liturgique_id
            else LectureLiturgique.objects.none()
        )
        self.fields["lecture_liturgique"].required = False
        self.fields["lecture_liturgique"].empty_label = (
            "Aucune lecture précise"
        )
        self.fields["lecture_liturgique"].help_text = (
            "La première lecture, le psaume ou la deuxième lecture "
            "peuvent être liés au lecteur."
        )

    def clean(self):
        cleaned_data = super().clean()
        messe = cleaned_data.get("messe")
        lecteur = cleaned_data.get("lecteur")
        ordre = cleaned_data.get("ordre")
        role_liturgique = cleaned_data.get("role_liturgique")
        lecture_liturgique = cleaned_data.get("lecture_liturgique")
        if not messe or not lecteur or not role_liturgique or not ordre:
            return cleaned_data

        roles_par_ordre = dict(messe.postes_liturgiques_requis)
        role_attendu = roles_par_ordre.get(ordre)
        if role_attendu is None:
            self.add_error(
                "ordre",
                "Ce numéro de poste ne correspond pas au nombre de lecteurs requis.",
            )
        elif role_liturgique != role_attendu and lecture_liturgique is None:
            self.add_error(
                "role_liturgique",
                "Le rôle choisi ne correspond pas à ce numéro de poste.",
            )

        if DisponibiliteLecteur.lecteur_est_indisponible(
            lecteur,
            messe.date_messe,
        ):
            self.add_error(
                "lecteur",
                "Ce lecteur est indisponible à la date de cette messe.",
            )

        affectations = Affectation.objects.filter(messe=messe)
        if self.instance.pk:
            affectations = affectations.exclude(pk=self.instance.pk)

        if affectations.filter(lecteur=lecteur).exists():
            self.add_error(
                "lecteur",
                "Ce lecteur est déjà programmé pour cette messe.",
            )
        if affectations.filter(role_liturgique=role_liturgique).exists():
            if role_liturgique == "LECTEUR_SUPPLEMENTAIRE":
                pass
            else:
                self.add_error(
                    "role_liturgique",
                    "Ce poste liturgique est déjà attribué pour cette messe.",
                )
        if affectations.filter(ordre=ordre).exists():
            self.add_error(
                "ordre",
                "Ce numéro de poste est déjà attribué pour cette messe.",
            )
        if affectations.count() >= messe.nombre_lecteurs_requis:
            self.add_error(
                "messe",
                "Cette messe a déjà atteint son nombre maximal de lecteurs.",
            )
        return cleaned_data


class ProgrammationMesseForm(forms.Form):
    """Programme tous les postes obligatoires d'une messe."""

    def __init__(self, *args, messe, **kwargs):
        super().__init__(*args, **kwargs)
        self.messe = messe
        self.postes = messe.postes_liturgiques_requis
        self.lectures_par_ordre = {}

        lecteurs = DisponibiliteLecteur.lecteurs_disponibles_pour(
            messe.date_messe
        ).select_related("candidat").order_by(
            "candidat__nom",
            "candidat__post_nom",
            "candidat__prenom",
        )
        affectations_existantes = {
            affectation.ordre: affectation
            for affectation in Affectation.objects.filter(messe=messe)
        }
        for ordre, role in self.postes:
            champ = self.nom_champ(ordre)
            lectures = messe.lectures_pour_role(role)
            lecture = lectures.first()
            self.lectures_par_ordre[ordre] = lecture
            self.fields[champ] = LecteurAvecNiveauChoiceField(
                label=self.libelle_poste(ordre, role),
                queryset=lecteurs,
                widget=forms.Select(attrs={"class": "form-select"}),
                help_text=(
                    f"Lecture associée : {lecture.reference_biblique}"
                    if lecture is not None
                    else "Ce poste n’est lié à aucune lecture biblique précise."
                ),
            )
            affectation = affectations_existantes.get(ordre)
            if affectation is not None:
                self.initial[champ] = affectation.lecteur_id
            if lectures.count() > 1:
                champ_lecture = self.nom_champ_lecture(ordre)
                self.fields[champ_lecture] = LectureLiturgiqueChoiceField(
                    label=f"Lecture exacte — {self.libelle_poste(ordre, role)}",
                    queryset=lectures,
                    widget=forms.Select(attrs={"class": "form-select"}),
                    help_text=(
                        "Repère conseillé : forme brève pour un débutant ; "
                        "forme longue pour un lecteur confirmé. Le choix reste libre."
                    ),
                )
                self.initial[champ_lecture] = (
                    affectation.lecture_liturgique_id
                    if affectation is not None
                    and affectation.lecture_liturgique_id
                    else lecture.pk
                )

    @staticmethod
    def nom_champ(ordre):
        return f"lecteur_poste_{ordre}"

    @staticmethod
    def nom_champ_lecture(ordre):
        return f"lecture_poste_{ordre}"

    @staticmethod
    def libelle_poste(ordre, role):
        if role == "LECTEUR_SUPPLEMENTAIRE":
            return f"Lecteur supplémentaire n°{ordre}"
        return dict(Affectation.ROLE)[role]

    def clean(self):
        cleaned_data = super().clean()
        lecteurs = [
            cleaned_data.get(self.nom_champ(ordre))
            for ordre, _ in self.postes
        ]
        lecteurs = [lecteur for lecteur in lecteurs if lecteur is not None]
        if len(lecteurs) != len(self.postes):
            return cleaned_data
        if len({lecteur.pk for lecteur in lecteurs}) != len(lecteurs):
            raise forms.ValidationError(
                "Un même lecteur ne peut pas occuper plusieurs postes dans une messe."
            )
        return cleaned_data

    def save(self, modifie_par=None):
        affectations_creees = []
        with transaction.atomic():
            affectations_existantes = {
                affectation.ordre: affectation
                for affectation in Affectation.objects.select_for_update().filter(
                    messe=self.messe
                )
            }
            if len(affectations_existantes) > self.messe.nombre_lecteurs_requis:
                raise ValidationError(
                    "Cette messe contient déjà trop d'affectations."
                )

            for ordre, role in self.postes:
                lecteur = self.cleaned_data[self.nom_champ(ordre)]
                lecture = self.cleaned_data.get(
                    self.nom_champ_lecture(ordre),
                    self.lectures_par_ordre[ordre],
                )
                affectation = affectations_existantes.get(ordre)
                if affectation is not None:
                    if (
                        affectation.lecteur_id != lecteur.pk
                        or affectation.role_liturgique != role
                    ):
                        raise ValidationError(
                            "Une affectation existante doit être modifiée depuis son historique."
                        )
                    if affectation.lecture_liturgique_id != getattr(
                        lecture,
                        "pk",
                        None,
                    ):
                        affectation.lecture_liturgique = lecture
                        affectation.save(
                            update_fields=[
                                "lecture_liturgique",
                                "updated_at",
                            ]
                        )
                    continue
                affectation = Affectation.objects.create(
                    messe=self.messe,
                    lecteur=lecteur,
                    role_liturgique=role,
                    ordre=ordre,
                    lecture_liturgique=lecture,
                )
                affectations_creees.append(affectation)
            if modifie_par is not None:
                HistoriqueMesse.objects.filter(
                    affectation__in=affectations_creees,
                    action=HistoriqueMesse.Action.PROGRAMMATION,
                ).update(modifie_par=modifie_par)
        return affectations_creees


class DisponibiliteLecteurForm(forms.ModelForm):
    class Meta:
        model = DisponibiliteLecteur
        fields = ("lecteur", "statut", "date_debut", "date_fin", "observation")
        widgets = {
            "lecteur": forms.Select(attrs={"class": "form-select"}),
            "statut": forms.Select(attrs={"class": "form-select"}),
            "date_debut": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "date_fin": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "observation": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lecteur"].queryset = Lecteur.objects.select_related(
            "candidat"
        ).order_by(
            "candidat__nom",
            "candidat__post_nom",
            "candidat__prenom",
        )


class ChoisirRemplacantForm(forms.Form):
    lecteur_remplacant = forms.ModelChoiceField(
        label="Lecteur remplaçant",
        queryset=Lecteur.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, remplacement, **kwargs):
        super().__init__(*args, **kwargs)
        self.remplacement = remplacement
        affectation = remplacement.affectation
        lecteurs_deja_programmes = Affectation.objects.filter(
            messe=affectation.messe
        ).exclude(pk=affectation.pk).values_list("lecteur_id", flat=True)
        self.fields[
            "lecteur_remplacant"
        ].queryset = DisponibiliteLecteur.lecteurs_disponibles_pour(
            affectation.messe.date_messe
        ).filter(
            niveau=remplacement.lecteur_initial.niveau
        ).exclude(pk__in=lecteurs_deja_programmes).exclude(
            pk=remplacement.lecteur_initial_id
        ).select_related("candidat").order_by(
            "candidat__nom",
            "candidat__post_nom",
            "candidat__prenom",
        )

    def save(self, utilisateur):
        with transaction.atomic():
            remplacement = RemplacementMesse.objects.select_for_update().select_related(
                "affectation__messe",
                "lecteur_initial",
            ).get(pk=self.remplacement.pk)
            if remplacement.statut != RemplacementMesse.Statut.EN_ATTENTE:
                raise ValidationError("Ce remplacement a déjà été traité.")

            lecteur = self.cleaned_data["lecteur_remplacant"]
            affectation = remplacement.affectation
            if lecteur.niveau != remplacement.lecteur_initial.niveau:
                raise ValidationError(
                    "Le remplaçant doit avoir le même niveau que le lecteur indisponible."
                )
            if DisponibiliteLecteur.lecteur_est_indisponible(
                lecteur,
                affectation.messe.date_messe,
            ):
                raise ValidationError(
                    "Le lecteur choisi est indisponible pour cette messe."
                )
            if Affectation.objects.filter(
                messe=affectation.messe,
                lecteur=lecteur,
            ).exclude(pk=affectation.pk).exists():
                raise ValidationError(
                    "Ce lecteur est déjà programmé pour cette messe."
                )

            affectation.lecteur = lecteur
            affectation.confirme = False
            affectation.confirme_le = None
            affectation.save(
                update_fields=[
                    "lecteur",
                    "confirme",
                    "confirme_le",
                    "updated_at",
                ]
            )
            remplacement.lecteur_remplacant = lecteur
            remplacement.statut = RemplacementMesse.Statut.ACCEPTE
            remplacement.traite_le = timezone.now()
            remplacement.traite_par = utilisateur
            remplacement.save(
                update_fields=[
                    "lecteur_remplacant",
                    "statut",
                    "traite_le",
                    "traite_par",
                ]
            )
            HistoriqueMesse.objects.create(
                messe=affectation.messe,
                affectation=affectation,
                lecteur_initial=remplacement.lecteur_initial,
                lecteur_final=lecteur,
                role_liturgique=affectation.role_liturgique,
                action=HistoriqueMesse.Action.REMPLACEMENT,
                modifie_par=utilisateur,
            )

        return affectation


class ProgrammeHebdomadaireForm(forms.Form):
    date_lundi = forms.DateField(
        label="Date du lundi de la semaine",
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    lieu = forms.CharField(
        label="Lieu",
        initial="Cathédrale Notre-Dame du Congo",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    fin_samedi_soir = forms.TimeField(
        label="Fin de la messe du samedi à 18h00",
        widget=forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
    )
    fin_dimanche_0630 = forms.TimeField(
        label="Fin de la messe du dimanche à 06h30",
        widget=forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
    )
    fin_dimanche_0900 = forms.TimeField(
        label="Fin de la messe du dimanche à 09h00",
        widget=forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
    )
    fin_dimanche_1100 = forms.TimeField(
        label="Fin de la messe du dimanche à 11h00",
        widget=forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
    )
    fin_dimanche_1830 = forms.TimeField(
        label="Fin de la messe du dimanche à 18h30",
        widget=forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
    )

    def clean_date_lundi(self):
        date_lundi = self.cleaned_data["date_lundi"]
        if date_lundi.weekday() != 0:
            raise forms.ValidationError("Veuillez sélectionner un lundi.")
        return date_lundi

    def clean(self):
        cleaned_data = super().clean()
        controles = (
            ("fin_samedi_soir", time(18, 0), None),
            ("fin_dimanche_0630", time(6, 30), time(9, 0)),
            ("fin_dimanche_0900", time(9, 0), time(11, 0)),
            ("fin_dimanche_1100", time(11, 0), time(18, 30)),
            ("fin_dimanche_1830", time(18, 30), None),
        )
        for champ, debut, limite in controles:
            fin = cleaned_data.get(champ)
            if fin and fin <= debut:
                self.add_error(champ, "L'heure de fin doit être après l'heure de début.")
            if fin and limite and fin >= limite:
                self.add_error(
                    champ,
                    "La messe doit se terminer avant le début de la suivante.",
                )
        return cleaned_data
