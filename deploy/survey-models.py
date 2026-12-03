"""Update the model chain on top of the currently deployed survey."""

import ast
import pathlib
import re
import shutil
import sys


CHAIN = '''def _calculate_risk_score_with_ai(answers: List[Dict[str, Any]]) -> Dict[str, Any]:
    from urllib3.util import Timeout

    if not settings.POLZA_API_KEY:
        return _fallback_calculate_risk_score(answers)

    system_prompt, user_prompt = _build_ai_prompt(answers)
    headers = {'Authorization': f'Bearer {settings.POLZA_API_KEY}'}
    url = f"{settings.POLZA_BASE_URL.rstrip('/')}/chat/completions"
    for model in ('ag/gemini-3.5-flash-lite', 'ds/deepseek-v4.1-flash'):
        payload = {
            'model': model,
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt},
            ],
            'temperature': 0,
            'max_tokens': 1400,
            'response_format': {'type': 'json_object'},
        }
        started = time.monotonic()
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=Timeout(total=30, connect=4, read=30))
            if response.status_code in {401, 402, 403}:
                logger.warning('Survey AI gateway rejected request, status=%s', response.status_code)
                break
            response.raise_for_status()
            choice = response.json()['choices'][0]
            if choice.get('finish_reason') == 'length':
                raise ValueError('Truncated JSON')
            content = choice['message']['content']
            if not isinstance(content, str):
                raise ValueError('Missing JSON content')
            content = content.strip()
            if content.startswith('```json') and content.endswith('```'):
                content = content[7:-3].strip()
            parsed = _validate_and_normalize_ai_response(json.loads(content))
            logger.info('Survey AI success model=%s elapsed=%.2fs', model, time.monotonic() - started)
            return parsed
        except (requests.RequestException, ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            logger.warning('Survey AI failed model=%s reason=%s elapsed=%.2fs', model, type(error).__name__, time.monotonic() - started)

    return _fallback_calculate_risk_score(answers)
'''


PROMPT_RULES = '''
Одинаковые ответы оценивай по одинаковым правилам. Сначала определи балл, затем категорию по заданным границам и только потом доли. Вопросы о характере — косвенные признаки. Не приписывай прошлый инвестиционный опыт, доход, горизонт, размер капитала, поведение на рынке или когнитивную ловушку, если этого нет во входе. Учитывай смысл каждого вопроса: согласие с разными утверждениями не означает одну и ту же направленность признака. Не считай ответ 3 сильным сигналом. Не обещай доходность и не называй конкретные инструменты или точки покупки. Балл и доли — учебная оценка. Используй краткие нейтральные формулировки и одинаковый порядок ключей. Дай ровно пять рекомендаций и четыре черты; все элементы — короткие строки.'''


VALIDATOR = '''def _validate_and_normalize_ai_response(data: Dict[str, Any]) -> Dict[str, Any]:
    expected = {'risk_score', 'risk_category', 'asset_allocation', 'recommendations', 'key_traits'}
    if not isinstance(data, dict) or set(data) != expected:
        raise ValueError('Unexpected survey JSON shape')
    score = data['risk_score']
    if type(score) is not int or not 0 <= score <= 100:
        raise ValueError('Invalid risk score')
    boundaries = [(30, 'Conservative'), (60, 'Moderate'), (80, 'Growth'), (100, 'Aggressive')]
    data['risk_category'] = next(category for limit, category in boundaries if score <= limit)
    weights = data['asset_allocation']
    assets = {'stocks', 'bonds', 'cash', 'alternatives'}
    if not isinstance(weights, dict) or set(weights) != assets:
        raise ValueError('Missing asset weights')
    if not all(type(value) in (float, int) and 0 <= value <= 100 for value in weights.values()):
        raise ValueError('Invalid asset weight')
    if abs(sum(weights.values()) - 100) > 0.000001:
        raise ValueError('Asset weights must sum to 100')
    for field, count in (('recommendations', 5), ('key_traits', 4)):
        items = data[field]
        if not isinstance(items, list) or len(items) != count or not all(isinstance(item, str) and item.strip() for item in items):
            raise ValueError(f'Invalid {field}')
    return data
'''


def substitute(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected active source near {old[:70]}')
    return text.replace(old, new, 1)


def replace_function(source, name, implementation):
    node, = [node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == name]
    lines = source.splitlines(keepends=True)
    return ''.join(lines[:node.lineno-1]) + implementation + ''.join(lines[node.end_lineno:])


def prepare(site, backend, output, release):
    source = backend.read_text(encoding='utf-8')
    source = replace_function(source, '_calculate_risk_score_with_ai', CHAIN)
    source = replace_function(source, '_validate_and_normalize_ai_response', VALIDATOR)
    source = substitute(source, 'клиента, вытекающие из его ответов."""', 'клиента, вытекающие из его ответов.' + PROMPT_RULES + '"""')
    source = substitute(source, '    for answer in answers:\n        q_id', "    for answer in sorted(answers, key=lambda answer: answer['question_id']):\n        q_id")
    ast.parse(source)
    (output / 'risk_calculator.py').write_text(source, encoding='utf-8')

    html = (site / 'index.html').read_text(encoding='utf-8')
    relative, = re.findall(r'<script type="module" crossorigin src="/assets/([^"\s]+\.js)"></script>', html)
    main = site / 'assets' / relative
    entry = main.read_text(encoding='utf-8')
    survey, = set(re.findall(r'\./(SurveyView-[\w-]+\.js)', entry))
    chunk = (main.parent / survey).read_text(encoding='utf-8')
    chunk = substitute(chunk, 'M.post(D.SURVEY.SUBMIT,{answers:n})', 'M.post(D.SURVEY.SUBMIT,{answers:n},{timeout:75000})')
    destination = output / release
    shutil.copytree(main.parent, destination)
    (destination / survey).write_text(chunk, encoding='utf-8')
    result = substitute(html, f'/assets/{relative}', f'/assets/{release}/{main.name}')
    (output / 'index.html').write_text(result, encoding='utf-8')
    print(f'Prepared model chain and request deadline in {survey}')


if __name__ == '__main__':
    site, backend, output, release = sys.argv[1:]
    if not re.fullmatch(r'hotfix-[a-f0-9]{7,40}', release):
        raise ValueError('Invalid release identifier')
    prepare(pathlib.Path(site), pathlib.Path(backend), pathlib.Path(output), release)
