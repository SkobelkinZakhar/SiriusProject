import re
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from django.core import signing
from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .market_constructor import ask_json, market_variants
from .models import InvestmentProfile
from .moex_portfolio import MoexQuotes
from .profile_portfolio import build_portfolio, instrument_catalog, profile_radar
from .serializers import InvestmentProfileSerializer


DISCUSSION_SALT = 'moex-portfolio-discussion-v1'


@lru_cache(maxsize=1)
def quotes_client():
    ca_file = Path(__file__).with_name('moex-ca.pem')
    return MoexQuotes(ca_file=str(ca_file) if ca_file.is_file() else None)


class PortfolioQuery(serializers.Serializer):
    budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('1'), required=False)
    exclude = serializers.CharField(required=False, allow_blank=True, max_length=1200)
    preference = serializers.CharField(required=False, allow_blank=True, max_length=240)


class DiscussionRequest(serializers.Serializer):
    snapshot = serializers.CharField(max_length=10000)
    question = serializers.CharField(max_length=420)


def discussion_snapshot(user_id, variant):
    facts = {'user': user_id, 'name': variant['name'], 'description': variant['description'], 'budget': str(variant['budget']),
             'buckets': {key: {k: str(v) for k, v in bucket.items()} for key, bucket in variant['buckets'].items()},
             'positions': [{key: str(row[key]) for key in ('ticker', 'name', 'class', 'reason', 'lot_price', 'amount', 'lots')}
                           for row in variant['positions'] if row.get('lots')]}
    return signing.dumps(facts, salt=DISCUSSION_SALT, compress=True)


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
        if any(not re.fullmatch(r'[A-Z0-9]{1,14}', ticker) for ticker in excluded):
            return Response({'detail': 'Проверьте список исключённых тикеров.'}, status=400)
        radar = profile_radar(profile)
        try:
            if budget is None:
                result = build_portfolio(profile, quotes_client())
                result['catalog'] = instrument_catalog()
            else:
                result = market_variants(profile, quotes_client(), budget, radar, excluded, parameters.get('preference', ''))
                for variant in result['variants']:
                    variant['discussion_snapshot'] = discussion_snapshot(request.user.pk, variant)
        except (ValueError, KeyError, TypeError, InvalidOperation):
            return Response({'detail': 'В сохранённом профиле некорректное распределение активов.'}, status=422)
        except OSError:
            return Response({'detail': 'Котировки Мосбиржи временно недоступны. Попробуйте ещё раз.'}, status=503)
        result['profile'] = InvestmentProfileSerializer(profile).data
        result['radar'] = radar
        return Response(result, headers={'Cache-Control': 'private, no-store'})

    def post(self, request):
        serializer = DiscussionRequest(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            facts = signing.loads(serializer.validated_data['snapshot'], salt=DISCUSSION_SALT, max_age=1800)
            if facts.pop('user', None) != request.user.pk:
                raise signing.BadSignature()
        except signing.BadSignature:
            return Response({'detail': 'Пересчитайте портфель, чтобы обсудить этот состав.'}, status=400)
        prompt = ('Ответь на вопрос об учебном составе по-русски в JSON {"answer":"…"}. '
                  'Используй только факты подписанного расчёта. Не выдумывай котировки, прогнозы, сравнения или рекомендации купить. '
                  'Если для ответа нужны другие данные, сообщи, какие. Пиши до 800 символов. '
                  'Если человек хочет изменить состав, объясни, что можно поменять предпочтение или исключения в калькуляторе.')
        output = ask_json(prompt, {'portfolio': facts, 'question': serializer.validated_data['question']})
        answer = output.get('answer')
        if not isinstance(answer, str) or not answer.strip():
            return Response({'detail': 'Обсуждение временно недоступно. Расчёт сохранён на экране.'}, status=503)
        return Response({'answer': answer.strip()[:1200]}, headers={'Cache-Control': 'private, no-store'})
