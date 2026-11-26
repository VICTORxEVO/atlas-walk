"""
python manage.py translations extract   ->  update locale/<lang>/LC_MESSAGES/django.po
python manage.py translations compile   ->  build the .mo files Django reads

Why not Django's own "makemessages" / "compilemessages"?
They need the GNU gettext programs, which Windows doesn't have. This command
does the same job with Babel (pure Python):

  1. Finds every text marked for translation: {% translate %} and
     {% blocktranslate %} in templates, _() / gettext() in Python files.
     Templates are first converted with Django's own templatize(), the exact
     step makemessages uses, so the keys match what Django looks up.
  2. Merges them into the .po file of each language. Translations you
     already wrote are kept; texts that no longer exist are marked obsolete.
  3. "compile" turns each .po (human-readable) into a .mo (fast, binary).
"""
from io import BytesIO
from pathlib import Path

from babel.messages.catalog import Catalog
from babel.messages.extract import DEFAULT_KEYWORDS, extract
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils.translation.template import templatize

# Function names that mark text for translation (and where the text is in the call)
KEYWORDS = {
    **DEFAULT_KEYWORDS,
    'gettext_lazy': None,
    'ngettext_lazy': (1, 2),
    'pgettext_lazy': ((1, 'c'), 2),
    'npgettext_lazy': ((1, 'c'), 2, 3),
    'gettext_noop': None,
}
SKIP_DIRS = {'.venv', 'venv', 'node_modules', 'migrations', 'media', 'staticfiles', '.git', '__pycache__'}
DOMAIN = 'django'
# Babel's newest rules give French 3 plural forms; gettext and Django use 2
# ("1 article" / "2 articles"), so we pin the classic rule.
PLURAL_RULES = {'fr': (2, '(n > 1)')}


def set_plural_rule(catalog, lang):
    if lang in PLURAL_RULES:
        catalog._num_plurals, catalog._plural_expr = PLURAL_RULES[lang]


def _source_files(root):
    for path in sorted(root.rglob('*')):
        if not path.is_file() or SKIP_DIRS & set(path.relative_to(root).parts):
            continue
        if path.suffix == '.py' and not path.name.startswith('test'):
            yield path, 'python'
        elif path.suffix in {'.html', '.txt'} and 'templates' in path.relative_to(root).parts:
            yield path, 'template'


class Command(BaseCommand):
    help = 'Extract translatable texts into .po files, or compile .po files into .mo.'

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['extract', 'compile'])

    def handle(self, action, **options):
        self.root = Path(settings.BASE_DIR)
        self.locale_dir = Path(settings.LOCALE_PATHS[0])
        # Every language except the one the code is written in
        self.languages = [code for code, _ in settings.LANGUAGES if code != settings.LANGUAGE_CODE]
        getattr(self, action)()

    # ---------- extract ----------
    def extract(self):
        template = Catalog(project='Atlas Walk', fuzzy=False)
        for path, kind in _source_files(self.root):
            source = path.read_text(encoding='utf-8')
            if kind == 'template':
                source = templatize(source, origin=str(path))
                # templatize() keeps the template's indentation, which Python's
                # tokenizer rejects. Texts are on one line each, so it's safe to strip.
                source = '\n'.join(line.lstrip() for line in source.splitlines())
            location = path.relative_to(self.root).as_posix()
            for lineno, message, comments, context in extract(
                'python', BytesIO(source.encode('utf-8')), keywords=KEYWORDS,
                comment_tags=('Translators',), options={'encoding': 'utf-8'},
            ):
                template.add(message, locations=[(location, lineno)], auto_comments=comments,
                             context=context)
        self.stdout.write(f'Found {len(template)} texts to translate.')

        for lang in self.languages:
            po_path = self.locale_dir / lang / 'LC_MESSAGES' / f'{DOMAIN}.po'
            if po_path.exists():
                with po_path.open('rb') as f:
                    catalog = read_po(f, locale=lang)
            else:
                po_path.parent.mkdir(parents=True, exist_ok=True)
                catalog = Catalog(locale=lang, project='Atlas Walk', fuzzy=False)
            set_plural_rule(catalog, lang)
            # Keep existing translations, add new texts, drop guesses ("fuzzy matching")
            catalog.update(template, no_fuzzy_matching=True)
            with po_path.open('wb') as f:
                write_po(f, catalog, width=100, ignore_obsolete=True)
            missing = sum(1 for m in catalog if m.id and not self._translated(m))
            self.stdout.write(f'  {lang}: {po_path.relative_to(self.root)} ({missing} not translated yet)')

    # ---------- compile ----------
    def compile(self):
        for lang in self.languages:
            po_path = self.locale_dir / lang / 'LC_MESSAGES' / f'{DOMAIN}.po'
            if not po_path.exists():
                raise CommandError(f'{po_path} is missing. Run "translations extract" first.')
            with po_path.open('rb') as f:
                catalog = read_po(f, locale=lang)
            with po_path.with_suffix('.mo').open('wb') as f:
                write_mo(f, catalog)
            done = sum(1 for m in catalog if m.id and self._translated(m))
            self.stdout.write(f'  {lang}: compiled {done} translations')

    @staticmethod
    def _translated(message):
        strings = message.string if isinstance(message.string, (list, tuple)) else [message.string]
        return all(strings) and not message.fuzzy
