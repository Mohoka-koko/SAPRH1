"""
Lleva las fotos de perfil de una computadora a otra (se emparejan por email).

    python manage.py fotos_perfil exportar fotos.zip
    python manage.py fotos_perfil importar fotos.zip
"""
import json
import zipfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Exporta o importa las fotos de perfil.'

    def add_arguments(self, parser):
        parser.add_argument('accion', choices=['exportar', 'importar'])
        parser.add_argument('archivo')

    def handle(self, *args, accion, archivo, **options):
        getattr(self, accion)(archivo)

    def exportar(self, archivo):
        Usuario = get_user_model()
        indice = {}
        with zipfile.ZipFile(archivo, 'w') as z:
            for u in Usuario.objects.exclude(foto_perfil='').exclude(foto_perfil=None):
                if not u.foto_perfil.storage.exists(u.foto_perfil.name):
                    self.stderr.write(f'Falta el archivo de {u.email}: {u.foto_perfil.name}')
                    continue
                nombre = f'{u.pk}_{Path(u.foto_perfil.name).name}'
                with u.foto_perfil.open('rb') as f:
                    z.writestr(nombre, f.read())
                indice[u.email] = nombre
            z.writestr('indice.json', json.dumps(indice))
        self.stdout.write(f'Fotos exportadas: {len(indice)}')

    def importar(self, archivo):
        Usuario = get_user_model()
        total = 0
        with zipfile.ZipFile(archivo) as z:
            for email, nombre in json.loads(z.read('indice.json')).items():
                u = Usuario.objects.filter(email=email).first()
                if not u:
                    self.stderr.write(f'No existe el usuario {email}, se omite.')
                    continue
                destino = nombre.split('_', 1)[1]
                u.foto_perfil.save(destino, ContentFile(z.read(nombre)), save=False)
                u.save(update_fields=['foto_perfil'])
                total += 1
        self.stdout.write(f'Fotos importadas: {total}')