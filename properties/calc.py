"""حسابات مالية نقية: خطط الدفع، القسط التمويلي، والاستطاعة.

لا توجد هنا أي قيم تجارية افتراضية: نسب الدفعة الأولى ومدد الأقساط تأتي من
خطط الدفع التي يضبطها الأدمن، وهامش الربح يدخله المستخدم بنفسه.
"""
from decimal import ROUND_HALF_UP, Decimal


def _q2(value):
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def payment_plan_breakdown(price, down_payment_percent, months):
    """تفكيك خطة دفع: دفعة أولى، والباقي أقساط شهرية متساوية."""
    price = Decimal(str(price))
    down = _q2(price * Decimal(str(down_payment_percent)) / 100)
    remaining = price - down
    monthly = _q2(remaining / months) if months else remaining
    return {
        "price": price,
        "down_payment": down,
        "remaining": remaining,
        "months": months,
        "monthly": monthly,
    }


def mortgage_monthly_payment(principal, annual_rate_percent, years):
    """القسط الشهري لتمويل بهامش ربح سنوي ثابت (صيغة الإطفاء القياسية)."""
    principal = Decimal(str(principal))
    months = int(years) * 12
    if months <= 0:
        return principal
    r = Decimal(str(annual_rate_percent)) / 100 / 12
    if r == 0:
        return _q2(principal / months)
    factor = (1 + r) ** months
    return _q2(principal * r * factor / (factor - 1))


def affordable_principal(monthly_budget, annual_rate_percent, years):
    """أكبر مبلغ تمويل يقابله قسط شهري محدد (عكس صيغة الإطفاء)."""
    monthly_budget = Decimal(str(monthly_budget))
    months = int(years) * 12
    if months <= 0:
        return Decimal("0")
    r = Decimal(str(annual_rate_percent)) / 100 / 12
    if r == 0:
        return _q2(monthly_budget * months)
    factor = (1 + r) ** months
    return _q2(monthly_budget * (factor - 1) / (r * factor))


def amortization_schedule(principal, annual_rate_percent, years):
    """جدول سداد كامل: القسط، هامش الربح، الجزء من الأصل، والرصيد المتبقي.

    القسط الأخير يُغلِق الرصيد بالضبط لتفادي كسور التقريب المتراكمة.
    """
    principal = Decimal(str(principal))
    months = int(float(years) * 12)
    if months <= 0 or principal <= 0:
        return []
    monthly = mortgage_monthly_payment(principal, annual_rate_percent, years)
    r = Decimal(str(annual_rate_percent)) / 100 / 12
    rows = []
    balance = principal
    for i in range(1, months + 1):
        profit = _q2(balance * r)
        principal_part = _q2(monthly - profit)
        if i == months:
            principal_part = balance
        payment = _q2(principal_part + profit)
        balance = _q2(balance - principal_part)
        rows.append({
            "month": i,
            "payment": payment,
            "profit": profit,
            "principal": principal_part,
            "balance": max(balance, Decimal("0")),
        })
    return rows


def rent_vs_own(annual_rent, price, down_percent, annual_rate_percent, years):
    """مقارنة استرشادية بين الإيجار والتملّك خلال المدة نفسها.

    بلا افتراضات مخترعة: لا زيادة إيجار سنوية ولا تغيّر في قيمة العقار؛
    النتائج تعتمد فقط على الأرقام التي يدخلها الزائر.
    """
    annual_rent = Decimal(str(annual_rent))
    price = Decimal(str(price))
    months = int(float(years) * 12)
    down = _q2(price * Decimal(str(down_percent)) / 100)
    loan = price - down
    monthly = mortgage_monthly_payment(loan, annual_rate_percent, years)
    total_paid = _q2(monthly * months + down)
    rows = amortization_schedule(loan, annual_rate_percent, years)
    remaining = rows[-1]["balance"] if rows else loan
    equity = _q2(down + loan - remaining)
    return {
        "monthly_rent": _q2(annual_rent / 12),
        "monthly_mortgage": monthly,
        "down": down,
        "loan": loan,
        "months": months,
        "total_rent": _q2(annual_rent * (Decimal(months) / 12)),
        "total_paid": total_paid,
        "remaining_balance": remaining,
        "equity": equity,
    }
