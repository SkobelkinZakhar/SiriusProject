"""Build the survey and results routes from the currently deployed assets."""

import pathlib
import re
import shutil
import sys


site, work = map(pathlib.Path, sys.argv[1:3])
release = sys.argv[3]
source = pathlib.Path(__file__).parent
html = (site / 'index.html').read_text(encoding='utf-8')
entry, = re.findall(r'<script type="module" crossorigin src="/assets/([^"\s]+\.js)"></script>', html)
main = site / 'assets' / entry
entry_source = main.read_text(encoding='utf-8')
survey, = set(re.findall(r'\./(SurveyView-[\w-]+\.js)', entry_source))
results, = set(re.findall(r'\./(ResultsView-[\w-]+\.js)', entry_source))
assert main.name == 'index-DhYhfS3T.js'
assets = work / release
shutil.copytree(main.parent, assets)
for original, destination in [('ui.js', survey), ('results.js', results), ('shared.js', 'survey-shared.js'), ('style.css', 'survey-v2.css')]:
    shutil.copyfile(source / original, assets / destination)
if (assets / 'info-pages.js').is_file():
    with (assets / 'survey-v2.css').open('a', encoding='utf-8') as styles:
        styles.write((source / 'info-pages.css').read_text(encoding='utf-8'))
html = html.replace(f'/assets/{entry}', f'/assets/{release}/{main.name}', 1)
html = re.sub(r'<script defer src="/assets/moex-results\.js\?v=[a-f0-9]+"></script>\s*', '', html)
(work / 'index.html').write_text(html, encoding='utf-8')
print(survey, results)
