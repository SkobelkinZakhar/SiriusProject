import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from functools import lru_cache

import requests
from django.conf import settings
from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import InvestmentProfile
from .moex_portfolio import MoexQuotes
from .profile_portfolio import VARIANTS, build_portfolio, construct_portfolios, instrument_catalog, profile_radar
from .serializers import InvestmentProfileSerializer


@lru_cache(maxsize=1)
def quotes_client():
    ca_file = Path(__file__).with_name('moex-ca.pem')
    return MoexQuotes(ca_file=str(ca_file) if ca_file.is_file() else None)


class PortfolioQuery(serializers.Serializer):
    budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('1'), required=False)
    preferred = serializers.ChoiceField(choices=list(VARIANTS), default='sectors')
    exclude = serializers.CharField(required=False, allow_blank=True, max_length=180)
    explain = serializers.BooleanField(default=False)


def explain_variants(variants, radar):
    if not settings.POLZA_API_KEY:
        return {}
    facts = [{'id': item['id'], 'rule': item['description'], 'positions': [row['name'] for row in item['positions'] if row.get('lots')],
              'remainder': {key: str(bucket.get('remainder', 0)) for key, bucket in item['buckets'].items() if key in ('stocks', 'bonds')}}
             for item in variants]
    data = {'variants': facts, 'horizon': next((axis['answer'] for axis in radar if axis['label'] == 'Горизонт'), None)}
    prompt = ('Верни JSON {"variants":{"compact":{"name":"…","description":"…"},"sectors":{…},"horizon":{…}}}. '
              'Для каждого варианта дай короткое понятное русское название до 40 символов и отличие до 160 символов. '
              'Опирайся только на входные данные. Без новых инструментов, обещаний доходности и указаний купить. '
              'Нулевое число лотов означает, что вариант не сформирован. Не придумывай сроки.')
    try:
        response = requests.post(settings.POLZA_BASE_URL.rstrip('/') + '/chat/completions',
                                 headers={'Authorization': 'Bearer ' + settings.POLZA_API_KEY}, timeout=(3, 8),
                                 json={'model': 'ag/gemini-3.5-flash-lite', 'temperature': 0, 'max_tokens': 500,
                                       'response_format': {'type': 'json_object'}, 'messages': [
                                           {'role': 'system', 'content': prompt},
                                           {'role': 'user', 'content': json.dumps(data, ensure_ascii=False)},
                                       ]})
        response.raise_for_status()
        answers = json.loads(response.json()['choices'][0]['message']['content'])['variants']
        return {key: {'name': item['name'].strip(), 'description': item['description'].strip()}
                for key, item in answers.items() if key in VARIANTS and isinstance(item, dict)
                and isinstance(item.get('name'), str) and 0 < len(item['name'].strip()) <= 40
                and isinstance(item.get('description'), str) and 0 < len(item['description'].strip()) <= 160}
    except (requests.RequestException, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return {}


class MoexPortfolioView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        query = PortfolioQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        profile = InvestmentProfile.objects.filter(user=request.user).first()
        if profile is None:
            return Response({'detail': 'Сначала пройдите анкету.'}, status=404)

        parameters = query.validated_data
        budget = parameters.get('budget')
        excluded = set(filter(None, parameters.get('exclude', '').split(',')))
        catalog = instrument_catalog()
        if excluded.difference(item['ticker'] for item in catalog):
            return Response({'detail': 'Выберите бумаги из доступного списка.'}, status=400)
        radar = profile_radar(profile)
        try:
            if budget is None:
                result = build_portfolio(profile, quotes_client())
                result['catalog'] = catalog
            else:
                result = construct_portfolios(profile, quotes_client(), budget, radar, parameters['preferred'], excluded)
        except (ValueError, KeyError, TypeError, InvalidOperation):
            return Response({'detail': 'В сохранённом профиле некорректное распределение активов.'}, status=422)
        except OSError:
            return Response({'detail': 'Источник котировок временно недоступен.'}, status=503)
        result['profile'] = InvestmentProfileSerializer(profile).data
        result['radar'] = radar
        if budget is not None and parameters['explain']:
            result['explanations'] = explain_variants(result['variants'], radar)
        return Response(result, headers={'Cache-Control': 'private, no-store'})
