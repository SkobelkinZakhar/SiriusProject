from decimal import Decimal, InvalidOperation
from pathlib import Path
from functools import lru_cache

from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import InvestmentProfile
from .moex_portfolio import MoexQuotes, calculate_portfolio


@lru_cache(maxsize=1)
def quotes_client():
    ca_file = Path(__file__).with_name('moex-ca.pem')
    return MoexQuotes(ca_file=str(ca_file) if ca_file.is_file() else None)


class PortfolioQuery(serializers.Serializer):
    budget = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('1'), required=False)


class MoexPortfolioView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        query = PortfolioQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        profile = InvestmentProfile.objects.filter(user=request.user).first()
        if profile is None:
            return Response({'detail': 'Сначала пройдите анкету.'}, status=404)

        try:
            result = calculate_portfolio(
                profile.asset_allocation, ('SBER', 'LKOH', 'YDEX'), quotes_client(),
                budget=query.validated_data.get('budget'),
            )
        except (ValueError, KeyError, TypeError, InvalidOperation):
            return Response({'detail': 'В результате анкеты отсутствует корректная доля акций.'}, status=422)
        except OSError:
            return Response({'detail': 'Источник котировок временно недоступен.'}, status=503)
        return Response(result, headers={'Cache-Control': 'private, no-store'})
