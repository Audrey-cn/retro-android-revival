"""Verify translations_reports.py matches source JSON."""
import json
import re
import sys

# Read the source JSON
with open('/Users/audrey/.gemini/antigravity/brain/574b55f7-df19-4a96-b6fd-5ef1434bfbeb/scratch/untrans_reports.json', 'r', encoding='utf-8') as f:
    source_data = json.load(f)

# Import the translations
import translations_reports

# Verify counts
source_keys = [entry['key'] for entry in source_data]
trans_keys = list(translations_reports.TRANSLATIONS.keys())

print(f'Source entries: {len(source_data)}')
print(f'Translations entries: {len(translations_reports.TRANSLATIONS)}')

# Check key match
missing = set(source_keys) - set(trans_keys)
extra = set(trans_keys) - set(source_keys)
if missing:
    print(f'MISSING keys: {missing}')
if extra:
    print(f'EXTRA keys: {extra}')
if not missing and not extra:
    print('All keys match!')

# Verify placeholder matching
placeholder_pattern = re.compile(r'%[a-zA-Z0-9_]+|<[^>]+>|\{\d+\}')

def extract_placeholders(text):
    return set(placeholder_pattern.findall(text))

print()
print('Verifying placeholder matching...')
mismatches = []
for entry in source_data:
    key = entry['key']
    en = entry['en']
    zh = translations_reports.TRANSLATIONS.get(key)
    if zh is None:
        mismatches.append((key, 'missing translation'))
        continue

    en_placeholders = extract_placeholders(en)
    zh_placeholders = extract_placeholders(zh)

    if en_placeholders != zh_placeholders:
        missing_in_zh = en_placeholders - zh_placeholders
        extra_in_zh = zh_placeholders - en_placeholders
        mismatches.append((key, f'en={en_placeholders}, zh={zh_placeholders}'))

if mismatches:
    print(f'Found {len(mismatches)} mismatches:')
    for key, issue in mismatches:
        print(f'  {key}: {issue}')
else:
    print('All placeholders match 100%!')

# Verify Python syntax
print()
print('Checking Python syntax...')
try:
    compile(open('translations_reports.py', encoding='utf-8').read(), 'translations_reports.py', 'exec')
    print('Python syntax is valid!')
except SyntaxError as e:
    print(f'Syntax error: {e}')
    sys.exit(1)

if missing or extra or mismatches:
    sys.exit(1)
print()
print('VERIFICATION PASSED')
