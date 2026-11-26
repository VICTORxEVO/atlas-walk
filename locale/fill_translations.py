"""
Copy the translations from translations_data.py into the .po files.

Usage (from the project folder):
    python manage.py translations extract    # 1. find texts
    python locale/fill_translations.py       # 2. fill in translations
    python manage.py translations compile    # 3. build .mo files

It checks that every placeholder (%(name)s, {amount}, <strong>...) is kept,
and lists any text that still has no translation.
"""
import re
import sys
from pathlib import Path

from babel.messages.pofile import read_po, write_po

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from translations_data import P, T  # noqa: E402

LANG_INDEX = {'fr': 0, 'ar': 1}
PLACEHOLDER = re.compile(r'%\([a-z_]+\)[sd]|\{[a-z_]+\}|</?strong>|__N__')


def placeholders(text):
    return sorted(PLACEHOLDER.findall(text))


def main():
    problems = 0
    for lang, idx in LANG_INDEX.items():
        po_path = HERE / lang / 'LC_MESSAGES' / 'django.po'
        with po_path.open('rb') as f:
            catalog = read_po(f, locale=lang)
        if lang == 'fr':  # same rule as Django: "1 article", "2 articles"
            catalog._num_plurals, catalog._plural_expr = 2, '(n > 1)'
        missing = []
        for message in catalog:
            if not message.id:
                continue
            if message.pluralizable:
                singular, plural = message.id
                if singular not in P:
                    missing.append(singular)
                    continue
                forms = P[singular][idx]
                if len(forms) != catalog.num_plurals:
                    print(f'  [{lang}] wrong number of plural forms for {singular!r}')
                    problems += 1
                    continue
                message.string = tuple(forms)
            else:
                if message.id not in T:
                    missing.append(message.id)
                    continue
                translated = T[message.id][idx]
                # Placeholders must survive translation, or Django will crash/garble the text
                if placeholders(translated) != placeholders(message.id):
                    print(f'  [{lang}] placeholder mismatch: {message.id!r} -> {translated!r}')
                    problems += 1
                    continue
                message.string = translated
            message.flags.discard('fuzzy')
        catalog.fuzzy = False
        with po_path.open('wb') as f:
            write_po(f, catalog, width=100, ignore_obsolete=True)
        print(f'{lang}: {len([m for m in catalog if m.id]) - len(missing)} translated, {len(missing)} missing')
        for text in missing:
            print(f'    missing: {text!r}')
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
