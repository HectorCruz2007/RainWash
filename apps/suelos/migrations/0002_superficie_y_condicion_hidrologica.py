# Escrita a mano: renombra el campo en vez de borrarlo y crearlo, para no perder datos.

from django.db import migrations, models

CONDICION = [("buena", "Buena"), ("regular", "Regular"), ("mala", "Mala")]
SUPERFICIE = [
    ("desnudo", "Suelo desnudo"),
    ("vegetacion", "Vegetación"),
    ("caminos", "Caminos"),
    ("otra", "Otras coberturas"),
]
TEXTURA = [
    ("arena", "Arena"),
    ("arena_franca", "Arena franca"),
    ("franca_arenosa", "Franca arenosa"),
    ("franca", "Franca"),
    ("franca_limosa", "Franca limosa"),
    ("limo", "Limo"),
    ("franca_arcillo_arenosa", "Franca arcillo arenosa"),
    ("franca_arcillosa", "Franca arcillosa"),
    ("franca_limo_arcillosa", "Franca limo arcillosa"),
    ("arcilla_arenosa", "Arcilla arenosa"),
    ("arcilla_limosa", "Arcilla limosa"),
    ("arcilla", "Arcilla"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("suelos", "0001_initial"),
    ]

    operations = []
    for modelo in ("suelo", "historicalsuelo"):
        operations += [
            migrations.RenameField(
                model_name=modelo,
                old_name="condicion_superficie",
                new_name="condicion_hidrologica",
            ),
            migrations.AlterField(
                model_name=modelo,
                name="condicion_hidrologica",
                field=models.CharField(
                    choices=CONDICION, max_length=20, verbose_name="condición hidrológica"
                ),
            ),
            migrations.AddField(
                model_name=modelo,
                name="superficie_predominante",
                field=models.CharField(choices=SUPERFICIE, default="vegetacion", max_length=20),
            ),
            migrations.AlterField(
                model_name=modelo,
                name="textura",
                field=models.CharField(choices=TEXTURA, max_length=30),
            ),
        ]
