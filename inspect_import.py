import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Gestion_lecteurs.settings')
import django
django.setup()
try:
    import lecteurs.models as lm
    print('lecteurs.models imported:', lm)
    print('Lecteur attr:', getattr(lm, 'Lecteur', None))
except Exception as e:
    import traceback
    traceback.print_exc()
