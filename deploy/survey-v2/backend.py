"""Versioned survey catalogue and response validation."""

import json
from pathlib import Path

from django.db import transaction

from .models import SurveyQuestion


CATALOG = json.loads(Path(__file__).with_name('survey_v2.json').read_text(encoding='utf-8'))
FIRST_ORDER = 201
LAST_ORDER = FIRST_ORDER + len(CATALOG) - 1


def questions():
    return SurveyQuestion.objects.filter(order__range=(FIRST_ORDER, LAST_ORDER), is_enabled=True).order_by('order')


@transaction.atomic
def install():
    for order, item in enumerate(CATALOG, FIRST_ORDER):
        SurveyQuestion.objects.update_or_create(order=order, defaults={'text': item['text'], 'is_enabled': True})


def listing():
    return [{**CATALOG[question.order - FIRST_ORDER], 'id': question.id} for question in questions()]


def normalize(answers, version):
    items = {item['id']: item for item in listing()}
    ids = {answer['question_id'] for answer in answers}
    if version != 2 and not ids.intersection(items):
        return answers
    if version != 2 or ids != items.keys() or len(items) != len(CATALOG):
        raise ValueError('Откройте актуальную анкету и ответьте на все 12 вопросов.')
    result = []
    for answer in answers:
        item = items[answer['question_id']]
        value = answer['answer_value']
        options = item.get('options')
        limit = len(options) if options else len(item['actions']) * 2
        if type(value) is not int or not 1 <= value <= limit:
            raise ValueError('Выберите один из предложенных вариантов ответа.')
        if options:
            label = options[value - 1]
        else:
            action, reason = divmod(value - 1, 2)
            label = f"{item['actions'][action]}. Причина: {item['reasons'][action][reason]}"
        result.append({**answer, 'answer_label': label})
    return result
