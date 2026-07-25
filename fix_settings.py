from pathlib import Path
p = Path('Gestion_lecteurs/settings.py')
t = p.read_text(encoding='utf-8')
old = "    'django.contrib.staticfiles',\n    'comptes',\n]"
new = "    'django.contrib.staticfiles',\n    'comptes',\n    'candidats',\n]"
if old not in t:
    raise SystemExit('target block not found')
p.write_text(t.replace(old, new, 1), encoding='utf-8')
print('updated settings.py')
