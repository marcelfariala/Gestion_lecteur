import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Gestion_lecteurs.settings')
import django
django.setup()
import importlib
mods = ['comptes.models', 'candidats.models', 'lecteurs.models']
for m in mods:
    print('IMPORT', m)
    importlib.import_module(m)
print('all imports ok')
