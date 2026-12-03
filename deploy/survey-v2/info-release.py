"""Install the project overview and methodology into the active web bundle."""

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
assets = work / release
shutil.copytree(main.parent, assets)
shutil.copyfile(source / 'info-pages.js', assets / 'info-pages.js')
for name, export in [('AboutView', 'About'), ('ContactsView', 'Methodology')]:
    chunk, = set(re.findall(rf'\./({name}-[\w-]+\.js)', entry_source))
    (assets / chunk).write_text(f"export {{{export} as default}} from './info-pages.js'\n", encoding='utf-8')
styles = assets / 'survey-v2.css'
info_styles = (source / 'info-pages.css').read_text(encoding='utf-8')
if info_styles.strip() not in styles.read_text(encoding='utf-8'):
    with styles.open('a', encoding='utf-8') as output:
        output.write(info_styles)
html = html.replace(f'/assets/{entry}', f'/assets/{release}/{main.name}', 1)
(work / 'index.html').write_text(html, encoding='utf-8')
