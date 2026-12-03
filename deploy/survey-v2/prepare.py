import ast
import pathlib
import re
import shutil
import sys


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected live source: {old[:70]}')
    return text.replace(old, new, 1)


site, backend, target = map(pathlib.Path, sys.argv[1:4])
release = sys.argv[4]
source = pathlib.Path(__file__).parent
html = (site / 'index.html').read_text(encoding='utf-8')
entry, = re.findall(r'<script type="module" crossorigin src="/assets/([^"\s]+\.js)"></script>', html)
main = site / 'assets' / entry
survey, = set(re.findall(r'\./(SurveyView-[\w-]+\.js)', main.read_text(encoding='utf-8')))
assets = target / release
shutil.copytree(main.parent, assets)
for path in [assets / main.name, *assets.glob('HomeView-*.js')]:
    text = path.read_text(encoding='utf-8')
    text = text.replace('12 ситуационных дилемм', '12 вопросов и ситуаций').replace('12 дилемм', '12 вопросов')
    path.write_text(text, encoding='utf-8')
shutil.copyfile(source / 'ui.js', assets / survey)
shutil.copyfile(source / 'style.css', assets / 'survey-v2.css')
(target / 'index.html').write_text(replace(html, f'/assets/{entry}', f'/assets/{release}/{main.name}'), encoding='utf-8')

views = (backend / 'views.py').read_text(encoding='utf-8')
views = replace(views, 'from .risk_calculator import calculate_risk_score', 'from .risk_calculator import calculate_risk_score\nfrom . import survey_v2')
views = replace(views, "        questions = SurveyQuestion.objects.filter(is_enabled=True).order_by('order')", "        if request.query_params.get('version') == '2':\n            return Response({'questions': survey_v2.listing(), 'version': 2})\n        questions = SurveyQuestion.objects.filter(is_enabled=True).exclude(order__range=(survey_v2.FIRST_ORDER, survey_v2.LAST_ORDER)).order_by('order')")
views = replace(views, "        answers_data = serializer.validated_data['answers']", "        try:\n            answers_data = survey_v2.normalize(serializer.validated_data['answers'], request.data.get('version'))\n        except ValueError as error:\n            return Response({'error': str(error)}, status=400)")
risk = (backend / 'risk_calculator.py').read_text(encoding='utf-8')
risk = replace(risk, "('ag/gemini-2.5-flash-lite', 'ds/deepseek-v4-flash')", "('ag/gemini-3.5-flash-lite', 'ds/deepseek-v4.1-flash')")
risk = replace(risk, 'Шкала: 1 — Категорически не согласен, 5 — Полностью согласен (если вопрос подразумевает степень согласия).', 'Для текстовых ответов учитывай фактический выбор и указанную причину. Для старых числовых ответов: 1 — полностью согласен, 5 — полностью не согласен.')
risk = replace(risk, '''        user_prompt += f"- Вопрос: \\"{text}\\" -> Ответ: {val}\\n"'''.replace('\\\\','\\'), '''        label = answer.get('answer_label', val)
        user_prompt += f"- Вопрос: \\"{text}\\" -> Ответ: {label}\\n"'''.replace('\\\\','\\'))
for path, text in [('views.py', views), ('risk_calculator.py', risk)]:
    ast.parse(text)
    (target / path).write_text(text, encoding='utf-8')
shutil.copyfile(source / 'backend.py', target / 'survey_v2.py')
shutil.copyfile(source / 'catalog.json', target / 'survey_v2.json')
print(survey)
