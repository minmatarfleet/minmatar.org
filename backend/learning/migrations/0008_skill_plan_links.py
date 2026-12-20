import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("eveonline", "0133_eveskillset_is_active"),
        ("fittings", "0045_fitting_change_request_submit_note"),
        ("learning", "0007_tribe_group_requirement_codes"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SkillPlanLink",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("required", "Required"),
                            ("recommended", "Recommended"),
                        ],
                        default="required",
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "doctrine",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="skill_plan_links",
                        to="fittings.evedoctrine",
                    ),
                ),
                (
                    "fitting",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="skill_plan_links",
                        to="fittings.evefitting",
                    ),
                ),
                (
                    "plan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="links",
                        to="eveonline.eveskillset",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("doctrine__isnull", False),
                                ("fitting__isnull", True),
                            ),
                            models.Q(
                                ("doctrine__isnull", True),
                                ("fitting__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="skill_plan_link_one_target",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("doctrine__isnull", False)),
                        fields=("doctrine", "kind"),
                        name="skill_plan_link_doctrine_kind_unique",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("fitting__isnull", False)),
                        fields=("fitting",),
                        name="skill_plan_link_fitting_unique",
                    ),
                ],
            },
        ),
    ]
