# Translations

Spoolio is written in English. Every other language is a JSON file in this folder, named by its language code (`de.json`, `fr.json`, `pt_BR.json`).

Each file maps the English text, exactly as it appears in `en.json`, to its translation:

```json
{
 "_meta": {"name": "Deutsch", "english": "German", "by": "Your name", "spoolio": "0.15.0"},
 "Add Spool": "Spule hinzufügen",
 "{n} of {m} spools": "{n} von {m} Spulen"
}
```

- Parts in braces, like `{n}`, stand for numbers, times or names. Keep them, in any order.
- Leave out anything you're not sure of. Spoolio shows the English text for it.
- Follow your language's own rules for capitals. Title Case is only for English.
- `python scripts/check_lang.py` lists what's missing and catches broken `{}` parts.

To try a file before it ships, put it in the `spoolio/lang` folder inside OrcaSlicer's data folder. Its texts are used on top of the built-in ones.
