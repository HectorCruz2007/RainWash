"""Respaldos de la base de datos (RF-11.7)."""

from datetime import UTC, datetime, timedelta

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

from apps.comun import respaldos
from apps.parcelas.models import Parcela


@pytest.fixture(autouse=True)
def hash_rapido(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def carpeta(tmp_path, settings):
    settings.RESPALDOS_DIR = tmp_path / "respaldos"
    settings.RESPALDOS_A_CONSERVAR = 3
    return settings.RESPALDOS_DIR


@pytest.mark.django_db
def test_crear_y_listar(carpeta, django_user_model):
    django_user_model.objects.create_user("ana", password="x", rol="productor")
    respaldo = respaldos.crear()
    assert respaldo.ruta.parent == carpeta and respaldo.nombre.endswith(".json.gz")
    assert respaldo.bytes > 0
    assert respaldos.listar() == [respaldo]
    assert not list(carpeta.glob("*.tmp"))


@pytest.mark.django_db
def test_conserva_solo_los_ultimos(carpeta):
    inicio = datetime(2026, 12, 1, 3, tzinfo=UTC)
    for dia in range(5):
        respaldos.crear(ahora=inicio + timedelta(days=dia))
    fechas = [r.fecha.day for r in respaldos.listar()]
    assert len(fechas) == 3 and fechas == sorted(fechas, reverse=True)
    with pytest.raises(ValueError):
        respaldos.borrar_sobrantes(conservar=0)


@pytest.mark.django_db(transaction=True)
def test_restaurar_devuelve_los_datos(carpeta, django_user_model):
    ana = django_user_model.objects.create_user("ana", password="x", rol="productor")
    Parcela.objects.create(nombre="Norte", propietario=ana)
    respaldo = respaldos.crear()

    Parcela.objects.create(nombre="Creada después", propietario=ana)
    Parcela.objects.filter(nombre="Norte").delete()
    respaldos.restaurar(respaldo.ruta)

    assert list(Parcela.objects.values_list("nombre", flat=True)) == ["Norte"]
    assert django_user_model.objects.get().check_password("x")


@pytest.mark.django_db
def test_restaurar_rechaza_archivos_ajenos(tmp_path):
    otro = tmp_path / "datos.json"
    otro.write_text("[]")
    with pytest.raises(ValueError):
        respaldos.restaurar(otro)


@pytest.mark.django_db
def test_comandos(carpeta, capsys):
    call_command("respaldar", conservar=2)
    assert "Respaldo guardado" in capsys.readouterr().out
    archivo = respaldos.listar()[0].ruta
    with pytest.raises(CommandError, match="--si"):
        call_command("restaurar", str(archivo))
    with pytest.raises(CommandError, match="No es un respaldo"):
        call_command("restaurar", str(carpeta / "nada.json.gz"), si=True)


@pytest.mark.django_db
def test_pagina_solo_para_administrador(client, carpeta, django_user_model):
    productor = django_user_model.objects.create_user("ana", password="x", rol="productor")
    client.force_login(productor)
    assert client.get(reverse("respaldos")).status_code == 403

    admin = django_user_model.objects.create_user("jefa", password="x", rol="administrador")
    client.force_login(admin)
    respuesta = client.post(reverse("respaldos"))
    assert respuesta.status_code == 302
    nombre = respaldos.listar()[0].nombre
    assert nombre in client.get(reverse("respaldos")).content.decode()
    descarga = client.get(reverse("descargar_respaldo", args=[nombre]))
    assert descarga["Content-Disposition"].startswith("attachment")
    inexistente = reverse("descargar_respaldo", args=["rainwash-20000101-000000.json.gz"])
    assert client.get(inexistente).status_code == 404
